"""The model client against a local stand-in server. No real model is called."""

import json
import threading
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path
from types import SimpleNamespace

import pytest

from runner import agent

ROOT = Path(__file__).resolve().parent.parent
THINKING_TOKENS = {"low": 200, None: 900}


class _FakeModel(BaseHTTPRequestHandler):
    """Behaves like a reasoning model: thinking is taken out of max_tokens first."""

    def do_POST(self):
        body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        self.server.requests.append(body)
        thinking = THINKING_TOKENS[body.get("reasoning_effort")] if "gpt-oss" in body["model"] else 0
        content = "I hold my position." if body["max_tokens"] > thinking else ""
        reply = json.dumps({
            "id": "1", "object": "chat.completion", "created": 0, "model": body["model"],
            "choices": [{"index": 0, "finish_reason": "stop" if content else "length",
                         "message": {"role": "assistant", "content": content}}],
        }).encode()
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(reply)))
        self.end_headers()
        self.wfile.write(reply)

    def log_message(self, *args):
        pass


@pytest.fixture
def server(monkeypatch):
    httpd = HTTPServer(("127.0.0.1", 0), _FakeModel)
    httpd.requests = []
    threading.Thread(target=httpd.serve_forever, daemon=True).start()
    monkeypatch.setenv("LLM_API_KEY", "test")
    monkeypatch.setenv("LLM_BASE_URL", f"http://127.0.0.1:{httpd.server_port}/v1")
    yield httpd
    httpd.shutdown()
    httpd.server_close()


def test_reasoning_model_still_answers_within_a_short_limit(server, monkeypatch):
    monkeypatch.setenv("COUNCIL_MODEL", "openai/gpt-oss-20b")
    council = agent.load_agents(ROOT)
    assert len(council) == 8
    reply = council["Richard Feynman"].respond([], current_topic="Why?", max_tokens=100)
    assert reply == "I hold my position."


def test_other_models_get_the_request_unchanged(server):
    agent._create_client().chat.completions.create(
        model="llama3.3:70b", max_tokens=100, temperature=0.5,
        messages=[{"role": "user", "content": "Why?"}],
    )
    assert server.requests == [{
        "model": "llama3.3:70b", "max_tokens": 100, "temperature": 0.5,
        "messages": [{"role": "user", "content": "Why?"}],
    }]


def test_flash_lite_gets_room_but_keeps_its_own_lower_effort(server):
    agent._create_client().chat.completions.create(
        model="gemini-3.5-flash-lite", max_tokens=100,
        messages=[{"role": "user", "content": "Why?"}],
    )
    assert server.requests[0]["max_tokens"] > 1000
    assert "reasoning_effort" not in server.requests[0]


def test_model_fits_the_address_when_none_is_named(monkeypatch):
    monkeypatch.delenv("COUNCIL_MODEL", raising=False)
    for address, model in (("", "gemini-3.5-flash-lite"),
                           ("https://generativelanguage.googleapis.com/v1beta/openai/", "gemini-3.5-flash-lite"),
                           ("https://api.groq.com/openai/v1", "openai/gpt-oss-120b"),
                           ("http://localhost:11434/v1", "qwen2.5:7b")):
        monkeypatch.setenv("LLM_BASE_URL", address)
        assert agent.default_model() == model
    monkeypatch.setenv("COUNCIL_MODEL", "my-model")
    assert agent.default_model() == "my-model"


def test_claude_request_and_reply(monkeypatch):
    sent = {}

    def create(**request):
        sent.update(request)
        return SimpleNamespace(content=[
            SimpleNamespace(type="thinking", thinking=""),
            SimpleNamespace(type="text", text="I hold my position."),
        ])

    monkeypatch.setattr(agent, "_AnthropicClient",
                        lambda api_key: SimpleNamespace(messages=SimpleNamespace(create=create)))
    reply = agent._AnthropicAdapter("test").create(
        model="claude-opus-5-6", max_tokens=100, temperature=0.5,
        messages=[{"role": "system", "content": "You are Feynman."},
                  {"role": "user", "content": "Why?"}],
    )
    assert reply.choices[0].message.content == "I hold my position."
    assert "temperature" not in sent
    assert sent["max_tokens"] > 1000
    assert sent["system"] == "You are Feynman."
