"""Requests, spending rules and the durable job queue."""

import logging
from datetime import timedelta

from sqlalchemy import func, select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from ..config import get_settings
from ..context.engine import DEFAULT_BUDGET
from ..db import session_scope
from ..errors import ApprovalRequired, BudgetExceeded, Conflict, LumenosError, NotFound
from ..models import Asset, Feedback, Generation, Project, Relation, new_id, now
from ..prompts.decompose import diff
from ..providers.base import ProviderError, ProviderRequest, Reference
from ..providers.registry import all_models, clean_params, get_model
from ..routing.router import WEIGHTS, recommend
from . import assets as asset_service
from . import context as context_service
from .accounts import Actor, audit, get_project, provider_key, provider_status

log = logging.getLogger("lumenos.jobs")
MAX_ATTEMPTS = 4
OPEN = ("queued", "running")


def estimate(model, params: dict) -> float | None:
    unit = model.unit_price(params)
    return None if unit is None else round(unit * params["count"], 5)


def committed_usd(db: Session, project_id: str) -> float:
    """Spent so far plus everything in flight. An interrupted job counts: it may have been billed."""
    cost = func.coalesce(Generation.actual_cost_usd, Generation.estimated_cost_usd, 0)
    query = select(func.coalesce(func.sum(cost), 0)).where(
        Generation.project_id == project_id, Generation.status.in_(("succeeded", "interrupted", *OPEN))
    )
    return float(db.scalar(query))


def plan(db: Session, actor: Actor, project_id: str, *, prompt: str, provider: str, model: str, params: dict,
         reference_ids: list[str], context_mode: str = "assembled", strategy: str = "task",
         budget: int = DEFAULT_BUDGET) -> dict:
    """Everything that would be sent and what it would cost. Nothing is stored or submitted."""
    project = get_project(db, actor, project_id)
    if not prompt.strip():
        raise LumenosError("Write a prompt first.")
    adapter, spec = get_model(provider, model)
    clean = clean_params(spec, params, len(reference_ids))
    for ref in reference_ids:
        asset = asset_service.get_asset(db, actor, ref)
        if asset.project_id != project_id:
            raise LumenosError("A reference image must belong to the same project.")
    package = context_service.build(db, actor, project_id, prompt, strategy, budget) if context_mode == "assembled" else None
    cost, spent = estimate(spec, clean), committed_usd(db, project_id)
    return {
        "project": project, "adapter": adapter, "spec": spec, "params": clean, "package": package,
        "final_prompt": package.final_prompt if package else prompt.strip(), "estimated_cost_usd": cost,
        "committed_usd": round(spent, 5), "needs_approval": cost is None or cost > project.approval_threshold_usd,
        "over_budget": project.budget_usd is not None and spent + (cost or 0) > project.budget_usd,
    }


def submit(db: Session, actor: Actor, project_id: str, *, idempotency_key: str, approved: bool = False,
           parent_id: str | None = None, compare_bare: bool = False, **request) -> list[Generation]:
    """Queue one generation, or a pair that differs only in whether project context is applied."""
    get_project(db, actor, project_id, "generate")
    if len(idempotency_key) > 70 or not idempotency_key:
        raise LumenosError("Send an idempotency key of 1 to 70 characters.")
    # Lock the project row so two requests arriving together cannot both fit into the last of the budget.
    db.execute(update(Project).where(Project.id == project_id).values(budget_usd=Project.budget_usd))
    keys = [idempotency_key, f"{idempotency_key}:bare"]
    existing = list(
        db.scalars(select(Generation).where(Generation.user_id == actor.user.id, Generation.idempotency_key.in_(keys))
                   .order_by(Generation.idempotency_key))
    )
    if existing:
        if any(g.project_id != project_id or g.prompt != request["prompt"].strip() for g in existing):
            raise Conflict("This idempotency key was already used for a different request.")
        return existing
    if parent_id:
        parent = db.get(Generation, parent_id)
        if not parent or parent.project_id != project_id:
            raise NotFound("The generation you are revising was not found in this project.")

    plans = [plan(db, actor, project_id, **request)]
    if compare_bare and plans[0]["package"]:
        plans.append(plan(db, actor, project_id, **{**request, "context_mode": "none"}))
    p = plans[0]
    if p["adapter"].needs_key and not provider_key(db, actor.user.id, p["adapter"].id):
        raise LumenosError(f"Add your {p['adapter'].name} API key under Models first.")
    unit = p["estimated_cost_usd"]
    total = None if unit is None else unit * len(plans)
    project: Project = p["project"]
    if project.budget_usd is not None:
        if total is None:
            raise BudgetExceeded("This model has no verified price, so it cannot run in a project with a budget.")
        if p["committed_usd"] + total > project.budget_usd:
            raise BudgetExceeded(
                f"This would cost ${total:.3f}. ${p['committed_usd']:.3f} of the ${project.budget_usd:.2f} budget is already committed."
            )
    if not approved and (total is None or total > project.approval_threshold_usd):
        what = "The price of this model could not be verified" if total is None else f"This is estimated at ${total:.3f}"
        raise ApprovalRequired(f"{what}. Approve it to continue.", estimated_cost_usd=total)

    group = new_id() if len(plans) > 1 else None
    out = []
    for n, item in enumerate(plans):
        package = context_service.save_package(db, project_id, item["package"]) if item["package"] else None
        g = Generation(
            project_id=project_id, user_id=actor.user.id, package_id=package and package.id, parent_id=parent_id,
            group_id=group, idempotency_key=keys[n], prompt=request["prompt"].strip(), final_prompt=item["final_prompt"],
            context_mode="assembled" if item["package"] else "none", provider=item["spec"].provider, model=item["spec"].id,
            params=item["params"], reference_ids=request["reference_ids"], estimated_cost_usd=item["estimated_cost_usd"],
        )
        db.add(g)
        try:
            db.flush()
        except IntegrityError as exc:
            raise Conflict("This request is already being submitted.") from exc
        edges = [("uses_context", "context", e["id"]) for e in (item["package"].included if item["package"] else [])]
        edges += [("uses_reference", "asset", ref) for ref in request["reference_ids"]]
        edges += [("revises", "generation", parent_id)] if parent_id else []
        for rel, kind, target in edges:
            db.add(Relation(project_id=project_id, src_type="generation", src_id=g.id, rel=rel, dst_type=kind, dst_id=target))
        audit(db, actor, "generation.submit", project_id, generation=g.id, model=g.model,
              estimated_cost_usd=g.estimated_cost_usd, approved=approved)
        out.append(g)
    return out


def get(db: Session, actor: Actor, generation_id: str, scope: str = "read") -> Generation:
    g = db.get(Generation, generation_id)
    if not g:
        raise NotFound("Generation not found.")
    get_project(db, actor, g.project_id, scope)
    return g


def recent(db: Session, actor: Actor, project_id: str, limit: int = 40) -> list[Generation]:
    get_project(db, actor, project_id)
    return list(
        db.scalars(select(Generation).where(Generation.project_id == project_id)
                   .order_by(Generation.created_at.desc(), Generation.idempotency_key).limit(limit))
    )


def outputs(db: Session, generation_id: str) -> list[Asset]:
    return list(db.scalars(select(Asset).where(Asset.generation_id == generation_id).order_by(Asset.created_at)))


def cancel(db: Session, actor: Actor, generation_id: str) -> Generation:
    g = get(db, actor, generation_id, "generate")
    done = db.execute(
        update(Generation).where(Generation.id == g.id, Generation.status == "queued", Generation.provider_task.is_(None))
        .values(status="cancelled", finished_at=now())
    )
    if not done.rowcount:
        if g.status not in OPEN:
            raise Conflict(f"This generation has already {g.status}.")
        # The provider has it. We stop waiting; the provider may still bill it.
        db.execute(update(Generation).where(Generation.id == g.id).values(cancel_requested=True))
    db.refresh(g)
    audit(db, actor, "generation.cancel", g.project_id, generation=g.id)
    return g


def compare(db: Session, actor: Actor, left_id: str, right_id: str) -> dict:
    a, b = get(db, actor, left_id), get(db, actor, right_id)
    fields = {"model": (a.model, b.model), "context_mode": (a.context_mode, b.context_mode)}
    fields |= {k: (a.params.get(k), b.params.get(k)) for k in sorted(a.params.keys() | b.params.keys())}
    fields["references"] = (len(a.reference_ids), len(b.reference_ids))
    changed = {k: v for k, v in fields.items() if v[0] != v[1]}
    if a.prompt != b.prompt:
        changed["prompt"] = (a.prompt, b.prompt)
    return {"left": a.id, "right": b.id, "prompt_diff": diff(a.prompt, b.prompt), "changed": changed,
            "controlled": len(changed) <= 1}


def route(db: Session, actor: Actor, project_id: str, mode: str = "balanced", **needs) -> list[dict]:
    get_project(db, actor, project_id)
    if mode not in WEIGHTS:
        raise LumenosError(f"Mode must be one of {', '.join(WEIGHTS)}.")
    evidence: dict[str, dict] = {}
    done = db.scalars(select(Generation).where(Generation.user_id == actor.user.id, Generation.status == "succeeded"))
    for g in done:
        row = evidence.setdefault(f"{g.provider}/{g.model}", {"accepted": 0, "rejected": 0, "latencies": []})
        if g.started_at and g.finished_at:
            row["latencies"].append((g.finished_at - g.started_at).total_seconds())
    votes = db.execute(
        select(Generation.provider, Generation.model, Feedback.verdict, func.count())
        .join(Asset, Feedback.asset_id == Asset.id).join(Generation, Asset.generation_id == Generation.id)
        .where(Generation.user_id == actor.user.id).group_by(Generation.provider, Generation.model, Feedback.verdict)
    )
    for provider, model, verdict, count in votes:
        row = evidence.setdefault(f"{provider}/{model}", {"accepted": 0, "rejected": 0, "latencies": []})
        row["accepted" if verdict == "accept" else "rejected"] = count
    configured = {p["id"] for p in provider_status(db, actor) if p["configured"]}
    return recommend(all_models(), configured, evidence, mode=mode, **needs)


# Worker side

def recover() -> int:
    """Deal with jobs whose worker died. A resumable task is picked up again; a paid call in flight is not repeated."""
    count = 0
    with session_scope() as db:
        stale = db.scalars(select(Generation).where(Generation.status == "running", Generation.lease_until < now()))
        for g in stale:
            count += 1
            if g.provider_task:
                g.status, g.lease_until, g.available_at = "queued", None, now()
            else:
                g.status, g.finished_at, g.error_code = "interrupted", now(), "interrupted"
                g.error_message = (
                    "LUMENOS stopped while the provider was working. It may have been billed, so it was not sent again automatically."
                )
    return count


def claim() -> str | None:
    """Take the oldest ready job. The conditional UPDATE makes this safe with several workers."""
    with session_scope() as db:
        ready = select(Generation.id).where(Generation.status == "queued", Generation.available_at <= now())
        for gid in db.scalars(ready.order_by(Generation.available_at).limit(5)).all():
            lease = now() + timedelta(seconds=get_settings().provider_timeout_seconds + get_settings().job_lease_seconds)
            won = db.execute(
                update(Generation).where(Generation.id == gid, Generation.status == "queued")
                .values(status="running", lease_until=lease, started_at=func.coalesce(Generation.started_at, now()))
            )
            if won.rowcount:
                return gid
    return None


def run(generation_id: str) -> None:
    """Advance one claimed job by one step: submit it, or poll the task it already has."""
    with session_scope() as db:
        g = db.get(Generation, generation_id)
        if g.cancel_requested:
            _finish(g, "cancelled", "cancelled", "You cancelled this. The provider may still bill work it had started.")
            return
        task = g.provider_task
        try:
            adapter, spec = get_model(g.provider, g.model)
            key = provider_key(db, g.user_id, g.provider) or ""
            if adapter.needs_key and not key:
                raise LumenosError(f"The {adapter.name} API key was removed.")
            refs = []
            for ref in g.reference_ids:
                asset = db.get(Asset, ref)
                if not asset:
                    raise LumenosError("A reference image was deleted before this ran.")
                refs.append(Reference(asset.mime, asset_service.file_path(asset).read_bytes()))
        except LumenosError as exc:
            _finish(g, "failed", exc.code, exc.message)
            return
        request = ProviderRequest(spec, g.final_prompt, g.params, refs)

    # No transaction is held open during the network call.
    try:
        result = adapter.poll(key, task) if task else adapter.submit(key, request)
    except ProviderError as exc:
        _on_error(generation_id, exc, polling=bool(task))
        return
    except Exception:
        log.exception("adapter crashed", extra={"generation": generation_id})
        _on_error(generation_id, ProviderError("internal", "The provider adapter crashed. See the server log."), polling=False)
        return

    try:
        with session_scope() as db:
            g = db.get(Generation, generation_id)
            g.response_meta = {**g.response_meta, **{k: v for k, v in result.meta.items() if v is not None}}
            if result.images is None:
                age = (now() - g.started_at).total_seconds()
                if age > 900:
                    _finish(g, "failed", "timeout", "The provider did not finish within 15 minutes.")
                    return
                g.provider_task, g.status, g.lease_until = result.task, "queued", None
                g.available_at = now() + timedelta(seconds=1 if age < 20 else 4)
                return
            origin = "fixture" if spec.is_fixture else "generated"
            for n, data in enumerate(result.images):
                title = g.prompt[:120] + (f" ({n + 1})" if len(result.images) > 1 else "")
                asset = asset_service.store(db, g.project_id, data, title, origin, g.id)
                db.add(Relation(project_id=g.project_id, src_type="asset", src_id=asset.id, rel="generated_from",
                                dst_type="generation", dst_id=g.id))
            # Providers do not return a billed USD amount here, so it stays an estimate. Fixtures are known to be free.
            g.actual_cost_usd = 0.0 if spec.is_fixture else None
            _finish(g, "succeeded")
    except Exception as exc:
        log.exception("could not store result", extra={"generation": generation_id})
        message = exc.message if isinstance(exc, LumenosError) else "The image arrived but could not be stored. See the server log."
        with session_scope() as db:
            _finish(db.get(Generation, generation_id), "interrupted", "storage_failed", message)


def _on_error(generation_id: str, exc: ProviderError, polling: bool) -> None:
    with session_scope() as db:
        g = db.get(Generation, generation_id)
        g.attempts += 1
        # Polling again is always free. Submitting again is only safe when the first try did no work.
        safe = exc.retryable or (polling and exc.code in ("timeout", "network"))
        if safe and g.attempts < (12 if polling else MAX_ATTEMPTS):
            g.status, g.lease_until = "queued", None
            g.available_at = now() + timedelta(seconds=min(60, 2**g.attempts))
            g.error_code, g.error_message = exc.code, f"{exc.message} Trying again shortly."
            return
        maybe_billed = not polling and exc.code in ("timeout", "network", "internal")
        _finish(g, "interrupted" if maybe_billed else "failed", exc.code, exc.message)


def _finish(g: Generation, status: str, code: str | None = None, message: str | None = None) -> None:
    g.status, g.finished_at, g.lease_until, g.error_code, g.error_message = status, now(), None, code, message


def usage(db: Session, actor: Actor, project_id: str) -> dict:
    project = get_project(db, actor, project_id)
    rows = list(db.scalars(select(Generation).where(Generation.project_id == project_id)))
    models: dict[str, dict] = {}
    for g in rows:
        m = models.setdefault(g.model, {"model": g.model, "provider": g.provider, "runs": 0, "succeeded": 0, "failed": 0,
                                        "estimated_usd": 0.0, "unpriced": 0, "seconds": []})
        m["runs"] += 1
        m["succeeded"] += g.status == "succeeded"
        m["failed"] += g.status in ("failed", "interrupted")
        if g.status in ("succeeded", "interrupted"):
            cost = g.actual_cost_usd if g.actual_cost_usd is not None else g.estimated_cost_usd
            m["unpriced"] += cost is None
            m["estimated_usd"] += cost or 0
        if g.status == "succeeded" and g.started_at:
            m["seconds"].append((g.finished_at - g.started_at).total_seconds())
    for m in models.values():
        s = m.pop("seconds")
        m["mean_seconds"] = round(sum(s) / len(s), 2) if s else None
        m["estimated_usd"] = round(m["estimated_usd"], 5)
    size = select(func.coalesce(func.sum(Asset.bytes), 0), func.count()).where(Asset.project_id == project_id)
    stored, count = db.execute(size).one()
    return {
        "budget_usd": project.budget_usd, "approval_threshold_usd": project.approval_threshold_usd,
        "committed_usd": round(committed_usd(db, project_id), 5), "runs": len(rows), "assets": count,
        "storage_bytes": int(stored), "models": sorted(models.values(), key=lambda m: -m["runs"]),
        "statuses": {s: sum(g.status == s for g in rows) for s in {g.status for g in rows}},
    }


