"""Compare the translation modes on a small fixed test set: chrF, glossary consistency, reading-speed violations, cost.

Dry run by default (no network): prints the test set size and the estimated cost per mode.
`--live` makes real API calls, and only when the needed key is in the environment (OPENROUTER_API_KEY for the LLM modes;
the free Google endpoint needs none). Run from the backend venv:  python scripts/eval_translation.py --live
"""
from __future__ import annotations

import argparse
import os
import sys
import tempfile
import threading
from collections import Counter
from pathlib import Path
from typing import Callable

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "backend"), str(ROOT / "scripts")]

from eval_translation_set import GLOSSARY, SET  # noqa: E402
from pardeh.adapters.db import Database  # noqa: E402
from pardeh.domain.subtitles import Cue  # noqa: E402
from pardeh.services.glossary import GlossaryStore  # noqa: E402
from pardeh.services.model_catalog import TOKENS_30MIN, estimate_cost, static_price  # noqa: E402
from pardeh.services.sentences import TranslationCache  # noqa: E402
from pardeh.services.settings import Settings  # noqa: E402
from pardeh.services.translate_modes import Env, run  # noqa: E402
from pardeh.services.translate_quality import MAX_CPS, glossary_violations, too_fast  # noqa: E402

MODES = ("google", "google+llm-fix", "llm")
DEFAULT_MODEL = "anthropic/claude-haiku-5.5"


def _ngrams(s: str, n: int) -> Counter:
    s = "".join(s.split())  # chrF ignores whitespace
    return Counter(s[i:i + n] for i in range(len(s) - n + 1))


def chrf(hyp: str, ref: str, max_n: int = 6, beta: float = 2.0) -> float:
    """Character n-gram F-score (chrF, beta=2 weights recall) in 0..100, averaged over n-gram orders."""
    precs, recs = [], []
    for n in range(1, max_n + 1):
        h, r = _ngrams(hyp, n), _ngrams(ref, n)
        if not h or not r:
            continue
        match = sum((h & r).values())
        precs.append(match / sum(h.values()))
        recs.append(match / sum(r.values()))
    if not precs:
        return 0.0
    p, r = sum(precs) / len(precs), sum(recs) / len(recs)
    return 0.0 if p + r == 0 else 100 * (1 + beta ** 2) * p * r / (beta ** 2 * p + r)


def build_cues(rows: list[tuple[str, str]] = SET) -> list[Cue]:
    """One cue per sentence; the duration follows the reference length at a comfortable 14 characters per second."""
    cues, t = [], 0.0
    for en, fa in rows:
        d = max(1.5, len(fa) / 14)
        cues.append(Cue(t, t + d, en))
        t += d + 0.3
    return cues


def evaluate(mode: str, cues: list[Cue], refs: list[str], env_factory: Callable[[Path], Env]) -> dict:
    with tempfile.TemporaryDirectory() as d:  # a throwaway database: the user's data is never touched
        result = run(mode, cues, env_factory(Path(d)))
    hyp = [c.text.replace("\n", " ") for c in result.cues]
    return {"mode": mode, "ran_as": result.info["mode"], "chrf": sum(chrf(h, r) for h, r in zip(hyp, refs)) / len(refs),
            "glossary_violations": glossary_violations([c.text for c in cues], hyp, GLOSSARY),
            "cps_violations": len(too_fast(result.cues, MAX_CPS)), "cost_usd": result.info.get("cost_usd"),
            "tokens": result.info.get("input_tokens", 0) + result.info.get("output_tokens", 0),
            "fallback": len(result.info.get("fallback_sentences", [])), "output": hyp}


def live_env_factory(key: str, model: str) -> Callable[[Path], Env]:
    """Real providers (free Google endpoint, OpenRouter with `key`). Only ever built under --live."""
    from pardeh.adapters.translators import GoogleTranslator, OpenRouterTranslator

    def make(tmp: Path) -> Env:
        db = Database(tmp / "eval.db")
        with db.tx() as c:
            c.execute("INSERT INTO videos(id, title, status) VALUES(1, 'eval', 'ready')")
        store = GlossaryStore(db)
        store.save_edited(1, GLOSSARY)  # the reference glossary, as if the user had reviewed it
        llm = OpenRouterTranslator(key, model) if key else None
        return Env(Settings(), TranslationCache(db), store, GoogleTranslator(), llm, llm, None, 1, lambda f, m: None, threading.Event())
    return make


def dry_run_costs(model: str) -> dict[str, float | None]:
    """Estimated USD for a 30-minute video per mode, from the built-in prices (no network)."""
    price = static_price(model)
    pi, po = price if price else (None, None)
    return {"google": 0.0, "google+llm-fix": estimate_cost("polish", pi, po), "llm": estimate_cost("translate", pi, po)}


def format_report(rows: list[dict]) -> str:
    head = f"{'mode':<16}{'chrF':>7}{'glossary':>10}{'cps>' + str(int(MAX_CPS)):>8}{'fallback':>10}{'tokens':>9}{'cost USD':>11}"
    lines = [head, "-" * len(head)]
    for r in rows:
        cost = "-" if r["cost_usd"] is None else f"{r['cost_usd']:.5f}"
        lines.append(f"{r['mode']:<16}{r['chrf']:>7.1f}{r['glossary_violations']:>10}{r['cps_violations']:>8}{r['fallback']:>10}{r['tokens']:>9}{cost:>11}")
    return "\n".join(lines)


def main(argv: list[str] | None = None, env_factory: Callable[[Path], Env] | None = None, out: Callable[[str], None] = print) -> list[dict]:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--live", action="store_true", help="make real API calls (needs OPENROUTER_API_KEY for the LLM modes)")
    ap.add_argument("--modes", default=",".join(MODES), help="comma separated: " + ", ".join(MODES))
    ap.add_argument("--model", default=DEFAULT_MODEL, help="OpenRouter model for the LLM modes")
    args = ap.parse_args(argv)
    modes = [m for m in args.modes.split(",") if m]
    bad = [m for m in modes if m not in MODES]
    if bad:
        ap.error(f"unknown mode(s): {', '.join(bad)}")
    cues, refs = build_cues(), [fa for _, fa in SET]
    out(f"{len(SET)} sentences, {len(GLOSSARY)} glossary terms, model {args.model}")
    key = os.environ.get("OPENROUTER_API_KEY", "")
    live = env_factory is None
    if live:
        if not args.live:
            out("Dry run (no network). Estimated cost of a 30-minute video per mode (USD): "
                + ", ".join(f"{m}={'?' if c is None else format(c, '.4f')}" for m, c in dry_run_costs(args.model).items()))
            out("Pass --live to translate the test set with real providers.")
            return []
        env_factory = live_env_factory(key, args.model)
    rows = []
    for m in modes:
        if live and m != "google" and not key:
            out(f"skipping {m}: OPENROUTER_API_KEY is not set")
            continue
        rows.append(evaluate(m, cues, refs, env_factory))
    out(format_report(rows))
    return rows


if __name__ == "__main__":
    main()
