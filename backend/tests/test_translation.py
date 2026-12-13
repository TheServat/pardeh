import threading

import pytest

from pardeh.adapters.translators import TranslationError, parse_translations
from pardeh.domain.errors import Cancelled
from pardeh.domain.subtitles import Cue
from pardeh.services.translation import translate_cues

CUES = [Cue(i, i + 1, f"line {i}") for i in range(10)]
NOSLEEP = lambda s: None


class Recorder:
    def __init__(self, bad_sizes=()):
        self.calls = []
        self.bad_sizes = bad_sizes

    def translate(self, lines, before, after, src, dst):
        self.calls.append((list(lines), list(before), list(after)))
        if len(lines) in self.bad_sizes:
            return lines[:-1]  # model drops a line
        return [f"fa {l}" for l in lines]


def run(tr, tmp_path, cancel=None, batch=4):
    return translate_cues(CUES, tr, "en", "fa", batch, tmp_path / "ck.json", lambda f, m: None, cancel or threading.Event(), NOSLEEP)


def test_keeps_timing_order_and_gives_context(tmp_path):
    tr = Recorder()
    out = run(tr, tmp_path)
    assert [(c.start, c.end) for c in out] == [(c.start, c.end) for c in CUES]
    assert out[5].text == "fa line 5"
    lines, before, after = tr.calls[1]
    assert lines[0] == "line 4" and before[-1] == "line 3" and after[0] == "line 8"


def test_count_mismatch_splits_batches(tmp_path):
    out = run(Recorder(bad_sizes=(4, 3, 2)), tmp_path)
    assert [c.text for c in out] == [f"fa line {i}" for i in range(10)]


def test_unrecoverable_raises(tmp_path):
    with pytest.raises(TranslationError):
        run(Recorder(bad_sizes=(1, 2, 3, 4)), tmp_path)


def test_resume_from_checkpoint(tmp_path):
    class Dies(Recorder):
        def translate(self, lines, before, after, src, dst):
            if "line 8" in lines:
                raise TranslationError("provider down")
            return super().translate(lines, before, after, src, dst)

    with pytest.raises(TranslationError):
        run(Dies(), tmp_path)
    assert (tmp_path / "ck.json").exists()
    tr = Recorder()
    out = run(tr, tmp_path)
    assert len(tr.calls) == 1 and tr.calls[0][0][0] == "line 8"  # only the unfinished batch is redone
    assert out[0].text == "fa line 0"
    assert not (tmp_path / "ck.json").exists()


def test_cancel(tmp_path):
    ev = threading.Event()
    ev.set()
    with pytest.raises(Cancelled):
        run(Recorder(), tmp_path, ev)


def test_parse_translations():
    assert parse_translations('```json\n{"translations": ["1. a", "b"]}\n```') == ["a", "b"]
    assert parse_translations('["x"]') == ["x"]
    for bad in ("no json", '{"translations": "str"}', '{"a": [1]}'):
        with pytest.raises(TranslationError):
            parse_translations(bad)
