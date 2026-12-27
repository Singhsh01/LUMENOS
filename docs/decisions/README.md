# Decisions

| # | Decision | Why | Revisit when |
|---|---|---|---|
| 1 | Job queue in the database, no Redis | One durable source of truth, lighter on 8 GB | Queue polling shows up in database load |
| 2 | SQLite by default, Postgres supported | Starts without Docker; both run the same tests | – |
| 3 | No pgvector yet | Projects hold hundreds of items, compared in memory | Neural embeddings or cross-project search arrive |
| 4 | Deterministic context engine, no LangGraph | Repeatable, instant, free and testable | Creative Director needs stateful agent runs |
| 5 | Router quality comes only from the user's ratings | We have no measured quality data and will not invent any | Blind preference results exist |
| 6 | Ambiguous paid calls are never retried | A lost image is cheaper than a double charge nobody noticed | A provider offers idempotency keys |
| 7 | Hero as a layered picture in one shader, no 3D library | Keeps the supplied picture's look and stays small | – |
| 8 | No Hugging Face adapter | The endpoint could not be confirmed in its documentation | It is documented |
