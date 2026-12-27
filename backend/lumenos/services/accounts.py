from dataclasses import dataclass
from datetime import timedelta

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from ..config import get_settings
from ..errors import Conflict, Forbidden, NotFound, Unauthorized
from ..models import AuditEvent, AuthToken, Credential, Project, User, now
from ..providers.base import ProviderError
from ..providers.registry import adapters
from ..security import decrypt, encrypt, hash_password, hash_token, new_token, verify_password

SCOPES = ("read", "write", "generate")
_DUMMY = hash_password("timing-equaliser")


@dataclass
class Actor:
    """Who is acting, through which door, and what that door allows. Every service call takes one."""

    user: User
    channel: str = "web"
    scopes: tuple[str, ...] = SCOPES
    project_ids: tuple[str, ...] = ()

    def need(self, scope: str) -> None:
        if scope not in self.scopes:
            raise Forbidden(f"This token does not have the {scope} permission.")


def audit(db: Session, actor: Actor, action: str, project_id: str | None = None, **data) -> None:
    db.add(AuditEvent(user_id=actor.user.id, project_id=project_id, actor=actor.channel, action=action, data=data))


def register(db: Session, email: str, name: str, password: str, *, force: bool = False) -> User:
    if not force and not get_settings().allow_registration:
        raise Forbidden("Registration is turned off on this server.")
    email = email.strip().lower()
    if db.scalar(select(User).where(User.email == email)):
        raise Conflict("An account with this email already exists. Sign in instead.")
    user = User(email=email, name=name.strip(), password_hash=hash_password(password))
    db.add(user)
    db.flush()
    return user


def login(db: Session, email: str, password: str) -> User:
    user = db.scalar(select(User).where(User.email == email.strip().lower()))
    # Hash either way, so response time does not reveal which emails have accounts.
    if not verify_password(password, user.password_hash if user else _DUMMY) or not user:
        raise Unauthorized("Email or password is wrong.")
    return user


def open_session(db: Session, user: User) -> str:
    token, digest = new_token("lms")
    expires = now() + timedelta(days=get_settings().session_days)
    db.add(AuthToken(user_id=user.id, kind="session", token_hash=digest, scopes=list(SCOPES), expires_at=expires))
    return token


def create_api_token(db: Session, actor: Actor, name: str, scopes: list[str], project_ids: list[str]) -> tuple[str, AuthToken]:
    if actor.channel in ("api", "mcp"):
        raise Forbidden("Tokens can only be created from the web app or the CLI.")
    if not scopes or set(scopes) - set(SCOPES):
        raise Conflict(f"Choose one or more of: {', '.join(SCOPES)}.")
    for pid in project_ids:
        get_project(db, actor, pid)
    token, digest = new_token("lma")
    row = AuthToken(user_id=actor.user.id, kind="api", name=name, token_hash=digest, scopes=scopes, project_ids=project_ids)
    db.add(row)
    db.flush()
    audit(db, actor, "token.create", name=name, scopes=scopes)
    return token, row


def authenticate(db: Session, token: str, kind: str, channel: str) -> Actor:
    row = db.scalar(select(AuthToken).where(AuthToken.token_hash == hash_token(token), AuthToken.kind == kind))
    if not row or (row.expires_at and row.expires_at < now()):
        raise Unauthorized("Your session has ended. Sign in again." if kind == "session" else "This API token is not valid.")
    if not row.last_used_at or now() - row.last_used_at > timedelta(minutes=5):
        row.last_used_at = now()
    return Actor(db.get(User, row.user_id), channel, tuple(row.scopes), tuple(row.project_ids))


# Projects

def list_projects(db: Session, actor: Actor) -> list[Project]:
    actor.need("read")
    query = select(Project).where(Project.owner_id == actor.user.id).order_by(Project.created_at.desc())
    if actor.project_ids:
        query = query.where(Project.id.in_(actor.project_ids))
    return list(db.scalars(query))


def get_project(db: Session, actor: Actor, project_id: str, scope: str = "read") -> Project:
    actor.need(scope)
    project = db.get(Project, project_id)
    # The same answer for missing and forbidden, so ids cannot be probed.
    if not project or project.owner_id != actor.user.id or (actor.project_ids and project.id not in actor.project_ids):
        raise NotFound("Project not found.")
    return project


def create_project(db: Session, actor: Actor, name: str, description: str = "", budget_usd: float | None = None, **kw) -> Project:
    actor.need("write")
    if actor.project_ids:
        raise Forbidden("A token limited to certain projects cannot create new ones.")
    project = Project(owner_id=actor.user.id, name=name.strip(), description=description.strip(), budget_usd=budget_usd, **kw)
    db.add(project)
    db.flush()
    audit(db, actor, "project.create", project.id, name=project.name)
    return project


# Provider credentials

def provider_status(db: Session, actor: Actor) -> list[dict]:
    rows = {c.provider: c for c in db.scalars(select(Credential).where(Credential.user_id == actor.user.id))}
    out = []
    for adapter in adapters().values():
        row = rows.get(adapter.id)
        out.append(
            {
                "id": adapter.id, "name": adapter.name, "needs_key": adapter.needs_key, "key_url": adapter.key_url,
                "is_fixture": all(m.is_fixture for m in adapter.models()), "configured": bool(row) or not adapter.needs_key,
                "status": row.status if row else ("ready" if not adapter.needs_key else "missing"),
                "hint": row.hint if row else None, "checked_at": row.checked_at if row else None,
            }
        )
    return out


def save_credential(db: Session, actor: Actor, provider: str, key: str) -> dict:
    """Check the key with the provider, then store it encrypted. A refused key is not stored."""
    if actor.channel in ("api", "mcp"):
        raise Forbidden("Provider keys can only be managed from the web app or the CLI.")
    adapter = adapters().get(provider)
    if not adapter or not adapter.needs_key:
        raise NotFound("This provider does not take a key.")
    key, status, message = key.strip(), "valid", f"{adapter.name} accepted the key."
    try:
        adapter.validate_key(key)
    except ProviderError as exc:
        if exc.code == "invalid_credentials":
            raise Conflict(f"{adapter.name} did not accept this key, so it was not saved.") from exc
        status, message = "unverified", f"Saved, but {adapter.name} could not confirm it: {exc.message}"
    row = db.scalar(select(Credential).where(Credential.user_id == actor.user.id, Credential.provider == provider))
    if not row:
        row = Credential(user_id=actor.user.id, provider=provider)
        db.add(row)
    row.ciphertext, row.hint, row.status, row.checked_at = encrypt(key), key[-4:], status, now()
    audit(db, actor, "credential.save", provider=provider, status=status)
    return {"status": status, "message": message}


def delete_credential(db: Session, actor: Actor, provider: str) -> None:
    if actor.channel in ("api", "mcp"):
        raise Forbidden("Provider keys can only be managed from the web app or the CLI.")
    row = db.scalar(select(Credential).where(Credential.user_id == actor.user.id, Credential.provider == provider))
    if row:
        db.delete(row)
        audit(db, actor, "credential.delete", provider=provider)


def provider_key(db: Session, user_id: str, provider: str) -> str | None:
    row = db.scalar(select(Credential).where(Credential.user_id == user_id, Credential.provider == provider))
    return decrypt(row.ciphertext) if row else None


def is_first_user(db: Session) -> bool:
    return not db.scalar(select(func.count()).select_from(User))
