import pytest

from pardeh.domain.errors import Invalid
from pardeh.domain.subtitles import (Cue, plan_subtitles, Word, clean_auto_captions, format_timestamp, parse_cues,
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
    assert [c.text for c in out] == ["hello world second line"]  # fragments merged into one readable cue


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


AUTO_VTT = """WEBVTT
Kind: captions
Language: en

00:00:00.320 --> 00:00:03.510 align:start position:0%
hello<00:00:00.640><c> and</c><00:00:00.800><c> welcome</c>

00:00:03.510 --> 00:00:03.520 align:start position:0%
hello and welcome
 
00:00:03.520 --> 00:00:06.230 align:start position:0%
hello and welcome
to<00:00:03.840><c> the</c><00:00:04.000><c> show.</c>

00:00:06.230 --> 00:00:06.240 align:start position:0%
to the show.
 
00:00:06.240 --> 00:00:09.000 align:start position:0%
to the show.
today<00:00:06.800><c> we</c><00:00:07.000><c> talk</c>

00:00:09.000 --> 00:00:09.010 align:start position:0%
today we talk
 
00:00:09.010 --> 00:00:12.000 align:start position:0%
today we talk
about<00:00:09.500><c> subtitles</c>
"""


def test_youtube_auto_caption_fixture_is_cleaned():
    out = clean_auto_captions(parse_cues(AUTO_VTT))
    texts = [c.text.replace("\n", " ") for c in out]
    assert texts == ["hello and welcome to the show.", "today we talk about subtitles"]
    assert all("<" not in c.text for c in out)
    assert all(a.end <= b.start for a, b in zip(out, out[1:]))
    assert all(c.text.count("\n") <= 1 and c.end > c.start for c in out)


def test_plan_subtitles_policy():
    both = ["fa", "en"]
    assert plan_subtitles(["en", "fa"], ["en", "fa"], both) == [("en", "en"), ("fa", "fa")]
    assert plan_subtitles([], ["en-orig", "en", "fa"], both) == [("en-orig", "en"), ("fa", "fa-yt")]
    assert plan_subtitles([], ["en", "fa"], both) == [("en", "en"), ("fa", "fa-yt")]      # spoken English, no -orig
    assert plan_subtitles([], ["de-orig", "en", "fa"], both) == [("fa", "fa-yt")]          # en would be a translation
    assert plan_subtitles([], [], both) == []
    assert plan_subtitles(["fa"], [], ["en"]) == []


ROLLING_VTT = """WEBVTT
Kind: captions
Language: en

00:00:00.080 --> 00:00:01.990 align:start position:0%
 
Give<00:00:00.240><c> me</c><00:00:00.400><c> 24</c><00:00:00.800><c> minutes.</c><00:00:01.360><c> I</c><00:00:01.520><c> will</c>

00:00:01.990 --> 00:00:02.000 align:start position:0%
Give me 24 minutes. I will
 

00:00:02.000 --> 00:00:04.070 align:start position:0%
Give me 24 minutes. I will
make<00:00:02.560><c> it</c><00:00:02.800><c> [music]</c><00:00:03.000><c> click,</c><00:00:03.600><c> forever.</c>
"""


def test_word_timed_captions_keep_first_line_and_word_times():
    from pardeh.domain.subtitles import parse_timed_words
    words = parse_timed_words(ROLLING_VTT)
    assert [w.text for w in words] == ["Give", "me", "24", "minutes.", "I", "will", "make", "it", "click,", "forever."]
    assert words[0].start == 0.08 and words[3].start == 0.8 and words[3].end == 1.36
    assert words[-1].start == 3.6 and words[-1].end == 4.07


def test_auto_captions_become_sentence_aligned_cues():
    from pardeh.domain.subtitles import auto_captions_to_cues
    cues = auto_captions_to_cues(ROLLING_VTT)
    assert [c.text.replace("\n", " ") for c in cues] == ["Give me 24 minutes.", "I will make it click, forever."]
    assert cues[0].start == 0.08 and cues[1].start == 1.36
    assert cues[0].end <= cues[1].start  # reading tail never overlaps the next cue
    assert all("<" not in c.text and "[" not in c.text for c in cues)


def test_whitespace_line_does_not_drop_a_cue():
    assert parse_cues("WEBVTT\n\n00:00:01.000 --> 00:00:02.000\n \nhello\n") == [Cue(1, 2, "hello")]


def test_forced_cut_prefers_clause_break_and_sentence_end_stays():
    words = [Word(i * 0.3, i * 0.3 + 0.25, t) for i, t in enumerate(
        "one two three four, five six seven eight nine ten eleven twelve thirteen done.".split())]
    texts = [c.text.replace("\n", " ") for c in segment_words(words, max_chars=20)]
    assert texts[0] == "one two three four,"
    assert texts[-1].endswith("done.") and texts[-1] != "done."
