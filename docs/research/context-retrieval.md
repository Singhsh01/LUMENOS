# Context selection benchmark

**Question.** For a given prompt, does the engine send the context an art director would want at hand, and leave out the rest?

**Data.** Three invented projects (a picture book, a tableware catalogue, a graphic novel), 35 items, 38 prompts: 15 for tuning, 23 held out. In `backend/lumenos/evaluation/dataset.json`.

**Measure.** Recall and precision pooled over situational items: characters, places, scenes, objects, notes. Standing items such as the brief are labelled relevant for every prompt, so including them would flatter any strategy that always sends them. The all-items numbers are in the JSON for completeness.

**Run it.** `make benchmark`. No key needed. Results: [context-retrieval.json](../results/context-retrieval.json).

**Findings.** Following links raises held-out recall from 0.63 (hybrid) to 0.92 at some cost in precision (0.96 to 0.88). The default sends about half the tokens of sending everything. Spelling overlap adds nothing measurable over keywords here.

**Failures.** "The whole station seen against tan and white bands" misses the station itself: its entry is named Relay Nine and describes itself in other words. "Tomatoes" pulls in a character called Toma by spelling. A neural embedder should help with the first.

**Limits.** Small, English only, and written by the same author as the engine, so labels and rules share assumptions. One bug in word stemming was fixed after the first held-out run; it was found by a unit test, and the reported strategies' numbers did not change. Nothing here shows that better context makes better images.
