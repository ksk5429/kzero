"""Session memory for K-ZERO Council deliberations.

Saves completed deliberation outcomes and loads recent history
so agents can reference past sessions.
"""

import json
from datetime import datetime
from pathlib import Path

SESSIONS_DIR = Path(__file__).parent.parent / "data" / "sessions"


def save_session(
    question: str,
    positions: dict,
    shifts: dict,
    confidence: dict,
    factions: str,
    ballot: dict,
    synthesis: str,
    next_question: str = "",
) -> str:
    """Save a completed deliberation session. Returns filepath."""
    SESSIONS_DIR.mkdir(parents=True, exist_ok=True)
    session = {
        "timestamp": datetime.now().isoformat(),
        "question": question,
        "final_positions": {k: v[:300] for k, v in positions.items()},
        "shifts": shifts,
        "confidence_history": confidence,
        "factions": factions,
        "ballot": ballot,
        "synthesis": synthesis,
        "next_question": next_question,
    }
    filename = f"{datetime.now().strftime('%Y%m%d_%H%M%S')}.json"
    path = SESSIONS_DIR / filename
    path.write_text(
        json.dumps(session, indent=2, ensure_ascii=False), encoding="utf-8"
    )
    return str(path)


def load_recent_sessions(n: int = 3) -> list[dict]:
    """Load the N most recent session summaries."""
    if not SESSIONS_DIR.exists():
        return []
    files = sorted(SESSIONS_DIR.glob("*.json"), reverse=True)[:n]
    sessions = []
    for f in files:
        try:
            sessions.append(json.loads(f.read_text(encoding="utf-8")))
        except (json.JSONDecodeError, OSError):
            pass
    return sessions


def build_session_context() -> str:
    """Build a context string from recent sessions for agent awareness."""
    sessions = load_recent_sessions(3)
    if not sessions:
        return ""
    lines = ["Previous council sessions (most recent first):"]
    for s in sessions:
        q = s.get("question", "?")
        date = s.get("timestamp", "")[:10]
        synth = s.get("synthesis", "")[:250]
        ballot = s.get("ballot", {})
        lines.append(f'\n**"{q}"** ({date})')
        if synth:
            lines.append(f"  Kevin's synthesis: {synth}")
        if ballot:
            top = sorted(ballot.items(), key=lambda x: -x[1])[:3]
            lines.append(
                f"  Ballot: {', '.join(f'{n}: {c} votes' for n, c in top)}"
            )
        next_q = s.get("next_question", "")
        if next_q:
            lines.append(f"  Unanswered question: {next_q[:150]}")
    return "\n".join(lines)


def get_next_question() -> str:
    """Get the unanswered question from the most recent session (for question evolution)."""
    sessions = load_recent_sessions(1)
    if sessions and sessions[0].get("next_question"):
        return sessions[0]["next_question"]
    return ""
