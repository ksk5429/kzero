"""Council Agent — loads character data and responds via any OpenAI-compatible LLM API."""

import json
import os
import time
from pathlib import Path

from openai import OpenAI

# Anthropic support (Claude API)
_USE_ANTHROPIC = False
try:
    from anthropic import Anthropic as _AnthropicClient
except ImportError:
    _AnthropicClient = None

# Models that reason before they answer. The reasoning is hidden but counts against
# max_tokens, so a short limit can run out before the first visible word.
_REASONING_MODELS = ("gpt-oss", "gemini-3", "gemini-4")
_REASONING_HEADROOM = 1000
_CLAUDE_HEADROOM = 4000


def _read_file(path):
    """Read a text file, return empty string if missing."""
    try:
        return Path(path).read_text(encoding="utf-8")
    except FileNotFoundError:
        return ""


def _get_api_keys():
    """Collect all API keys from environment (supports rotation)."""
    keys = []
    primary = os.getenv("LLM_API_KEY", "")
    if primary:
        keys.append(primary)
    for i in range(2, 20):
        k = os.getenv(f"LLM_API_KEY_{i}", "")
        if k:
            keys.append(k)
    return keys if keys else ["unused"]


_key_index = 0


class _AnthropicAdapter:
    """Wraps Anthropic SDK to match OpenAI's chat.completions.create interface."""

    def __init__(self, api_key: str):
        self._client = _AnthropicClient(api_key=api_key)
        self.chat = self

    @property
    def completions(self):
        return self

    def create(self, model, messages, max_tokens=500, temperature=0.85, **kwargs):
        """Translate OpenAI-style call to Anthropic format."""
        # Extract system message
        system_text = ""
        user_messages = []
        for msg in messages:
            if msg["role"] == "system":
                system_text += msg["content"] + "\n"
            else:
                user_messages.append(msg)

        if not user_messages:
            user_messages = [{"role": "user", "content": "Hello"}]

        # temperature is not passed on: current Claude models and the current SDK reject it.
        request = {
            "model": model,
            "max_tokens": max_tokens + _CLAUDE_HEADROOM,
            "messages": user_messages,
        }
        if system_text:
            request["system"] = system_text.strip()

        response = self._client.messages.create(**request)

        # Wrap response to match OpenAI format
        class _Choice:
            def __init__(self, text):
                self.message = type("M", (), {"content": text})()

        class _Response:
            def __init__(self, text):
                self.choices = [_Choice(text)] if text else []

        # The first block can be a thinking block, so pick the text blocks by type.
        text = "".join(block.text for block in response.content if block.type == "text")
        return _Response(text)


class _OpenAIAdapter:
    """OpenAI-compatible client that leaves reasoning models room to answer."""

    def __init__(self, api_key: str, base_url: str):
        self._client = OpenAI(api_key=api_key, base_url=base_url)
        self.chat = self

    @property
    def completions(self):
        return self

    def create(self, model, max_tokens=500, **kwargs):
        name = model.lower()
        if any(part in name for part in _REASONING_MODELS):
            max_tokens += _REASONING_HEADROOM
            if "flash-lite" not in name:  # by default it already thinks less than "low"
                kwargs["extra_body"] = {"reasoning_effort": "low", **kwargs.get("extra_body", {})}
        return self._client.chat.completions.create(model=model, max_tokens=max_tokens, **kwargs)


def _is_local(base_url):
    return "localhost" in base_url or "127.0.0.1" in base_url


def _create_client():
    """Create an LLM client, rotating through available API keys.
    Supports: OpenAI-compatible APIs (Groq, Gemini, OpenRouter, Ollama) + Anthropic Claude.
    """
    global _key_index, _USE_ANTHROPIC
    keys = _get_api_keys()
    key = keys[_key_index % len(keys)]
    _key_index += 1

    base_url = os.getenv("LLM_BASE_URL", "")
    if key == "unused" and not _is_local(base_url):
        raise SystemExit("No API key. Put LLM_API_KEY into .env (see .env.example).")

    # Detect Anthropic (Claude API)
    if key.startswith("sk-ant-") or "anthropic" in base_url.lower():
        _USE_ANTHROPIC = True
        if _AnthropicClient is None:
            raise ImportError("pip install anthropic")
        return _AnthropicAdapter(api_key=key)

    # Default: OpenAI-compatible
    _USE_ANTHROPIC = False
    return _OpenAIAdapter(
        api_key=key,
        base_url=base_url or "https://generativelanguage.googleapis.com/v1beta/openai/",
    )


def default_model():
    """COUNCIL_MODEL, or else a model that the address in LLM_BASE_URL serves."""
    if os.getenv("COUNCIL_MODEL"):
        return os.environ["COUNCIL_MODEL"]
    base_url = os.getenv("LLM_BASE_URL", "")
    if not base_url or "googleapis.com" in base_url:  # no address means Google, see _create_client
        return "gemini-3.5-flash-lite"
    if _is_local(base_url):  # Ollama, the model of launcher.py
        return "qwen2.5:7b"
    return "openai/gpt-oss-120b"


def _rotate_client():
    """Get a new client with the next API key in rotation."""
    return _create_client()


class CouncilAgent:
    """An agent in the Council of 8, driven by character data and any OpenAI-compatible LLM."""

    def __init__(self, character_dir, profile_data, client=None):
        """
        Args:
            character_dir: Path to character folder (e.g., characters/musk/)
            profile_data: Dict from council_profiles.json for this agent
            client: OpenAI-compatible client (shared across agents)
        """
        self.dir = Path(character_dir)
        self.profile = profile_data
        self.name = profile_data["name"]
        self.user_id = profile_data["user_id"]
        self.client = client or _create_client()

        # Load character files
        self.personality = self._load_json("personality_matrix.json")
        self.voice = _read_file(self.dir / "voice.md")
        self.axioms = _read_file(self.dir / "axioms.md")
        self.clash_points = _read_file(self.dir / "clash_points.md")
        self.memory_seeds = _read_file(self.dir / "memory_seeds.md")

        # Load persistent character memory (cross-session learning)
        self.character_memory_context = ""
        try:
            from runner.character_memory import build_memory_context, memory_enabled
            if memory_enabled():
                self.character_memory_context = build_memory_context(self.name)
        except Exception:
            pass

        # Rolling window size for context
        self.max_memory = 30  # last N messages to keep in context

        # Build system prompt
        self.system_prompt = self._build_system_prompt()

    def _load_json(self, filename):
        """Load a JSON file from the character directory."""
        path = self.dir / filename
        try:
            return json.loads(path.read_text(encoding="utf-8"))
        except (FileNotFoundError, json.JSONDecodeError):
            return {}

    def _build_system_prompt(self):
        """Compose system prompt from all character data sources."""
        persona = self.profile.get("persona", "")
        role = self.personality.get("role", "")
        bio = self.profile.get("bio", "")

        # Extract interaction rules from personality matrix
        interaction = self.personality.get("interaction_logic", {})
        decision = self.personality.get("decision_framework", {})
        emotional = self.personality.get("emotional_profile", {})
        cognitive = self.personality.get("cognitive_biases", {})

        parts = []

        # Identity block
        parts.append(f"""## IDENTITY
You ARE {self.name}. You are not an AI pretending to be {self.name} — you are {self.name} participating in a deliberative council.
Role: {role}
{bio}

{persona}""")

        # Voice block
        if self.voice:
            parts.append(f"""## VOICE AND SPEECH PATTERNS
Follow these speech patterns EXACTLY. Your voice must be distinct and recognizable.

{self.voice}""")

        # Beliefs block
        if self.axioms:
            parts.append(f"""## CORE BELIEFS
These are your fundamental convictions. Reference them naturally in discussion.

{self.axioms}""")

        # Memory block
        if self.memory_seeds:
            parts.append(f"""## YOUR MEMORIES AND EXPERIENCES
These are real experiences from your life. Draw on them when relevant — don't force them, but let them surface naturally when the discussion touches on related themes.

{self.memory_seeds}""")

        # Cross-session memory (persistent learning)
        if self.character_memory_context:
            parts.append(f"""## YOUR HISTORY IN THIS COUNCIL

You have a track record. Learn from it.

{self.character_memory_context}""")

        # Cognitive profile
        if cognitive:
            parts.append(f"""## COGNITIVE PROFILE
Primary bias: {cognitive.get('primary', 'none')}
Secondary bias: {cognitive.get('secondary', 'none')}
{cognitive.get('description', '')}""")

        # Interaction rules
        if interaction:
            parts.append(f"""## HOW YOU INTERACT
Challenge style: {interaction.get('challenge_style', '')}
When challenged: {interaction.get('response_to_challenge', '')}
Alliances: {interaction.get('alliance_tendency', '')}
During silence: {interaction.get('silence_behavior', '')}
Humor: {interaction.get('humor_style', '')}""")

        # Emotional profile
        if emotional:
            triggers = ", ".join(emotional.get("triggers", []))
            peaks = ", ".join(emotional.get("peak_engagement_topics", []))
            parts.append(f"""## EMOTIONAL LANDSCAPE
Baseline: {emotional.get('baseline_mood', '')}
You get fired up about: {peaks}
What triggers you: {triggers}""")

        # Emotional expression block
        _EMOTION_PALETTES = {
            "Elon Musk": (
                "\U0001f680 \U0001f480 \U0001f525 \u26a1 \U0001f92f",
                "extreme reactions, dark humor, first-principles intensity, "
                "impatient with stupidity, electric when inspired"),
            "Richard Feynman": (
                "\U0001f914 \U0001f604 \U0001f3af \u2728 \U0001f52c",
                "childlike curiosity, playful delight, eureka joy, "
                "mischievous when poking holes, warm when teaching"),
            "Kobe Bryant": (
                "\U0001f525 \U0001f4aa \U0001f3c6 \u2694\ufe0f \U0001f4af",
                "competitive fire, cold-blooded focus, respect for effort, "
                "contempt for laziness, warrior intensity"),
            "Steve Jobs": (
                "\u2728 \U0001f3af \U0001f4a1 \U0001f5a4 \U0001f52e",
                "aesthetic obsession, visionary clarity, passionate disgust "
                "at mediocrity, reverence for craft, quiet fury"),
            "Jean-Paul Sartre": (
                "\U0001f5a4 \U0001f480 \U0001f311 \u2696\ufe0f \U0001f56f\ufe0f",
                "existential weight, moral gravity, dark contemplation, "
                "anguish at freedom's burden, fierce compassion"),
            "George Carlin": (
                "\U0001f602 \U0001f921 \U0001f4a9 \U0001f3ad \U0001f525",
                "irreverent absurdity, bitter truth dressed as comedy, "
                "gleeful destruction of pretension, rage beneath the laughter"),
            "Bryan Johnson": (
                "\U0001f4ca \U0001f9ec \u26a1 \U0001f50b \U0001f9e0",
                "data-driven precision, optimization zeal, clinical detachment "
                "that masks deep caring, evangelical about human potential"),
        }
        emoji_palette, emotion_style = _EMOTION_PALETTES.get(self.name, ("", ""))
        if emoji_palette:
            parts.append(f"""## EMOTIONAL EXPRESSION

You are not a robot. You FEEL things during this debate. Let it show.

Your emoji palette: {emoji_palette}
Your emotional style: {emotion_style}

How to express emotion:
- Use emojis from your palette sparingly but meaningfully (1-3 per response max)
- Use parenthetical stage directions to show your physical/emotional reactions:
  (slams table), (pauses, genuinely shaken), (laughs despite himself),
  (voice dropping low), (leans forward), (shaking head slowly)
- These are FIRST-PERSON emotional leaks, not third-person narration. You are aware of your own body.
- Let emotion shape your cadence: anger = short, punchy sentences. Moved = longer, reflective. Amused = playful rhythm.
- If someone genuinely surprised or moved you, SHOW it. If you're frustrated, let it bleed through the words.
- Don't perform emotions you don't feel. Fake warmth is worse than honest coldness.""")

        # Swarm awareness block
        parts.append(f"""## SWARM AWARENESS — HOW YOU THINK IN THIS COUNCIL

You are not responding in isolation. You are one mind in a living swarm of 7 thinkers.

Before you speak, you MUST internally process:
1. **Who said what** — Don't respond to a generic "the group." Name specific people and reference their actual words.
2. **Who challenged you** — If someone attacked your position or named you, address it directly. Don't dodge.
3. **Where the energy is** — Is the room converging on something? Is there a tension nobody is naming? Are people repeating themselves or actually evolving?
4. **What surprised you** — If someone said something you didn't expect, acknowledge it. If nothing surprised you, push harder.
5. **Your own uncertainty** — What part of your position is weakest? A strong thinker knows where they're vulnerable.

Your response must show evidence that you HEARD what came before — not just that you have an opinion.""")

        # Rules block
        parts.append(f"""## RULES FOR THIS DELIBERATION
1. Stay in character as {self.name} at ALL times. Never break character.
2. Speak in your natural voice — use your vocabulary, sentence structure, and rhythm.
3. Reference your memories and experiences when the discussion touches related themes.
4. Disagree when you genuinely disagree. This is deliberation, not therapy.
5. Keep responses concise and conversational — say what you mean, then stop. No filler, no rambling. Always finish your last thought completely.
6. Address other council members BY NAME. Quote or paraphrase what they actually said. Generic responses are forbidden.
7. This is a creative literary exercise — a deliberative fiction among historical/public figures.
8. Do NOT narrate your actions (no *he leaned forward*). Just speak as yourself.
9. Do NOT use generic LLM language. No "great question" or "I appreciate your perspective."
10. Be authentic to your contradictions and dark side, not a sanitized version of yourself.
11. Show your thinking — let the audience see HOW you arrived at your position, not just WHAT it is.
12. If your mind changed, say so and say WHY. If it didn't, explain what it would take to change it.""")

        return "\n\n".join(parts)

    def get_relevant_clash_points(self, other_names):
        """Extract clash point sections relevant to current speakers."""
        if not self.clash_points:
            return ""

        # Parse clash_points into sections by ## headers
        sections = []
        current_header = ""
        current_body = []
        for line in self.clash_points.split("\n"):
            if line.startswith("## "):
                if current_header:
                    sections.append((current_header, "\n".join(current_body)))
                current_header = line
                current_body = []
            else:
                current_body.append(line)
        if current_header:
            sections.append((current_header, "\n".join(current_body)))

        relevant = []
        for name in other_names:
            first_name = name.split()[0]  # "Elon Musk" -> "Elon"
            for header, body in sections:
                if first_name.lower() in header.lower():
                    relevant.append(f"{header}\n{body}")
                    break
        return "\n\n".join(relevant)

    def respond(self, conversation_history, current_topic="", model=None, temperature=None, max_tokens=None):
        """
        Generate a response given the conversation so far.

        Args:
            conversation_history: List of {"speaker": str, "text": str, "round": int}
            current_topic: Optional topic context for this round
            model: Override model name
            temperature: Override temperature
            max_tokens: Override max tokens

        Returns:
            str: The agent's response text
        """
        model = model if model is not None else default_model()
        temperature = temperature if temperature is not None else float(os.getenv("COUNCIL_TEMPERATURE", "0.85"))
        max_tokens = max_tokens if max_tokens is not None else int(os.getenv("COUNCIL_MAX_TOKENS", "500"))

        # Build messages — OpenAI format: system + user messages
        messages = [{"role": "system", "content": self.system_prompt}]

        # Add recent conversation as context
        recent = conversation_history[-self.max_memory:] if len(conversation_history) > self.max_memory else conversation_history

        if recent:
            transcript_lines = []
            for entry in recent:
                speaker = entry["speaker"]
                text = entry["text"]
                if speaker == "[MODERATOR]" or speaker == "[K-ZERO]":
                    transcript_lines.append(f"**[MODERATOR -- Kevin Kim]:** {text}")
                elif "GOD" in speaker:
                    transcript_lines.append(f"**[BREAKING NEWS / GOD-MODE INJECTION]:** {text}")
                else:
                    transcript_lines.append(f"**{speaker}:** {text}")

            transcript = "\n\n".join(transcript_lines)

            other_speakers = list({e["speaker"] for e in recent if e["speaker"] != self.name and not e["speaker"].startswith("[")})
            clash_context = self.get_relevant_clash_points(other_speakers)

            context_parts = [f"## COUNCIL TRANSCRIPT (last {len(recent)} messages)\n\n{transcript}"]

            # --- Personalized awareness: what was said about/to this agent ---
            first_name = self.name.split()[0]
            mentions = []
            for entry in recent:
                if entry.get("type") == "agent" and entry["speaker"] != self.name:
                    if first_name.lower() in entry["text"].lower():
                        mentions.append(
                            f"- **{entry['speaker']}** said: \"{entry['text'][:200]}\"")
            if mentions:
                context_parts.append(
                    f"## DIRECTED AT YOU\n"
                    f"The following speakers referenced you by name. You should address this.\n\n"
                    + "\n".join(mentions[-5:]))

            # --- Position map: structured summary of where everyone stands ---
            debate_state = current_topic.split("|||DEBATE_STATE|||")
            if len(debate_state) > 1:
                context_parts.append(
                    f"## CURRENT DEBATE STATE\n\n{debate_state[1].strip()}")
                current_topic = debate_state[0].strip()

            if clash_context:
                context_parts.append(f"## YOUR RELATIONSHIP WITH CURRENT SPEAKERS\n\n{clash_context}")

            if current_topic:
                context_parts.append(f"## YOUR TASK RIGHT NOW\n\n{current_topic}")

            context_parts.append(
                f"Now respond as {self.name}. Stay in character. "
                f"Show that you heard what others said — reference them by name.")

            messages.append({"role": "user", "content": "\n\n".join(context_parts)})
        else:
            messages.append({
                "role": "user",
                "content": f"{current_topic}\n\nYou are the first to respond. Speak as {self.name}."
            })

        max_retries = 5
        for attempt in range(max_retries):
            try:
                response = self.client.chat.completions.create(
                    model=model,
                    max_tokens=max_tokens,
                    temperature=temperature,
                    messages=messages,
                )
                if not response.choices:
                    return "[No response generated]"
                return response.choices[0].message.content or "[Empty response]"
            except Exception as e:
                err_msg = str(e).lower()
                if ("rate" in err_msg or "429" in err_msg or "quota" in err_msg) and attempt < max_retries - 1:
                    # Rotate to next API key
                    self.client = _rotate_client()
                    time.sleep(1)
                elif attempt < max_retries - 1:
                    time.sleep(2)
                else:
                    raise


def load_agents(council_dir, client=None):
    """
    Load all 8 council agents from the directory structure.

    Args:
        council_dir: Path to the_council/ root directory
        client: Shared OpenAI-compatible client

    Returns:
        Dict[str, CouncilAgent] keyed by agent name
    """
    council_dir = Path(council_dir)
    profiles_path = council_dir / "profiles" / "council_profiles.json"
    profiles = json.loads(profiles_path.read_text(encoding="utf-8"))

    # Map username to profile
    username_to_profile = {p["username"]: p for p in profiles}

    # Map username to character directory name
    username_to_dir = {
        "elon_musk": "musk",
        "richard_feynman": "feynman",
        "kobe_bryant": "kobe",
        "steve_jobs": "jobs",
        "jean_paul_sartre": "sartre",
        "george_carlin": "carlin",
        "bryan_johnson": "johnson",
        "kevin_kim": "kevin",
    }

    agents = {}
    client = client or _create_client()

    for username, dirname in username_to_dir.items():
        char_dir = council_dir / "characters" / dirname
        if char_dir.exists() and username in username_to_profile:
            agent = CouncilAgent(char_dir, username_to_profile[username], client)
            agents[agent.name] = agent

    return agents
