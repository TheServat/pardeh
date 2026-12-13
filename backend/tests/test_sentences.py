import threading

import httpx
import pytest

from pardeh.adapters.translators import GoogleTranslator, OllamaTranslator, TranslationError
from pardeh.domain.subtitles import Cue
from pardeh.services.sentences import TranslationCache, distribute, group_sentences, pack, translate_cues_by_sentence
from pardeh.adapters.db import Database

CUES = [Cue(0, 1.5, "Hello and welcome"), Cue(1.5, 3, "to the show."), Cue(3.2, 4, "Today we talk"), Cue(4, 6, "about subtitles and how they work."),
        Cue(10, 11, "A separate line")]


def test_group_sentences_by_punctuation_and_pause():
    assert group_sentences(CUES) == [[0, 1], [2, 3], [4]]


def test_distribute_keeps_timing_proportions_and_line_length():
    cues = [Cue(0, 1, "a"), Cue(1, 4, "b")]
    parts = distribute("یک دو سه چهار پنج شش هفت هشت", cues)
    assert len(parts) == 2 and len(parts[0].split()) < len(parts[1].split())
    assert all(len(line) <= 42 for p in parts for line in p.split("\n")) and all(p.count("\n") <= 1 for p in parts)
    assert distribute("تک", [Cue(0, 1, "x"), Cue(1, 2, "y")]) == ["تک", "…"]


def test_pack_respects_request_size():
    packs = pack([(i, "x" * 1000) for i in range(10)], limit=4500)
    assert all(sum(len(t) + 8 for _, t in p) <= 4500 for p in packs) and sum(len(p) for p in packs) == 10


class Fake:
    def __init__(self, drop_when_big=False):
        self.calls = []
        self.drop = drop_when_big

    def translate(self, lines, before, after, src, dst):
        self.calls.append(len(lines))
        out = [l.replace(". ", ". fa:", 1) for l in lines]
        return out[:-1] if self.drop and len(lines) > 1 else out


def run(tr, tmp_path, cache=None):
    cache = cache or TranslationCache(Database(tmp_path / "c.db"))
    seen = []
    out = translate_cues_by_sentence(CUES, tr, cache, "google", "en", "fa", lambda f, m: seen.append((f, m)), threading.Event())
    return out, seen, cache


def test_sentence_translation_keeps_cue_timing_and_reports_real_progress(tmp_path):
    out, seen, _ = run(Fake(), tmp_path)
    assert [(c.start, c.end) for c in out] == [(c.start, c.end) for c in CUES]
    assert "fa:Hello" in out[0].text + out[1].text and seen[-1][0] == 1.0
    assert [f for f, _ in seen] == sorted(f for f, _ in seen)


def test_count_mismatch_falls_back_to_smaller_packs(tmp_path):
    tr = Fake(drop_when_big=True)
    out, _, _ = run(tr, tmp_path)
    assert tr.calls[0] == 3 and tr.calls[-1] == 1 and len(out) == len(CUES)


def test_cache_makes_reruns_instant(tmp_path):
    cache = TranslationCache(Database(tmp_path / "c.db"))
    run(Fake(), tmp_path, cache)
    tr = Fake()
    run(tr, tmp_path, cache)
    assert tr.calls == []


def test_google_backoff_on_429_then_success_and_failure_is_bounded():
    hits = []

    def handler(request):
        hits.append(1)
        return httpx.Response(429) if len(hits) < 3 else httpx.Response(200, json=[[["مرحبا\nسلام", "x"]]])

    g = GoogleTranslator(sleep=lambda s: None, client=httpx.Client(transport=httpx.MockTransport(handler)))
    assert g.translate(["a", "b"], [], [], "en", "fa") == ["مرحبا", "سلام"] and len(hits) == 3
    g2 = GoogleTranslator(sleep=lambda s: None, client=httpx.Client(transport=httpx.MockTransport(lambda r: httpx.Response(429))))
    with pytest.raises(TranslationError, match="google_unavailable"):
        g2.translate(["a"], [], [], "en", "fa")


def test_ollama_sends_small_context_and_keep_alive_and_streams(monkeypatch):
    sent = {}

    class R:
        status_code = 200
        def __enter__(self): return self
        def __exit__(self, *a): return False
        def raise_for_status(self): pass
        def iter_lines(self):
            yield '{"message":{"content":"{\\"translations\\":"}}'
            yield '{"message":{"content":"[\\"x\\"]}"},"done":true,"eval_count":10,"eval_duration":1000000000}'

    def fake_stream(method, url, **kw):
        sent.update(kw["json"])
        return R()

    monkeypatch.setattr(httpx, "stream", fake_stream)
    ticks = []
    t = OllamaTranslator("http://x", "m", 4096)
    t.sub_progress = ticks.append
    assert t.translate(["hello"], [], [], "en", "fa") == ["x"]
    assert sent["options"]["num_ctx"] == 4096 and sent["keep_alive"] == "10m" and sent["stream"] is True
    assert ticks and t.last_tps == 10.0


def test_distribute_snaps_cut_to_clause_end():
    from pardeh.domain.subtitles import Cue
    from pardeh.services.sentences import distribute
    cues = [Cue(0, 2, "a"), Cue(2, 4, "b")]
    parts = distribute("یک دو سه، چهار پنج شش هفت", cues)
    assert parts[0] == "یک دو سه،" and parts[1] == "چهار پنج شش هفت"
