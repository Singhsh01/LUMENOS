# LUMENOS

**The operating system for creative intelligence.**

An image generator answers one prompt and forgets it. LUMENOS holds the brief, the brand, the characters and every decision you made, and gives each model exactly the part it needs. Models are interchangeable; the project is what lasts.

![Twelve seconds of LUMENOS: the front page, a prompt gathering its project context, the text a model would receive, a paired run and its lineage](docs/media/lumenos-demo.gif)

*Recorded from the running app ([MP4, 1080p](docs/media/lumenos-demo.mp4)). The images in the run are labelled test cards, not AI output.*

![The front page: a packet of light bursts against a crystal hanging in a round concrete hall](docs/screenshots/home.png)

*The front page is drawn live in one WebGL shader. Click to send a packet of light; move the pointer past the crystal to swing it.*

## Why "operating system"

| An operating system has | LUMENOS has | What it does |
|---|---|---|
| Memory management | **Context engine** | Selects what a prompt needs, fits it to a token budget, resolves conflicts, lists what it left out and why |
| Long-term storage | **Creative memory** | Turns feedback into proposed preferences; nothing reaches a model until a person approves it |
| Device drivers | **Provider gateway** | OpenAI, Google Gemini and FLUX.2 behind one contract; unsupported settings are refused, never dropped |
| Scheduler | **Router and job queue** | Ranks models on price, your timings and your ratings; jobs survive restarts without paying twice |
| File system | **Assets and lineage** | Every image keeps its prompt, context, model, settings and ancestry |
| Permissions | **Budgets and approvals** | Hard project budgets, an approval limit, scoped tokens for agents |
| System calls | **REST, MCP, CLI, SDK** | One service layer, so an agent obeys the same limits as a person |

## Status of version 0.1

| Area | State |
|---|---|
| Accounts, projects, encrypted provider keys, budgets, audit trail | Works, tested |
| Context engine, conflict detection, context inspector | Works, tested and [benchmarked](docs/research/context-retrieval.md) |
| Memory with approval, staleness warnings and reset | Works, tested |
| Text-to-image and reference images: OpenAI, Gemini, FLUX.2 | Implemented from the published APIs and tested against simulated responses. **Not yet run against the live services**, because no keys were available |
| Paired runs (with and without context), revisions, lineage graph, manifests, export | Works, tested with the test-card provider |
| MCP server (13 tools), CLI, Python SDK | Works; MCP tested over stdio with the official client |
| Docker Compose | Written, **not yet run** |
| Canvas, workflows, agents, storyboards, video, audio, image quality evaluation | Not built. See [PROGRESS.md](PROGRESS.md) |

## Quick start on macOS

Needs Python 3.11 or newer and Node 20.9 or newer. No Docker, no GPU and no model downloads.

```bash
make setup
make dev          # open http://localhost:3100
```

Create an account, open the example project, then add a key under **Models**. To look around without a key, run `make demo`: it adds a provider that draws cards labelled "TEST FIXTURE, NOT AI OUTPUT".

Data lives in `~/.lumenos` (SQLite and images). For Postgres, set `LUMENOS_DATABASE_URL`; the test suite runs on both. All settings are in [.env.example](.env.example).

With Docker: copy `.env.example` to `.env`, fill in the two required values and run `docker compose up --build`.

## What a model receives

You type `Mira beside the car, soft rain on the glass roof`. In the example project the engine:

- sends 8 of 10 items, about 257 tokens, including the hall Mira works in, because her entry links to it
- leaves out the harbour and an abandoned idea as not relevant
- finds that a house rule says "No rain or wet streets", lets your prompt win and shows you the clash

![The context inspector showing the conflict and the full text](docs/screenshots/context-package.png)

## Benchmark

Does the engine pick the right characters, places and scenes for a prompt? Held-out split, 23 prompts, hand labels:

| Strategy | Recall | Precision | F1 | Context tokens |
|---|---|---|---|---|
| Send everything | 1.00 | 0.24 | 0.38 | 256 |
| Keyword | 0.66 | 0.96 | 0.78 | 30 |
| Hybrid | 0.63 | 0.96 | 0.76 | 29 |
| Links | 0.92 | 0.88 | 0.90 | 45 |
| **Project-aware (default)** | **0.92** | **0.88** | **0.90** | 136 |

Recall, precision and F1 count situational items only. The default uses more tokens than "Links" because it also sends the brief, brand and rules. The dataset is small and was written alongside the engine, and this measures context selection, **not image quality**. [Method and failures](docs/research/context-retrieval.md).

## Agents, scripts and terminal

Create a token under **Settings**, or with `lumenos token create agent --scope read --scope generate`.

```json
{ "mcpServers": { "lumenos": { "command": "/path/to/LUMENOS/backend/.venv/bin/lumenos-mcp", "env": { "LUMENOS_API_TOKEN": "lma_..." } } } }
```

An agent cannot approve costs above the project limit, change limits, read provider keys or approve memories.

```python
from lumenos_sdk import Lumenos          # pip install ./sdk/python

studio = Lumenos("http://localhost:8400", token="lma_...")
project = studio.projects()[0]
print(studio.compile(project["id"], "Mira at her desk")["final_prompt"])
```

```bash
lumenos context inspect "Aria One launch" "Mira at her desk"
lumenos models recommend "Aria One launch" --mode cost
lumenos doctor
```

The REST API documents itself at `http://localhost:8400/docs`.

## Learn more

[Architecture](docs/architecture.md) · [Adding a provider](docs/providers.md) · [Positioning](docs/positioning.md) · [Decisions](docs/decisions/README.md) · [Security](SECURITY.md) · [Contributing](CONTRIBUTING.md)

![The studio with a paired run](docs/screenshots/studio.png)

*A paired run with the test-card provider: the same prompt with and without project context.*

## Licence

Code: Apache 2.0. The hero picture in `frontend/public/hero` was supplied by the maintainer; confirm its rights before publishing or replace it with `scripts/build_hero.py`.
