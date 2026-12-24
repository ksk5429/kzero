"""Offline checks with a fake model client. No network, no real model."""

import json
from pathlib import Path
from types import SimpleNamespace

import pytest

from runner import agent, character_memory, export_transcript, self_review, session_memory

ROOT = Path(__file__).resolve().parent.parent
NAMES = {"Elon Musk", "Richard Feynman", "Kobe Bryant", "Steve Jobs", "Jean-Paul Sartre",
         "George Carlin", "Bryan Johnson", "Kevin (\uae40\uacbd\uc120)"}


class FakeClient:
    """Answers like a model would, and records every request."""

    def __init__(self, clock=None, seconds=0.5, review="PASS"):
        self.requests = []
        self.clock = clock
        self.seconds = seconds  # 0.5: a fast hosted model
        self.review = review
        self.chat = SimpleNamespace(completions=SimpleNamespace(create=self.create))

    def create(self, **request):
        self.requests.append(request)
        if self.clock:
            self.clock.now += self.seconds
        prompt = request["messages"][-1]["content"]
        if "SELF-REVIEW" in prompt:
            text = self.review
        elif "SECRET BALLOT" in prompt:
            text = "Richard Feynman\nHe took Elon's best argument apart."
        elif "decide who should speak next" in prompt:
            text = "George Carlin\nSteve Jobs"
        elif "converging" in prompt:
            text = "SPLIT. Two camps hold."
        else:
            text = "Kobe, you dodged it. I hold my position. [CONFIDENCE: 7/10]"
        return SimpleNamespace(choices=[SimpleNamespace(message=SimpleNamespace(content=text))])


@pytest.fixture
def data_dirs(tmp_path, monkeypatch):
    """Point every module that writes to data/ at a temporary folder."""
    monkeypatch.setattr(character_memory, "MEMORY_DIR", tmp_path / "character_memory")
    monkeypatch.setattr(session_memory, "SESSIONS_DIR", tmp_path / "sessions")
    monkeypatch.setattr(export_transcript, "EXPORT_DIR", tmp_path / "transcripts")
    monkeypatch.delenv("COUNCIL_MEMORY", raising=False)
    return tmp_path


# --- the eight characters -------------------------------------------------

def test_all_eight_characters_load_with_their_data(data_dirs):
    council = agent.load_agents(ROOT, client=FakeClient())
    assert set(council) == NAMES
    for member in council.values():
        assert member.voice and member.axioms and member.clash_points and member.memory_seeds
        assert "RULES FOR THIS DELIBERATION" in member.system_prompt


def test_memory_stays_out_of_prompts_unless_switched_on(data_dirs, monkeypatch):
    character_memory.update_after_session(
        "Richard Feynman", "Is time real?", "Time is what clocks measure.",
        position_changed=False, votes_received=3, challenged_by=["George Carlin"],
        confidence_trajectory=[5, 9])
    off = agent.load_agents(ROOT, client=FakeClient())["Richard Feynman"]
    assert off.character_memory_context == ""
    assert "YOUR HISTORY IN THIS COUNCIL" not in off.system_prompt

    monkeypatch.setenv("COUNCIL_MEMORY", "1")
    on = agent.load_agents(ROOT, client=FakeClient())["Richard Feynman"]
    assert "Your most frequent challenger: George Carlin" in on.system_prompt


# --- the prompt that respond() builds ---------------------------------------

def test_debate_state_mentions_and_moderator_reach_the_prompt(data_dirs):
    client = FakeClient()
    feynman = agent.load_agents(ROOT, client=client)["Richard Feynman"]
    history = [
        {"speaker": "[K-ZERO]", "text": "THESIS: state your position.", "type": "moderator"},
        {"speaker": "George Carlin", "text": "Richard is selling wonder.", "type": "agent"},
    ]
    reply = feynman.respond(history, current_topic="Answer Carlin.|||DEBATE_STATE|||Carlin: no.",
                            max_tokens=120)
    assert reply.startswith("Kobe")
    prompt = client.requests[-1]["messages"][-1]["content"]
    assert "**[MODERATOR -- Kevin Kim]:** THESIS" in prompt
    assert "## DIRECTED AT YOU" in prompt and "Richard is selling wonder." in prompt
    assert "## CURRENT DEBATE STATE\n\nCarlin: no." in prompt
    assert "## YOUR TASK RIGHT NOW\n\nAnswer Carlin." in prompt
    assert "|||DEBATE_STATE|||" not in prompt
    assert client.requests[-1]["max_tokens"] == 120


# --- character memory -------------------------------------------------------

def test_character_memory_round_trip_stays_in_its_folder(data_dirs):
    for votes in (2, 0):
        character_memory.update_after_session(
            "Kevin (\uae40\uacbd\uc120)", "Q?", f"position {votes}", False, votes, ["Steve Jobs"], [3, 8])
    files = list(data_dirs.rglob("*.json"))
    assert files == [data_dirs / "character_memory" / "kevin.json"]
    memory = json.loads(files[0].read_text(encoding="utf-8"))
    assert memory["sessions_participated"] == 2
    assert memory["hardest_opponents"] == {"Steve Jobs": 2}
    context = character_memory.build_memory_context("Kevin (\uae40\uacbd\uc120)")
    assert "2 council sessions" in context and "position 2" in context and "position 0" in context


def test_damaged_memory_file_starts_fresh(data_dirs):
    path = data_dirs / "character_memory" / "steve_jobs.json"
    path.parent.mkdir()
    path.write_text("{not json", encoding="utf-8")
    assert character_memory.load_memory("Steve Jobs")["sessions_participated"] == 0
    assert character_memory.build_memory_context("Steve Jobs") == ""


# --- session memory ---------------------------------------------------------

def test_session_memory_round_trip(data_dirs):
    assert session_memory.build_session_context() == ""
    path = Path(session_memory.save_session(
        "Is time real?", {"Richard Feynman": "x" * 500}, {}, {}, "", {"Richard Feynman": 3},
        "They split.", next_question="What is a clock?"))
    assert path.parent == data_dirs / "sessions"
    saved = json.loads(path.read_text(encoding="utf-8"))
    assert len(saved["final_positions"]["Richard Feynman"]) == 300
    assert session_memory.get_next_question() == "What is a clock?"
    assert '"Is time real?"' in session_memory.build_session_context()
    (data_dirs / "sessions" / "00000000_000000.json").write_text("broken", encoding="utf-8")
    assert len(session_memory.load_recent_sessions(5)) == 1


# --- transcript export and self-review prompts ------------------------------

def test_export_escapes_html_and_writes_into_its_folder(data_dirs):
    path = Path(export_transcript.export_html(
        "<script>alert(1)</script>?",
        [{"speaker": "George Carlin", "text": "<b>loud</b>", "type": "agent", "phase": "S1 THESIS"},
         {"speaker": "George Carlin", "text": "...", "type": "thinking"}],
        {}, {"George Carlin": "held <firm>"}, {"George Carlin": [6, 8]}, "", {"George Carlin": 1}, ""))
    assert path.parent == data_dirs / "transcripts"
    html = path.read_text(encoding="utf-8")
    assert "<script>" not in html and "&lt;b&gt;loud&lt;/b&gt;" in html
    assert "held &lt;firm&gt;" in html and "6 \u2192 8" in html


def test_review_prompt_names_the_challengers():
    prompt = self_review.build_review_prompt("Steve Jobs", "Ship it.", "THESIS", ["Elon Musk"])
    assert "challenged by Elon Musk" in prompt and "PASS" in prompt
    assert "Ship it." in self_review.build_revision_prompt("Ship it.", "Too vague.", "Q")
