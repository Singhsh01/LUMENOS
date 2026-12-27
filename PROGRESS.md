# Progress

Kept up to date so work can continue in a later session. Last update: 2026-12-27.

## Test results on 2026-12-27

| Suite | Result |
|---|---|
| Backend, SQLite | 86 passed |
| Backend, Postgres 16 | 86 passed |
| Browser, Playwright | 9 passed |
| Lint, type check, production build | clean |

Not run: live calls to OpenAI, Gemini or BFL (no keys), Docker images (no Docker daemon), the GitHub Actions workflow, macOS.

## Specification phases

| Phase | Done | Missing |
|---|---|---|
| 1 Foundation | All items | One live provider run |
| 2 Context intelligence | Context engine and inspector, prompt decomposition, memory, gateway with three providers, router, lineage, references | Neural embeddings and semantic image search; prompt templates, branching and translation; inpainting and other edits |
| 3 Production | Paired comparison, character, brand and place items inside context | Canvas, workflow builder and engine, batch runs, storyboards, dedicated brand and character studios |
| 4 Agents and research | Context retrieval benchmark, controlled comparison endpoint | Creative Director, agents, refinement loops, ensembles, image quality evaluation |
| 5 Ecosystem | MCP, REST, SDK, CLI, provider plugins, CI file | Other plugin types, OpenTelemetry, S3 storage |

## Hero scene

All timing and paths are constants at the top of `frontend/src/lib/crystal.ts`: `CYCLE` (seconds between impacts), `TRAVEL`, `IMPACT`. `freeze(age)` shows one moment for stills. To change the picture, update the outline in `scripts/build_hero.py` and the matching constants. One flash every 5.6 s; clicks are limited so it cannot strobe, and reduced motion shows a still.

## Next, in order of value

1. Run each provider once with a real key and record the result.
2. Workflow engine as a plain service, then the visual builder. Batches, refinement and agents all depend on it.
3. A neural embedder behind `subword_vector`, measured on the same benchmark.
4. Image quality evaluation: blind human preference between paired runs. This is what would answer the core research question.
5. Canvas.

## Known limitations

- Conflict and prompt analysis use word lists in English. Other languages work as plain text but get little analysis.
- Search matches words, not picture content.
- Projects have one owner; there is no team sharing.
- Costs are estimates. Reference images and prompt tokens are billed on top by some providers.
- Rate limits are per process. A shared server needs a proxy in front.
- Dark theme only. No resizable panels or command palette.
