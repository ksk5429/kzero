"""
K-ZERO -- Council of 8
A live chat interface where 8 AI agents debate using Hegelian dialectic.

Run locally:  python app.py
Deploy:       Hugging Face Spaces, Render, Railway
"""

import json
import os
import random
import re
import sys
import threading
import time
from pathlib import Path
from typing import Any

from dotenv import load_dotenv

load_dotenv()

sys.path.insert(0, str(Path(__file__).parent))

# ---------------------------------------------------------------------------
# Theme
# ---------------------------------------------------------------------------

BG = "#0d1117"
CARD = "#161b22"
BORDER = "#30363d"
TEXT = "#e6edf3"
MUTED = "#8b949e"
GOLD = "#f0c040"
RED = "#f85149"

AGENT_COLORS: dict[str, str] = {
    "Elon Musk": "#f44336",
    "Richard Feynman": "#2196f3",
    "Kobe Bryant": "#ff9800",
    "Steve Jobs": "#e0e0e0",
    "Jean-Paul Sartre": "#9c27b0",
    "George Carlin": "#4caf50",
    "Bryan Johnson": "#1976d2",
    "Kevin (\uae40\uacbd\uc120)": "#90a4ae",
}

AGENT_ROLES: dict[str, str] = {
    "Elon Musk": "First-Principles Thinker",
    "Richard Feynman": "Curious Explorer",
    "Kobe Bryant": "Relentless Competitor",
    "Steve Jobs": "Visionary Designer",
    "Jean-Paul Sartre": "Existential Philosopher",
    "George Carlin": "Absurdist Comedian",
    "Bryan Johnson": "Biohacker Optimizer",
    "Kevin (\uae40\uacbd\uc120)": "The Moderator",
}

PLACEHOLDER_QUESTIONS = [
    "What would you sacrifice everything for?",
    "Is consciousness an illusion?",
    "Should we colonize Mars before fixing Earth?",
    "Is the pursuit of immortality noble or foolish?",
    "Can AI ever truly understand human suffering?",
    "What is more important: freedom or security?",
    "Is ambition a virtue or a vice?",
    "Should we fear death or embrace it?",
]

from runner.character_memory import memory_enabled

# Question evolution: surface last session's unanswered question
try:
    from runner.session_memory import get_next_question
    _evolved_q = get_next_question() if memory_enabled() else ""
    if _evolved_q:
        PLACEHOLDER_QUESTIONS.insert(0, _evolved_q[:200])
except Exception:
    pass

PROJECT_ROOT = Path(__file__).parent

# ---------------------------------------------------------------------------
# Environment
# ---------------------------------------------------------------------------

LLM_API_KEY = os.getenv("LLM_API_KEY", "")
LLM_BASE_URL = os.getenv("LLM_BASE_URL", "https://api.groq.com/openai/v1")
COUNCIL_MODEL = os.getenv("COUNCIL_MODEL", "openai/gpt-oss-20b")

# ---------------------------------------------------------------------------
# Shared state for thread communication
# ---------------------------------------------------------------------------

_sim_messages: list[dict[str, Any]] = []
_sim_running: bool = False
_sim_done: bool = False
_sim_stop: bool = False
_sim_start_time: float = 0
# Seconds per step. A shared key on a hosted page needs a limit; a local model may set more
_SIM_TIMEOUT_PER_STEP = int(os.getenv("COUNCIL_STEP_TIMEOUT", "300"))
# Tokens per answer. Kept short for the same reason
_REPLY_TOKENS = int(os.getenv("COUNCIL_APP_MAX_TOKENS", "120"))
# Most steps a visitor can ask for. One step is about 95 requests
_MAX_STEPS = int(os.getenv("COUNCIL_MAX_STEPS", "5"))
# Who can open the page and so spend the key: only this computer. The Dockerfile sets 0.0.0.0
HOST = os.getenv("COUNCIL_HOST") or "127.0.0.1"

# ---------------------------------------------------------------------------
# Background thread: multi-step Hegelian dialectic
# ---------------------------------------------------------------------------

GOD_TWISTS = [
    "What if the question itself is wrong? What is the REAL question?",
    "Assume your position is completely wrong. What changes?",
    "If only ONE idea from this debate survives, which should it be?",
    "200 years from now, which side will history vindicate?",
    "What would a child say that none of you have considered?",
]


def _run_council(question: str, n_steps: int = 3) -> None:
    """Run multi-step evolving deliberation. Appends messages to _sim_messages."""
    global _sim_messages, _sim_running, _sim_done, _sim_stop, _sim_start_time
    _sim_messages = []
    _sim_running = True
    _sim_done = False
    _sim_stop = False
    _sim_start_time = time.time()

    try:
        from runner.agent import _create_client, load_agents

        # Set env vars for agent module
        original_env = {
            k: os.environ.get(k, "")
            for k in ("LLM_API_KEY", "LLM_BASE_URL", "COUNCIL_MODEL")
        }
        if LLM_API_KEY:
            os.environ["LLM_API_KEY"] = LLM_API_KEY
        if LLM_BASE_URL:
            os.environ["LLM_BASE_URL"] = LLM_BASE_URL
        if COUNCIL_MODEL:
            os.environ["COUNCIL_MODEL"] = COUNCIL_MODEL
        os.environ["COUNCIL_MAX_TOKENS"] = str(_REPLY_TOKENS)  # stays set for every answer

        client = _create_client()
        agents = load_agents(PROJECT_ROOT, client=client)

        # Restore env
        for k, v in original_env.items():
            if v:
                os.environ[k] = v

        agent_names = [n for n in agents if "Kevin" not in n]
        history: list[dict[str, Any]] = []
        time_up = False

        def _add(speaker: str, text: str, rnd: int,
                 msg_type: str = "agent", phase: str = "") -> None:
            entry = {
                "speaker": speaker, "text": text,
                "round": rnd, "type": msg_type, "phase": phase,
            }
            history.append(entry)
            _sim_messages.append(entry)

        def _is_timed_out() -> bool:
            """Check if deliberation has exceeded its time budget."""
            return time.time() - _sim_start_time > _SIM_TIMEOUT_PER_STEP * n_steps

        # Phases that get inner monologue (deep thinking before speaking)
        _INNER_PHASES = {
            "THESIS", "STEELMAN", "CROSS-EXAM", "REBUTTAL",
            "SYNTHESIS", "REVISION",
        }

        def _clean_response(text: str) -> str:
            """Strip LLM-generated speaker prefixes."""
            cleaned = text.strip()
            if cleaned.startswith("**["):
                idx = cleaned.find("]:**")
                if idx != -1:
                    cleaned = cleaned[idx + 4:].strip()
            elif cleaned.startswith("[") and "]:" in cleaned[:60]:
                idx = cleaned.find("]:")
                if idx != -1:
                    cleaned = cleaned[idx + 2:].strip()
            return cleaned

        def _agent_speak(name: str, topic: str, rnd: int,
                         phase: str = "") -> None:
            global _sim_stop
            nonlocal time_up
            if not _sim_stop and _is_timed_out():
                _sim_stop = time_up = True
            if _sim_stop:
                return
            agent = agents[name]
            short = name.split()[0]
            phase_key = phase.split()[-1] if phase else ""

            thinking_prompts = {
                "THESIS": "formulating position on the question",
                "STEELMAN": "steelmanning the strongest opposing argument",
                "CROSS-EXAM": "preparing a pointed question",
                "REBUTTAL": "defending their position",
                "FACTION": "reading the room",
                "SYNTHESIS": "reflecting on tensions in the debate",
                "REVISION": "deciding whether to revise or hold firm",
                "BALLOT": "casting their private vote",
                "SUB-Q": "considering the emergent question",
            }

            # ==============================================
            # PHASE 1: Inner monologue (private thinking)
            # ==============================================
            inner_text = ""
            do_inner = phase_key in _INNER_PHASES

            if do_inner:
                reflect_entry = {
                    "speaker": name,
                    "text": f"{short} is reflecting privately...",
                    "round": rnd, "type": "thinking", "phase": phase,
                }
                _sim_messages.append(reflect_entry)
                reflect_start = time.time()

                try:
                    inner_prompt = (
                        f"You are {name}. Before speaking publicly, think privately.\n"
                        f"Context: {topic[:600]}\n\n"
                        f"In 2-3 raw, honest sentences:\n"
                        f"- What's your gut emotional reaction right now?\n"
                        f"- Who said something that got under your skin or moved you?\n"
                        f"- What are you tempted to say vs. what would be strategic?\n"
                        f"Be brutally honest. Nobody else sees this.")
                    raw_inner = agent.respond(
                        history, current_topic=inner_prompt)

                    elapsed = time.time() - reflect_start
                    if elapsed < 2:
                        time.sleep(2 - elapsed)

                    if reflect_entry in _sim_messages:
                        _sim_messages.remove(reflect_entry)

                    if raw_inner:
                        inner_text = _clean_response(raw_inner)[:400]
                        # Show inner monologue to USER (not added to history)
                        _sim_messages.append({
                            "speaker": name,
                            "text": inner_text,
                            "round": rnd,
                            "type": "inner_monologue",
                            "phase": phase,
                        })
                except Exception:
                    if reflect_entry in _sim_messages:
                        _sim_messages.remove(reflect_entry)

            # ==============================================
            # PHASE 2: Public response
            # ==============================================
            thinking_desc = thinking_prompts.get(phase_key, "thinking")
            thinking_entry = {
                "speaker": name,
                "text": f"{short} is {thinking_desc}...",
                "round": rnd, "type": "thinking", "phase": phase,
            }
            _sim_messages.append(thinking_entry)
            think_start = time.time()

            try:
                # Inject inner monologue as private context
                if inner_text:
                    full_topic = (
                        f'Your private thoughts (only you see this): "{inner_text}"\n\n'
                        f"Now respond publicly. Your inner thoughts inform your response "
                        f"\u2014 you may reveal or hide your true feelings. "
                        f"Let your emotions show through emojis and stage directions "
                        f"where they feel natural.\n\n{topic}")
                else:
                    full_topic = topic

                text = agent.respond(history, current_topic=full_topic)

                elapsed = time.time() - think_start
                if elapsed < 3:
                    time.sleep(3 - elapsed)

                if thinking_entry in _sim_messages:
                    _sim_messages.remove(thinking_entry)

                if text:
                    cleaned = _clean_response(text)

                    # Parse and extract confidence score
                    conf_match = re.search(
                        r'\[CONFIDENCE:\s*(\d+)/10\]', cleaned)
                    if conf_match:
                        score = min(10, max(1, int(conf_match.group(1))))
                        confidence.setdefault(name, []).append(score)
                        cleaned = re.sub(
                            r'\s*\[CONFIDENCE:\s*\d+/10\]', '', cleaned
                        ).strip()

                    if cleaned and not cleaned.startswith("[Error") and not cleaned.startswith("[No ") and not cleaned.startswith("[Empty"):

                        # === SELF-REVIEW GATE (3d) ===
                        if do_inner and not _is_timed_out():
                            try:
                                from runner.self_review import (
                                    build_review_prompt, build_revision_prompt)
                                challengers = [
                                    m["speaker"] for m in history
                                    if m.get("type") == "agent"
                                    and m["speaker"] != name
                                    and short.lower() in m["text"].lower()
                                ][-3:]
                                review_prompt = build_review_prompt(
                                    name, cleaned, phase_key, challengers)
                                review = agent.respond(
                                    [], current_topic=review_prompt,
                                    max_tokens=100)
                                if review and re.match(r"\W*FAIL\b", review, re.IGNORECASE):
                                    # Regenerate with feedback
                                    feedback = review.split(":", 1)[-1].strip()
                                    revision_prompt = build_revision_prompt(
                                        cleaned, feedback, topic[:500])
                                    revised = agent.respond(
                                        history, current_topic=revision_prompt)
                                    if revised:
                                        revised_clean = _clean_response(revised)
                                        conf2 = re.search(
                                            r'\[CONFIDENCE:\s*(\d+)/10\]',
                                            revised_clean)
                                        if conf2:
                                            revised_clean = re.sub(
                                                r'\s*\[CONFIDENCE:\s*\d+/10\]',
                                                '', revised_clean).strip()
                                        if revised_clean:
                                            cleaned = revised_clean
                            except Exception:
                                pass  # Self-review is best-effort

                        _add(name, cleaned, rnd, "agent", phase)
                        time.sleep(1)
                        return

                _add(name, f"[{short} could not respond]", rnd, "system", phase)

            except Exception as e:
                if thinking_entry in _sim_messages:
                    _sim_messages.remove(thinking_entry)
                _add(name, f"[Error: {str(e)[:100]}]", rnd, "system", phase)

        # ==============================================================
        # DEBATE STATE TRACKING
        # ==============================================================

        def _build_position_map() -> str:
            """Build a structured summary of where every agent currently stands."""
            if not positions:
                return ""
            lines = ["Each agent's latest known position:"]
            for agent_name, pos in positions.items():
                lines.append(f"- **{agent_name}**: {pos[:200]}")
            return "\n".join(lines)

        def _build_challenges() -> dict[str, list[str]]:
            """Track who challenged whom in the most recent phase."""
            challenges: dict[str, list[str]] = {}
            for msg in history:
                if msg.get("type") != "agent":
                    continue
                speaker = msg["speaker"]
                text = msg["text"]
                for other in all_agents:
                    if other != speaker:
                        first = other.split()[0]
                        if first.lower() in text.lower():
                            challenges.setdefault(other, []).append(
                                f"{speaker}: \"{text[:150]}\"")
            return challenges

        def _build_debate_state(for_agent: str) -> str:
            """Build personalized debate briefing for a specific agent."""
            parts = []

            # Position map
            pos_map = _build_position_map()
            if pos_map:
                parts.append(pos_map)

            # Who challenged this agent
            challenges = _build_challenges()
            agent_challenges = challenges.get(for_agent, [])
            if agent_challenges:
                parts.append(
                    f"People who challenged or referenced {for_agent.split()[0]}:\n"
                    + "\n".join(f"- {c}" for c in agent_challenges[-3:]))

            # Shifts tracking
            if shifts:
                shift_lines = [f"- **{a}** shifted: {s}" for a, s in shifts.items()]
                parts.append("Position shifts so far:\n" + "\n".join(shift_lines))

            # Confidence scores
            if confidence:
                conf_lines = []
                for agent_name, scores in confidence.items():
                    latest = scores[-1] if scores else "?"
                    trend = ""
                    if len(scores) >= 2:
                        diff = scores[-1] - scores[-2]
                        trend = f" ({'↑' if diff > 0 else '↓' if diff < 0 else '→'})"
                    conf_lines.append(f"- {agent_name}: {latest}/10{trend}")
                parts.append("Confidence levels:\n" + "\n".join(conf_lines))

            # Faction analysis
            if factions:
                parts.append(f"Current factions:\n{factions[:300]}")

            # Session history
            if session_context:
                parts.append(session_context)

            return "\n\n".join(parts) if parts else ""

        def _inject_state(topic: str, agent_name: str) -> str:
            """Append debate state to topic using separator protocol."""
            state = _build_debate_state(agent_name)
            if state:
                return f"{topic}|||DEBATE_STATE|||{state}"
            return topic

        # ==============================================================
        # MULTI-STEP HEGELIAN DIALECTIC
        # ==============================================================

        all_agents = list(agent_names)
        positions: dict[str, str] = {}
        shifts: dict[str, str] = {}
        confidence: dict[str, list[int]] = {}
        factions: str = ""
        convergence_detected: bool = False
        ballot_results: dict[str, int] = {}
        kevin_synthesis_text: str = ""
        rnd = 0

        # Load session history for cross-session awareness
        try:
            from runner.session_memory import build_session_context
            session_context = build_session_context() if memory_enabled() else ""
        except Exception:
            session_context = ""

        _TONE = (
            "Speak naturally — say what you mean, then stop. "
            "No filler, no rambling. A few sharp sentences beat a long speech. "
            "End your response with [CONFIDENCE: X/10] rating how certain you are.")

        for step in range(1, n_steps + 1):
            if _sim_stop:
                _add("[K-ZERO]", "Deliberation stopped.", rnd, "moderator")
                break

            random.shuffle(all_agents)

            # --- Step header ---
            if step == 1:
                _add("[K-ZERO]",
                     f"\u2501\u2501\u2501 THE COUNCIL CONVENES \u2501\u2501\u2501\n"
                     f'Question: "{question}"\n'
                     f"Steps: {n_steps} | Agents: {len(all_agents)}\n"
                     f"THESIS \u2192 STEELMAN \u2192 CROSS-EXAM \u2192 SYNTHESIS \u2192 REVISION",
                     rnd, "moderator")
            else:
                _add("[K-ZERO]",
                     f"\u2501\u2501\u2501 STEP {step}/{n_steps} \u2501\u2501\u2501\n"
                     f"Positions carry forward. The dialectic deepens.",
                     rnd, "moderator")

            # --- THESIS ---
            rnd += 1
            phase = f"S{step} THESIS"
            if step == 1:
                _add("[K-ZERO]",
                     f"Step {step} \u2014 THESIS: State your position.",
                     rnd, "moderator", phase)
            else:
                _add("[K-ZERO]",
                     f"Step {step} \u2014 THESIS: Has your thinking evolved? "
                     f"If so, name what changed it.",
                     rnd, "moderator", phase)

            for name in all_agents:
                prev = positions.get(name, "")
                if step == 1:
                    topic = (
                        f'Question: "{question}". '
                        f"State your position. Ground it in your experience — "
                        f"what have you seen or lived that makes you believe this? {_TONE}")
                else:
                    topic = (
                        f'Question: "{question}". '
                        f'Your previous position: "{prev[:200]}". '
                        f"Has the debate changed your thinking? If yes, name WHO or WHAT shifted you. "
                        f"If not, explain what it would take. {_TONE}")
                _agent_speak(name, _inject_state(topic, name), rnd, phase)

            # Capture thesis positions
            for msg in history:
                if msg.get("phase") == phase and msg["type"] == "agent":
                    positions[msg["speaker"]] = msg["text"][:300]

            # --- KEVIN: FACTION ANALYSIS (reads the room) ---
            if _sim_stop:
                break
            kevin = agents.get("Kevin (\uae40\uacbd\uc120)")
            if kevin and len(positions) >= 3:
                rnd += 1
                faction_phase = f"S{step} FACTION"
                try:
                    faction_text = kevin.respond(
                        history,
                        current_topic=(
                            f'Question: "{question}". '
                            f"As moderator, identify the FACTIONS in this debate. "
                            f"Group agents who hold similar positions. Name the groups, "
                            f"list members, and describe each faction's core claim "
                            f"in one sentence. Identify any swing votes — agents whose "
                            f"position could go either way. {_TONE}"))
                    if faction_text:
                        factions = faction_text
                        _add("Kevin (\uae40\uacbd\uc120)", faction_text,
                             rnd, "moderator", faction_phase)
                except Exception as e:
                    _add("Kevin (\uae40\uacbd\uc120)", f"[Error: {e}]",
                         rnd, "system", faction_phase)

            # --- ANTITHESIS (with steelman gate) ---
            if _sim_stop:
                break
            rnd += 1
            phase = f"S{step} STEELMAN"
            _add("[K-ZERO]",
                 f"Step {step} \u2014 STEELMAN: Before you attack, prove you understand. "
                 f"State the STRONGEST version of the argument you disagree with most.",
                 rnd, "moderator", phase)
            random.shuffle(all_agents)

            # Track who each agent targets for cross-examination
            attack_targets: dict[str, str] = {}
            for name in all_agents:
                topic = (
                    f'Question: "{question}". '
                    f"Pick the ONE person you disagree with most. "
                    f"First, state THEIR argument in its strongest possible form — "
                    f"better than they stated it themselves. Show you truly understand their position. "
                    f"Then explain where it breaks down. Name them. {_TONE}")
                _agent_speak(name, _inject_state(topic, name), rnd, phase)

            # Parse steelman phase to find who targeted whom
            for msg in history:
                if msg.get("phase") == phase and msg["type"] == "agent":
                    attacker = msg["speaker"]
                    text_lower = msg["text"].lower()
                    for target in all_agents:
                        if target != attacker and target.split()[0].lower() in text_lower:
                            attack_targets[attacker] = target
                            break

            # --- CROSS-EXAMINATION: direct 1-on-1 exchanges ---
            if _sim_stop:
                break

            # Build unique challenger-defender pairs
            cross_pairs: list[tuple[str, str]] = []
            used_defenders: set[str] = set()
            for challenger, defender in attack_targets.items():
                if defender not in used_defenders:
                    cross_pairs.append((challenger, defender))
                    used_defenders.add(defender)
            # Cap at 3 pairs to keep it tight
            cross_pairs = cross_pairs[:3]

            if cross_pairs:
                rnd += 1
                phase = f"S{step} CROSS-EXAM"
                pair_names = ", ".join(
                    f"{c.split()[0]} \u2194 {d.split()[0]}" for c, d in cross_pairs)
                _add("[K-ZERO]",
                     f"Step {step} \u2014 CROSS-EXAMINATION: Direct exchange.\n"
                     f"Pairs: {pair_names}",
                     rnd, "moderator", phase)

                for challenger, defender in cross_pairs:
                    if _sim_stop:
                        break

                    # Get the challenger's steelman/attack from history
                    challenger_attack = ""
                    for msg in history:
                        if (msg.get("phase") == f"S{step} STEELMAN"
                                and msg["speaker"] == challenger
                                and msg["type"] == "agent"):
                            challenger_attack = msg["text"][:300]
                            break

                    # Challenger asks a pointed question
                    topic = (
                        f'{challenger_attack}\n\n'
                        f"You just challenged {defender}. Now ask them ONE direct question "
                        f"that exposes the weakest point in their position. "
                        f"Make it specific — no vague philosophical softballs. {_TONE}")
                    _agent_speak(
                        challenger, _inject_state(topic, challenger),
                        rnd, phase)

                    # Defender rebuts
                    rebuttal_phase = f"S{step} REBUTTAL"
                    topic = (
                        f"{challenger} just challenged your position directly. "
                        f'Their attack: "{challenger_attack[:200]}". '
                        f"Defend yourself. Address their specific point — don't dodge, don't deflect. "
                        f"If they found a real weakness, acknowledge it. "
                        f"If they missed the point, explain what they got wrong. {_TONE}")
                    _agent_speak(
                        defender, _inject_state(topic, defender),
                        rnd, rebuttal_phase)

            # --- ACTIVE KEVIN: mid-debate intervention ---
            if _sim_stop:
                break
            kevin = agents.get("Kevin (\uae40\uacbd\uc120)")
            if kevin:
                rnd += 1
                intervention_phase = f"S{step} INTERVENTION"
                try:
                    intervention = kevin.respond(
                        history,
                        current_topic=(
                            f'Question: "{question}". '
                            f"You are the moderator. You've heard the thesis, steelman, "
                            f"and cross-examination. Your job:\n"
                            f"1. Call out anyone who is talking past each other or dodging.\n"
                            f"2. Name the core tension the room hasn't resolved.\n"
                            f"3. Redirect: ask the ONE question that would move this forward.\n"
                            f"{_TONE}"))
                    if intervention:
                        _add("Kevin (\uae40\uacbd\uc120)", intervention,
                             rnd, "moderator", intervention_phase)
                except Exception as e:
                    _add("Kevin (\uae40\uacbd\uc120)", f"[Error: {e}]",
                         rnd, "system", intervention_phase)

            # --- SYNTHESIS (with autonomous turn order from Kevin) ---
            if _sim_stop:
                break
            rnd += 1
            phase = f"S{step} SYNTHESIS"
            _add("[K-ZERO]",
                 f"Step {step} \u2014 SYNTHESIS: What tension exists? What are you NOT seeing?",
                 rnd, "moderator", phase)

            # 3e: Kevin decides speaker order for synthesis
            synth_order = list(all_agents)
            random.shuffle(synth_order)
            if kevin and not _sim_stop:
                try:
                    order_check = kevin.respond(
                        history,
                        current_topic=(
                            f"As moderator, decide who should speak next in synthesis. "
                            f"Available: {', '.join(all_agents)}. "
                            f"List them in order of who has the most unresolved tension "
                            f"or was most directly challenged. "
                            f"Reply with ONLY the names, one per line, most urgent first. "
                            f"Anyone with nothing new to add should be listed last."),
                        max_tokens=200)
                    if order_check:
                        ordered = []
                        for line in order_check.strip().split("\n"):
                            for a in all_agents:
                                if a.split()[0].lower() in line.lower() and a not in ordered:
                                    ordered.append(a)
                        # Add anyone Kevin missed
                        for a in all_agents:
                            if a not in ordered:
                                ordered.append(a)
                        synth_order = ordered
                except Exception:
                    pass

            for name in synth_order:
                topic = (
                    f'Question: "{question}". '
                    f"After the cross-examination and Kevin's intervention, "
                    f"what is the deepest tension in this debate that nobody has resolved? "
                    f"Name the two strongest opposing views and say what truth each one holds. "
                    f"What would it look like to reconcile them — or is reconciliation impossible? {_TONE}")
                _agent_speak(name, _inject_state(topic, name), rnd, phase)

            # --- GOD twist (convergence-aware) ---
            if _sim_stop:
                break
            rnd += 1
            if convergence_detected:
                god_msg = random.choice([
                    "STOP. You're all agreeing too easily. Someone is being polite instead of honest. Who?",
                    "Consensus is comfortable. What is the UNCOMFORTABLE truth nobody wants to say?",
                    "If everyone agrees, nobody is thinking hard enough. Find the fatal flaw in the emerging consensus.",
                    "The room is converging. That means someone surrendered too easily. Call them out.",
                ])
                convergence_detected = False
            else:
                god_msg = random.choice(GOD_TWISTS)
            _add("[GOD]", god_msg, rnd, "god_mode")

            # --- REVISION ---
            if _sim_stop:
                break
            rnd += 1
            phase = f"S{step} REVISION"
            is_final = step == n_steps
            header = (f"Step {step} \u2014 FINAL REVISION: State your ultimate position."
                      if is_final else
                      f"Step {step} \u2014 REVISION: Revised position carries into Step {step + 1}.")
            _add("[K-ZERO]", header, rnd, "moderator", phase)
            random.shuffle(all_agents)
            for name in all_agents:
                prev = positions.get(name, "")
                if is_final:
                    topic = (
                        f'Question: "{question}". '
                        f'Your position was: "{prev[:200]}". '
                        f"This is your FINAL statement to the council. "
                        f"What is your ultimate position? Has anyone changed your mind? "
                        f"End with the one thing you want the room to remember. {_TONE}")
                else:
                    topic = (
                        f'Question: "{question}". '
                        f'Your position was: "{prev[:200]}". '
                        f"After the steelman, cross-examination, Kevin's redirect, and synthesis — "
                        f"state your revised position. "
                        f"If you changed, say who or what convinced you. "
                        f"If you held firm, say what the strongest counter was and why it wasn't enough. {_TONE}")
                _agent_speak(name, _inject_state(topic, name), rnd, phase)

            # Carry positions forward and track shifts
            for msg in history:
                if msg.get("phase") == phase and msg["type"] == "agent":
                    new_pos = msg["text"][:300]
                    old_pos = positions.get(msg["speaker"], "")
                    if old_pos and new_pos != old_pos:
                        shifts[msg["speaker"]] = f"Step {step}: \"{old_pos[:80]}\u2026\" \u2192 \"{new_pos[:80]}\u2026\""
                    positions[msg["speaker"]] = new_pos

            # --- CONVERGENCE DETECTION (influences next step's GOD twist) ---
            if step < n_steps and kevin and not _sim_stop:
                try:
                    conv_check = kevin.respond(
                        history,
                        current_topic=(
                            "As moderator, assess briefly: is the council converging "
                            "toward consensus, diverging into deeper disagreement, or "
                            "split into stable factions? Reply with ONLY one word first "
                            "(CONVERGING, DIVERGING, or SPLIT) then one sentence why."),
                        max_tokens=100)
                    if conv_check and "CONVERGING" in conv_check.upper():
                        convergence_detected = True
                    else:
                        convergence_detected = False
                except Exception:
                    pass

        if time_up:  # the limit ends the debate, not the answer: one more request for the synthesis
            _sim_stop = False
            _add("[K-ZERO]", "Time is up. The council skips the ballot and goes to the final synthesis.",
                 rnd, "moderator")

        # ==============================================================
        # SECRET BALLOT (each agent votes for best position != their own)
        # ==============================================================
        if not _sim_stop and not time_up and positions:
            rnd += 1
            ballot_phase = "BALLOT"
            _add("[K-ZERO]",
                 "\u2501\u2501\u2501 SECRET BALLOT \u2501\u2501\u2501\n"
                 "Each agent now votes for the most compelling position "
                 "that is NOT their own. Honest votes only.",
                 rnd, "moderator", ballot_phase)

            ballot_results = {}
            for name in all_agents:
                if _sim_stop:
                    break
                others = [a for a in all_agents if a != name]
                others_str = ", ".join(others)
                topic = (
                    f"SECRET BALLOT. You must vote for the ONE person whose position "
                    f"you find most compelling — but it CANNOT be yourself.\n"
                    f"Candidates: {others_str}\n"
                    f"Reply with ONLY the person's full name on the first line, "
                    f"then one sentence explaining why their argument convinced you most.")
                _agent_speak(name, _inject_state(topic, name), rnd, ballot_phase)

            # Tally votes from ballot responses
            for msg in history:
                if msg.get("phase") == ballot_phase and msg["type"] == "agent":
                    voter = msg["speaker"]
                    # The name is asked for on the first line; the reason may name others
                    first_line, _, rest = msg["text"].lower().partition("\n")
                    named = [c for part in (first_line, rest) for c in all_agents
                             if c != voter and c.split()[0].lower() in part]
                    if named:
                        ballot_results[named[0]] = ballot_results.get(named[0], 0) + 1

            if ballot_results:
                ranked = sorted(ballot_results.items(), key=lambda x: -x[1])
                result_lines = [f"  {name}: {count} vote{'s' if count != 1 else ''}"
                                for name, count in ranked]
                _add("[K-ZERO]",
                     "BALLOT RESULTS:\n" + "\n".join(result_lines),
                     rnd, "moderator", ballot_phase)

        # === KEVIN: FINAL SYNTHESIS ===
        kevin = agents.get("Kevin (\uae40\uacbd\uc120)")
        if kevin and not _sim_stop:
            # Build comprehensive summary for Kevin
            shift_summary = ""
            if shifts:
                shift_lines = [f"- {a}: {s}" for a, s in shifts.items()]
                shift_summary = "\nPosition shifts observed:\n" + "\n".join(shift_lines)

            conf_summary = ""
            if confidence:
                conf_lines = []
                for agent_name, scores in confidence.items():
                    if scores:
                        trajectory = " \u2192 ".join(str(s) for s in scores)
                        conf_lines.append(f"- {agent_name}: {trajectory}")
                conf_summary = "\nConfidence trajectories:\n" + "\n".join(conf_lines)

            ballot_summary = ""
            if ballot_results:
                ranked = sorted(ballot_results.items(), key=lambda x: -x[1])
                ballot_lines = [f"- {n}: {c} vote{'s' if c != 1 else ''}"
                                for n, c in ranked]
                ballot_summary = "\nSecret ballot results:\n" + "\n".join(ballot_lines)

            try:
                synthesis = kevin.respond(
                    history,
                    current_topic=(
                        f'The deliberation on "{question}" is complete.'
                        f"{shift_summary}{conf_summary}{ballot_summary}\n\n"
                        f"As moderator, deliver your final synthesis:\n"
                        f"1. Who evolved their thinking and what caused it?\n"
                        f"2. Who held firm and were they right to?\n"
                        f"3. What insight emerged from the cross-examinations "
                        f"that no one held at the start?\n"
                        f"4. What did the confidence scores and ballot reveal about "
                        f"the difference between stated positions and actual convictions?\n"
                        f"5. What is the council's collective answer — or is there none?\n"
                        f"6. End with ONE unanswered question that deserves its own session.\n"
                        f"{_TONE}"),
                    max_tokens=max(200, _REPLY_TOKENS))
                if synthesis:
                    kevin_synthesis_text = synthesis
                    _add("Kevin (\uae40\uacbd\uc120)", synthesis,
                         rnd + 1, "moderator", "FINAL SYNTHESIS")
            except Exception as e:
                _add("Kevin (\uae40\uacbd\uc120)", f"[Error: {e}]",
                     rnd + 1, "system")

        # === MEMORY: off unless COUNCIL_MEMORY=1. On a shared page it would carry one
        # visitor's question and answers into the next visitor's debate ===
        if memory_enabled():
            # === 3g: QUESTION EVOLUTION (seed next session) ===
            next_question = ""
            if kevin_synthesis_text:
                # Extract the unanswered question from Kevin's synthesis
                for line in kevin_synthesis_text.split("\n"):
                    if "?" in line and len(line.strip()) > 20:
                        next_question = line.strip()
                if next_question:
                    _sim_messages.append({
                        "speaker": "[K-ZERO]",
                        "text": f"\u2192 Next session seed: \"{next_question}\"",
                        "round": rnd + 2, "type": "moderator", "phase": "EVOLUTION",
                    })

            # === 3b: UPDATE CHARACTER MEMORIES ===
            try:
                from runner.character_memory import update_after_session
                for agent_name in all_agents:
                    agent_pos = positions.get(agent_name, "")
                    agent_changed = agent_name in shifts
                    agent_votes = ballot_results.get(agent_name, 0)
                    agent_challengers = []
                    for msg in history:
                        if (msg.get("type") == "agent"
                                and msg["speaker"] != agent_name
                                and agent_name.split()[0].lower()
                                in msg["text"].lower()):
                            agent_challengers.append(msg["speaker"])
                    agent_conf = confidence.get(agent_name, [])
                    update_after_session(
                        character_name=agent_name,
                        question=question,
                        final_position=agent_pos,
                        position_changed=agent_changed,
                        votes_received=agent_votes,
                        challenged_by=list(set(agent_challengers)),
                        confidence_trajectory=agent_conf,
                    )
            except Exception:
                pass  # Character memory update is best-effort

            # === SAVE SESSION ===
            try:
                from runner.session_memory import save_session
                filepath = save_session(
                    question=question,
                    positions=positions,
                    shifts=shifts,
                    confidence=confidence,
                    factions=factions,
                    ballot=ballot_results,
                    synthesis=kevin_synthesis_text,
                    next_question=next_question,
                )
                _sim_messages.append({
                    "speaker": "[K-ZERO]",
                    "text": f"Session saved: {filepath}",
                    "round": rnd + 3, "type": "system", "phase": "",
                })
            except Exception as e:
                _sim_messages.append({
                    "speaker": "[K-ZERO]",
                    "text": f"Session save failed: {e}",
                    "round": rnd + 3, "type": "system", "phase": "",
                })

            # === 3f: EXPORT TRANSCRIPT ===
            try:
                from runner.export_transcript import export_html
                html_path = export_html(
                    question=question,
                    messages=list(_sim_messages),
                    positions=positions,
                    shifts=shifts,
                    confidence=confidence,
                    factions=factions,
                    ballot=ballot_results,
                    synthesis=kevin_synthesis_text,
                )
                _sim_messages.append({
                    "speaker": "[K-ZERO]",
                    "text": f"Transcript exported: {html_path}",
                    "round": rnd + 4, "type": "system", "phase": "",
                })
            except Exception as e:
                _sim_messages.append({
                    "speaker": "[K-ZERO]",
                    "text": f"Export failed: {e}",
                    "round": rnd + 4, "type": "system", "phase": "",
                })

    except Exception as e:
        _sim_messages.append({
            "speaker": "[K-ZERO]",
            "text": f"Fatal error: {e}",
            "round": 0, "type": "system", "phase": "",
        })

    _sim_running = False
    _sim_done = True


# ---------------------------------------------------------------------------
# Dash app
# ---------------------------------------------------------------------------

from dash import Dash, Input, Output, State, dcc, html, no_update

app = Dash(__name__, title="K-ZERO")
app.config.suppress_callback_exceptions = True

# ---------------------------------------------------------------------------
# Layout
# ---------------------------------------------------------------------------


def _make_layout() -> html.Div:
    return html.Div([

        # --- Header bar ---
        html.Div([
            html.Span("K", style={"color": GOLD, "fontWeight": "800"}),
            html.Span("-ZERO", style={"color": TEXT, "fontWeight": "800"}),
            html.Span(" \u00b7 Council of 8", style={
                "color": MUTED, "fontWeight": "400", "fontSize": "0.85em",
                "marginLeft": "6px",
            }),
        ], style={
            "padding": "12px 20px",
            "borderBottom": f"1px solid {BORDER}",
            "fontSize": "1.1em",
            "fontFamily": "'Inter', 'Segoe UI', system-ui, sans-serif",
        }),

        # --- Chat area ---
        html.Div(
            id="chat-area",
            children=[
                html.Div("Ask a question to begin.", style={
                    "color": MUTED, "textAlign": "center",
                    "paddingTop": "40vh", "fontSize": "0.95em",
                }),
            ],
            style={
                "height": "calc(100vh - 120px)",
                "overflowY": "auto",
                "padding": "20px",
                "display": "flex",
                "flexDirection": "column",
                "gap": "12px",
            },
        ),

        # --- Input bar (always visible at bottom) ---
        html.Div([
            # Step spinner
            dcc.Input(
                id="step-spinner",
                type="number",
                value=3,
                min=1,
                max=_MAX_STEPS,
                step=1,
                debounce=True,
                style={
                    "width": "48px", "height": "44px",
                    "backgroundColor": BG,
                    "color": GOLD,
                    "border": f"1px solid {BORDER}",
                    "borderRadius": "8px",
                    "fontSize": "1em",
                    "fontWeight": "700",
                    "textAlign": "center",
                    "flexShrink": "0",
                    "padding": "0 4px",
                    "fontFamily": "inherit",
                },
            ),
            # Question input
            dcc.Input(
                id="question-input",
                type="text",
                placeholder=random.choice(PLACEHOLDER_QUESTIONS),
                debounce=True,
                n_submit=0,
                style={
                    "flex": "1",
                    "padding": "16px 20px",
                    "fontSize": "1.05em",
                    "lineHeight": "1.4",
                    "height": "54px",
                    "backgroundColor": BG,
                    "color": TEXT,
                    "border": f"1px solid {BORDER}",
                    "borderRadius": "8px",
                    "outline": "none",
                    "fontFamily": "inherit",
                },
            ),
            # Send button
            html.Button(
                "\u25b6", id="send-btn", n_clicks=0,
                style={
                    "width": "44px", "height": "44px",
                    "fontSize": "1.1em", "fontWeight": "700",
                    "backgroundColor": GOLD, "color": BG,
                    "border": "none", "borderRadius": "50%",
                    "cursor": "pointer", "flexShrink": "0",
                    "display": "flex", "alignItems": "center",
                    "justifyContent": "center",
                },
            ),
            # Stop / New Question — hits /stop endpoint then reloads
            html.A(
                "\u21bb New", href="/stop",
                style={
                    "color": RED, "fontSize": "0.8em", "fontWeight": "700",
                    "textDecoration": "none", "padding": "8px 10px",
                    "flexShrink": "0", "letterSpacing": "0.03em",
                },
            ),
        ], style={
            "display": "flex",
            "alignItems": "center",
            "gap": "10px",
            "padding": "16px 16px",
            "backgroundColor": CARD,
            "borderTop": f"1px solid {BORDER}",
            "position": "fixed",
            "bottom": "0",
            "left": "0",
            "right": "0",
            "zIndex": "100",
        }),

        # --- Status line ---
        html.Div(id="status-line", role="status", style={
            "position": "fixed", "bottom": "90px", "left": "0", "right": "0", "zIndex": "100",
            "textAlign": "center", "color": GOLD, "fontSize": "0.85em", "pointerEvents": "none",
            "backgroundColor": BG,
        }),

        # --- Polling interval ---
        dcc.Interval(id="sim-poll", interval=2000, disabled=True),

        # --- Hidden stores ---
        dcc.Store(id="sim-timestamp", data=0),

    ], style={
        "backgroundColor": BG,
        "minHeight": "100vh",
        "fontFamily": "'Inter', 'Segoe UI', 'Noto Sans KR', system-ui, sans-serif",
        "color": TEXT,
        "margin": "0",
        "paddingBottom": "120px",
    })


app.layout = _make_layout


# ---------------------------------------------------------------------------
# Chat bubble builders
# ---------------------------------------------------------------------------


def _bubble_moderator(text: str) -> html.Div:
    """K-ZERO moderator message: gold left border, full width."""
    return html.Div([
        html.Div("[K-ZERO]", style={
            "color": GOLD, "fontWeight": "700", "fontSize": "0.8em",
            "marginBottom": "4px", "letterSpacing": "0.05em",
        }),
        html.Div(text, style={
            "color": TEXT, "fontSize": "0.9em",
            "whiteSpace": "pre-wrap", "lineHeight": "1.5",
        }),
    ], style={
        "borderLeft": f"3px solid {GOLD}",
        "padding": "12px 16px",
        "backgroundColor": CARD,
        "borderRadius": "0 8px 8px 0",
    })


def _bubble_god(text: str) -> html.Div:
    """GOD mode message: red border, centered, dramatic."""
    return html.Div([
        html.Div("\u26a1 GOD MODE", style={
            "color": RED, "fontWeight": "800", "fontSize": "0.75em",
            "letterSpacing": "0.1em", "marginBottom": "4px",
            "textAlign": "center",
        }),
        html.Div(text, style={
            "color": TEXT, "fontSize": "0.9em",
            "textAlign": "center", "fontStyle": "italic",
        }),
    ], style={
        "border": f"1px solid {RED}",
        "padding": "12px 20px",
        "borderRadius": "8px",
        "backgroundColor": "#1a0a0a",
        "maxWidth": "600px",
        "margin": "8px auto",
    })


def _bubble_system(text: str) -> html.Div:
    """System / error message: muted, small."""
    return html.Div(text, style={
        "color": MUTED, "fontSize": "0.8em",
        "fontStyle": "italic", "padding": "4px 16px",
    })


def _bubble_inner_monologue(name: str, text: str) -> html.Div:
    """Inner monologue — dimmed, italic, dashed border. The audience peeks inside."""
    color = AGENT_COLORS.get(name, MUTED)
    short = name.split()[0] if name else "?"
    return html.Div([
        html.Div([
            html.Span("\U0001f9e0 ", style={"fontSize": "0.8em"}),
            html.Span(f"{short}\u2019s inner voice", style={
                "color": color, "fontWeight": "600", "fontSize": "0.75em",
                "fontStyle": "italic",
            }),
        ]),
        html.Div(text, style={
            "color": MUTED, "fontSize": "0.8em",
            "fontStyle": "italic", "lineHeight": "1.4",
            "marginTop": "4px",
        }),
    ], style={
        "borderLeft": f"2px dashed {color}50",
        "padding": "8px 14px",
        "opacity": "0.55",
        "marginLeft": "20px",
    })


def _bubble_agent(name: str, text: str, phase: str) -> html.Div:
    """Agent chat bubble with colored avatar dot and phase badge."""
    color = AGENT_COLORS.get(name, MUTED)
    role = AGENT_ROLES.get(name, "")

    # Parse phase for badge display
    badge_text = ""
    if phase:
        parts = phase.split()
        if len(parts) >= 2:
            badge_text = parts[-1]  # e.g. "THESIS", "ANTITHESIS"
        else:
            badge_text = phase

    badge_color = {
        "THESIS": "#2196f3",
        "ANTITHESIS": "#f44336",
        "STEELMAN": "#ff9800",
        "CROSS-EXAM": "#e91e63",
        "REBUTTAL": "#e91e63",
        "SYNTHESIS": "#9c27b0",
        "REVISION": "#4caf50",
        "INTERVENTION": "#f0c040",
        "FACTION": "#00bcd4",
        "BALLOT": "#ffc107",
    }.get(badge_text.upper(), MUTED)

    # Extract step number from phase like "S1 THESIS"
    step_label = ""
    if phase and phase[0] == "S" and len(phase) > 1 and phase[1].isdigit():
        step_label = phase.split()[0]  # "S1"

    return html.Div([
        # Header: dot + name + role + phase badge
        html.Div([
            # Avatar dot
            html.Span("\u25cf ", style={
                "color": color, "fontSize": "0.9em",
            }),
            # Name
            html.Span(name, style={
                "color": color, "fontWeight": "700", "fontSize": "0.85em",
            }),
            # Role
            html.Span(f" \u00b7 {role}", style={
                "color": MUTED, "fontSize": "0.75em",
            }) if role else None,
            # Phase badge
            html.Span(f"  {badge_text}", style={
                "color": badge_color, "fontSize": "0.7em",
                "fontWeight": "700", "letterSpacing": "0.05em",
                "marginLeft": "auto",
            }) if badge_text else None,
            # Step label
            html.Span(f" {step_label}", style={
                "color": MUTED, "fontSize": "0.65em",
            }) if step_label else None,
        ], style={
            "display": "flex", "alignItems": "center",
            "gap": "2px", "marginBottom": "4px",
        }),
        # Message body
        html.Div(text, style={
            "color": TEXT, "fontSize": "0.9em",
            "lineHeight": "1.5",
        }),
    ], style={
        "borderLeft": f"3px solid {color}",
        "padding": "10px 14px",
        "backgroundColor": CARD,
        "borderRadius": "0 8px 8px 0",
    })


def _bubble_thinking(name: str, text: str) -> html.Div:
    """Thinking indicator — shows agent name + what they're doing, like Claude Code."""
    color = AGENT_COLORS.get(name, MUTED)
    short = name.split()[0] if name else "?"
    return html.Div([
        html.Div(style={"display": "flex", "alignItems": "center", "gap": "10px"}, children=[
            # Pulsing avatar
            html.Div(short[0], style={
                "width": "28px", "height": "28px", "borderRadius": "50%",
                "backgroundColor": color, "color": BG,
                "display": "flex", "alignItems": "center", "justifyContent": "center",
                "fontWeight": "700", "fontSize": "0.75em",
                "animation": "pulse 1.5s ease-in-out infinite",
            }),
            # Thinking text with animated dots
            html.Span([
                html.Span(short, style={"color": color, "fontWeight": "600"}),
                html.Span(f" is ", style={"color": MUTED}),
                html.Span(text.split("is ")[-1] if "is " in text else "thinking...",
                          style={"color": MUTED, "fontStyle": "italic"}),
            ], style={"fontSize": "0.85em"}),
        ]),
    ], style={
        "padding": "10px 16px",
        "borderLeft": f"2px solid {color}40",
        "opacity": "0.7",
    })


def _build_chat(messages: list[dict]) -> list:
    """Convert message list to chat bubble components."""
    bubbles = []
    for msg in messages:
        msg_type = msg.get("type", "agent")
        speaker = msg.get("speaker", "")
        text = msg.get("text", "")
        phase = msg.get("phase", "")

        if msg_type == "thinking":
            bubbles.append(_bubble_thinking(speaker, text))
        elif msg_type == "inner_monologue":
            bubbles.append(_bubble_inner_monologue(speaker, text))
        elif msg_type == "moderator" or speaker == "[K-ZERO]":
            bubbles.append(_bubble_moderator(text))
        elif msg_type == "god_mode" or speaker == "[GOD]":
            bubbles.append(_bubble_god(text))
        elif msg_type == "system":
            bubbles.append(_bubble_system(f"{speaker}: {text}" if speaker else text))
        else:
            bubbles.append(_bubble_agent(speaker, text, phase))

    return bubbles


# ---------------------------------------------------------------------------
# Callback 1: Start simulation
# ---------------------------------------------------------------------------

@app.callback(
    Output("status-line", "children"),
    Output("sim-timestamp", "data"),
    Output("sim-poll", "disabled"),
    Input("send-btn", "n_clicks"),
    Input("question-input", "n_submit"),
    State("question-input", "value"),
    State("step-spinner", "value"),
    State("sim-timestamp", "data"),
    prevent_initial_call=True,
)
def start_simulation(n_clicks, n_submit, question, n_steps, last_ts):
    global _sim_running, _sim_done, _sim_stop
    try:
        if (not n_clicks and not n_submit) or not question or not question.strip():
            return no_update, no_update, no_update

        # Rate limit: 30s cooldown
        now = time.time()
        if last_ts and (now - last_ts) < 30:
            return f"Wait {int(30 - (now - last_ts))}s...", no_update, True

        # Force reset if stuck from previous run
        if _sim_running:
            _sim_stop = True
            _sim_running = False
            _sim_done = False
            _sim_messages.clear()
            time.sleep(2)  # Give old thread time to die

        if not LLM_API_KEY:
            return (
                f"No API key. Put LLM_API_KEY into .env (see .env.example), or into the secrets of the Space. "
                f"(URL={LLM_BASE_URL}, MODEL={COUNCIL_MODEL})",
                no_update, True,
            )

        n_steps = min(max(int(n_steps or 3), 1), _MAX_STEPS)  # the browser's min and max are not enforced here
        t = threading.Thread(
            target=_run_council,
            args=(question.strip(), n_steps),
            daemon=True,
        )
        t.start()

        return "Council convened...", time.time(), False
    except Exception as e:
        return f"Error: {e}", no_update, True


# ---------------------------------------------------------------------------
# Callback 2: Poll for messages
# ---------------------------------------------------------------------------

@app.callback(
    Output("chat-area", "children"),
    Output("sim-poll", "disabled", allow_duplicate=True),
    Output("status-line", "children", allow_duplicate=True),
    Input("sim-poll", "n_intervals"),
    prevent_initial_call=True,
)
def poll_messages(n_intervals):
    messages = list(_sim_messages)

    if not messages and not _sim_done:
        return [html.Div(
            "\u25cf Convening the council...",
            style={"color": GOLD, "textAlign": "center", "paddingTop": "20vh"},
        )], False, "Waiting for first response..."

    bubbles = _build_chat(messages)

    # Typing indicator
    if _sim_running:
        # Find last speaker to show "X is thinking..."
        thinking_name = "An agent"
        for msg in reversed(messages):
            if msg.get("type") == "agent":
                thinking_name = msg["speaker"].split()[0]
                break
        bubbles.append(html.Div(
            f"\u25cf {thinking_name} is thinking...",
            style={
                "color": MUTED, "fontSize": "0.8em",
                "fontStyle": "italic", "padding": "8px 16px",
                "animation": "pulse 1.5s infinite",
            },
        ))

    # Auto-scroll anchor
    bubbles.append(html.Div(id="scroll-anchor"))

    if _sim_done:
        status = f"Done. {len(messages)} messages."
        return bubbles, True, status

    status = f"{len(messages)} messages..."
    return bubbles, False, status


# ---------------------------------------------------------------------------
# Inject auto-scroll JS + global CSS
# ---------------------------------------------------------------------------

app.index_string = """<!DOCTYPE html>
<html>
<head>
    {%metas%}
    <title>{%title%}</title>
    {%favicon%}
    {%css%}
    <style>
        body { margin: 0; background: #0d1117; }
        * { box-sizing: border-box; }
        /* Step pill hover */
        button:hover { opacity: 0.8; }
        /* Pulse animation for typing indicator */
        @keyframes pulse {
            0%, 100% { opacity: 1; }
            50% { opacity: 0.4; }
        }
        /* Scrollbar */
        ::-webkit-scrollbar { width: 6px; }
        ::-webkit-scrollbar-track { background: #0d1117; }
        ::-webkit-scrollbar-thumb { background: #30363d; border-radius: 3px; }
    </style>
</head>
<body>
    {%app_entry%}
    <footer>
        {%config%}
        {%scripts%}
        {%renderer%}
    </footer>
    <script>
        // Auto-scroll to bottom when new messages arrive
        const observer = new MutationObserver(function() {
            const anchor = document.getElementById('scroll-anchor');
            if (anchor) anchor.scrollIntoView({behavior: 'smooth'});
        });
        const chatCheck = setInterval(function() {
            const chat = document.getElementById('chat-area');
            if (chat) {
                observer.observe(chat, {childList: true, subtree: true});
                clearInterval(chatCheck);
            }
        }, 500);
    </script>
</body>
</html>"""

# ---------------------------------------------------------------------------
# Run
# ---------------------------------------------------------------------------
# Flask route: /stop — kills simulation and redirects to /
# ---------------------------------------------------------------------------

from flask import redirect

@app.server.route("/stop")
def stop_and_redirect():
    global _sim_stop, _sim_running, _sim_done, _sim_messages
    _sim_stop = True
    _sim_running = False
    _sim_done = False  # False so the poll callback doesn't show old results
    _sim_messages = []  # Clear old messages
    time.sleep(1)  # Give thread time to see _sim_stop
    return redirect("/")


# ---------------------------------------------------------------------------
# Entry point
# ---------------------------------------------------------------------------

server = app.server  # For WSGI deployment

if __name__ == "__main__":
    app.run(host=HOST, port=7860, debug=False)
