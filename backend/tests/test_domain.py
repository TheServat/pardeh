import pytest

from pardeh.domain.errors import Invalid
from pardeh.domain.subtitles import (Cue, Word, clean_auto_captions, format_timestamp, parse_cues,
                                     parse_timestamp, segment_words, to_srt, to_vtt)
from pardeh.domain.urls import safe_join, validate_http_url, youtube_playlist_id, youtube_video_id


def test_timestamps_roundtrip():
    assert parse_timestamp("01:02:03.500") == 3723.5
    assert parse_timestamp("02:03,250") == 123.25
    assert format_timestamp(3723.5) == "01:02:03.500"
    assert format_timestamp(1.5, ",") == "00:00:01,500"


def test_vtt_srt_roundtrip():
    cues = [Cue(1, 2.5, "Hello"), Cue(3, 4, "Two\nlines")]
    assert parse_cues(to_vtt(cues)) == cues
    assert parse_cues(to_srt(cues)) == cues
    assert to_srt(cues).startswith("1\n00:00:01,000 --> 00:00:02,500\nHello")


def test_parse_skips_garbage():
    assert parse_cues("WEBVTT\n\nNOTE x\n\nbad --> worse\nfoo\n\n00:01.000 --> 00:02.000 align:start\nok") == [Cue(1, 2, "ok")]


def test_clean_rolling_auto_captions():
    raw = parse_cues(
        "WEBVTT\n\n00:00:01.000 --> 00:00:03.000\nhello<00:00:01.500><c> world</c>\n\n"
        "00:00:03.000 --> 00:00:03.050\nhello world\n\n"
        "00:00:03.050 --> 00:00:05.000\nhello world\nsecond line\n")
    out = clean_auto_captions(raw)
    assert [c.text for c in out] == ["hello world", "second line"]
    assert out[0].end <= out[1].start


def test_segment_words_limits():
    words = [Word(i * 0.4, i * 0.4 + 0.3, f"word{i}") for i in range(30)]
    cues = segment_words(words)
    assert len(cues) > 1
    for c in cues:
        assert len(c.text.replace("\n", " ")) <= 84 and c.text.count("\n") <= 1
        assert c.end - c.start <= 6.5
    assert cues[0].start == 0


def test_segment_splits_on_gap_and_sentence():
    words = [Word(0, .5, "Hello"), Word(.5, 1, "there."), Word(1, 1.5, "Hi"), Word(5, 5.5, "later")]
    assert [c.text for c in segment_words(words, max_chars=8)] == ["Hello\nthere.", "Hi", "later"]


def test_url_validation():
    assert validate_http_url(" https://youtu.be/abc ") == "https://youtu.be/abc"
    for bad in ("file:///etc/passwd", "javascript:alert(1)", "ftp://x", "notaurl", ""):
        with pytest.raises(Invalid):
            validate_http_url(bad)
    assert youtube_video_id("https://www.youtube.com/watch?v=dQw4w9WgXcQ&list=PLx") == "dQw4w9WgXcQ"
    assert youtube_video_id("https://youtu.be/dQw4w9WgXcQ") == "dQw4w9WgXcQ"
    assert youtube_video_id("https://evil.com/watch?v=dQw4w9WgXcQ") is None
    assert youtube_playlist_id("https://www.youtube.com/playlist?list=PLabcdefghijk") == "PLabcdefghijk"


def test_safe_join(tmp_path):
    assert safe_join(tmp_path, "a/b.txt") == (tmp_path / "a" / "b.txt").resolve()
    with pytest.raises(Invalid):
        safe_join(tmp_path, "../x")
    with pytest.raises(Invalid):
        safe_join(tmp_path, "a/../../x")
