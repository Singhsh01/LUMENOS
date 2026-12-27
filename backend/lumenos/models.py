import uuid
from datetime import UTC, datetime

from sqlalchemy import (
    JSON,
    Boolean,
    DateTime,
    Float,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column
from sqlalchemy.types import TypeDecorator


def new_id() -> str:
    return uuid.uuid4().hex


def now() -> datetime:
    return datetime.now(UTC)


class UTCDateTime(TypeDecorator):
    """SQLite drops the time zone; put UTC back so both databases behave the same."""

    impl = DateTime(timezone=True)
    cache_ok = True

    def process_result_value(self, value, dialect):
        return value.replace(tzinfo=UTC) if value is not None and value.tzinfo is None else value


class Base(DeclarativeBase):
    type_annotation_map = {dict: JSON, list: JSON, datetime: UTCDateTime}


class Row:
    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=new_id)
    created_at: Mapped[datetime] = mapped_column(default=now)


def fk(target: str, ondelete: str = "CASCADE", **kw):
    return mapped_column(ForeignKey(target, ondelete=ondelete), index=True, **kw)


class User(Row, Base):
    __tablename__ = "users"
    email: Mapped[str] = mapped_column(String(254), unique=True)
    name: Mapped[str] = mapped_column(String(120))
    password_hash: Mapped[str] = mapped_column(String(300))


class AuthToken(Row, Base):
    """Browser sessions and API tokens. Only a SHA-256 of the token is stored."""

    __tablename__ = "auth_tokens"
    user_id: Mapped[str] = fk("users.id")
    kind: Mapped[str] = mapped_column(String(10))  # session | api
    name: Mapped[str] = mapped_column(String(120), default="")
    token_hash: Mapped[str] = mapped_column(String(64), unique=True)
    scopes: Mapped[list] = mapped_column(default=list)  # read | write | generate
    project_ids: Mapped[list] = mapped_column(default=list)  # empty = every project of the user
    expires_at: Mapped[datetime | None]
    last_used_at: Mapped[datetime | None]


class Credential(Row, Base):
    __tablename__ = "provider_credentials"
    __table_args__ = (UniqueConstraint("user_id", "provider"),)
    user_id: Mapped[str] = fk("users.id")
    provider: Mapped[str] = mapped_column(String(40))
    ciphertext: Mapped[str] = mapped_column(Text)
    hint: Mapped[str] = mapped_column(String(12))
    status: Mapped[str] = mapped_column(String(20), default="unverified")  # unverified | valid | invalid
    checked_at: Mapped[datetime | None]


class Project(Row, Base):
    __tablename__ = "projects"
    owner_id: Mapped[str] = fk("users.id")
    name: Mapped[str] = mapped_column(String(160))
    description: Mapped[str] = mapped_column(Text, default="")
    budget_usd: Mapped[float | None] = mapped_column(Float)
    approval_threshold_usd: Mapped[float] = mapped_column(Float, default=0.10)
    is_demo: Mapped[bool] = mapped_column(Boolean, default=False)


class ContextItem(Row, Base):
    __tablename__ = "context_items"
    project_id: Mapped[str] = fk("projects.id")
    kind: Mapped[str] = mapped_column(String(20))
    title: Mapped[str] = mapped_column(String(160))
    body: Mapped[str] = mapped_column(Text)
    # explicit: the user wrote it. approved: inferred, then accepted by the user.
    authority: Mapped[str] = mapped_column(String(12), default="explicit")
    pinned: Mapped[bool] = mapped_column(Boolean, default=False)
    excluded: Mapped[bool] = mapped_column(Boolean, default=False)
    version: Mapped[int] = mapped_column(Integer, default=1)
    history: Mapped[list] = mapped_column(default=list)
    updated_at: Mapped[datetime] = mapped_column(default=now)


class ContextPackage(Row, Base):
    """A frozen record of what was sent to a model, and what was left out and why."""

    __tablename__ = "context_packages"
    project_id: Mapped[str] = fk("projects.id")
    prompt: Mapped[str] = mapped_column(Text)
    final_prompt: Mapped[str] = mapped_column(Text)
    strategy: Mapped[str] = mapped_column(String(20))
    digest: Mapped[str] = mapped_column(String(64), index=True)
    data: Mapped[dict]


class Generation(Row, Base):
    """The request, its provenance and its job state in one durable row."""

    __tablename__ = "generations"
    __table_args__ = (
        UniqueConstraint("user_id", "idempotency_key"),
        Index("ix_generations_queue", "status", "available_at"),
    )
    project_id: Mapped[str] = fk("projects.id")
    user_id: Mapped[str] = fk("users.id")
    package_id: Mapped[str | None] = fk("context_packages.id", "SET NULL", nullable=True)
    parent_id: Mapped[str | None] = fk("generations.id", "SET NULL", nullable=True)
    group_id: Mapped[str | None] = mapped_column(String(32), index=True)
    idempotency_key: Mapped[str] = mapped_column(String(80))

    prompt: Mapped[str] = mapped_column(Text)
    final_prompt: Mapped[str] = mapped_column(Text)
    context_mode: Mapped[str] = mapped_column(String(12))  # assembled | none
    provider: Mapped[str] = mapped_column(String(40))
    model: Mapped[str] = mapped_column(String(120))
    params: Mapped[dict]
    reference_ids: Mapped[list] = mapped_column(default=list)

    # queued | running | succeeded | failed | cancelled | interrupted
    status: Mapped[str] = mapped_column(String(12), default="queued")
    attempts: Mapped[int] = mapped_column(Integer, default=0)
    available_at: Mapped[datetime] = mapped_column(default=now)
    lease_until: Mapped[datetime | None]
    cancel_requested: Mapped[bool] = mapped_column(Boolean, default=False)
    provider_task: Mapped[str | None] = mapped_column(Text)
    error_code: Mapped[str | None] = mapped_column(String(40))
    error_message: Mapped[str | None] = mapped_column(Text)
    response_meta: Mapped[dict] = mapped_column(default=dict)

    estimated_cost_usd: Mapped[float | None] = mapped_column(Float)
    actual_cost_usd: Mapped[float | None] = mapped_column(Float)
    started_at: Mapped[datetime | None]
    finished_at: Mapped[datetime | None]


class Asset(Row, Base):
    __tablename__ = "assets"
    project_id: Mapped[str] = fk("projects.id")
    generation_id: Mapped[str | None] = fk("generations.id", "SET NULL", nullable=True)
    origin: Mapped[str] = mapped_column(String(10))  # generated | imported | fixture
    title: Mapped[str] = mapped_column(String(200))
    sha256: Mapped[str] = mapped_column(String(64), index=True)
    mime: Mapped[str] = mapped_column(String(40))
    width: Mapped[int] = mapped_column(Integer)
    height: Mapped[int] = mapped_column(Integer)
    bytes: Mapped[int] = mapped_column(Integer)
    storage_key: Mapped[str] = mapped_column(String(200))
    favourite: Mapped[bool] = mapped_column(Boolean, default=False)
    tags: Mapped[list] = mapped_column(default=list)
    palette: Mapped[list] = mapped_column(default=list)


class Relation(Row, Base):
    """Edges of the creative graph. verified=False marks anything a machine only suspects."""

    __tablename__ = "relations"
    __table_args__ = (Index("ix_relations_src", "src_id"), Index("ix_relations_dst", "dst_id"))
    project_id: Mapped[str] = fk("projects.id")
    src_type: Mapped[str] = mapped_column(String(16))
    src_id: Mapped[str] = mapped_column(String(32))
    rel: Mapped[str] = mapped_column(String(24))
    dst_type: Mapped[str] = mapped_column(String(16))
    dst_id: Mapped[str] = mapped_column(String(32))
    verified: Mapped[bool] = mapped_column(Boolean, default=True)


class Feedback(Row, Base):
    __tablename__ = "feedback"
    project_id: Mapped[str] = fk("projects.id")
    asset_id: Mapped[str] = fk("assets.id")
    verdict: Mapped[str] = mapped_column(String(8))  # accept | reject
    aspect: Mapped[str] = mapped_column(String(20), default="overall")
    note: Mapped[str] = mapped_column(Text, default="")


class MemoryProposal(Row, Base):
    """An inferred preference. It never reaches a model until the user approves it."""

    __tablename__ = "memory_proposals"
    project_id: Mapped[str] = fk("projects.id")
    kind: Mapped[str] = mapped_column(String(20))
    text: Mapped[str] = mapped_column(Text)
    evidence: Mapped[list] = mapped_column(default=list)
    status: Mapped[str] = mapped_column(String(10), default="proposed")  # proposed | approved | rejected
    item_id: Mapped[str | None] = fk("context_items.id", "SET NULL", nullable=True)


class AuditEvent(Row, Base):
    __tablename__ = "audit_events"
    user_id: Mapped[str] = fk("users.id")
    project_id: Mapped[str | None] = mapped_column(String(32), index=True)
    actor: Mapped[str] = mapped_column(String(20), default="web")  # web | api | mcp | cli | system
    action: Mapped[str] = mapped_column(String(60))
    data: Mapped[dict] = mapped_column(default=dict)
