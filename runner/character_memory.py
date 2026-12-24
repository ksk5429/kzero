"""Per-character persistent memory for K-ZERO Council agents.

Each character accumulates learning across sessions:
- Arguments they've used and how they landed
- Opponents they find hardest to debate
- Positions they've changed on (character growth)
- Strategies that won votes vs. fell flat
"""

import json
import os
from pathlib import Path

MEMORY_DIR = Path(__file__).parent.parent / "data" / "character_memory"


def memory_enabled() -> bool:
    """Memory across sessions is off unless COUNCIL_MEMORY=1 (see .env.example)."""
    return os.getenv("COUNCIL_MEMORY", "") == "1"


def _memory_path(character_name: str) -> Path:
    """Get the memory file path for a character."""
    safe_name = character_name.lower().replace(" ", "_").split("(")[0].strip("_")
    return MEMORY_DIR / f"{safe_name}.json"


def load_memory(character_name: str) -> dict:
    """Load a character's persistent memory."""
    path = _memory_path(character_name)
    if path.exists():
        try:
            return json.loads(path.read_text(encoding="utf-8"))
        except (json.JSONDecodeError, OSError):
            pass
    return {
        "name": character_name,
        "sessions_participated": 0,
        "arguments_used": [],
        "hardest_opponents": {},
        "positions_changed": [],
        "strategies_that_worked": [],
        "strategies_that_failed": [],
        "votes_received_total": 0,
        "growth_notes": [],
    }


def save_memory(character_name: str, memory: dict) -> None:
    """Save a character's persistent memory."""
    MEMORY_DIR.mkdir(parents=True, exist_ok=True)
    path = _memory_path(character_name)
    path.write_text(
        json.dumps(memory, indent=2, ensure_ascii=False), encoding="utf-8"
    )


def update_after_session(
    character_name: str,
    question: str,
    final_position: str,
    position_changed: bool,
    votes_received: int,
    challenged_by: list[str],
    confidence_trajectory: list[int],
) -> dict:
    """Update a character's memory after a deliberation session."""
    mem = load_memory(character_name)
    mem["sessions_participated"] += 1
    mem["votes_received_total"] += votes_received

    # Track argument
    mem["arguments_used"].append({
        "question": question[:200],
        "position": final_position[:200],
        "votes": votes_received,
        "changed": position_changed,
    })
    # Keep last 20 arguments
    mem["arguments_used"] = mem["arguments_used"][-20:]

    # Track opponents
    for opponent in challenged_by:
        mem["hardest_opponents"][opponent] = (
            mem["hardest_opponents"].get(opponent, 0) + 1
        )

    # Track position changes
    if position_changed:
        mem["positions_changed"].append({
            "question": question[:200],
            "new_position": final_position[:150],
        })
        mem["positions_changed"] = mem["positions_changed"][-10:]

    # Track strategy effectiveness
    if votes_received >= 2:
        mem["strategies_that_worked"].append({
            "question": question[:100],
            "position": final_position[:150],
            "votes": votes_received,
        })
        mem["strategies_that_worked"] = mem["strategies_that_worked"][-10:]
    elif votes_received == 0 and not position_changed:
        mem["strategies_that_failed"].append({
            "question": question[:100],
            "position": final_position[:150],
        })
        mem["strategies_that_failed"] = mem["strategies_that_failed"][-10:]

    # Confidence growth note
    if confidence_trajectory and len(confidence_trajectory) >= 2:
        start, end = confidence_trajectory[0], confidence_trajectory[-1]
        if abs(end - start) >= 3:
            direction = "grew" if end > start else "dropped"
            mem["growth_notes"].append(
                f"On \"{question[:80]}\": confidence {direction} "
                f"from {start} to {end}"
            )
            mem["growth_notes"] = mem["growth_notes"][-10:]

    save_memory(character_name, mem)
    return mem


def build_memory_context(character_name: str) -> str:
    """Build a context string from character memory for injection into prompts."""
    mem = load_memory(character_name)
    if mem["sessions_participated"] == 0:
        return ""

    parts = [f"You have participated in {mem['sessions_participated']} council sessions."]

    # What worked
    if mem["strategies_that_worked"]:
        best = max(mem["strategies_that_worked"], key=lambda x: x.get("votes", 0))
        parts.append(
            f"Your strongest argument ({best['votes']} votes): \"{best['position'][:120]}\""
        )

    # What failed
    if mem["strategies_that_failed"]:
        recent_fail = mem["strategies_that_failed"][-1]
        parts.append(
            f"An argument that fell flat: \"{recent_fail['position'][:120]}\""
        )

    # Hardest opponents
    if mem["hardest_opponents"]:
        top_rival = max(mem["hardest_opponents"], key=mem["hardest_opponents"].get)
        parts.append(f"Your most frequent challenger: {top_rival}")

    # Growth
    if mem["growth_notes"]:
        parts.append(f"Recent growth: {mem['growth_notes'][-1]}")

    # Times you changed your mind
    if mem["positions_changed"]:
        parts.append(
            f"You've changed your mind {len(mem['positions_changed'])} time(s) "
            f"across sessions. You are not rigid — you evolve when the argument is strong enough."
        )

    return "\n".join(parts)
