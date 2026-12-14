# Persian subtitle translation

Goal: better Persian subtitles at the same or lower cost. Four modes (Settings, "Subtitle translation"), one deterministic
normaliser at the end of all of them, a per-video glossary, and a small evaluation harness.

## Modes (`translation_mode`)

| Mode | What happens | Cost (30 min of video) |
|---|---|---|
| `auto` (default) | Old behaviour from the translation provider: Google -> `google`, Ollama -> `local`, OpenRouter/Gemini -> `llm` | - |
| `google` | Free Google draft, sentence level, then the Persian normaliser | 0 |
| `google+llm-fix` | Google draft; heuristics flag suspicious sentences (English left over, glossary term translated differently, odd length ratio, wrong script); the **polish** task model rewrites only those | about 0.001 USD (Claude Haiku 5.5) |
| `llm` | Glossary pass + sentence batches with context and structured JSON output (details below) | about 0.008 USD (Claude Haiku 5.5, before prompt caching) |
| `local` | Ollama, cue batches with checkpoint (unchanged) | 0 |

Recommended: `llm` with `anthropic/claude-haiku-5.5` on OpenRouter for the best value; `google+llm-fix` as the cheapest upgrade.
`llm` uses the **translate** task model (falls back to the polish task model when translate is the free Google provider);
`google+llm-fix` uses the **polish** task model. If no LLM is available a mode degrades to Google instead of failing.

## The `llm` pipeline (`services/translate_llm.py`, `translate_modes.py`)

1. **Glossary pass** (`services/glossary.py`): one cheap call over the whole transcript returns up to 60 terms, names and recurring
   phrases as JSON `{en, fa, keep}` (`keep` = leave in English). It is cached per transcript hash (also reused by another video with
   the same transcript) and stored per video. The user can view and edit it in the watch page ("Translation glossary" under the
   subtitle tracks, API `GET/PUT/DELETE /api/videos/{id}/glossary`). A user edit is never overwritten by a later extraction and
   changes the cache key, so edited terms are re-translated. A failed extraction only means "no glossary".
2. **Main pass**: sentence groups (as for Google) in batches of `translate_sentence_batch` (default 40). Request layout:
   system = style guide, then glossary (the stable, cacheable prefix); user = the previous two sentences with their translations
   (context only), then the batch as `[id] text` lines. Reply: `{"items": [{"id": 12, "fa": "..."}]}`, so alignment is by id.
   - Prompt caching: OpenRouter Anthropic models get a `cache_control` breakpoint on the system prefix; Gemini and other providers
     rely on implicit caching because the prefix is identical and first.
3. **Validation per item**: present, mostly Persian script, sane length ratio, not identical to the source (unless the source only
   contains glossary keep-English terms). Only the failed ids are asked again (3 attempts, backoff with jitter). Items that still fail
   fall back to Google and are listed in `fallback_sentences`. Two consecutive batches where every call errored open a circuit breaker:
   the rest goes to Google at once (no more paid retries against a dead provider).
4. **Reading speed**: cues above `max_cps` (17) are sent to a cheap "shorten" pass (only those cues, 2 attempts); a result is kept only
   when it is shorter and still passes the ratio check.
5. **Normaliser** (`domain/persian.py`) and cue distribution keep timing untouched.

Resumability and cancel: validated sentences are persisted per batch in the translation cache under
`llm:<model>:<glossary hash>:<prompt version>`, so a cancelled or crashed job continues without paying twice; cancel is checked
between batches and between retry attempts. A changed model, glossary or prompt version never reuses older sentences. Existing Google
cache entries and checkpoints keep working.

## Persian normaliser (`domain/persian.py`)

`normalize(text, digits="keep"|"persian"|"latin")`, pure and idempotent, applied to every provider's output:
Arabic ي/ك/ى to ی/ک, tatweel removed; half space (ZWNJ) after می/نمی, before ها/های/تر/ترین... and in common compounds
(نرم‌افزار, برنامه‌نویسی, خانه‌ای); `, ; ?` to `، ؛ ؟`; straight and curly quotes to «»; no space before punctuation, one after;
collapsed spaces. Digits are left alone unless `persian_digits` says otherwise. Latin words, formulas (`x^2 + 3x = 7`), numbers with
units, code spans, URLs and e-mail addresses are masked first and restored byte for byte: nothing inside an LTR run is altered.

## Cost and usage

Every provider call adds to a per-job `Usage` (input, output, cached tokens; OpenRouter also reports the cost). The final job
message is e.g. `llm · 41.3k tokens · $0.0079 · 2 via Google`; the same data is stored in `translation_info` (migration 7) and returned
by `GET /api/videos/{id}/translation/fa`. Without a reported cost the built-in price table is used (an upper bound, cached input is
cheaper). `services/model_catalog.py` holds the recommendations and the per-mode token estimates (`TOKENS_30MIN`).

## Evaluation harness

`python scripts/eval_translation.py` (backend venv). Dry run by default: prints the test-set size and the estimated cost per mode,
no network. `--live` runs the 30-sentence test set (`scripts/eval_translation_set.py`, hand-written references and glossary) through
`google`, `google+llm-fix` and `llm` and prints chrF (character n-grams 1-6, beta 2), glossary violations, cues above 17 cps,
Google fallbacks, tokens and cost. Real calls need `--live`; the LLM modes also need `OPENROUTER_API_KEY` in the environment (the free
Google endpoint needs none). `--modes` and `--model` select what to run. It uses a throwaway database and never touches `data/`.

## Why quality goes up while cost stays flat

- The same Persian normaliser fixes the typography problems Google leaves (half spaces, punctuation, ی/ک), for free.
- The glossary makes terms consistent across the whole video, which a per-batch prompt cannot do.
- Bigger batches (40 instead of 10) send the style guide fewer times, and the stable prefix is cached, so input cost per sentence
  falls even though the glossary pass adds about 7k input tokens once per video.
- Retrying only failed ids, validating each item and shortening only fast cues avoids re-paying for good output.
- `google+llm-fix` pays for an LLM only where a cheap heuristic says Google was probably wrong.
