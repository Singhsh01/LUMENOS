from datetime import datetime
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, StringConstraints

Text = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1)]
Short = Annotated[Text, Field(max_length=160)]


class Out(BaseModel):
    model_config = ConfigDict(from_attributes=True)


class RegisterIn(BaseModel):
    email: Annotated[Text, Field(max_length=254, pattern=r"^[^@\s]+@[^@\s]+$")]
    name: Annotated[Text, Field(max_length=120)]
    password: Annotated[str, Field(min_length=10, max_length=200)]


class LoginIn(BaseModel):
    email: Annotated[Text, Field(max_length=254)]
    password: Annotated[str, Field(max_length=200)]


class UserOut(Out):
    id: str
    email: str
    name: str


class ProjectIn(BaseModel):
    name: Short
    description: Annotated[str, Field(max_length=4000)] = ""
    budget_usd: Annotated[float, Field(ge=0, le=100_000)] | None = None


class ProjectPatch(BaseModel):
    name: Short | None = None
    description: Annotated[str, Field(max_length=4000)] | None = None
    budget_usd: Annotated[float, Field(ge=0, le=100_000)] | None = None
    approval_threshold_usd: Annotated[float, Field(ge=0, le=1000)] | None = None


class ProjectOut(Out):
    id: str
    name: str
    description: str
    budget_usd: float | None
    approval_threshold_usd: float
    is_demo: bool
    created_at: datetime


class ItemIn(BaseModel):
    kind: str
    title: Short
    body: Annotated[Text, Field(max_length=8000)]
    pinned: bool = False


class ItemPatch(BaseModel):
    kind: str | None = None
    title: Short | None = None
    body: Annotated[Text, Field(max_length=8000)] | None = None
    pinned: bool | None = None
    excluded: bool | None = None


class ItemOut(Out):
    id: str
    kind: str
    title: str
    body: str
    authority: str
    pinned: bool
    excluded: bool
    version: int
    history: list
    updated_at: datetime


class CompileIn(BaseModel):
    prompt: Annotated[str, Field(max_length=8000)] = ""
    strategy: str = "task"
    budget: Annotated[int, Field(ge=50, le=4000)] = 600


class PlanIn(BaseModel):
    prompt: Annotated[Text, Field(max_length=8000)]
    provider: str
    model: str
    params: dict = {}
    reference_ids: Annotated[list[str], Field(max_length=14)] = []
    context_mode: Literal["assembled", "none"] = "assembled"
    strategy: str = "task"
    budget: Annotated[int, Field(ge=50, le=4000)] = 600


class GenerateIn(PlanIn):
    parent_id: str | None = None
    compare_bare: bool = False
    approved: bool = False


class AssetOut(Out):
    id: str
    project_id: str
    generation_id: str | None
    origin: str
    title: str
    mime: str
    width: int
    height: int
    bytes: int
    favourite: bool
    tags: list
    palette: list
    created_at: datetime


class GenerationOut(Out):
    id: str
    project_id: str
    parent_id: str | None
    group_id: str | None
    package_id: str | None
    prompt: str
    final_prompt: str
    context_mode: str
    provider: str
    model: str
    params: dict
    reference_ids: list
    status: str
    cancel_requested: bool
    error_code: str | None
    error_message: str | None
    estimated_cost_usd: float | None
    actual_cost_usd: float | None
    created_at: datetime
    started_at: datetime | None
    finished_at: datetime | None
    outputs: list[AssetOut] = []


class AssetPatch(BaseModel):
    title: Short | None = None
    favourite: bool | None = None
    tags: Annotated[list[Annotated[Text, Field(max_length=40)]], Field(max_length=20)] | None = None


class FeedbackIn(BaseModel):
    verdict: Literal["accept", "reject"]
    aspect: str = "overall"
    note: Annotated[str, Field(max_length=500)] = ""


class ProposalOut(Out):
    id: str
    kind: str
    text: str
    evidence: list
    status: str
    created_at: datetime


class DecisionIn(BaseModel):
    approve: bool
    text: Annotated[str, Field(max_length=2000)] | None = None


class RouteIn(BaseModel):
    mode: str = "balanced"
    aspect_ratio: str | None = None
    references: Annotated[int, Field(ge=0, le=14)] = 0
    needs_seed: bool = False
    max_cost: Annotated[float, Field(ge=0)] | None = None


class KeyIn(BaseModel):
    key: Annotated[Text, Field(min_length=8, max_length=400)]


class TokenIn(BaseModel):
    name: Annotated[Text, Field(max_length=120)]
    scopes: list[str] = ["read"]
    project_ids: list[str] = []


class TokenOut(Out):
    id: str
    name: str
    scopes: list
    project_ids: list
    created_at: datetime
    last_used_at: datetime | None
