import json
import re
import threading

import pytest

from pardeh.adapters.db import Database
from pardeh.adapters.translators import TranslationError, Usage, parse_translations
from pardeh.domain.errors import Cancelled
from pardeh.domain.subtitles import Cue
from pardeh.services.glossary import GlossaryStore, Term, clean_terms, glossary_hash, parse_terms, render
from pardeh.services.sentences import TranslationCache
from pardeh.services.settings import Settings
from pardeh.services.translate_llm import fix_flagged, parse_items, run_items, shorten_cues, translate_sentences
from pardeh.services.translate_modes import Env, estimate_cost_usd, run
from pardeh.services.translate_quality import cps, flag_draft, glossary_violations, too_fast, validate

NOSLEEP = lambda s: None  # noqa: E731


class FakeLlm:
    """Structured-output model: answers [id] lines with a Persian echo; scripted failures per call."""
    model = "anthropic/claude-haiku-5.5"

    def __init__(self, script=None, glossary_reply=None):
        self.usage, self.calls, self.script, self.glossary_reply = Usage(), [], list(script or []), glossary_reply

    def complete_json(self, system, user, expected_tokens=0):
        self.calls.append((system, user))
        self.usage.add(100, 50, 0, None)
        if "translation glossary" in system:
            if isinstance(self.glossary_reply, Exception):
                raise self.glossary_reply
            return json.dumps({"terms": self.glossary_reply or []})
        step = self.script.pop(0) if self.script else None
        if isinstance(step, Exception):
            raise step
        ids = [int(i) for i in re.findall(r"^\[(\d+)\]", user, re.M)] or [json.loads(l)["id"] for l in user.splitlines() if l.startswith("{")]
        drop = set(step or [])
        if "shorten Persian subtitle" in system:
            return json.dumps({"items": [{"id": i, "fa": "جمله طولانی را نمی‌شود خواند"} for i in ids if i not in drop]})
        return json.dumps({"items": [{"id": i, "fa": f"ترجمه شماره {i}" } for i in ids if i not in drop]})


class FakeGoogle:
    def __init__(self):
        self.calls = 0

    def translate(self, lines, before, after, src, dst):
        self.calls += 1
        return [re.sub(r"^(\d+)\. ", r"\1. گوگل ", l) for l in lines]


def cache(tmp_path):
    return TranslationCache(Database(tmp_path / "c.db"))


def texts(n):
    return [f"This is English sentence number {i}." for i in range(n)]


def run_sent(tmp_path, llm, n=5, batch=40, cancel=None, c=None, glossary=None):
    return translate_sentences(texts(n), llm, glossary or [], c or cache(tmp_path), "llm:k", FakeGoogle(), lambda f, m: None,
                               cancel or threading.Event(), batch, sleep=NOSLEEP)


def test_parse_items_tolerates_fences_and_junk():
    raw = 'sure!\n```json\n{"items": [{"id": 3, "fa": " سلام "}, {"id": "4", "fa": "x"}, {"id": 3, "fa": "dup"}, {"id": 5}, 7]}\n```'
    assert parse_items(raw) == {3: "سلام", 4: "x"}
    assert parse_items('[{"id": 1, "fa": "الف"}]') == {1: "الف"}
    for bad in ("no json", '{"items": "x"}'):
        with pytest.raises(TranslationError):
            parse_items(bad)


def test_main_pass_batches_context_and_stable_prefix(tmp_path):
    llm = FakeLlm()
    out = run_sent(tmp_path, llm, n=5, batch=2, glossary=[Term("Kubernetes", keep=True)])
    assert [llm.calls[i][0] for i in range(3)] == [llm.calls[0][0]] * 3  # same system prefix every call: cache friendly
    assert "Kubernetes => (keep in English)" in llm.calls[0][0] and llm.calls[0][0].startswith("You are a professional subtitle translator") and llm.calls[0][0].index("Glossary") > 100
    assert len(llm.calls) == 3 and out.texts[4] == "ترجمه شماره 4" and not out.fallback
    assert "Previous sentence" not in llm.calls[0][1]
    assert "EN: This is English sentence number 1." in llm.calls[1][1] and "FA: ترجمه شماره 1" in llm.calls[1][1]
    assert llm.calls[1][1].count("Previous sentence") == 2  # the previous two


def test_only_failed_ids_are_retried(tmp_path):
    llm = FakeLlm(script=[[1, 3]])  # first call drops ids 1 and 3
    out = run_sent(tmp_path, llm, n=5)
    assert len(llm.calls) == 2 and re.findall(r"^\[(\d+)\]", llm.calls[1][1], re.M) == ["1", "3"]
    assert not out.fallback and out.texts[1] == "ترجمه شماره 1"


def test_invalid_items_are_retried_then_fall_back_to_google_and_are_marked(tmp_path):
    class Bad(FakeLlm):
        def complete_json(self, system, user, expected_tokens=0):
            self.calls.append(user)
            self.usage.add(10, 5)
            return json.dumps({"items": [{"id": 0, "fa": "This stays English text"}, {"id": 1, "fa": "ترجمه درست"}]})
    llm = Bad()
    out = run_sent(tmp_path, llm, n=2)
    assert len(llm.calls) == 3  # bounded: MAX_ATTEMPTS, and the retries carry only the failing id
    assert out.fallback == {0} and out.texts[0].startswith("گوگل") and out.texts[1] == "ترجمه درست"


def test_circuit_breaker_stops_paying_for_a_dead_provider(tmp_path):
    llm = FakeLlm(script=[TranslationError("down")] * 100)
    out = run_sent(tmp_path, llm, n=10, batch=2)
    assert len(llm.calls) == 6 and out.fallback == set(range(10)) and out.llm_unavailable  # 2 batches x 3 attempts, then straight to Google


def test_progress_is_resumable_per_batch_and_cache_reused(tmp_path):
    c = cache(tmp_path)
    llm = FakeLlm(script=[None, TranslationError("x"), TranslationError("x"), TranslationError("x")])
    # batch 1 ok and persisted; the rest of the run is cancelled after the first batch
    cancel = threading.Event()
    seen = []
    def progress(f, m):
        seen.append(f)
        if f > 0.3:
            cancel.set()
    with pytest.raises(Cancelled):
        translate_sentences(texts(6), llm, [], c, "llm:k", FakeGoogle(), progress, cancel, 2, sleep=NOSLEEP)
    again = FakeLlm()
    out = translate_sentences(texts(6), again, [], c, "llm:k", FakeGoogle(), lambda f, m: None, threading.Event(), 2, sleep=NOSLEEP)
    assert len(again.calls) == 2 and sorted(out.texts) == list(range(6))  # the first batch came from the cache


def test_different_glossary_or_model_key_does_not_reuse_cache(tmp_path):
    c = cache(tmp_path)
    translate_sentences(texts(2), FakeLlm(), [], c, "llm:a:none", FakeGoogle(), lambda f, m: None, threading.Event(), sleep=NOSLEEP)
    llm = FakeLlm()
    translate_sentences(texts(2), llm, [], c, "llm:a:" + glossary_hash([Term("x", "ایکس")]), FakeGoogle(), lambda f, m: None, threading.Event(), sleep=NOSLEEP)
    assert len(llm.calls) == 1


def test_validation_rules():
    kube = [Term("Kubernetes", keep=True)]
    assert validate("Hello there my friend", "سلام دوست من") is None
    assert validate("Hello there my friend", "") == "empty"
    assert validate("Hello there my friend", "Hello there my friend") == "script"
    assert validate("Hello there my friend", "x" * 200) == "script"
    assert validate("Hello there my friend", "سلام" * 40) == "ratio"
    assert validate("Kubernetes", "Kubernetes", kube) is None  # identical allowed when the glossary says keep English
    assert validate("Use Kubernetes now", "use Kubernetes now", kube) == "script"  # only the keep term may stay English
    assert validate("Use Kubernetes now", "حالا از Kubernetes استفاده کن", kube) is None
    assert validate("2 + 2 = 4", "2 + 2 = 4") is None  # no real words to translate
    assert validate("The `x` variable here", "متغیر `x` اینجا") is None


def test_flag_draft_heuristics():
    g = [Term("neural network", "شبکه عصبی")]
    assert flag_draft("We train a neural network today", "ما امروز یک شبکه عصبی آموزش می‌دهیم", g) is None
    assert flag_draft("We train a neural network today", "ما امروز یک شبکه نورال آموزش می‌دهیم", g) == "glossary"
    assert flag_draft("Please open the settings window now", "لطفا بعد از آن پنجره settings window را باز کنید", []) == "english_left"
    assert flag_draft("Please open the settings window now", "لطفا", []) == "ratio"
    assert flag_draft("Please open the settings window now", "لطفا settings را باز کنید", []) is None  # one stray word is fine


def test_glossary_violations_metric():
    g = [Term("neural network", "شبکه عصبی"), Term("GPU", keep=True)]
    assert glossary_violations(["A neural network on a GPU"], ["یک شبکه عصبی روی GPU"], g) == 0
    assert glossary_violations(["A neural network on a GPU"], ["یک شبکه روی پردازنده"], g) == 2


def test_reading_speed_and_shorten_only_slow_cues():
    cues = [Cue(0, 1, "یک جمله خیلی خیلی طولانی که نمی‌شود در یک ثانیه خواند"), Cue(1, 5, "کوتاه")]
    assert cps(cues[0]) > 17 and too_fast(cues) == [0]
    llm = FakeLlm()
    out, n = shorten_cues(cues, llm, threading.Event(), sleep=NOSLEEP)
    assert n == 1 and out[0].text == "جمله طولانی را نمی‌شود خواند" and out[1] == cues[1] and len(llm.calls) == 1
    assert json.loads(llm.calls[0][1])["max_chars"] == 17
    again, none = shorten_cues([out[1]], llm, threading.Event(), sleep=NOSLEEP)
    assert none == 0 and len(llm.calls) == 1  # nothing slow: no call at all


def test_shorten_rejects_results_that_are_not_shorter():
    class Longer(FakeLlm):
        def complete_json(self, system, user, expected_tokens=0):
            self.calls.append(user)
            return json.dumps({"items": [{"id": 0, "fa": "این یک جمله خیلی خیلی طولانی تر از قبلی است که اضافه شده"}]})
    cues = [Cue(0, 1, "یک جمله خیلی خیلی طولانی که نمی‌شود در یک ثانیه خواند")]
    out, n = shorten_cues(cues, Longer(), threading.Event(), sleep=NOSLEEP)
    assert n == 0 and out == cues


def test_glossary_parsing_and_cleaning():
    terms = parse_terms('```{"terms": [{"en": "GPU", "keep": true}, {"en": "gradient", "fa": "گرادیان"}, {"en": "bad"}, {"fa": "x"}, {"en": "gpu", "fa": "dup"}]}```')
    assert [(t.en, t.fa, t.keep) for t in terms] == [("GPU", "", True), ("gradient", "گرادیان", False)]
    assert len(clean_terms([{"en": f"t{i}", "fa": "ت"} for i in range(200)])) == 60
    assert clean_terms("nope") == [] and render([]) == ""
    assert "gradient => گرادیان" in render(terms)


def test_glossary_store_edits_win_and_cache_by_transcript_hash(tmp_path):
    db = Database(tmp_path / "g.db")
    with db.tx() as c:
        for i in (1, 2):
            c.execute("INSERT INTO videos(id, title, status) VALUES(?, 'v', 'ready')", (i,))
    st = GlossaryStore(db)
    assert st.get(1) is None and st.reusable(1, "h") is None
    st.save_extracted(1, "h", [Term("GPU", keep=True)])
    assert st.reusable(1, "h") == [Term("GPU", "", True)] and st.reusable(1, "other") is None
    assert st.reusable(2, "h") == [Term("GPU", "", True)]  # same transcript on another video reuses the extraction
    st.save_edited(1, [Term("loss", "زیان")])
    st.save_extracted(1, "h2", [Term("GPU", keep=True)])  # a late extraction must not clobber the user's edit
    assert st.terms(1) == [Term("loss", "زیان")] and st.get(1)["edited"] is True
    assert st.reusable(1, "anything") == [Term("loss", "زیان")]
    assert st.reusable(2, "h") is None  # the edited row is the user's own and never shared
    st.reset(1)
    assert st.get(1) is None


CUES = [Cue(0, 2, "We train a neural network"), Cue(2, 4, "on a GPU."), Cue(5, 7, "It works well.")]


def env(tmp_path, llm, mode_settings=None, google=None):
    db = Database(tmp_path / "m.db")
    with db.tx() as c:
        c.execute("INSERT INTO videos(id, title, status) VALUES(1, 'v', 'ready')")
    return Env(Settings(**(mode_settings or {})), TranslationCache(db), GlossaryStore(db), google or FakeGoogle(), llm, llm, None, 1,
               lambda f, m: None, threading.Event(), tmp_path / "ck.json", sleep=NOSLEEP)


def test_llm_mode_end_to_end_normalises_extracts_glossary_and_tracks_cost(tmp_path):
    class Fa(FakeLlm):
        def complete_json(self, system, user, expected_tokens=0):
            if "translation glossary" in system:
                self.usage.add(500, 100)
                return json.dumps({"terms": [{"en": "GPU", "keep": True}, {"en": "neural network", "fa": "شبکه عصبی"}]})
            self.usage.add(300, 200)
            ids = [int(i) for i in re.findall(r"^\[(\d+)\]", user, re.M)]
            return json.dumps({"items": [{"id": i, "fa": "ما یک شبکه عصبی را روی GPU آموزش می دهیم ," if i == 0 else "كار می كند"} for i in ids]})
    llm = Fa()
    e = env(tmp_path, llm)
    r = run("llm", CUES, e)
    text = " ".join(c.text for c in r.cues)
    assert "می‌دهیم،" in text and "کار" in text and "ي" not in text and "ك" not in text
    assert [(c.start, c.end) for c in r.cues] == [(c.start, c.end) for c in CUES]
    assert r.info["mode"] == "llm" and r.info["glossary_terms"] == 2 and r.info["input_tokens"] == 800 and r.info["output_tokens"] == 300
    assert r.info["cost_usd"] == pytest.approx(800 / 1e6 * 0.10 + 300 / 1e6 * 0.50, abs=1e-6)
    assert "$" in r.summary() and e.glossaries.terms(1)[1].fa == "شبکه عصبی"
    # second run: glossary reused (no extraction call), sentences cached (no main calls)
    before = len(llm.calls)
    run("llm", CUES, e)
    assert len(llm.calls) == before


def test_llm_glossary_failure_does_not_fail_translation(tmp_path):
    llm = FakeLlm(glossary_reply=TranslationError("no"))
    r = run("llm", CUES, env(tmp_path, llm))
    assert r.info["glossary_terms"] == 0 and len(r.cues) == 3


def test_llm_mode_without_llm_degrades_to_google(tmp_path):
    e = env(tmp_path, None)
    r = run("llm", CUES, e)
    assert r.info["mode"] == "google" and all("گوگل" in c.text for c in r.cues[:1])


def test_google_mode_is_normalised(tmp_path):
    class G(FakeGoogle):
        def translate(self, lines, before, after, src, dst):
            return [re.sub(r"^(\d+)\. .*", r"\1. كتاب ها می روند , و", l) for l in lines]
    r = run("google", CUES, env(tmp_path, FakeLlm(), google=G()))
    assert "کتاب‌ها" in r.cues[0].text and "می‌روند،" in " ".join(c.text for c in r.cues)


def test_fix_mode_sends_only_flagged_sentences(tmp_path):
    class G(FakeGoogle):
        def translate(self, lines, before, after, src, dst):
            out = []
            for l in lines:
                n, t = l.split(". ", 1)
                out.append(f"{n}. " + ("ما امروز این را آزمایش می‌کنیم" if "works" not in t else "it works well ok fine"))
            return out
    llm = FakeLlm()
    r = run("google+llm-fix", CUES, env(tmp_path, llm, google=G()))
    assert r.info["mode"] == "google+llm-fix" and r.info["fixed"] == 1 and len(llm.calls) == 1
    assert re.findall(r"^\[(\d+)\]", llm.calls[0][1], re.M) == ["1"]  # only the second sentence
    assert "ترجمه شماره 1" in " ".join(c.text for c in r.cues)


def test_fix_failure_keeps_the_draft(tmp_path):
    texts_ = ["Open the settings window now"]
    drafts = {0: "open the settings window now"}
    llm = FakeLlm(script=[TranslationError("x")] * 3)
    fixed, kept = fix_flagged(texts_, drafts, llm, [], lambda f, m: None, threading.Event(), sleep=NOSLEEP)
    assert fixed == {} and kept == [0]


def test_cancel_is_honoured_between_batches(tmp_path):
    e = env(tmp_path, FakeLlm())
    e.cancel.set()
    with pytest.raises(Cancelled):
        run("llm", CUES, e)


def test_estimate_cost_prefers_reported_cost_and_handles_unknown_models():
    u = Usage(); u.add(1000, 1000, 0, 0.5)
    assert estimate_cost_usd(u, "x/y") == 0.5
    u2 = Usage(); u2.add(1_000_000, 0)
    assert estimate_cost_usd(u2, "anthropic/claude-haiku-5.5") == pytest.approx(0.10)
    assert estimate_cost_usd(u2, "unknown/model") is None


def test_run_items_reports_error_state(tmp_path):
    llm = FakeLlm(script=[TranslationError("x")] * 3)
    done, pending, errored = run_items(llm, "sys", [1, 2], lambda ids: "".join(f"[{i}] a\n" for i in ids), lambda i, t: None, threading.Event(), NOSLEEP)
    assert done == {} and pending == [1, 2] and errored


def test_legacy_parser_still_works():
    assert parse_translations('{"translations": ["a"]}') == ["a"]
