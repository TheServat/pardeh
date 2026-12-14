import importlib.util
import json
import re
import sys
import threading
from pathlib import Path

import pytest

from pardeh.adapters.db import Database
from pardeh.adapters.translators import Usage
from pardeh.services.glossary import GlossaryStore
from pardeh.services.sentences import TranslationCache
from pardeh.services.settings import Settings
from pardeh.services.translate_modes import Env

SCRIPTS = Path(__file__).resolve().parents[2] / "scripts"
sys.path.insert(0, str(SCRIPTS))
spec = importlib.util.spec_from_file_location("eval_translation", SCRIPTS / "eval_translation.py")
ev = importlib.util.module_from_spec(spec)
spec.loader.exec_module(ev)
from eval_translation_set import GLOSSARY, SET  # noqa: E402


def test_test_set_is_well_formed():
    assert 28 <= len(SET) <= 40
    assert all(en.strip() and fa.strip() for en, fa in SET) and len({en for en, _ in SET}) == len(SET)
    assert any("?" in en for en, _ in SET) and any(len(en.split()) <= 2 for en, _ in SET) and any(re.search(r"\d", en) for en, _ in SET)
    assert all(re.search(r"[؀-ۿ]", fa) for _, fa in SET)


def test_chrf_properties():
    assert ev.chrf("سلام دنیا", "سلام دنیا") == pytest.approx(100)
    assert ev.chrf("", "سلام") == 0 and ev.chrf("abc", "xyz") == 0
    close, far = ev.chrf("سلام دنیای زیبا", "سلام دنیا"), ev.chrf("خداحافظ", "سلام دنیا")
    assert 0 < far < close < 100
    assert ev.chrf("سلام  دنیا", "سلامدنیا") == pytest.approx(100)  # whitespace is ignored
    assert ev.chrf("a b", "ab") == pytest.approx(100)


class RefLlm:
    """Mock LLM that answers with the reference Persian (a perfect translator), counting tokens."""
    model = "anthropic/claude-haiku-5.5"

    def __init__(self):
        self.usage = Usage()
        self.refs = {en: fa for en, fa in SET}

    def complete_json(self, system, user, expected_tokens=0):
        self.usage.add(2000, 1000)
        items = []
        for m in re.finditer(r"^\[(\d+)\] (.*?)(?:\n    FA draft:.*)?$", user, re.M):
            items.append({"id": int(m.group(1)), "fa": self.refs[m.group(2).replace("EN: ", "")]})
        return json.dumps({"items": items, "terms": []})


class BadGoogle:
    """Mock Google: literal word salad that leaves English words and ignores the glossary."""
    def translate(self, lines, before, after, src, dst):
        return [re.sub(r"^(\d+)\. (.*)$", r"\1. \2 است", l) for l in lines]


def mock_env(tmp: Path) -> Env:
    db = Database(tmp / "e.db")
    with db.tx() as c:
        c.execute("INSERT INTO videos(id, title, status) VALUES(1, 'e', 'ready')")
    store = GlossaryStore(db)
    store.save_edited(1, GLOSSARY)
    llm = RefLlm()
    return Env(Settings(), TranslationCache(db), store, BadGoogle(), llm, llm, None, 1, lambda f, m: None, threading.Event(), sleep=lambda s: None)


def test_harness_runs_all_modes_with_mocked_providers():
    rows = ev.main(["--modes", "google,google+llm-fix,llm"], env_factory=mock_env, out=lambda s: None)
    by = {r["mode"]: r for r in rows}
    assert set(by) == {"google", "google+llm-fix", "llm"}
    assert by["llm"]["chrf"] > 95 and by["llm"]["glossary_violations"] == 0
    assert by["google"]["chrf"] < by["google+llm-fix"]["chrf"] <= by["llm"]["chrf"] + 1e-6
    assert by["google"]["cost_usd"] is None and by["google"]["tokens"] == 0
    assert by["llm"]["cost_usd"] > 0 and by["llm"]["tokens"] > 0 and by["google+llm-fix"]["cost_usd"] > 0
    assert by["google"]["glossary_violations"] > by["llm"]["glossary_violations"]


def test_report_formatting_and_unknown_mode():
    rows = ev.main(["--modes", "llm"], env_factory=mock_env, out=lambda s: None)
    text = ev.format_report(rows)
    assert "chrF" in text and "llm" in text and "cps>17" in text
    with pytest.raises(SystemExit):
        ev.main(["--modes", "nonsense"], env_factory=mock_env, out=lambda s: None)


def test_dry_run_makes_no_calls_and_reports_estimates(monkeypatch):
    def boom(*a, **k):
        raise AssertionError("network used in a dry run")
    monkeypatch.setattr("httpx.post", boom)
    monkeypatch.setattr("httpx.get", boom)
    lines = []
    assert ev.main([], out=lines.append) == []
    assert any("Dry run" in l and "llm=0.0080" in l for l in lines)


def test_live_without_key_skips_llm_modes_but_never_calls_network_in_tests(monkeypatch):
    class FakeGoogleNet:
        def translate(self, lines, before, after, src, dst):
            return [re.sub(r"^(\d+)\. .*", r"\1. سلام دوست من", l) for l in lines]
    monkeypatch.delenv("OPENROUTER_API_KEY", raising=False)
    monkeypatch.setattr("pardeh.adapters.translators.GoogleTranslator", FakeGoogleNet)
    lines = []
    rows = ev.main(["--live"], out=lines.append)
    assert [r["mode"] for r in rows] == ["google"] and any("skipping llm" in l for l in lines)
