"""Ranking strategies over project context. Each one can be benchmarked on its own."""

import re
from dataclasses import dataclass, field

import numpy as np

from .text import bm25, subword_vector, terms

STRATEGIES = ("keyword", "subword", "hybrid", "graph", "task")

# Standing context applies to everything in a project. Situational context applies when the task calls for it.
STANDING = {"brief", "brand", "style", "palette", "audience", "technical", "constraint", "preference"}
SITUATIONAL = {"character", "world", "scene", "reference", "note"}
KINDS = STANDING | SITUATIONAL

_LINK = re.compile(r"\[\[([^\]]+)\]\]")


@dataclass
class Ranked:
    index: int
    score: float
    signals: dict = field(default_factory=dict)
    reasons: list[str] = field(default_factory=list)


def _mentions(title: str, text: str) -> bool:
    """A title is mentioned when its distinctive first word, or all of its words, appear in the text."""
    title_terms, text_terms = terms(title), set(terms(text))
    if not title_terms:
        return False
    return all(t in text_terms for t in title_terms) or (len(title_terms[0]) > 3 and title_terms[0] in text_terms)


def links(items: list) -> list[tuple[int, int]]:
    """Edges between items: explicit [[links]] and full-title mentions."""
    edges = set()
    by_title = {i.title.lower(): n for n, i in enumerate(items)}
    for a, item in enumerate(items):
        for target in _LINK.findall(item.body):
            if (b := by_title.get(target.strip().lower())) is not None and a != b:
                edges.add((a, b))
        for b, other in enumerate(items):
            if a != b and len(other.title) > 3 and re.search(rf"\b{re.escape(other.title)}\b", item.body, re.I):
                edges.add((a, b))
    return sorted(edges)


def rank(items: list, query: str, strategy: str = "task") -> list[Ranked]:
    if strategy not in STRATEGIES:
        raise ValueError(f"Unknown strategy {strategy!r}")
    if not items:
        return []
    docs = [f"{i.title} {i.title} {i.body}" for i in items]
    out = [Ranked(n, 0.0) for n in range(len(items))]

    kw = np.array(bm25(query, docs))
    kw = kw / kw.max() if kw.max() > 0 else kw
    qv = subword_vector(query)
    sub = np.clip(np.array([float(qv @ subword_vector(d)) for d in docs]), 0, 1)
    for r in out:
        r.signals = {"keyword": round(float(kw[r.index]), 3), "subword": round(float(sub[r.index]), 3)}

    if strategy == "keyword":
        base = kw
    elif strategy == "subword":
        base = sub
    else:
        # Weighted sum, not rank fusion: project stores are small and an absolute score is needed for a cut-off.
        base = 0.65 * kw + 0.35 * sub
    for r in out:
        r.score = float(base[r.index])
        if r.signals["keyword"] > 0:
            shared = sorted(set(terms(query)) & set(terms(docs[r.index])))
            r.reasons.append("shares terms: " + ", ".join(shared[:5]))

    if strategy in ("graph", "task"):
        for r in out:
            if items[r.index].kind in SITUATIONAL and _mentions(items[r.index].title, query):
                r.score = max(r.score, 0.9)
                r.signals["named"] = 1
                r.reasons.insert(0, "named in the prompt")
        seeds = {r.index: r.score for r in out if r.signals.get("named") or r.score >= 0.6}
        for a, b in links(items):
            for source, target in ((a, b), (b, a)):
                if source in seeds and target not in seeds:
                    gained = 0.5 * seeds[source]
                    if gained > out[target].score:
                        out[target].score = gained
                        out[target].signals["linked"] = round(gained, 3)
                        out[target].reasons.append(f"linked to {items[source].title}")

    if strategy == "task":
        for r in out:
            if items[r.index].kind in STANDING:
                r.score = 0.5 + 0.5 * r.score
                r.signals["standing"] = 1
                r.reasons.append("applies to the whole project")

    return sorted(out, key=lambda r: (-r.score, r.index))
