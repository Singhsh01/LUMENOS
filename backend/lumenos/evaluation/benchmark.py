"""Does the context engine pick the right context? Measured on hand-labelled prompts, no model involved.

This says nothing about image quality. It checks the step before the image: which items reach the model.

Two views are reported. "All items" is easy for any strategy that always sends standing context such as the brief,
because the labels mark that context relevant every time. "Situational" pools only characters, places, scenes,
references and notes, where the engine has to make a real choice. Read the situational numbers first.
"""

import hashlib
import json
import platform
import time
from datetime import UTC, datetime
from pathlib import Path
from types import SimpleNamespace

from .. import __version__
from ..context.engine import THRESHOLD, compile_package
from ..context.retrieval import SITUATIONAL, STRATEGIES

DATASET = Path(__file__).with_name("dataset.json")


def _items(project):
    return [
        SimpleNamespace(id=i["id"], kind=i["kind"], title=i["title"], body=i["body"], authority="explicit", pinned=False, excluded=False, version=1)
        for i in project["items"]
    ]


def run(budget: int = 4000) -> dict:
    raw = DATASET.read_bytes()
    data = json.loads(raw)
    results, count = {}, {"tuning": 0, "held_out": 0}
    for strategy in ("everything", *STRATEGIES):
        pooled = {"tuning": [0, 0, 0], "held_out": [0, 0, 0]}
        rows = {"tuning": [], "held_out": []}
        per_case = []
        for project in data["projects"]:
            items = _items(project)
            situational = {i.id for i in items if i.kind in SITUATIONAL}
            for case in project["cases"]:
                started = time.perf_counter()
                if strategy == "everything":
                    pinned = [SimpleNamespace(**{**vars(i), "pinned": True}) for i in items]
                    package = compile_package(pinned, case["prompt"], strategy="keyword", budget=budget)
                else:
                    package = compile_package(items, case["prompt"], strategy=strategy, budget=budget)
                ms = (time.perf_counter() - started) * 1000
                ranked = [e["id"] for e in sorted(package.included, key=lambda e: -e["score"])]
                got, want = set(ranked), set(case["relevant"])
                hit = len(got & want)
                g, w = got & situational, want & situational
                for n, value in enumerate((len(g & w), len(g), len(w))):
                    pooled[case["split"]][n] += value
                recall, precision = hit / len(want), hit / len(got) if got else 0.0
                row = {
                    "recall": recall, "precision": precision, "tokens": package.tokens["context"], "ms": ms,
                    "f1": 2 * precision * recall / (precision + recall) if hit else 0.0,
                    "mrr": next((1 / n for n, i in enumerate(ranked, 1) if i in want), 0.0),
                }
                rows[case["split"]].append(row)
                per_case.append({"prompt": case["prompt"], "split": case["split"], "missed": sorted(want - got),
                                 "extra": sorted(got - want), "recall": round(recall, 3), "precision": round(precision, 3)})
        count = {k: len(v) for k, v in rows.items()}
        results[strategy] = {
            split: {k: round(sum(r[k] for r in rs) / len(rs), 3) for k in rs[0]} for split, rs in rows.items()
        } | {"per_case": per_case}
        for split, (tp, sent, wanted) in pooled.items():
            p, r = tp / sent if sent else 0.0, tp / wanted
            results[strategy][split]["situational"] = {
                "recall": round(r, 3), "precision": round(p, 3), "f1": round(2 * p * r / (p + r), 3) if tp else 0.0,
                "correct": tp, "sent": sent, "wanted": wanted,
            }
    return {
        "schema": "lumenos.benchmark/1", "version": __version__, "ran_at": datetime.now(UTC).isoformat(timespec="seconds"),
        "python": platform.python_version(), "dataset_sha256": hashlib.sha256(raw).hexdigest(), "threshold": THRESHOLD,
        "budget_tokens": budget, "cases": count, "results": results,
        "measures": "Selection of context items against hand labels. Not image quality, not user preference.",
    }
