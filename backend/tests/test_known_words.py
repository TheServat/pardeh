"""Lemma-lite, known words, word statuses and the cached comprehension score."""
from __future__ import annotations

import pytest

from pardeh.domain.lemma import lemma, words
from pardeh.domain.subtitles import Cue
from .test_learning import vid  # noqa: F401  (fixture)


@pytest.mark.parametrize("word,expected", [
    ("Dogs", "dog"), ("boxes", "box"), ("cities", "city"), ("studied", "study"), ("stopped", "stop"), ("running", "run"),
    ("making", "make"), ("created", "create"), ("walked", "walk"), ("going", "go"), ("children", "child"), ("loved", "love"),
    ("happily", "happy"), ("this", "this"), ("class", "class"), ("news", "news"), ("Don't", "don"), ("it's", "it"), ("the", "the"),
    ("went", "go"), ("“Hello,”", "hello"),
])
def test_lemma_lite(word, expected):
    assert lemma(word) == expected


def test_words_tokenizer_keeps_apostrophes_and_skips_numbers():
    assert words("It's 5 o'clock, state-of-the-art!") == ["It's", "o'clock", "state-of-the-art"]


@pytest.fixture
def track(env, vid):  # noqa: F811
    env.svc.lib.save_subtitle(vid, "en", "manual", [Cue(0, 1, "The dogs were running"), Cue(1, 2, "Running dogs run")])
    return vid


def test_status_map_and_marking_known_is_idempotent(env, track):
    st = env.get(f"/api/videos/{track}/words").json()
    assert st["dogs"] == "new" and st["running"] == "new" and set(st) == {"the", "dogs", "were", "running", "run"}
    assert env.post("/api/words/known", json={"word": "Dog"}).json() == {"lemma": "dog"}
    assert env.post("/api/words/known", json={"word": "dogs"}).status_code == 200
    assert env.get(f"/api/videos/{track}/words").json()["dogs"] == "known"
    env.post("/api/vocabulary", json={"word": "running", "video_id": track, "sentence": "x"})
    assert env.get(f"/api/videos/{track}/words").json()["running"] == "learning"
    env.post("/api/words/known", json={"word": "run"})  # known wins over learning
    assert env.get(f"/api/videos/{track}/words").json()["running"] == "known"
    assert env.delete("/api/words/known/dog").status_code == 204
    assert env.get(f"/api/videos/{track}/words").json()["dogs"] == "new"
    assert env.post("/api/words/known", json={"word": "123"}).status_code == 422


def test_comprehension_is_cached_and_invalidated(env, track):
    assert env.get(f"/api/videos/{track}/comprehension").json() == {"percent": 0, "known": 0, "total": 7}
    env.post("/api/words/known", json={"word": "dog"})
    assert env.get(f"/api/videos/{track}/comprehension").json() == {"percent": 29, "known": 2, "total": 7}
    calls = []
    real = env.svc.lib.subtitle_file
    from pardeh.services import known_words as kw
    orig = kw.KnownWords._tokens
    kw.KnownWords._tokens = lambda self, v: calls.append(v) or orig(self, v)
    try:
        env.get(f"/api/videos/{track}/comprehension")
        assert calls == []  # served from the cache
        env.svc.lib.save_subtitle(track, "en", "edited", [Cue(0, 1, "dog dog")])  # the track changed
        assert env.get(f"/api/videos/{track}/comprehension").json() == {"percent": 100, "known": 2, "total": 2}
        assert calls == [track]
    finally:
        kw.KnownWords._tokens = orig
    assert env.get("/api/library/comprehension").json() == {str(track): 100}


def test_comprehension_without_english_track(env, sample_mp4):
    other = env.post("/api/videos/import", json={"path": str(sample_mp4)}).json()["id"]
    assert env.get(f"/api/videos/{other}/comprehension").json()["percent"] is None
    assert env.get("/api/videos/999/comprehension").status_code == 404
