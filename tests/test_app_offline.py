"""The web app's debate, start to finish, with a fake model and a virtual clock."""

import os
import time

import pytest

# app.py reads its limits when it is imported; a local .env must not change this test
os.environ.update(COUNCIL_APP_MAX_TOKENS="120", COUNCIL_STEP_TIMEOUT="300", COUNCIL_MAX_STEPS="5",
                  COUNCIL_HOST="")

import app  # noqa: E402
from runner import agent  # noqa: E402
from test_offline import FakeClient, data_dirs  # noqa: E402, F401  (fixture)


class Clock:
    def __init__(self):
        self.now = 1_000_000.0

    def time(self):
        return self.now

    def sleep(self, seconds):
        self.now += seconds


@pytest.fixture
def fake(monkeypatch, data_dirs):  # noqa: F811
    clock = Clock()
    client = FakeClient(clock)
    monkeypatch.setattr(time, "time", clock.time)
    monkeypatch.setattr(time, "sleep", clock.sleep)
    monkeypatch.setattr(agent, "_create_client", lambda: client)
    monkeypatch.setattr(app.random, "shuffle", lambda seq: None)
    return client, clock


def _phases():
    return [m.get("phase", "") for m in app._sim_messages]


def test_default_question_reaches_the_final_synthesis(fake, data_dirs):  # noqa: F811
    client, clock = fake
    app._run_council("Is persistence enough?", n_steps=3)
    phases = _phases()
    assert "FINAL SYNTHESIS" in phases, "stopped early: " + str(app._sim_messages[-3:])
    assert phases.count("BALLOT") >= 2
    assert all(not m["text"].startswith("[Error") for m in app._sim_messages)
    ballot = [m for m in app._sim_messages if m["text"].startswith("BALLOT RESULTS")]
    assert "Richard Feynman: 6 votes" in ballot[0]["text"]
    assert clock.now - 1_000_000.0 < 3 * app._SIM_TIMEOUT_PER_STEP
    # Old limit by default: 120 tokens an answer, 200 for the final synthesis
    assert max(r["max_tokens"] for r in client.requests) == 200
    assert {r["max_tokens"] for r in client.requests} == {100, 120, 200}
    # Confidence tags are read and taken out of the text
    agents_said = [m["text"] for m in app._sim_messages if m["type"] == "agent"]
    assert agents_said and not any("[CONFIDENCE" in t for t in agents_said)
    # Memory is off by default: nothing written, nothing said about saving
    assert not any(data_dirs.rglob("*.*"))
    assert not any("saved" in m["text"] or "exported" in m["text"] for m in app._sim_messages)


def test_slow_model_still_gets_a_final_synthesis(fake):
    """When the time is up, the debate ends, but the answer still comes."""
    client, _ = fake
    client.seconds = 5.0
    app._run_council("Is persistence enough?", n_steps=3)
    phases = _phases()
    assert "FINAL SYNTHESIS" in phases
    assert "BALLOT" not in phases
    assert any(m["text"].startswith("Time is up") for m in app._sim_messages)


def test_only_a_reply_that_starts_with_fail_is_a_fail(fake):
    client, _ = fake
    counts = {}
    for review in ("PASS, there is no failure of voice", "**FAIL**: too vague"):
        client.review = review
        client.requests.clear()
        app._run_council("Is persistence enough?", n_steps=1)
        counts[review[:4]] = sum("needs improvement" in r["messages"][-1]["content"] for r in client.requests)
    assert counts["PASS"] == 0
    assert counts["**FA"] > 0


def test_memory_switch_writes_only_into_data(fake, data_dirs, monkeypatch):  # noqa: F811
    monkeypatch.setenv("COUNCIL_MEMORY", "1")
    app._run_council("Is persistence enough?", n_steps=1)
    written = {p.relative_to(data_dirs).parts[0] for p in data_dirs.rglob("*.*")}
    assert written == {"character_memory", "sessions", "transcripts"}
    assert any(m["text"].startswith("Session saved") for m in app._sim_messages)


def test_step_count_from_the_browser_is_kept_in_range(monkeypatch):
    started = []
    monkeypatch.setattr(app, "LLM_API_KEY", "test")
    monkeypatch.setattr(app.threading, "Thread",
                        lambda target, args, daemon: type("T", (), {"start": lambda s: started.append(args)})())
    monkeypatch.setattr(app, "_sim_running", False)
    for sent, kept in ((1000, 5), (0, 3), (-4, 1), (2.0, 2), ("4", 4), (None, 3)):
        app.start_simulation(1, None, "Why?", sent, None)
        assert started[-1] == ("Why?", kept), sent


def test_a_missing_key_is_said_on_the_page(monkeypatch):
    monkeypatch.setattr(app, "LLM_API_KEY", "")
    monkeypatch.setattr(app, "_sim_running", False)
    message = app.start_simulation(1, None, "Why?", 3, None)[0]
    assert "No API key" in message and ".env" in message
    layout = app.app.layout() if callable(app.app.layout) else app.app.layout
    assert layout["status-line"].style.get("display") != "none"


def test_only_this_computer_can_open_the_page_by_default():
    """Whoever can open the page spends the key of its owner."""
    assert app.HOST == "127.0.0.1"
