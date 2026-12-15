"""Built-in offline translator: TranslateGemma prompt, batch/line fallback and missing-model handling (fake llama-server)."""
from __future__ import annotations

import http.server
import json
import threading
from pathlib import Path

import pytest

from pardeh.adapters.llama import BuiltinTranslator, find_binary, translategemma_prompt
from pardeh.adapters.translators import TranslationError
from pardeh.domain.errors import ModelMissing


class FakeServer:
    def __init__(self, reply) -> None:
        self.prompts: list[str] = []
        outer = self

        class H(http.server.BaseHTTPRequestHandler):
            def log_message(self, *a): ...

            def do_POST(self):
                body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
                outer.prompts.append(body["prompt"])
                text = reply(body["prompt"])
                data = json.dumps({"content": text, "tokens_evaluated": 10, "tokens_predicted": 5, "timings": {"predicted_per_second": 12.5}}).encode()
                self.send_response(200); self.send_header("Content-Length", str(len(data))); self.end_headers(); self.wfile.write(data)

        self.srv = http.server.ThreadingHTTPServer(("127.0.0.1", 0), H)
        self.url = f"http://127.0.0.1:{self.srv.server_port}"
        threading.Thread(target=self.srv.serve_forever, daemon=True).start()

    def close(self): self.srv.shutdown(); self.srv.server_close()


class FakeRuntime:
    def __init__(self, url): self.url, self.models = url, []
    def ensure(self, model): self.models.append(model); return self.url


@pytest.fixture
def model_dir(tmp_path):
    d = tmp_path / "translategemma-4b"; d.mkdir(); (d / "m.gguf").write_bytes(b"x")
    return d


def make(reply, model_dir):
    srv = FakeServer(reply)
    rt = FakeRuntime(srv.url)
    return srv, rt, BuiltinTranslator(rt, lambda mid: model_dir if mid == "translategemma-4b" else None, "translategemma-4b")


def test_prompt_matches_the_model_card_template():
    p = translategemma_prompt("Hello", "en", "fa")
    assert p == ("You are a professional English (en) to Persian (fa) translator. Your goal is to accurately convey the meaning and nuances "
                 "of the original English text while adhering to Persian grammar, vocabulary, and cultural sensitivities.\n"
                 "Produce only the Persian translation, without any additional explanations or commentary. "
                 "Please translate the following English text into Persian:\n\n\nHello")


def test_batch_is_one_request_and_keeps_line_count(model_dir):
    srv, rt, tr = make(lambda p: "یک\nدو\nسه", model_dir)
    try:
        assert tr.translate(["one", "two", "three"], [], [], "en", "fa") == ["یک", "دو", "سه"]
        assert len(srv.prompts) == 1 and srv.prompts[0].startswith("<start_of_turn>user\nYou are a professional English")
        assert srv.prompts[0].endswith("<end_of_turn>\n<start_of_turn>model\n") and "one\ntwo\nthree" in srv.prompts[0]
        assert tr.last_tps == 12.5 and tr.usage.calls == 1 and rt.models == [model_dir / "m.gguf"]
    finally:
        srv.close()


def test_line_count_mismatch_falls_back_to_one_request_per_line(model_dir):
    def reply(p):
        return "merged" if "a\nb" in p else p.rsplit("\n\n\n", 1)[1].split("<end_of_turn>")[0].upper()
    srv, _, tr = make(reply, model_dir)
    try:
        assert tr.translate(["a", "b"], [], [], "en", "fa") == ["A", "B"]
        assert len(srv.prompts) == 3
    finally:
        srv.close()


def test_whitespace_is_normalised_and_single_line_never_splits(model_dir):
    srv, _, tr = make(lambda p: "x\ny", model_dir)
    try:
        assert tr.translate(["  hello   world "], [], [], "en", "fa") == ["x y"]
        assert "hello world" in srv.prompts[0]
    finally:
        srv.close()


def test_missing_model_is_reported_not_downloaded(model_dir):
    tr = BuiltinTranslator(FakeRuntime("http://127.0.0.1:1"), lambda mid: None, "translategemma-4b")
    with pytest.raises(ModelMissing) as e:
        tr.translate(["a"], [], [], "en", "fa")
    assert e.value.model_id == "translategemma-4b"


def test_server_down_becomes_translation_error(model_dir):
    tr = BuiltinTranslator(FakeRuntime("http://127.0.0.1:1"), lambda mid: model_dir, "translategemma-4b")
    with pytest.raises(TranslationError):
        tr.translate(["a"], [], [], "en", "fa")


def test_find_binary_honours_override(tmp_path, monkeypatch):
    exe = tmp_path / "llama-server.exe"; exe.write_bytes(b"x")
    monkeypatch.setenv("OLY_LLAMA_SERVER", str(exe))
    assert find_binary() == exe
    monkeypatch.setenv("OLY_LLAMA_SERVER", str(tmp_path / "nope"))
    assert find_binary() is None
