"""The programs in runner/ on the command line: only a real question with a real key starts a run."""

import importlib
import os
import sys
from pathlib import Path

import pytest

from runner import agent, predict

PROGRAMS = ("analyze", "artifacts", "council_runner", "demiurge", "dialectic", "overnight", "predict", "report",
            "thread", "visualize")


@pytest.mark.parametrize("name", PROGRAMS)
def test_help_explains_and_starts_nothing(name, monkeypatch, capsys):
    def started(*args, **kwargs):
        raise AssertionError("a run was started")

    module = importlib.import_module(f"runner.{name}")
    monkeypatch.setattr(module, "_create_client", started, raising=False)
    monkeypatch.setattr(agent, "_create_client", started)
    monkeypatch.setattr(sys, "argv", [name, "--help"])
    with pytest.raises(SystemExit) as stop:
        module.main()
    assert not stop.value.code
    text = capsys.readouterr().out
    assert "usage:" in text and f"python -m runner.{name}" in text
    text.encode("cp949")  # a Korean Windows can print it into a file or a pipe


def test_options_may_stand_before_the_question(monkeypatch):
    calls = []
    monkeypatch.setattr(predict, "run_prediction", lambda question, **options: calls.append((question, options)))
    monkeypatch.setattr(sys, "argv", ["predict", "--runs", "3", "Why?"])
    predict.main()
    assert calls == [("Why?", {"n_runs": 3, "rounds_per_run": 3})]


@pytest.fixture
def no_key(monkeypatch):
    for name in [n for n in os.environ if n.startswith("LLM_API_KEY")]:
        monkeypatch.delenv(name)


@pytest.mark.parametrize("address", ("", "https://api.groq.com/openai/v1"))
def test_no_key_stops_the_run_before_the_first_request(address, monkeypatch, no_key):
    monkeypatch.setenv("LLM_BASE_URL", address)
    with pytest.raises(SystemExit, match=r"LLM_API_KEY.*\.env"):
        agent._create_client()


@pytest.mark.parametrize("host", ("localhost", "127.0.0.1", "0.0.0.0", "[::1]", "192.168.0.10", "host.docker.internal"))
def test_a_model_server_of_your_own_needs_no_key(host, monkeypatch, no_key):
    monkeypatch.setenv("LLM_BASE_URL", f"http://{host}:11434/v1")
    agent._create_client()


def test_both_ways_to_open_the_page_ask_for_the_host():
    for name in ("app.py", "launcher.py"):
        text = (Path(__file__).resolve().parent.parent / name).read_text(encoding="utf-8")
        assert ".run(host=HOST, " in text and "0.0.0.0\"" not in text
