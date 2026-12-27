from sqlalchemy import select
from sqlalchemy.orm import Session

from ..context.constraints import find_conflicts
from ..context.engine import DEFAULT_BUDGET, Package, compile_package
from ..context.retrieval import KINDS, STRATEGIES
from ..errors import LumenosError, NotFound
from ..models import Asset, ContextItem, ContextPackage, Feedback, Generation, MemoryProposal, now
from ..prompts.decompose import decompose
from .accounts import Actor, audit, get_project

EDITABLE = ("kind", "title", "body", "pinned", "excluded")


def list_items(db: Session, actor: Actor, project_id: str) -> list[ContextItem]:
    get_project(db, actor, project_id)
    query = select(ContextItem).where(ContextItem.project_id == project_id)
    return list(db.scalars(query.order_by(ContextItem.created_at, ContextItem.id)))


def _get_item(db, actor, item_id):
    item = db.get(ContextItem, item_id)
    if not item:
        raise NotFound("Context item not found.")
    get_project(db, actor, item.project_id, "write")
    return item


def add_item(db: Session, actor: Actor, project_id: str, kind: str, title: str, body: str, **flags) -> ContextItem:
    get_project(db, actor, project_id, "write")
    if kind not in KINDS:
        raise LumenosError(f"Kind must be one of {', '.join(sorted(KINDS))}.")
    item = ContextItem(project_id=project_id, kind=kind, title=title.strip(), body=body.strip(), **flags)
    db.add(item)
    db.flush()
    audit(db, actor, "context.add", project_id, title=item.title)
    return item


def update_item(db: Session, actor: Actor, item_id: str, changes: dict) -> ContextItem:
    item = _get_item(db, actor, item_id)
    changes = {k: v for k, v in changes.items() if k in EDITABLE and v is not None}
    if changes.get("kind", item.kind) not in KINDS:
        raise LumenosError(f"Kind must be one of {', '.join(sorted(KINDS))}.")
    if any(getattr(item, k) != v for k, v in changes.items() if k in ("kind", "title", "body")):
        old = {"version": item.version, "title": item.title, "body": item.body, "at": item.updated_at.isoformat()}
        item.history = [*item.history, old]
        item.version += 1
        item.updated_at = now()
        # Once you have rewritten an inferred preference, the words are yours.
        if "body" in changes:
            item.authority = "explicit"
    for key, value in changes.items():
        setattr(item, key, value)
    audit(db, actor, "context.update", item.project_id, title=item.title, fields=sorted(changes))
    return item


def delete_item(db: Session, actor: Actor, item_id: str) -> None:
    item = _get_item(db, actor, item_id)
    audit(db, actor, "context.delete", item.project_id, title=item.title)
    db.delete(item)


def build(db: Session, actor: Actor, project_id: str, prompt: str, strategy: str = "task", budget: int = DEFAULT_BUDGET) -> Package:
    if strategy not in STRATEGIES:
        raise LumenosError(f"Strategy must be one of {', '.join(STRATEGIES)}.")
    return compile_package(list_items(db, actor, project_id), prompt, strategy=strategy, budget=budget)


def save_package(db: Session, project_id: str, package: Package) -> ContextPackage:
    data = package.dict()
    row = ContextPackage(project_id=project_id, prompt=package.prompt, final_prompt=package.final_prompt,
                         strategy=package.strategy, digest=package.digest, data=data)
    db.add(row)
    db.flush()
    return row


# Memory: feedback in, proposals out, approval required before anything reaches a model.

ASPECTS = ("overall", "composition", "lighting", "palette", "style", "atmosphere", "materials", "character", "brand")
_KIND = {"palette": "palette", "style": "style", "character": "character", "brand": "brand"}


def give_feedback(db: Session, actor: Actor, asset_id: str, verdict: str, aspect: str, note: str) -> dict:
    asset = db.get(Asset, asset_id)
    if not asset:
        raise NotFound("Asset not found.")
    get_project(db, actor, asset.project_id, "write")
    if verdict not in ("accept", "reject") or aspect not in ASPECTS:
        raise LumenosError(f"Aspect must be one of {', '.join(ASPECTS)}, and the verdict accept or reject.")
    row = Feedback(project_id=asset.project_id, asset_id=asset.id, verdict=verdict, aspect=aspect, note=note.strip())
    db.add(row)
    db.flush()
    proposal = _propose(db, asset, row)
    return {"feedback_id": row.id, "proposal": proposal}


def _propose(db, asset, row) -> MemoryProposal | None:
    if row.note:
        text = f"{'Prefer' if row.verdict == 'accept' else 'Avoid'}: {row.note.rstrip('.')}."
    elif row.aspect != "overall" and asset.generation_id:
        # No note: the only evidence is what the prompt asked for on that aspect.
        prompt = db.get(Generation, asset.generation_id).prompt
        phrases = decompose(prompt)["components"].get(row.aspect, [])
        if not phrases:
            return None
        text = f"{'Prefer' if row.verdict == 'accept' else 'Avoid'} this {row.aspect}: {', '.join(phrases)}."
    else:
        return None
    existing = db.scalar(
        select(MemoryProposal).where(MemoryProposal.project_id == row.project_id, MemoryProposal.text == text)
    )
    if existing:
        # A rejected proposal stays rejected, however often the same evidence turns up.
        existing.evidence = [*existing.evidence, row.id]
        return existing if existing.status == "proposed" else None
    proposal = MemoryProposal(project_id=row.project_id, kind=_KIND.get(row.aspect, "preference"), text=text, evidence=[row.id])
    db.add(proposal)
    db.flush()
    return proposal


def list_memory(db: Session, actor: Actor, project_id: str) -> dict:
    items = list_items(db, actor, project_id)
    query = select(MemoryProposal).where(MemoryProposal.project_id == project_id).order_by(MemoryProposal.created_at.desc())
    proposals = list(db.scalars(query))
    approved = [i for i in items if i.authority == "approved"]
    explicit = [i for i in items if i.authority == "explicit" and not i.excluded]
    stale = {}
    for memory in approved:
        # Contradicted by something the user wrote or changed after approving it.
        newer = [i for i in explicit if i.updated_at > memory.updated_at]
        clash = find_conflicts("", [memory, *newer])
        by_id = {i.id: i for i in newer}
        for c in clash:
            other = c.right if c.left == memory.id else c.left
            if memory.id in (c.left, c.right) and other in by_id:
                stale[memory.id] = f"Contradicts {by_id[other].title}, which changed later ({c.about})."
    return {"proposals": proposals, "approved": approved, "stale": stale}


def decide(db: Session, actor: Actor, proposal_id: str, approve: bool, text: str | None = None) -> MemoryProposal:
    proposal = db.get(MemoryProposal, proposal_id)
    if not proposal:
        raise NotFound("Proposal not found.")
    get_project(db, actor, proposal.project_id, "write")
    if actor.channel == "mcp":
        raise LumenosError("Only a person can approve or reject a memory.")
    if proposal.status != "proposed":
        raise LumenosError(f"This proposal was already {proposal.status}.")
    proposal.status = "approved" if approve else "rejected"
    if approve:
        body = (text or proposal.text).strip()
        item = add_item(db, actor, proposal.project_id, proposal.kind, body[:60].rstrip(". ") or "Preference", body,
                        authority="explicit" if text and text.strip() != proposal.text else "approved")
        proposal.item_id = item.id
    audit(db, actor, f"memory.{proposal.status}", proposal.project_id, text=proposal.text)
    return proposal


def reset_memory(db: Session, actor: Actor, project_id: str) -> int:
    get_project(db, actor, project_id, "write")
    rows = [
        *db.scalars(select(MemoryProposal).where(MemoryProposal.project_id == project_id)),
        *db.scalars(select(ContextItem).where(ContextItem.project_id == project_id, ContextItem.authority == "approved")),
    ]
    for row in rows:
        db.delete(row)
    audit(db, actor, "memory.reset", project_id, removed=len(rows))
    return len(rows)
