"""Export deliberation transcripts as formatted HTML reports.

Generates a standalone HTML file with the full deliberation:
inner monologues, faction analysis, confidence trajectories,
cross-examinations, ballot results, and final synthesis.
"""

import json
from datetime import datetime
from pathlib import Path

EXPORT_DIR = Path(__file__).parent.parent / "data" / "transcripts"


def export_html(
    question: str,
    messages: list[dict],
    positions: dict,
    shifts: dict,
    confidence: dict,
    factions: str,
    ballot: dict,
    synthesis: str,
) -> str:
    """Export the full deliberation as a standalone HTML file. Returns filepath."""
    EXPORT_DIR.mkdir(parents=True, exist_ok=True)

    agent_colors = {
        "Elon Musk": "#f44336",
        "Richard Feynman": "#2196f3",
        "Kobe Bryant": "#ff9800",
        "Steve Jobs": "#e0e0e0",
        "Jean-Paul Sartre": "#9c27b0",
        "George Carlin": "#4caf50",
        "Bryan Johnson": "#1976d2",
        "Kevin (\uae40\uacbd\uc120)": "#90a4ae",
    }

    # Build message HTML
    msg_html = []
    for msg in messages:
        speaker = msg.get("speaker", "")
        text = _escape(msg.get("text", ""))
        msg_type = msg.get("type", "agent")
        phase = msg.get("phase", "")

        if msg_type == "thinking":
            continue  # Skip thinking indicators

        if msg_type == "inner_monologue":
            color = agent_colors.get(speaker, "#8b949e")
            short = speaker.split()[0] if speaker else "?"
            msg_html.append(
                f'<div class="inner-monologue" style="border-left-color:{color}50">'
                f'<div class="inner-header">'
                f'\U0001f9e0 {short}\'s inner voice</div>'
                f'<div class="inner-text">{text}</div></div>'
            )
        elif msg_type == "moderator" or speaker in ("[K-ZERO]", "[GOD]"):
            if speaker == "[GOD]" or msg_type == "god_mode":
                msg_html.append(
                    f'<div class="god-mode">'
                    f'<div class="god-header">\u26a1 GOD MODE</div>'
                    f'<div class="god-text">{text}</div></div>'
                )
            else:
                msg_html.append(
                    f'<div class="moderator">'
                    f'<div class="mod-header">[K-ZERO]</div>'
                    f'<div class="mod-text">{text}</div></div>'
                )
        elif msg_type == "system":
            msg_html.append(f'<div class="system">{speaker}: {text}</div>')
        else:
            color = agent_colors.get(speaker, "#8b949e")
            phase_badge = ""
            if phase:
                phase_parts = phase.split()
                badge = phase_parts[-1] if len(phase_parts) >= 2 else phase
                phase_badge = f'<span class="phase-badge">{badge}</span>'
            msg_html.append(
                f'<div class="agent" style="border-left-color:{color}">'
                f'<div class="agent-header">'
                f'<span style="color:{color}">\u25cf {speaker}</span>'
                f'{phase_badge}</div>'
                f'<div class="agent-text">{text}</div></div>'
            )

    messages_block = "\n".join(msg_html)

    # Build stats section
    stats_parts = []
    if confidence:
        stats_parts.append("<h3>Confidence Trajectories</h3><ul>")
        for name, scores in confidence.items():
            trajectory = " \u2192 ".join(str(s) for s in scores)
            stats_parts.append(f"<li><strong>{name}</strong>: {trajectory}</li>")
        stats_parts.append("</ul>")

    if shifts:
        stats_parts.append("<h3>Position Shifts</h3><ul>")
        for name, shift in shifts.items():
            stats_parts.append(f"<li><strong>{name}</strong>: {_escape(shift)}</li>")
        stats_parts.append("</ul>")

    if ballot:
        stats_parts.append("<h3>Secret Ballot</h3><ul>")
        ranked = sorted(ballot.items(), key=lambda x: -x[1])
        for name, count in ranked:
            stats_parts.append(
                f"<li><strong>{name}</strong>: {count} vote{'s' if count != 1 else ''}</li>"
            )
        stats_parts.append("</ul>")

    stats_block = "\n".join(stats_parts)

    timestamp = datetime.now().strftime("%Y-%m-%d %H:%M")
    html = f"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="UTF-8">
<title>K-ZERO Deliberation: {_escape(question[:80])}</title>
<style>
body {{ font-family: 'Inter','Segoe UI',system-ui,sans-serif; background:#0d1117; color:#e6edf3; margin:0; padding:20px 40px; line-height:1.6; }}
h1 {{ color:#f0c040; font-size:1.4em; }}
h2 {{ color:#f0c040; font-size:1.1em; border-bottom:1px solid #30363d; padding-bottom:8px; }}
h3 {{ color:#8b949e; font-size:0.95em; }}
.meta {{ color:#8b949e; font-size:0.85em; margin-bottom:20px; }}
.transcript {{ max-width:800px; margin:0 auto; }}
.moderator {{ border-left:3px solid #f0c040; padding:12px 16px; background:#161b22; border-radius:0 8px 8px 0; margin:12px 0; }}
.mod-header {{ color:#f0c040; font-weight:700; font-size:0.8em; letter-spacing:0.05em; }}
.mod-text {{ font-size:0.9em; white-space:pre-wrap; }}
.god-mode {{ border:1px solid #f85149; padding:12px 20px; border-radius:8px; background:#1a0a0a; max-width:600px; margin:12px auto; text-align:center; }}
.god-header {{ color:#f85149; font-weight:800; font-size:0.75em; letter-spacing:0.1em; }}
.god-text {{ font-style:italic; font-size:0.9em; }}
.agent {{ border-left:3px solid #8b949e; padding:10px 14px; background:#161b22; border-radius:0 8px 8px 0; margin:10px 0; }}
.agent-header {{ display:flex; align-items:center; gap:8px; margin-bottom:4px; font-size:0.85em; font-weight:700; }}
.agent-text {{ font-size:0.9em; }}
.phase-badge {{ color:#9c27b0; font-size:0.7em; font-weight:700; letter-spacing:0.05em; margin-left:auto; }}
.inner-monologue {{ border-left:2px dashed #8b949e50; padding:8px 14px; opacity:0.55; margin:4px 0 4px 20px; }}
.inner-header {{ font-size:0.75em; font-style:italic; color:#8b949e; }}
.inner-text {{ font-size:0.8em; font-style:italic; color:#8b949e; }}
.system {{ color:#8b949e; font-size:0.8em; font-style:italic; padding:4px 16px; }}
.stats {{ max-width:800px; margin:30px auto; padding:20px; background:#161b22; border-radius:8px; }}
ul {{ padding-left:20px; }}
li {{ margin:4px 0; font-size:0.9em; }}
</style>
</head>
<body>
<div class="transcript">
<h1>K-ZERO \u00b7 Council of 8</h1>
<div class="meta">{timestamp} | Question: &ldquo;{_escape(question)}&rdquo;</div>

<h2>Deliberation Transcript</h2>
{messages_block}

<div class="stats">
<h2>Deliberation Analytics</h2>
{stats_block}
</div>

</div>
</body>
</html>"""

    filename = f"{datetime.now().strftime('%Y%m%d_%H%M%S')}.html"
    path = EXPORT_DIR / filename
    path.write_text(html, encoding="utf-8")
    return str(path)


def _escape(text: str) -> str:
    """Basic HTML escaping."""
    return (
        text.replace("&", "&amp;")
        .replace("<", "&lt;")
        .replace(">", "&gt;")
        .replace('"', "&quot;")
        .replace("\n", "<br>")
    )
