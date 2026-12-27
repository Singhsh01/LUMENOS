"""Compiles a project's context into the exact text a generation model will receive.

ingest -> rank -> extract constraints -> detect conflicts -> prioritise -> compress -> assemble

The function is pure: same items, prompt and options give the same package and the same digest.
"""

import hashlib
import json
from dataclasses import dataclass, field

from .constraints import extract, find_conflicts
from .retrieval import STANDING, rank
from .text import estimate_tokens, sentences, terms

THRESHOLD = 0.3
DEFAULT_BUDGET = 600
AUTHORITY_RANK = {"approved": 1, "explicit": 2}

LABELS = {
    "brief": "Creative brief", "brand": "Brand", "style": "Visual style", "palette": "Colour palette",
    "audience": "Audience", "technical": "Technical", "constraint": "Rules", "preference": "Approved preferences",
    "character": "Character", "world": "World", "scene": "Scene", "reference": "Reference notes", "note": "Notes",
}
ORDER = list(LABELS)


@dataclass
class Package:
    prompt: str
    strategy: str
    budget: int
    included: list[dict] = field(default_factory=list)
    excluded: list[dict] = field(default_factory=list)
    constraints: list[dict] = field(default_factory=list)
    conflicts: list[dict] = field(default_factory=list)
    final_prompt: str = ""
    tokens: dict = field(default_factory=dict)
    digest: str = ""

    def dict(self) -> dict:
        return self.__dict__.copy()


def compile_package(items: list, prompt: str, *, strategy: str = "task", budget: int = DEFAULT_BUDGET) -> Package:
    package = Package(prompt=prompt.strip(), strategy=strategy, budget=budget)
    active = []
    for item in items:
        if item.excluded:
            package.excluded.append(_entry(item, reason="excluded_by_user", detail="You excluded this item."))
        else:
            active.append(item)

    ranked = rank(active, prompt, strategy)
    chosen = []
    for r in ranked:
        item = active[r.index]
        if item.pinned:
            r.reasons.insert(0, "pinned by you")
        if item.pinned or r.score >= THRESHOLD:
            chosen.append((item, r))
        else:
            package.excluded.append(
                _entry(item, r, reason="not_relevant", detail=f"Relevance {r.score:.2f} is below {THRESHOLD:.2f}.")
            )

    dropped = _resolve_conflicts(package, prompt, [item for item, _ in chosen])

    # Pins first, then rules, then relevance. Rules are short and costly to lose.
    chosen.sort(key=lambda c: (not c[0].pinned, c[0].kind != "constraint", -c[1].score))
    used = 0
    for item, r in chosen:
        kept = [s for s in sentences(item.body) if (item.id, s) not in dropped]
        if not kept:
            package.excluded.append(
                _entry(item, r, reason="overridden", detail="Every statement lost a conflict with a higher authority.")
            )
            continue
        text, compressed = " ".join(kept), False
        cost = estimate_tokens(f"{item.title}: {text}")
        if used + cost > budget:
            text = _compress(kept, prompt, budget - used - estimate_tokens(item.title) - 1)
            compressed = True
            if not text:
                package.excluded.append(
                    _entry(item, r, reason="over_budget", detail=f"Needs about {cost} tokens; {budget - used} left.")
                )
                continue
            cost = estimate_tokens(f"{item.title}: {text}")
        used += cost
        package.included.append(
            _entry(item, r, text=text, tokens=cost, compressed=compressed, trimmed=len(kept) < len(sentences(item.body)))
        )

    for entry in package.included:
        for rule in extract(entry["text"], entry["id"]):
            package.constraints.append(
                {"kind": rule.kind, "text": rule.text, "source": entry["id"], "source_title": entry["title"]}
            )
    package.final_prompt = _assemble(package)
    package.tokens = {
        "prompt": estimate_tokens(package.prompt), "context": used, "final": estimate_tokens(package.final_prompt),
        "available": sum(estimate_tokens(i.body) for i in items),
    }
    package.digest = hashlib.sha256(
        json.dumps(
            [package.final_prompt, strategy, budget, [(i.id, i.version) for i in active]], sort_keys=True
        ).encode()
    ).hexdigest()
    return package


def _entry(item, ranked=None, **extra) -> dict:
    return {
        "id": item.id, "kind": item.kind, "title": item.title, "authority": item.authority, "pinned": item.pinned,
        "version": item.version, "score": round(ranked.score, 3) if ranked else None,
        "signals": ranked.signals if ranked else {}, "why": ranked.reasons if ranked else [], **extra,
    }


def _resolve_conflicts(package: Package, prompt: str, items: list) -> set:
    """The current prompt outranks stored context, and what you wrote outranks what was inferred.

    Pinned items are never trimmed: a clash with one stays unresolved and is shown to the user.
    """
    by_id = {i.id: i for i in items}
    dropped = set()

    def rank_of(source):
        if source == "prompt":
            return 3
        return 4 if by_id[source].pinned else AUTHORITY_RANK[by_id[source].authority]

    for c in find_conflicts(prompt, items):
        left, right = rank_of(c.left), rank_of(c.right)
        prompt_vs_pin = "prompt" in (c.left, c.right) and 4 in (left, right)
        if left != right and not prompt_vs_pin:
            loser, text = (c.right, c.right_text) if left > right else (c.left, c.left_text)
            c.winner = c.left if left > right else c.right
            c.resolution = "prompt_wins" if c.winner == "prompt" else "higher_authority_wins"
            dropped.add((loser, text))
        data = c.dict()
        for side in ("left", "right"):
            data[f"{side}_title"] = "Your prompt" if data[side] == "prompt" else by_id[data[side]].title
        package.conflicts.append(data)
    return dropped


def _compress(kept: list[str], prompt: str, room: int) -> str:
    """Extractive only: whole sentences are kept or left out, never reworded. Rules go first."""
    wanted = set(terms(prompt))
    scored = sorted(
        enumerate(kept), key=lambda p: (not extract(p[1], ""), -len(wanted & set(terms(p[1]))), p[0])
    )
    picked = []
    for n, sentence in scored:
        cost = estimate_tokens(sentence + " ")
        if cost <= room:
            picked.append((n, sentence))
            room -= cost
    return " ".join(s for _, s in sorted(picked))


def _assemble(package: Package) -> str:
    if not package.included:
        return package.prompt
    lines = [package.prompt, "", "Project context to respect:"]
    entries = sorted(package.included, key=lambda e: (ORDER.index(e["kind"]), -(e["score"] or 0)))
    for e in entries:
        label = LABELS[e["kind"]]
        text = e["text"].replace("[[", "").replace("]]", "")
        lines.append(f"- {label}: {text}" if e["kind"] in STANDING else f"- {label} ({e['title']}): {text}")
    return "\n".join(lines)
