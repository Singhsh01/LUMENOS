# Architecture

A modular monolith with a durable job queue in the database.

```mermaid
flowchart LR
  Web[Web studio] --> API
  SDK[SDK and scripts] --> API[REST API]
  Agent[AI agents] --> MCP[MCP server]
  Term[Terminal] --> CLI
  API & MCP & CLI --> S[Services: access, spending rules, audit]
  S --> C[Context engine]
  S --> R[Router]
  S --> DB[(SQLite or Postgres)]
  W[Worker] --> DB
  W --> G[Provider gateway] --> P[OpenAI, Gemini, FLUX]
  W --> F[(Image files)]
```

Every service call takes an `Actor`: the user, the door they came through and what that door allows. Rules therefore live in one place.

## Context engine

`compile_package()` is a pure function: the same items, prompt and options give the same digest.

1. Drop items the user excluded.
2. Rank the rest. Standing context (brief, brand, rules) always applies. Situational context (characters, places, scenes) must be named, share words or be linked by something that is.
3. Extract rules and find contradictions, including opposites such as matte and glossy.
4. Resolve: prompt over stored text, written over learned. A pinned item is never trimmed; a clash with one is shown as unresolved.
5. Fit the token budget by dropping whole sentences, rules last.
6. Assemble the text and record everything that was left out.

## A generation

`plan` shows the text and price. `submit` locks the project row, checks the budget including jobs in flight, asks for approval above the limit, and queues. The worker claims a job with a conditional update, makes the call without an open transaction, then stores image, lineage and status together.

| Failure | What happens |
|---|---|
| Connection refused, HTTP 429 or 503 | Retried with growing pauses |
| Timeout or broken connection during a paid call | Marked interrupted, never resent: it may have been billed |
| Worker dies while FLUX works | The stored task is polled again |
| Worker dies during an OpenAI or Gemini call | Marked interrupted |
| Same request sent twice | Same idempotency key, same job |

## Data

Tables are defined in `backend/lumenos/models.py` and created by Alembic. Images are stored by content hash outside the database. `relations` holds the creative graph; `verified` separates recorded facts from machine guesses. This version records only facts.
