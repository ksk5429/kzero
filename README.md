---
title: K-ZERO Council of 8
emoji: 🎯
colorFrom: red
colorTo: purple
sdk: docker
app_port: 7860
pinned: true
license: mit
short_description: 8 minds. 1 question. Infinite consequences.
---

```
 ██████╗ ██████╗ ██╗   ██╗███╗   ██╗ ██████╗██╗██╗          ██████╗ ███████╗     █████╗ 
██╔════╝██╔═══██╗██║   ██║████╗  ██║██╔════╝██║██║         ██╔═══██╗██╔════╝    ██╔══██╗
██║     ██║   ██║██║   ██║██╔██╗ ██║██║     ██║██║         ██║   ██║█████╗      ╚█████╔╝
██║     ██║   ██║██║   ██║██║╚██╗██║██║     ██║██║         ██║   ██║██╔══╝      ██╔══██╗
╚██████╗╚██████╔╝╚██████╔╝██║ ╚████║╚██████╗██║███████╗    ╚██████╔╝██║         ╚█████╔╝
 ╚═════╝ ╚═════╝  ╚═════╝ ╚═╝  ╚═══╝ ╚═════╝╚═╝╚══════╝     ╚═════╝ ╚═╝          ╚════╝ 
```

> Every answer is invented by a language model playing a role. Nothing here is a statement of the people portrayed.

### 8 minds. 1 question. Infinite consequences.

> Drop 8 of history's greatest minds into a room. Ask a question. Watch them collide. Then turn their collision into a book, a podcast, a probability distribution, and a Twitter thread.

![Python](https://img.shields.io/badge/python-3.10+-blue?style=flat-square)
![License](https://img.shields.io/badge/license-MIT-green?style=flat-square)
![Cost](https://img.shields.io/badge/cost-%240-brightgreen?style=flat-square)
[![PyPI](https://img.shields.io/pypi/v/the-council?style=flat-square&color=orange)](https://pypi.org/project/the-council/)
![Stars](https://img.shields.io/github/stars/ksk5429/kzero?style=flat-square)
[![Hugging Face](https://img.shields.io/badge/%F0%9F%A4%97-Live%20Demo-yellow?style=flat-square)](https://huggingface.co/spaces/kyeongsun/kzero)

---

## Status

| | |
|---|---|
| Stage | Working prototype, built in April 2026 and paused since then. On 25 Dec 2026 the model settings were brought up to date and the web app's later work of 3 April was added |
| Works today | The web app with its default of 3 steps, the council runner, console, dialectic, prediction, thread and dashboard ran start to finish on Windows, and the Kaggle notebook up to the end of the deliberation. All of it against a stand-in for the model; no real model was called. The offline tests pass on Python 3.11 to 3.14 |
| Not checked | How well a real model follows the web app's longer prompts (steelman, cross-examination, ballot, self-review), the transcript analysis, NotebookLM artifacts and a new Windows .exe. Reports were written as Quarto source; rendering them needs Quarto and Jupyter |
| Live demo | **Its agents fail.** The Space runs the version of 3 April 2026 (commit `7d4794d`), without the fixes and the later work here. Asked one question on 25 Dec 2026, its agents answered with a 404 error, because it still asks Groq for `llama-3.3-70b-versatile`, shut down on 16 August 2026. Run it locally until the Space is updated |
| PyPI package | `the-council` 0.1.0 (2 April 2026) holds 14 modules of `runner/` and nothing else: no web app, no characters, no settings, so its `council` command stops with a missing-file error. Use the clone below |
| Windows .exe | Release v0.2.0 (3 April 2026): the web app with a local Ollama model (`qwen2.5:7b`). Built before the later work of 3 April and before the fixes of 25 Dec 2026; not run on 25 Dec |
| Last checked | 25 Dec 2026, by an AI agent; no person has checked this |

---

## Live Demo

**[https://kyeongsun-kzero.hf.space](https://huggingface.co/spaces/kyeongsun/kzero)** — no install, no API key, just go. Down at the moment, see Status.

The web app (`python app.py`, then http://localhost:7860, open to this computer only unless `COUNCIL_HOST` says otherwise) runs each step as THESIS → STEELMAN → CROSS-EXAM → SYNTHESIS → REVISION, with Kevin reading the factions and stepping in, then a secret ballot and Kevin's final synthesis. Before most turns an agent thinks privately (shown dimmed) and checks its own answer once. With 7 agents and the default of 3 steps that is about 290 to 330 requests, and up to about 430 when the checks ask for rewrites. Settings in `.env` (see `.env.example`): `COUNCIL_APP_MAX_TOKENS` (default 120 tokens an answer), `COUNCIL_STEP_TIMEOUT` (default 300 seconds a step; when the time is up, the debate skips the ballot and goes to the final synthesis), `COUNCIL_MAX_STEPS` (default 5) and `COUNCIL_MEMORY=1`, which keeps memory, session summaries and HTML transcripts in `data/` and feeds them into later debates. Leave memory off on a shared page.

---

## Try It Now

| Method | Link | What You Get |
|--------|------|-------------|
| **Windows .exe** | [Download kzero.exe](https://github.com/ksk5429/kzero/releases/latest) | Double-click to run. Auto-installs Ollama + model. No setup needed. |
| **Live Demo** | [kyeongsun-kzero.hf.space](https://huggingface.co/spaces/kyeongsun/kzero) | Chat with the Council in your browser. Zero install. Down at the moment, see Status. |
| **Local** | See Quick Start below | Full K-ZERO Console + Hegelian dialectic + overnight batch runs |
| **Kaggle** | [council_kaggle.ipynb](notebooks/council_kaggle.ipynb) | Upload the notebook to Kaggle, uncomment the two clone lines in its first cell and add your free key |

---

## Quick Start

```bash
git clone https://github.com/ksk5429/kzero.git && cd kzero
pip install -r requirements.txt
```

Get a free API key from [aistudio.google.com](https://aistudio.google.com/apikey) (no credit card), then copy the example settings. For Groq, OpenRouter or a local model, see `.env.example`.

```bash
cp .env.example .env
```

Then open `.env` in a text editor and put your key in place of `your-google-ai-key`. The other settings in it are ready for Google.

Three ways to run:

```bash
# 1. Council Runner — automated multi-agent deliberation
python -m runner.council_runner --rounds 5

# 2. K-ZERO Console — YOU are God, the council obeys
python -m runner.demiurge

# 3. Dialectic Evolution — Hegelian thesis/antithesis/synthesis
python -m runner.dialectic "Should humanity pursue immortality?" --rounds 5
```

---

## The Pipeline

One question in. Seven artifacts out.

```
  QUESTION
     |
     v
 +-----------+    +-----------+    +----------+    +----------+    +------------+
 | Simulate  | -> | Analyze   | -> | Report   | -> | Artifacts| -> | Distribute |
 | 8 agents  |    | LLM parse |    | Quarto   |    | NbookLM  |    | X thread   |
 | N rounds  |    | positions |    | HTML/PDF |    | podcast  |    | 280 chars  |
 +-----------+    +-----------+    +----------+    +----------+    +------------+
      |                |                |               |                |
  transcript.json  analysis.json   report.pdf     flashcards       thread.md
                                                  study guide
                                                  quiz, slides
                                                  mind map
                                                  briefing doc
```

```bash
# Full pipeline, start to finish. Each step prints the name of the file that it wrote:
# put that name into the lines after it, in place of TIME (such as 20260402_204836) and QUESTION.
# --help after any of them lists its options and starts nothing
python -m runner.council_runner --rounds 5                                 # Simulate
python -m runner.analyze transcripts/meaning_of_life_TIME.json             # Analyze
python -m runner.predict "Is AI the next stage of evolution?" --runs 10    # Predict
python -m runner.report predictions/QUESTION_TIME.json --format all        # Report
python -m runner.artifacts reports/QUESTION_TIME.qmd --all                 # Artifacts
python -m runner.thread transcripts/meaning_of_life_TIME.json              # Twitter thread
python -m runner.visualize transcripts/meaning_of_life_TIME_analysis.json  # Dashboard
```

---

## Simulation Modes

Three engines, three philosophies.

### 1. Council Runner

Natural multi-agent conversation with god-mode injection. Set a scenario, choose a discussion mode, and let 8 agents argue while you inject plot twists mid-session.

```bash
python -m runner.council_runner --scenario scenarios/scenario_01_meaning_of_life.json --rounds 5
```

### 2. K-ZERO Console

Interactive REPL. You are the demiurge. Type anything and the council reacts. Whisper to one agent. Inject breaking news. Force a vote. Pull one thread and watch the whole tapestry shift.

```bash
python -m runner.demiurge --scenario scenarios/scenario_02_ai_alignment.json
```

### 3. Dialectic Evolution

Hegelian algorithm. No free-form conversation — each round follows a strict protocol:

```
THESIS      Agent states their position
     |
ANTITHESIS  Agent reviews ALL other positions, identifies challenges
     |
SYNTHESIS   Agent integrates what challenged them most
     |
REVISION    Agent produces a revised position (may shift, may hold)
```

Over N rounds, positions genuinely evolve. The output is not a transcript but a **thought evolution map** — showing how each mind changed and why.

```bash
python -m runner.dialectic "What is consciousness?" --rounds 5 --agents 4
```

---

## Discussion Modes

Every simulation can run in any of 8 modes. Switch mid-session with `/mode <name>`.

| Mode | Emoji | What Happens |
|------|-------|-------------|
| `philosophical_seminar` | :books: | Open exploration, Socratic depth, no winners |
| `oxford_debate` | :crossed_swords: | Formal adversarial debate, proposition vs opposition |
| `yes_no_vote` | :ballot_box_with_ballot: | Council votes YES or NO, majority wins |
| `multiple_choice` | :bar_chart: | Council picks from options, ranked results |
| `brainstorm` | :bulb: | No criticism allowed, pure ideation, wild ideas welcomed |
| `war_room` | :military_helmet: | Crisis scenario, time pressure, decisive action required |
| `socratic_dialogue` | :thinking: | Question-driven inquiry, no assertions, only questions |
| `delphi_method` | :crystal_ball: | Anonymous rounds, convergence tracking, expert consensus |

---

## The Council

| | Name | Role | MBTI | One-liner |
|---|------|------|------|-----------|
| :red_circle: | **Elon Musk** | The Builder | INTJ | "Consciousness must become multi-planetary or it dies." |
| :large_blue_circle: | **Richard Feynman** | The Curious One | ENTP | "I'd rather have questions that can't be answered than answers that can't be questioned." |
| :yellow_circle: | **Kobe Bryant** | Mamba Mentality | ENTJ | "Rest at the end, not in the middle." |
| :white_circle: | **Steve Jobs** | The Curator | ENTJ | "Real artists ship." |
| :purple_circle: | **Jean-Paul Sartre** | The Existentialist | INFJ | "Man is condemned to be free." |
| :green_circle: | **George Carlin** | The Satirist | INTP | "Think of how stupid the average person is. Half of them are stupider than that." |
| :diamond_shape_with_a_dot_inside: | **Bryan Johnson** | The Extreme Optimizer | INTJ | "Don't die." |
| :white_large_square: | **Kevin Kim** | The Moderator | INTJ | "The question behind the question is the real question." |

### Natural Alliances & Tensions

```
    MUSK ←——0.7——→ JOBS          Feynman ←—0.65—→ Carlin
      ↕                              ↕
   (0.6)                          (0.7) tension
      ↕                              ↕
    KOBE              SARTRE ←——0.65——→ KOBE
      ↕                              
   (0.5)             CARLIN ←—0.75—→ JOHNSON
      ↕
   JOHNSON           MUSK  ←——0.8——→ JOHNSON
```

Each persona is built from about 3,500 to 5,000 tokens (14 to 20 KB) of researched personality data — speech patterns, core axioms, clash dynamics, and formative memories sourced from primary texts. The LLM doesn't improvise a personality. It inhabits one. What it says in that role is still the model's invention, not the words or views of the person portrayed.

---

## K-ZERO Console

You are the demiurge. The council exists because you willed it.

```
K-ZERO > What if humans could upload their consciousness to the cloud?
         (type anything — the council reacts)

K-ZERO > /ask feynman Does Bryan's immortality quest make any sense?
         (whisper to one agent)

K-ZERO > /inject BREAKING: A message from the future confirms no one
         will remember any of you in 200 years.
         (watch the shockwave)

K-ZERO > /mode war_room
         (switch to crisis mode)

K-ZERO > /vote Should humanity pursue immortality?
         (force YES/NO vote)

K-ZERO > /end
         (save transcript, get synthesis, exit)
```

### All Commands

| Command | What it does |
|---------|-------------|
| `(any text)` | Pose a question — all 8 agents respond |
| `/all <question>` | Same as above, explicit |
| `/ask <name> <text>` | Whisper to one agent directly |
| `/inject <text>` | God-mode variable injection — mid-debate plot twist |
| `/next` | Let the next round play out naturally |
| `/next <N>` | Run N rounds without intervention |
| `/mode <name>` | Switch discussion mode (see 8 modes above) |
| `/vote <question>` | Force YES/NO vote |
| `/who` | Show all members and their current stance |
| `/history` | Show recent transcript |
| `/synthesis` | Kevin synthesizes the discussion so far |
| `/end` | End session and save transcript |

---

## Dialectic Evolution

The Hegelian engine doesn't produce conversations. It produces **evolution maps**.

```bash
python -m runner.dialectic "Is free will an illusion?" --rounds 5
```

Each agent goes through 4 phases per round. Over 5 rounds, that's 20 introspective steps per agent. Positions genuinely shift. Alliances form and break. The output tracks:

- **Position trajectory** — Where each agent started vs where they ended
- **Key shifts** — The exact moment an argument changed someone's mind
- **Convergence score** — Did the council find common ground, or split further apart?
- **Strongest argument** — Which thesis survived the most scrutiny?

---

## Prediction Engine

Run the same question N times. If answers converge, it has an answer. If they diverge, it's genuinely open.

```bash
python -m runner.predict "Should humanity pursue immortality?" --runs 10 --rounds 3
```

Outputs:
- **Probability distribution** — What percentage of runs reached each conclusion
- **Convergence metric** — How stable is the answer across runs?
- **Minority reports** — The strongest dissenting positions
- **Confidence interval** — How much to trust the majority

The distribution reveals what no single run can: whether the question has a center of gravity or is fundamentally contested.

---

## Report Generation

Turn simulation results into polished Quarto reports — the translation layer between swarm intelligence and human understanding.

```bash
# with the prediction that comes with the repository
python -m runner.report predictions/should_humanity_pursue_biological_immort_20260402_180818.json --format html
# or --format pdf, --format docx, --format all
```

The report is written as Quarto source. Drawing it as HTML, PDF or DOCX needs [Quarto](https://quarto.org) and Jupyter in the same Python (`pip install jupyter`); PDF needs LaTeX, too (`quarto install tinytex`). Drawing was not checked on 25 Dec 2026.

Reports include:
- Executive summary (LLM-generated)
- Position evolution charts (Plotly)
- Agreement/conflict maps
- Prediction distributions
- K-ZERO's divine recommendation

---

## NotebookLM Artifacts

The report is the seed. NotebookLM is the multiplier. One question becomes seven learning materials. This step uses the unofficial `notebooklm-py` library: run `pip install "notebooklm-py[browser]"`, then `notebooklm login`.

```bash
python -m runner.artifacts reports/should_humanity_pursue_biological_immortality_20260402_181950.qmd --all
```

| Artifact | What You Get |
|----------|-------------|
| `--podcast` | Audio Overview — two hosts discussing the council's deliberation |
| `--study-guide` | Structured study guide with key concepts and takeaways |
| `--quiz` | Multiple-choice quiz to test comprehension |
| `--flashcards` | Spaced-repetition flashcards for key arguments |
| `--slides` | Slide deck summarizing the deliberation |
| `--mind-map` | Visual mind map of connected ideas |
| `--briefing` | Executive briefing document |
| `--all` | Generate everything |

---

## Visualization

Interactive Plotly Dash dashboard showing everything that happened.

```bash
# an analysis that comes with the repository: needs no model
python -m runner.visualize transcripts/meaning_of_life_20260402_204836_analysis.json
# Opens at http://localhost:8050

# a transcript of your own is analyzed first
python -m runner.analyze transcripts/meaning_of_life_TIME.json
```

The dashboard shows:
- **Network graph** — Who agrees with whom, weighted by interaction strength
- **Conflict heatmap** — Pairwise agreement/disagreement intensity
- **Position timeline** — How each agent's stance evolves across rounds
- **Key quotes** — Most impactful moments, auto-extracted
- **Emergent insights** — Ideas no individual proposed, but the group produced
- **Chat log panel** — Full transcript with agent colors and round markers

---

## Architecture

19 Python files in `runner/` (about 6,900 lines) plus the web app `app.py` (about 1,500). Zero fluff.

```
the_council/
├── runner/
│   ├── agent.py               # Agent class, OpenAI-compatible, 4-key rotation
│   ├── council_runner.py      # Mode-aware automated simulation engine
│   ├── demiurge.py            # K-ZERO Console (interactive god-mode REPL)
│   ├── dialectic.py           # Hegelian dialectic evolution engine
│   ├── modes.py               # 8 discussion modes + voting engine
│   ├── evolution.py           # Opinion tracking + convergence/divergence detection
│   ├── predict.py             # Multi-run aggregation + probability distribution
│   ├── overnight.py           # Unattended batch runs on a local Ollama model
│   ├── analyze.py             # LLM transcript analysis + JSON repair
│   ├── visualize.py           # Plotly Dash dashboard with chat log panel
│   ├── report.py              # Quarto report generator (HTML, PDF, DOCX)
│   ├── artifacts.py           # NotebookLM artifact pipeline
│   ├── thread.py              # Twitter/X thread generator
│   ├── validate.py            # Data integrity checker
│   ├── self_review.py         # Web app: an agent checks its own answer once
│   ├── character_memory.py    # Web app: memory per character (COUNCIL_MEMORY=1)
│   ├── session_memory.py      # Web app: summaries of past sessions (COUNCIL_MEMORY=1)
│   ├── export_transcript.py   # Web app: HTML transcript (COUNCIL_MEMORY=1)
│   └── __init__.py
├── characters/
│   ├── musk/                  # 3,500 to 5,000 tokens of personality data each
│   │   ├── personality_matrix.json
│   │   ├── voice.md           # Speech patterns
│   │   ├── axioms.md          # 10 core beliefs
│   │   ├── clash_points.md    # Dynamics with every other member
│   │   └── memory_seeds.md    # Key life experiences
│   ├── feynman/
│   ├── kobe/
│   ├── jobs/
│   ├── sartre/
│   ├── carlin/
│   ├── johnson/
│   └── kevin/
├── scenarios/
│   ├── scenario_01_meaning_of_life.json
│   ├── scenario_02_ai_alignment.json
│   └── scenario_03_death_and_legacy.json
├── config/
│   └── discussion_modes.json  # 8 mode definitions
├── transcripts/               # Auto-saved session transcripts (JSON)
├── predictions/               # Multi-run prediction results
├── reports/                   # Generated Quarto reports
├── visualizations/            # Exported dashboard assets
├── dialectics/                # Dialectic evolution outputs
├── profiles/
│   └── council_profiles.json
├── tests/                     # Offline checks with a fake model, no real model needed
├── data/                      # Web app memory and transcripts, not committed
├── requirements.txt
├── pyproject.toml
├── Dockerfile                 # HF Spaces deployment
├── app.py                     # Dash app for HF Spaces
└── .env                       # Your API key (not committed)
```

---

## Free LLM Providers

No credit card needed. Seriously.

| Provider | Free Tier | Best Model | Signup |
|----------|-----------|-----------|--------|
| **Ollama** | Unlimited, local, free forever | `llama3.3:70b`, `qwen2.5:32b` | [ollama.com](https://ollama.com) |
| **Google AI Studio** | Free of charge, "limited access to certain models" | `gemini-3.5-flash-lite` | [aistudio.google.com](https://aistudio.google.com) |
| **Groq** | 10 requests and 8,000 tokens a minute, 100 requests a day | `openai/gpt-oss-120b` | [console.groq.com](https://console.groq.com) |
| **OpenRouter** | Free models: 20 requests a minute, 50 a day | `google/gemma-4-31b-it:free` | [openrouter.ai](https://openrouter.ai) |

Limits as published on 25 Dec 2026; Google shows its own only after signing in. One question in the web app takes about 290 to 430 requests with the default of 3 steps (see Live Demo). That is far too much for Groq's free plan.

```env
# Ollama (local, unlimited, recommended for heavy use)
LLM_API_KEY=ollama
LLM_BASE_URL=http://localhost:11434/v1
COUNCIL_MODEL=llama3.3:70b

# Google AI Studio
LLM_API_KEY=your_google_key
LLM_BASE_URL=https://generativelanguage.googleapis.com/v1beta/openai/
COUNCIL_MODEL=gemini-3.5-flash-lite

# Groq (fastest inference)
LLM_API_KEY=gsk_your_groq_key
LLM_BASE_URL=https://api.groq.com/openai/v1
COUNCIL_MODEL=openai/gpt-oss-120b

# OpenRouter (most model variety)
LLM_API_KEY=sk-or-your_key
LLM_BASE_URL=https://openrouter.ai/api/v1
COUNCIL_MODEL=google/gemma-4-31b-it:free
```

Providers retire free models often. If every reply is a 404, pick a current name from the provider's model list and set `COUNCIL_MODEL` to it. The names above were checked against the providers' pages on 25 Dec 2026.

---

## Add Your Own Council

Each character is a folder under `characters/` with 5 files:

| File | Purpose |
|------|---------|
| `personality_matrix.json` | Cognitive biases, knowledge domains, interaction weights |
| `voice.md` | How they talk — sentence structure, vocabulary, verbal tics |
| `axioms.md` | 10 non-negotiable beliefs |
| `clash_points.md` | How they react to every other member |
| `memory_seeds.md` | Formative experiences the LLM can reference |

Use primary sources. Biographies, interviews, their own writing. The richer the data, the more the agent sounds like *them* instead of a chatbot cosplaying.

```bash
mkdir characters/nietzsche
# Create the 5 files above
# Add an entry to profiles/council_profiles.json, and its username and folder
# to username_to_dir in runner/agent.py (load_agents)
```

---

## Philosophy

> "The book is the translation layer between swarm intelligence and individual human understanding."

K-ZERO doesn't answer questions. It generates **thought landscapes** — showing where 8 brilliant minds agree, where they clash, and where none of them have been yet.

The pipeline turns that landscape into something you can read, listen to, quiz yourself on, and share. One question becomes a book, a podcast, a probability distribution, and a Twitter thread.

The question was never "What is the answer?"

The question was always "What does the answer look like from 8 directions at once?"

---

## Contributing

1. Fork the repo
2. Create a branch (`git checkout -b feat/nietzsche-agent`)
3. Add your character, scenario, mode, or feature
4. Test it runs with at least one free API
5. Open a PR

Character contributions are especially welcome. The world needs a council with Nietzsche, Ada Lovelace, Marcus Aurelius, or Frida Kahlo in it.

---

## License

MIT. Do whatever you want. Build your own council. Ask your own questions. Break reality.

---

<p align="center">
<i>"The unexamined life is not worth living." — Socrates<br>
"Examine it with 8 agents, a Hegelian dialectic, and a free API." — K-ZERO</i>
</p>
