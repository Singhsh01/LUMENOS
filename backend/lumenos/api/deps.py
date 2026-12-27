from collections.abc import Iterator

from fastapi import Depends, Request
from sqlalchemy.orm import Session

from ..config import get_settings
from ..db import session_scope
from ..errors import Forbidden, Unauthorized
from ..services.accounts import Actor, authenticate

COOKIE = "lumenos_session"


def get_db() -> Iterator[Session]:
    with session_scope() as db:
        yield db


def get_actor(request: Request, db: Session = Depends(get_db)) -> Actor:
    header = request.headers.get("authorization", "")
    if header.lower().startswith("bearer "):
        return authenticate(db, header[7:].strip(), "api", "api")
    token = request.cookies.get(COOKIE)
    if not token:
        raise Unauthorized("Sign in to continue.")
    check_origin(request)
    return authenticate(db, token, "session", "web")


def check_origin(request: Request) -> None:
    """Cookies travel by themselves, so a write must come from our own pages. Backs up SameSite=Lax."""
    if request.method in ("GET", "HEAD", "OPTIONS"):
        return
    origin = request.headers.get("origin")
    if origin and origin.rstrip("/") != get_settings().web_origin.rstrip("/"):
        raise Forbidden("This request came from another site.")
