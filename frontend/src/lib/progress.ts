import type { Job } from '../types'

export type JobKind = Job['kind']
export type UiState = 'idle' | 'queued' | 'running' | 'done' | 'failed'

export interface Progress {
  state: UiState
  /** 0..100, or null when the real value is unknown (indeterminate). */
  pct: number | null
  stage: string          // i18n key
  detail: string         // e.g. "3/10" or "2.1MiB/s"
  jobId?: number
  error?: string
}

export const idle: Progress = { state: 'idle', pct: null, stage: '', detail: '' }

/** Latest job (highest id) for a video and kind, or undefined. */
export function latestJob(jobs: Iterable<Job>, videoId: number, kind: JobKind): Job | undefined {
  let best: Job | undefined
  for (const j of jobs) if (j.kind === kind && j.payload?.video_id === videoId && (!best || j.id > best.id)) best = j
  return best
}

/** Map a backend job to what the UI shows; real values only, indeterminate when unknown. */
export function describe(job: Job | undefined): Progress {
  if (!job) return idle
  if (job.status === 'cancelled') return idle
  if (job.status === 'done') return { state: 'done', pct: 100, stage: '', detail: '', jobId: job.id }
  if (job.status === 'failed') return { state: 'failed', pct: null, stage: '', detail: '', jobId: job.id, error: job.message }
  const msg = job.message ?? ''
  let stage = 'stage_working'; let detail = ''
  const batch = /^batch (\d+)\/(\d+)$/.exec(msg)
  const sent = /^sentence (\d+)\/(\d+)$/.exec(msg)
  if (msg === 'preparing') stage = 'stage_extracting'
  else if (msg === 'transcribing') stage = 'stage_transcribing'
  else if (msg === 'loading model') stage = 'stage_loadingModel'
  else if (sent) { stage = 'stage_sentences'; detail = `${sent[1]}/${sent[2]}` }
  else if (batch) { stage = 'stage_translating'; detail = `${batch[1]}/${batch[2]}` }
  else if (job.kind === 'download') { stage = 'stage_downloading'; detail = msg === 'downloading' ? '' : msg }
  else if (job.kind === 'subtitles' || job.kind === 'resolve') stage = 'stage_contacting'
  else if (job.kind === 'transcribe') stage = 'stage_transcribing'
  else if (job.kind === 'translate') stage = 'stage_translating'
  if (job.status === 'queued') return { state: 'queued', pct: null, stage: 'stage_queued', detail: '', jobId: job.id }
  const known = job.progress > 0
  return { state: 'running', pct: known ? Math.round(job.progress * 100) : null, stage, detail, jobId: job.id }
}

/** Displayed value never moves backwards within one attempt of one job. */
export function monotonic(prev: { key: string; pct: number } | null, key: string, pct: number | null): { key: string; pct: number | null } {
  if (pct === null) return { key, pct: prev?.key === key ? prev.pct : null }
  return { key, pct: prev && prev.key === key ? Math.max(prev.pct, pct) : pct }
}

/** Aggregate several jobs (playlist actions): n of m finished, mean progress. */
export function aggregate(jobs: Job[]): Progress & { done: number; total: number } {
  const total = jobs.length
  const done = jobs.filter((j) => j.status === 'done').length
  const active = jobs.filter((j) => j.status === 'queued' || j.status === 'running')
  const failed = jobs.filter((j) => j.status === 'failed')
  if (!total) return { ...idle, done, total }
  const mean = Math.round((jobs.reduce((n, j) => n + (j.status === 'done' ? 1 : j.status === 'running' ? j.progress : 0), 0) / total) * 100)
  if (active.length) return { state: 'running', pct: mean, stage: 'stage_playlist', detail: `${done}/${total}`, done, total }
  if (failed.length) return { state: 'failed', pct: null, stage: '', detail: `${done}/${total}`, error: failed[0].message, done, total }
  return { state: done === total ? 'done' : 'idle', pct: 100, stage: '', detail: `${done}/${total}`, done, total }
}
