import httpx
import pytest

from pardeh.adapters import translators as T


class Resp:
    def __init__(self, status, data):
        self.status_code, self._d = status, data

    def json(self):
        return self._d

    def raise_for_status(self):
        if self.status_code >= 400:
            raise httpx.HTTPStatusError("x", request=httpx.Request("POST", "http://x"), response=httpx.Response(self.status_code))


OK = {"choices": [{"message": {"content": '{"items": []}'}}],
      "usage": {"prompt_tokens": 1200, "completion_tokens": 300, "cost": 0.0021, "prompt_tokens_details": {"cached_tokens": 1000}}}


def test_openrouter_marks_cache_breakpoint_for_anthropic_and_tracks_usage(monkeypatch):
    sent = []
    monkeypatch.setattr(T.httpx, "post", lambda url, **kw: sent.append(kw["json"]) or Resp(200, OK))
    tr = T.OpenRouterTranslator("key", "anthropic/claude-haiku-5.5")
    assert tr.complete_json("STYLE+GLOSSARY", "batch") == '{"items": []}'
    sys_msg = sent[0]["messages"][0]
    assert sys_msg["content"][0]["cache_control"] == {"type": "ephemeral"} and sys_msg["content"][0]["text"] == "STYLE+GLOSSARY"
    assert sent[0]["messages"][1]["content"] == "batch" and sent[0]["response_format"] == {"type": "json_object"}
    assert (tr.usage.input_tokens, tr.usage.output_tokens, tr.usage.cached_tokens, tr.usage.cost_usd, tr.usage.calls) == (1200, 300, 1000, 0.0021, 1)


def test_openrouter_other_models_use_plain_system_and_retry_without_json_mode(monkeypatch):
    sent = []

    def post(url, **kw):
        sent.append(kw["json"])
        return Resp(400, {}) if "response_format" in kw["json"] else Resp(200, OK)
    monkeypatch.setattr(T.httpx, "post", post)
    tr = T.OpenRouterTranslator("key", "google/gemini-3.5-flash-lite")
    tr.complete_json("S", "U")
    assert sent[0]["messages"][0]["content"] == "S" and len(sent) == 2 and "response_format" not in sent[1]


def test_http_errors_become_translation_errors(monkeypatch):
    monkeypatch.setattr(T.httpx, "post", lambda url, **kw: Resp(503, {}))
    with pytest.raises(T.TranslationError):
        T.OpenRouterTranslator("key", "m").complete_json("S", "U")
    with pytest.raises(T.TranslationError, match="key"):
        T.GeminiTranslator("", "m").complete_json("S", "U")


def test_gemini_keeps_stable_prefix_in_system_instruction_and_reads_cached_tokens(monkeypatch):
    sent = []
    data = {"candidates": [{"content": {"parts": [{"text": "{}"}]}}],
            "usageMetadata": {"promptTokenCount": 900, "candidatesTokenCount": 100, "cachedContentTokenCount": 800}}
    monkeypatch.setattr(T.httpx, "post", lambda url, **kw: sent.append(kw["json"]) or Resp(200, data))
    tr = T.GeminiTranslator("k", "gemini-2.5-flash")
    tr.complete_json("PREFIX", "batch")
    assert sent[0]["systemInstruction"]["parts"][0]["text"] == "PREFIX" and sent[0]["contents"][0]["parts"][0]["text"] == "batch"
    assert (tr.usage.input_tokens, tr.usage.cached_tokens) == (900, 800)


def test_usage_merge_and_independent_instances():
    a, b = T.OpenRouterTranslator("k", "m"), T.OpenRouterTranslator("k", "m")
    a.usage.add(10, 5, 0, 0.1)
    b.usage.add(1, 1)
    a.usage.merge(b.usage)
    assert (a.usage.calls, a.usage.input_tokens, a.usage.cost_usd) == (2, 11, 0.1) and b.usage.calls == 1
