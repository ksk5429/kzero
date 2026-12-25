"""The programs in runner/ on the command line: only a real question with a real key starts a run."""

import importlib
import os
import sys

import pytest

from runner import agent, predict

PROGRAMS = ("analyze", "council_runner", "demiurge", "dialectic", "overnight", "predict", "report", "thread")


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


def test_no_key_stops_the_run_before_the_first_request(monkeypatch):
    for name in [n for n in os.environ if n.startswith("LLM_API_KEY")]:
        monkeypatch.delenv(name)
    monkeypatch.setenv("LLM_BASE_URL", "")
    with pytest.raises(SystemExit, match=r"LLM_API_KEY.*\.env"):
        agent._create_client()
    monkeypatch.setenv("LLM_BASE_URL", "http://localhost:11434/v1")
    agent._create_client()  # a model on this computer asks for none
