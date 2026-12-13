from pardeh.domain.subtitles import Cue
from pardeh.domain.transcript import (chunk_budget, chunk_transcript, clean_article, fmt_stamp, group_lines,
                                      link_stamps, transcript_hash)
from pardeh.services.chapters import normalize, parse_reply, parse_time
from pardeh.services.search import build_match, highlight, normalize as norm_text
from pardeh.services.subscriptions import BACKOFF_CAP, next_delay, validate_feed_url
from pardeh.domain.errors import Invalid
import pytest


def cues(n=40, step=10.0):
    return [Cue(i * step, i * step + step, f"line number {i} " + "word " * 6) for i in range(n)]


def test_chunks_respect_budget_and_cover_everything():
    cs = cues()
    chunks = chunk_transcript(cs, 400)
    assert len(chunks) > 3
    assert all(len(c.text) < 400 + 100 for c in chunks)
    joined = "\n".join(c.text for c in chunks)
    assert all(f"line number {i} " in joined for i in range(40))
    assert chunks[0].text.startswith("[00:00]") and chunks == sorted(chunks, key=lambda c: c.start)


def test_chunk_budget_keeps_ollama_context_sane():
    assert chunk_budget("ollama", 1024) == chunk_budget("ollama", 4096)  # never below a usable context
    assert chunk_budget("ollama", 32768) == chunk_budget("ollama", 16384)  # never spills to CPU
    assert chunk_budget("gemini", 4096) > chunk_budget("ollama", 4096)


def test_hash_changes_with_text_and_stamps_format():
    a = cues(3)
    b = cues(3)
    b[1] = Cue(10.0, 20.0, "different")
    assert transcript_hash(a) == transcript_hash(cues(3)) != transcript_hash(b)
    assert fmt_stamp(65) == "01:05" and fmt_stamp(3725) == "1:02:05"


def test_clean_article_drops_impossible_citations_and_fences():
    md = clean_article("```markdown\n# T\n\nPoint [00:30] and wrong [99:00].\n```", 120)
    assert "[00:30]" in md and "[99:00]" not in md and "```" not in md and md.endswith("\n")


def test_link_stamps_for_youtube_only():
    assert "(https://youtu.be/abcdefghijk?t=90)" in link_stamps("see [01:30]", "abcdefghijk")
    assert link_stamps("see [01:30]", None) == "see [01:30]"


def test_group_lines_packs_by_size():
    g = group_lines("\n".join(["a" * 30] * 10), 100)
    assert len(g) == 4 and all(len(x) <= 100 for x in g)


def test_chapter_parsing_and_normalising():
    assert parse_time("1:02:03") == 3723 and parse_time("[05:10]") == 310 and parse_time("x") is None
    items = parse_reply('Sure!\n```json\n{"chapters":[{"time":"05:00","title":"B"},{"time":"00:20","title":"A"},{"time":"05:03","title":"dup"},{"time":"99:00","title":"late"}]}\n```')
    out = normalize(items, 600)
    assert out == [(0.0, "A"), (300.0, "B")]  # sorted, first at 0, near-duplicate and out-of-range dropped
    with pytest.raises(Exception):
        parse_reply("no json here")


def test_search_normalisation_match_and_highlight():
    assert norm_text("كتاب ي ۱۲۳ می‌خواهم") == "کتاب ی 123 می خواهم"
    assert build_match('foo "bar" OR *') == ('"foo" "bar" "OR"*', ["foo", "bar", "OR"])
    assert build_match("  ") == ("", [])
    segs = highlight("The Quick brown fox", ["quick", "fo"])
    assert [(s["text"], s["hit"]) for s in segs] == [("The ", False), ("Quick", True), (" brown ", False), ("fox", True)]
    assert "".join(s["text"] for s in highlight("می‌خواهم", ["خواهم"])) == "می‌خواهم"  # offsets stay valid for the original


def test_feed_url_validation_and_backoff():
    assert validate_feed_url("https://www.youtube.com/@name")
    assert validate_feed_url("https://www.youtube.com/playlist?list=PLabcdefghij")
    for bad in ("https://example.com/@x", "https://www.youtube.com/watch?v=abcdefghijk", "ftp://youtube.com/@x"):
        with pytest.raises(Invalid):
            validate_feed_url(bad)
    d = [next_delay(n, 6 * 3600, rng=lambda: 0.5) for n in range(0, 12)]
    assert d[0] == 6 * 3600 and d[1] == 15 * 60 and d[2] == 30 * 60  # normal interval, then exponential from 15 min
    assert max(d) <= BACKOFF_CAP * 1.1  # bounded
    assert next_delay(1, 3600, needs_cookies=True, rng=lambda: 0.5) >= 6 * 3600  # bot check: long cool-off at once
