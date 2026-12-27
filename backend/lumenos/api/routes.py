from fastapi import APIRouter, Depends, Header, Query, Request, Response, UploadFile
from fastapi.responses import FileResponse
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..config import get_settings
from ..errors import LumenosError, NotFound
from ..models import AuditEvent, AuthToken, ContextPackage
from ..prompts.decompose import decompose
from ..providers.registry import all_models
from ..security import RateLimiter, hash_token
from ..services import accounts, assets, context, generation
from ..services.accounts import Actor
from . import schemas as s
from .deps import COOKIE, check_origin, get_actor, get_db

router = APIRouter(prefix="/api/v1")
_logins = RateLimiter(limit=10, window=60)
_submits = RateLimiter(limit=30, window=60)


def _start_session(response: Response, db: Session, user) -> None:
    settings = get_settings()
    response.set_cookie(COOKIE, accounts.open_session(db, user), max_age=settings.session_days * 86400, httponly=True,
                        secure=settings.cookie_secure, samesite="lax", path="/")


@router.post("/auth/register", response_model=s.UserOut, status_code=201, tags=["auth"])
def register(body: s.RegisterIn, request: Request, response: Response, db: Session = Depends(get_db)):
    check_origin(request)
    _logins.check(request.client.host)
    user = accounts.register(db, body.email, body.name, body.password)
    _start_session(response, db, user)
    return user


@router.post("/auth/login", response_model=s.UserOut, tags=["auth"])
def login(body: s.LoginIn, request: Request, response: Response, db: Session = Depends(get_db)):
    check_origin(request)
    _logins.check(request.client.host)
    user = accounts.login(db, body.email, body.password)
    _start_session(response, db, user)
    return user


@router.post("/auth/logout", status_code=204, tags=["auth"])
def logout(request: Request, response: Response, db: Session = Depends(get_db), actor: Actor = Depends(get_actor)):
    if token := request.cookies.get(COOKIE):
        row = db.scalar(select(AuthToken).where(AuthToken.token_hash == hash_token(token)))
        if row:
            db.delete(row)
    response.delete_cookie(COOKIE, path="/")


@router.get("/me", response_model=s.UserOut, tags=["auth"])
def me(actor: Actor = Depends(get_actor)):
    return actor.user


@router.get("/projects", response_model=list[s.ProjectOut], tags=["projects"])
def projects(db: Session = Depends(get_db), actor: Actor = Depends(get_actor)):
    return accounts.list_projects(db, actor)


@router.post("/projects", response_model=s.ProjectOut, status_code=201, tags=["projects"])
def create_project(body: s.ProjectIn, db: Session = Depends(get_db), actor: Actor = Depends(get_actor)):
    return accounts.create_project(db, actor, body.name, body.description, body.budget_usd)


@router.post("/projects/demo", response_model=s.ProjectOut, status_code=201, tags=["projects"])
def demo_project(db: Session = Depends(get_db), actor: Actor = Depends(get_actor)):
    from ..services.demo import create_demo

    return create_demo(db, actor)


@router.get("/projects/{pid}", response_model=s.ProjectOut, tags=["projects"])
def project(pid: str, db: Session = Depends(get_db), actor: Actor = Depends(get_actor)):
    return accounts.get_project(db, actor, pid)


@router.patch("/projects/{pid}", response_model=s.ProjectOut, tags=["projects"])
def patch_project(pid: str, body: s.ProjectPatch, db: Session = Depends(get_db), actor: Actor = Depends(get_actor)):
    row = accounts.get_project(db, actor, pid, "write")
    if actor.channel != "web" and {"budget_usd", "approval_threshold_usd"} & body.model_fields_set:
        raise LumenosError("Spending limits can only be changed in the web app.")
    for key, value in body.model_dump(exclude_unset=True).items():
        if value is not None or key == "budget_usd":
            setattr(row, key, value)
    accounts.audit(db, actor, "project.update", pid, fields=sorted(body.model_fields_set))
    return row


@router.delete("/projects/{pid}", status_code=204, tags=["projects"])
def delete_project(pid: str, db: Session = Depends(get_db), actor: Actor = Depends(get_actor)):
    row = accounts.get_project(db, actor, pid, "write")
    for asset in assets.search(db, actor, pid, limit=100_000):
        assets.delete(db, actor, asset.id)
    accounts.audit(db, actor, "project.delete", None, name=row.name)
    db.delete(row)


@router.get("/projects/{pid}/export", tags=["projects"])
def export_project(pid: str, db: Session = Depends(get_db), actor: Actor = Depends(get_actor)):
    from ..services.export import export_zip

    name, data = export_zip(db, actor, pid)
    return Response(data, media_type="application/zip", headers={"Content-Disposition": f'attachment; filename="{name}"'})


@router.get("/projects/{pid}/context", response_model=list[s.ItemOut], tags=["context"])
def context_items(pid: str, db: Session = Depends(get_db), actor: Actor = Depends(get_actor)):
    return context.list_items(db, actor, pid)


@router.post("/projects/{pid}/context", response_model=s.ItemOut, status_code=201, tags=["context"])
def add_context(pid: str, body: s.ItemIn, db: Session = Depends(get_db), actor: Actor = Depends(get_actor)):
    return context.add_item(db, actor, pid, body.kind, body.title, body.body, pinned=body.pinned)


@router.patch("/context/{iid}", response_model=s.ItemOut, tags=["context"])
def patch_context(iid: str, body: s.ItemPatch, db: Session = Depends(get_db), actor: Actor = Depends(get_actor)):
    return context.update_item(db, actor, iid, body.model_dump(exclude_unset=True))


@router.delete("/context/{iid}", status_code=204, tags=["context"])
def delete_context(iid: str, db: Session = Depends(get_db), actor: Actor = Depends(get_actor)):
    context.delete_item(db, actor, iid)


@router.post("/projects/{pid}/context/compile", tags=["context"])
def compile_context(pid: str, body: s.CompileIn, db: Session = Depends(get_db), actor: Actor = Depends(get_actor)):
    """Preview the package for a prompt. Nothing is stored and no model is called."""
    return context.build(db, actor, pid, body.prompt, body.strategy, body.budget).dict()


@router.get("/packages/{package_id}", tags=["context"])
def package(package_id: str, db: Session = Depends(get_db), actor: Actor = Depends(get_actor)):
    row = db.get(ContextPackage, package_id)
    if not row:
        raise NotFound("Context package not found.")
    accounts.get_project(db, actor, row.project_id)
    return row.data


@router.post("/prompts/analyse", tags=["prompts"])
def analyse(body: s.CompileIn, actor: Actor = Depends(get_actor)):
    return decompose(body.prompt)


@router.get("/models", tags=["models"])
def models(actor: Actor = Depends(get_actor)):
    return [m.dict() for m in all_models()]


@router.get("/providers", tags=["models"])
def providers(db: Session = Depends(get_db), actor: Actor = Depends(get_actor)):
    return accounts.provider_status(db, actor)


@router.put("/providers/{provider}/key", tags=["models"])
def put_key(provider: str, body: s.KeyIn, db: Session = Depends(get_db), actor: Actor = Depends(get_actor)):
    return accounts.save_credential(db, actor, provider, body.key)


@router.delete("/providers/{provider}/key", status_code=204, tags=["models"])
def delete_key(provider: str, db: Session = Depends(get_db), actor: Actor = Depends(get_actor)):
    accounts.delete_credential(db, actor, provider)


@router.post("/projects/{pid}/route", tags=["models"])
def route(pid: str, body: s.RouteIn, db: Session = Depends(get_db), actor: Actor = Depends(get_actor)):
    return generation.route(db, actor, pid, body.mode, **body.model_dump(exclude={"mode"}))


def _generation(db: Session, g) -> s.GenerationOut:
    out = s.GenerationOut.model_validate(g)
    out.outputs = [s.AssetOut.model_validate(a) for a in generation.outputs(db, g.id)]
    return out


@router.post("/projects/{pid}/plan", tags=["generations"])
def plan(pid: str, body: s.PlanIn, db: Session = Depends(get_db), actor: Actor = Depends(get_actor)):
    """Show exactly what would be sent and what it would cost."""
    p = generation.plan(db, actor, pid, **body.model_dump())
    return {
        "final_prompt": p["final_prompt"], "params": p["params"], "package": p["package"] and p["package"].dict(),
        "estimated_cost_usd": p["estimated_cost_usd"], "committed_usd": p["committed_usd"],
        "needs_approval": p["needs_approval"], "over_budget": p["over_budget"],
    }


@router.post("/projects/{pid}/generations", response_model=list[s.GenerationOut], status_code=202, tags=["generations"])
def generate(pid: str, body: s.GenerateIn, idempotency_key: str = Header(min_length=1, max_length=70),
             db: Session = Depends(get_db), actor: Actor = Depends(get_actor)):
    _submits.check(actor.user.id)
    rows = generation.submit(db, actor, pid, idempotency_key=idempotency_key, **body.model_dump())
    return [_generation(db, g) for g in rows]


@router.get("/projects/{pid}/generations", response_model=list[s.GenerationOut], tags=["generations"])
def generations(pid: str, limit: int = Query(40, ge=1, le=200), db: Session = Depends(get_db), actor: Actor = Depends(get_actor)):
    return [_generation(db, g) for g in generation.recent(db, actor, pid, limit)]


@router.get("/generations/{gid}", response_model=s.GenerationOut, tags=["generations"])
def get_generation(gid: str, db: Session = Depends(get_db), actor: Actor = Depends(get_actor)):
    return _generation(db, generation.get(db, actor, gid))


@router.post("/generations/{gid}/cancel", response_model=s.GenerationOut, tags=["generations"])
def cancel(gid: str, db: Session = Depends(get_db), actor: Actor = Depends(get_actor)):
    return _generation(db, generation.cancel(db, actor, gid))


@router.get("/generations/{gid}/compare/{other}", tags=["generations"])
def compare(gid: str, other: str, db: Session = Depends(get_db), actor: Actor = Depends(get_actor)):
    return generation.compare(db, actor, gid, other)


@router.get("/projects/{pid}/assets", response_model=list[s.AssetOut], tags=["assets"])
def list_assets(pid: str, q: str = "", origin: str = "", model: str = "", favourite: bool = False,
                db: Session = Depends(get_db), actor: Actor = Depends(get_actor)):
    return assets.search(db, actor, pid, q, origin, model, favourite)


@router.post("/projects/{pid}/assets", response_model=s.AssetOut, status_code=201, tags=["assets"])
def upload(pid: str, file: UploadFile, db: Session = Depends(get_db), actor: Actor = Depends(get_actor)):
    data = file.file.read(get_settings().max_upload_mb * 1024 * 1024 + 1)
    return assets.upload(db, actor, pid, data, (file.filename or "Imported image").rsplit(".", 1)[0])


@router.patch("/assets/{aid}", response_model=s.AssetOut, tags=["assets"])
def patch_asset(aid: str, body: s.AssetPatch, db: Session = Depends(get_db), actor: Actor = Depends(get_actor)):
    row = assets.get_asset(db, actor, aid, "write")
    for key, value in body.model_dump(exclude_unset=True, exclude_none=True).items():
        setattr(row, key, value)
    return row


@router.delete("/assets/{aid}", status_code=204, tags=["assets"])
def delete_asset(aid: str, db: Session = Depends(get_db), actor: Actor = Depends(get_actor)):
    assets.delete(db, actor, aid)


@router.get("/assets/{aid}/file", tags=["assets"])
def asset_file(aid: str, thumb: bool = False, download: bool = False, db: Session = Depends(get_db), actor: Actor = Depends(get_actor)):
    row = assets.get_asset(db, actor, aid)
    path = assets.file_path(row, thumb)
    return FileResponse(
        path, media_type="image/webp" if thumb else row.mime, filename=f"lumenos-{row.id[:8]}{path.suffix}",
        content_disposition_type="attachment" if download else "inline",
        headers={"Cache-Control": "private, max-age=86400, immutable", "X-Content-Type-Options": "nosniff"},
    )


@router.get("/assets/{aid}/lineage", tags=["assets"])
def lineage(aid: str, db: Session = Depends(get_db), actor: Actor = Depends(get_actor)):
    return assets.lineage(db, actor, aid)


@router.get("/assets/{aid}/manifest", tags=["assets"])
def manifest(aid: str, db: Session = Depends(get_db), actor: Actor = Depends(get_actor)):
    return assets.manifest(db, actor, aid)


@router.post("/assets/{aid}/feedback", tags=["memory"])
def feedback(aid: str, body: s.FeedbackIn, db: Session = Depends(get_db), actor: Actor = Depends(get_actor)):
    out = context.give_feedback(db, actor, aid, body.verdict, body.aspect, body.note)
    return {**out, "proposal": out["proposal"] and s.ProposalOut.model_validate(out["proposal"])}


@router.get("/projects/{pid}/memory", tags=["memory"])
def memory(pid: str, db: Session = Depends(get_db), actor: Actor = Depends(get_actor)):
    out = context.list_memory(db, actor, pid)
    return {
        "proposals": [s.ProposalOut.model_validate(p) for p in out["proposals"]],
        "approved": [s.ItemOut.model_validate(i) for i in out["approved"]], "stale": out["stale"],
    }


@router.post("/memory/{mid}/decision", response_model=s.ProposalOut, tags=["memory"])
def decide(mid: str, body: s.DecisionIn, db: Session = Depends(get_db), actor: Actor = Depends(get_actor)):
    return context.decide(db, actor, mid, body.approve, body.text)


@router.delete("/projects/{pid}/memory", tags=["memory"])
def reset_memory(pid: str, db: Session = Depends(get_db), actor: Actor = Depends(get_actor)):
    return {"removed": context.reset_memory(db, actor, pid)}


@router.get("/projects/{pid}/usage", tags=["usage"])
def usage(pid: str, db: Session = Depends(get_db), actor: Actor = Depends(get_actor)):
    return generation.usage(db, actor, pid)


@router.get("/projects/{pid}/activity", tags=["usage"])
def activity(pid: str, db: Session = Depends(get_db), actor: Actor = Depends(get_actor)):
    accounts.get_project(db, actor, pid)
    rows = db.scalars(select(AuditEvent).where(AuditEvent.project_id == pid).order_by(AuditEvent.created_at.desc()).limit(50))
    return [{"id": e.id, "at": e.created_at, "actor": e.actor, "action": e.action, "data": e.data} for e in rows]


@router.get("/tokens", response_model=list[s.TokenOut], tags=["auth"])
def tokens(db: Session = Depends(get_db), actor: Actor = Depends(get_actor)):
    return list(db.scalars(select(AuthToken).where(AuthToken.user_id == actor.user.id, AuthToken.kind == "api")))


@router.post("/tokens", status_code=201, tags=["auth"])
def create_token(body: s.TokenIn, db: Session = Depends(get_db), actor: Actor = Depends(get_actor)):
    token, row = accounts.create_api_token(db, actor, body.name, body.scopes, body.project_ids)
    return {"token": token, "info": s.TokenOut.model_validate(row)}


@router.delete("/tokens/{tid}", status_code=204, tags=["auth"])
def delete_token(tid: str, db: Session = Depends(get_db), actor: Actor = Depends(get_actor)):
    row = db.get(AuthToken, tid)
    if row and row.user_id == actor.user.id and row.kind == "api":
        db.delete(row)
        accounts.audit(db, actor, "token.delete", name=row.name)
