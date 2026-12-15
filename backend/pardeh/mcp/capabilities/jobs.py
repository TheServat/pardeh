"""Jobs: start and follow downloads, transcription, translation, summaries and chapters; cancel and wait with a timeout."""
from __future__ import annotations

import asyncio
import time
from typing import Any, Literal

from pydantic import Field

from ...domain.errors import NotFound
from ..registry import Effect, Out, Scope, Strict, capability
from ._common import ItemsOut, Length, Limit, SummaryLang, VideoArgs, VideoId, page

ACTIVE = ("queued", "running")
MAX_WAIT = 600.0
POLL = 0.5
PAID = ("openrouter", "gemini")


def public_job(j: dict[str, Any]) -> dict[str, Any]:
    keys = ("id", "kind", "status", "progress", "message", "title", "attempts", "created_at", "updated_at")
    return {k: j.get(k) for k in keys}


class JobArgs(Strict):
    job_id: int = Field(ge=1)


class JobListArgs(Strict):
    status: Literal["active", "finished", "all"] = "all"
    limit: Limit = 30


class JobOut(Out):
    job: dict[str, Any]


@capability("job_list", title="List jobs", scope=Scope.READ, effect=Effect.READ, input=JobListArgs, output=ItemsOut, third_party=True)
def job_list(ctx, a: JobListArgs):
    """Recent jobs (downloads, transcription, translation, summaries) with status and real progress (0 to 1)."""
    jobs = ctx.svc.queue.list(500)
    if a.status == "active":
        jobs = [j for j in jobs if j["status"] in ACTIVE]
    elif a.status == "finished":
        jobs = [j for j in jobs if j["status"] not in ACTIVE]
    return page([public_job(j) for j in jobs[:a.limit]])


@capability("job_get", title="Get one job", scope=Scope.READ, effect=Effect.READ, input=JobArgs, output=JobOut, third_party=True)
def job_get(ctx, a: JobArgs):
    """Status and progress (0 to 1) of one job."""
    return {"job": public_job(ctx.svc.queue.get(a.job_id))}


class WaitArgs(JobArgs):
    timeout_seconds: float = Field(60, ge=1, le=MAX_WAIT, description="Give up waiting after this long (the job keeps running)")


class WaitOut(Out):
    job: dict[str, Any]
    finished: bool
    waited_seconds: float


@capability("job_wait", title="Wait for a job to finish", scope=Scope.READ, effect=Effect.READ, input=WaitArgs, output=WaitOut, long_running=True,
            third_party=True)
async def job_wait(ctx, a: WaitArgs):
    """Wait until the job is done, failed or cancelled, or the timeout passes (then finished=false and the job keeps running).
    Sends progress notifications when the client asks for them; cancelling this call does not cancel the job."""
    t0 = time.monotonic()
    last = -1.0
    while True:
        job = await asyncio.to_thread(ctx.svc.queue.get, a.job_id)
        done = job["status"] not in ACTIVE
        if job["progress"] != last:
            last = job["progress"]
            await ctx.progress(last, 1.0, job.get("message") or job["status"])
        waited = time.monotonic() - t0
        if done or waited >= a.timeout_seconds:
            return {"job": public_job(job), "finished": done, "waited_seconds": round(waited, 1)}
        await asyncio.sleep(min(POLL, max(a.timeout_seconds - waited, 0.05)))


@capability("job_cancel", title="Cancel a job", scope=Scope.JOBS, effect=Effect.WRITE, input=JobArgs, output=JobOut, idempotent=True)
def job_cancel(ctx, a: JobArgs):
    """Cancel a queued or running job (idempotent)."""
    return {"job": public_job(ctx.svc.queue.cancel(a.job_id))}


@capability("job_retry", title="Retry a failed or cancelled job", scope=Scope.JOBS, effect=Effect.WRITE, input=JobArgs, output=JobOut, idempotent=True)
def job_retry(ctx, a: JobArgs):
    """Queue a failed or cancelled job again (the same job is returned if it is already active)."""
    return {"job": public_job(ctx.svc.queue.retry(a.job_id))}


# ---- starting work --------------------------------------------------------------------------------------------------
def _minutes(ctx, video_id: int) -> float:
    try:
        return float(ctx.svc.lib.raw_video(video_id)["duration"] or 0) / 60
    except NotFound:
        return 0.0


def llm_confirm(ctx, task: str, provider: str | None) -> str | None:
    """Reason to confirm when a call would spend money (a paid API) or the user's own agent's tokens (sampling)."""
    chosen = provider or ctx.svc.settings.get().model_for(task).provider
    if chosen in PAID:
        return f"This uses the paid provider {chosen} and may cost money"
    if chosen == "mcp-sampling":
        return "This asks your connected agent's model to do the work and uses its tokens"
    return None


@capability("transcribe_start", title="Generate English subtitles (speech to text)", scope=Scope.JOBS, effect=Effect.COSTLY, input=VideoArgs,
            output=JobOut, idempotent=True, long_running=True,
            confirm=lambda ctx, a: (f"Transcribing {_minutes(ctx, a.video_id):.0f} minutes of audio takes a lot of GPU/CPU time"
                                    if _minutes(ctx, a.video_id) > 30 else None))
def transcribe_start(ctx, a: VideoArgs):
    """Start speech-to-text for a video that has no subtitles (local model). Returns the job; follow it with job_wait.
    Long videos (over 30 minutes) need the user's confirmation."""
    return {"job": public_job(ctx.svc.pipes.submit_transcribe(a.video_id))}


@capability("subtitles_refetch_start", title="Fetch YouTube subtitles again", scope=Scope.JOBS, effect=Effect.NETWORK, input=VideoArgs, output=JobOut,
            idempotent=True)
def subtitles_refetch_start(ctx, a: VideoArgs):
    """Fetch YouTube subtitles again for an already downloaded video (no media download)."""
    return {"job": public_job(ctx.svc.pipes.submit_subtitle_fetch(a.video_id))}


class TranslateStartArgs(VideoArgs):
    provider: Literal["google", "builtin", "ollama", "openrouter", "gemini", "mcp-sampling", "agent"] | None = Field(
        None, description="Overrides the saved translation provider for this job. 'agent' waits for your own agent to translate through "
                          "translate_begin/next_batch/submit_batch/commit; 'mcp-sampling' asks the connected client's model.")


@capability("translate_start", title="Translate English subtitles to Persian with Pisheyar", scope=Scope.JOBS, effect=Effect.COSTLY, input=TranslateStartArgs,
            output=JobOut, idempotent=True, long_running=True,
            confirm=lambda ctx, a: llm_confirm(ctx, "translate", a.provider))
def translate_start(ctx, a: TranslateStartArgs):
    """Run Pisheyar's own translation job (en to fa) with the chosen provider (default: the saved setting). Generates English
    first when missing. Paid providers and mcp-sampling need the user's confirmation. To translate with YOUR OWN model instead,
    use translate_begin."""
    return {"job": public_job(ctx.svc.pipes.submit_translate(a.video_id, provider=a.provider))}


class SummaryStartArgs(VideoArgs):
    lang: SummaryLang = "fa"
    length: Length = "short"
    provider: Literal["ollama", "openrouter", "gemini", "mcp-sampling"] | None = None
    force: bool = Field(False, description="Recompute even when a current summary exists")


class SummaryStartOut(Out):
    cached: bool
    job: dict[str, Any] | None = None


@capability("summary_start", title="Summarize a video with Pisheyar", scope=Scope.JOBS, effect=Effect.COSTLY, input=SummaryStartArgs, output=SummaryStartOut,
            idempotent=True, long_running=True, confirm=lambda ctx, a: llm_confirm(ctx, "summary", a.provider))
def summary_start(ctx, a: SummaryStartArgs):
    """Make a timestamped Markdown summary with Pisheyar's summary provider. cached=true means a current one already exists.
    To write the summary yourself instead, use summary_context and summary_save."""
    r = ctx.svc.discover.summaries.submit(a.video_id, a.lang, a.length, a.provider, a.force)
    return {"cached": r["cached"], "job": public_job(r["job"]) if r["job"] else None}


class ChaptersStartArgs(VideoArgs):
    lang: SummaryLang = "fa"
    provider: Literal["ollama", "openrouter", "gemini", "mcp-sampling"] | None = None
    force: bool = False


@capability("chapters_start", title="Generate chapters with Pisheyar", scope=Scope.JOBS, effect=Effect.COSTLY, input=ChaptersStartArgs, idempotent=True,
            long_running=True, confirm=lambda ctx, a: llm_confirm(ctx, "chapters", a.provider))
def chapters_start(ctx, a: ChaptersStartArgs):
    """Generate chapters with Pisheyar's summary provider (a job). To write chapters yourself use chapters_save."""
    return {"job": public_job(ctx.svc.discover.chapters.submit(a.video_id, a.lang, a.provider, a.force))}
