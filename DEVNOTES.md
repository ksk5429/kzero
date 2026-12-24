# K-ZERO Developer Notes

> Running log of decisions, bugs, fixes, and learnings. Updated every session.

---

## 2026-12-25

- **Live demo down**: Groq shut down `llama-3.1-8b-instant` and `llama-3.3-70b-versatile` on 16 August 2026, and the Space still asks for the second one, so every agent returns a 404. **Fix here**: defaults, `.env.example`, README and the Kaggle notebook now name models that are served. The Space needs its own update: push this version to it and give it a provider with enough room. One question took 85 requests at 3 steps before the later work below, and takes about 290 to 430 with it; Groq's free plan allows 10 requests and 8,000 tokens a minute and 100 requests a day. For Google AI Studio set `LLM_BASE_URL=https://generativelanguage.googleapis.com/v1beta/openai/`, `COUNCIL_MODEL=gemini-3.5-flash-lite` and a key from there.
- **Empty replies from reasoning models**: the replacement models think first, and that counts against `max_tokens`, so a limit of 100 can leave no text. **Fix**: `_OpenAIAdapter` in `runner/agent.py` asks for low reasoning effort and adds room for it.
- **Default question never finished**: the web app stopped every run after 5 minutes, but 3 steps are 84 turns of at least 4 seconds, so the final synthesis never came. **Fix**: the limit now counts per step, and when it is used up the debate skips the ballot and still gives the final synthesis.
- **Kaggle notebook**: `validate()` failed in a notebook, where `sys.stdout` has no `buffer`. **Fix**: it checks first.
- **Claude**: the adapter read the first content block as text and sent `temperature`. Current Claude models start with a thinking block and reject `temperature`. **Fix**: read text blocks by type, send no `temperature`.
- **Later work of 3 April brought in** (it never reached GitHub then): steelman, cross-examination, factions, Kevin's intervention, secret ballot, inner monologue, self-review, confidence scores, character and session memory, HTML transcripts (`runner/character_memory.py`, `session_memory.py`, `self_review.py`, `export_transcript.py`). Changed on the way in: the limits of 1024 tokens and 3600 seconds a step were set for a local model; the web app keeps 120 tokens and 300 seconds by default (`COUNCIL_APP_MAX_TOKENS`, `COUNCIL_STEP_TIMEOUT`), and the Windows launcher sets the local values. Memory and transcripts are off unless `COUNCIL_MEMORY=1`, because on a shared page one visitor's question would reach the next visitor's debate; they are written only under `data/`, which git and Docker ignore. Left out: `test_full_pipeline.py` (calls a real model; replaced by `tests/test_app_offline.py` with a fake one) and `kzero.spec` (what `build_exe.py` makes).
- **Ballot counted the wrong name**: a vote went to the first council member named anywhere in the reply, so "Richard Feynman / He took Elon's best argument apart" counted for Musk. **Fix**: the first line, where the name is asked for, counts first.
- **Step count not checked on the server**: the browser's 1 to 10 is not enforced on the server, so a request with 1000 steps started a run of 1000 steps. **Fix**: clamped to 1 to `COUNCIL_MAX_STEPS` (5; the Windows launcher allows 10).
- **Self-review took "PASS, does not fail" for a FAIL**: any reply with the word in it triggered a rewrite. **Fix**: only a reply that starts with FAIL counts.
- **Model that does not fit the address**: with a Google or Ollama address and no `COUNCIL_MODEL`, the default was a Groq name. **Fix**: `default_model()` in `runner/agent.py` picks a name that the address serves.
- **Key on the screen**: `runner/validate.py` printed the first 12 characters of the API key. **Fix**: it only says that a key was found.
- **Prompts**: the emotion and swarm lines of the later work are in `runner/agent.py`, so they apply to every entry point, not only to the web app.
- **Known limit**: a one-file .exe unpacks itself into a temporary folder, so memory would not outlive a session there. Not fixed.
- **PyPI**: `the-council` 0.1.0 has no `characters/`, `config/`, `profiles/` or `scenarios/`, so `council` fails after `pip install`. Not fixed; the README points to the clone.

---

## 2026-04-03

### Bugs Fixed
- **Zombie processes**: Background `python app.py &` from Claude Code created unkillable orphan processes. **Fix**: Always run in foreground in user's terminal. Never use `&` from Claude Code.
- **`_sim_stop` UnboundLocalError**: Nested function `_agent_speak` wrote to `_sim_stop` without `global` declaration. Python treated it as local. **Fix**: Added `global _sim_stop`.
- **Stuck simulation state**: `_sim_running=True` persisted after failed Groq API calls, blocking all future simulations. **Fix**: Auto-reset on new request + `/stop` route clears state.
- **Thinking indicator invisible on Groq**: Groq responds in ~1s, poll interval is 2s, so thinking message was added and removed before poll caught it. **Fix**: Minimum 3-second display time for thinking indicators.
- **Dash 4 button serialization bug**: `html.Button` with `id="stop-btn"` was not serialized into `_dash-layout` JSON when used as `Input` in callbacks. **Workaround**: Use `html.A(href="/stop")` instead of `html.Button`.
- **HF Spaces 30s timeout**: Synchronous callbacks that ran simulations hit the HF proxy timeout. **Fix**: Background thread + `dcc.Interval` polling every 2s.

### Architecture Decisions
- **Callable layout** (`app.layout = _make_layout`): Fresh layout on each page load. Means `_dash-layout` API returns minimal data but browser renders correctly.
- **5-minute auto-timeout**: Simulations killed after 300s to prevent zombie threads on HF Spaces.
- **Rate limit resilience**: 4 retries with exponential backoff (5s/10s/15s) + API key rotation + 2s pacing between agents.
- **`/stop` Flask route**: Plain HTML link instead of Dash callback to stop simulation. Resets all state and clears messages.

### Performance Benchmarks (Qwen 2.5 7B on RTX 2060)
- 1-step dialectic (4 rounds × 7 agents = 28 messages): ~24 min
- 3-step dialectic (84 messages): ~71 min
- Overnight capacity: ~7 runs × 3 steps in 9 hours

### Key Files
| File | Lines | Purpose |
|------|-------|---------|
| `app.py` | ~500 | Dash chat interface (HF Spaces + local) |
| `launcher.py` | ~230 | Windows .exe launcher with auto Ollama setup |
| `runner/overnight.py` | ~330 | Multi-run batch for overnight Ollama execution |
| `runner/dialectic.py` | ~392 | Hegelian dialectic engine (CLI) |

### Tokens/Costs
- Groq free: 100K tokens/day, 30 req/min — good for ~1 demo session
- Groq free with `llama-3.1-8b-instant`: faster, higher rate limits (shut down 16 August 2026)
- Google Gemini free: 20 req/day/model/key — too limited
- Ollama local: unlimited, ~5 min per agent response on CPU

### Known Issues
- 4 unkillable orphan Python processes from earlier `&` background launches (die on reboot)
- Overnight batch killed early due to Ollama being slow on CPU (~70 min per 3-step run)
- HF Spaces Dash dropdown styling doesn't match dark theme perfectly
