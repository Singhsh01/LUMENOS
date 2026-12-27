import io
import threading
import zipfile
from datetime import timedelta

import pytest
from conftest import FIXTURE, generate, sign_up
from PIL import Image
from sqlalchemy import select

from lumenos.config import get_settings
from lumenos.db import session_scope
from lumenos.models import Credential, Generation, User, now
from lumenos.providers.base import Model, ProviderAdapter, ProviderError, Result
from lumenos.providers.fixture import FixtureAdapter
from lumenos.security import encrypt
from lumenos.services import generation as jobs
from lumenos.worker import drain


def png(size=(40, 30), fmt="PNG"):
    out = io.BytesIO()
    Image.new("RGB", size, (200, 120, 40)).save(out, fmt)
    return out.getvalue()


@pytest.fixture
def paid(monkeypatch, client):
    """A priced, scriptable provider. steps holds what each call returns or raises."""

    class Paid(ProviderAdapter):
        id, name, resumable, steps, calls = "paid", "Paid", True, [], []

        def models(self):
            shared = dict(provider="paid", summary="", aspect_ratios=("1:1",), params={}, max_references=1)
            return [Model(id="m", name="M", prices={"any": 0.05}, **shared), Model(id="dear", name="Dear", prices={"any": 0.5}, **shared),
                    Model(id="unpriced", name="Unpriced", **shared)]

        def _next(self, what):
            self.calls.append(what)
            step = self.steps.pop(0) if self.steps else Result(images=[png()])
            if isinstance(step, Exception):
                raise step
            return step

        def submit(self, key, request):
            return self._next("submit")

        def poll(self, key, task):
            return self._next("poll")

    a = Paid()
    a.steps, a.calls = [], []
    for module in ("providers.registry", "services.accounts"):
        monkeypatch.setattr(f"lumenos.{module}.adapters", lambda: {"paid": a, "fixture": FixtureAdapter()})
    with session_scope() as db:
        db.add(Credential(user_id=db.scalar(select(User.id)), provider="paid", ciphertext=encrypt("secret-key"), hint="-key", status="valid"))
    return a


def run_paid(client, pid, model="m", **kw):
    return generate(client, pid, provider="paid", model=model, **kw)


def status(client, gid):
    return client.get(f"/api/v1/generations/{gid}").json()


# Accounts and isolation

def test_everything_needs_a_session(client, project):
    client.cookies.clear()
    for path in ("/me", "/projects", f"/projects/{project}/context", "/models", "/tokens"):
        assert client.get(f"/api/v1{path}").status_code == 401


def test_login_errors_do_not_reveal_accounts(client):
    a = client.post("/api/v1/auth/login", json={"email": "mira@example.com", "password": "wrong"})
    b = client.post("/api/v1/auth/login", json={"email": "nobody@example.com", "password": "wrong"})
    assert a.status_code == b.status_code == 401 and a.json() == b.json()


def test_login_is_rate_limited(client):
    codes = [client.post("/api/v1/auth/login", json={"email": "x@example.com", "password": "wrong"}).status_code for _ in range(11)]
    assert codes[-1] == 429


def test_other_users_see_nothing(client, project):
    gid = generate(client, project).json()[0]["id"]
    drain()
    aid = status(client, gid)["outputs"][0]["id"]
    item = client.get(f"/api/v1/projects/{project}/context").json()[0]["id"]
    other = sign_up("other@example.com")
    for path in (f"projects/{project}", f"projects/{project}/assets", f"generations/{gid}", f"assets/{aid}/file", f"assets/{aid}/manifest",
                 f"assets/{aid}/lineage", f"projects/{project}/export", f"projects/{project}/usage"):
        assert other.get(f"/api/v1/{path}").status_code == 404, path
    assert other.patch(f"/api/v1/context/{item}", json={"body": "x"}).status_code == 404
    assert other.delete(f"/api/v1/assets/{aid}").status_code == 404
    assert generate(other, project).status_code == 404


def test_cross_site_writes_are_refused(client, project):
    r = client.post("/api/v1/projects", json={"name": "x"}, headers={"Origin": "https://evil.test"})
    assert r.status_code == 403
    assert client.post("/api/v1/projects", json={"name": "x"}, headers={"Origin": "http://localhost:3100"}).status_code == 201


def test_token_scopes_and_project_list(client, project):
    second = client.post("/api/v1/projects", json={"name": "Second"}).json()["id"]
    token = client.post("/api/v1/tokens", json={"name": "agent", "scopes": ["read"], "project_ids": [project]}).json()["token"]
    client.cookies.clear()
    h = {"Authorization": f"Bearer {token}"}
    assert [p["id"] for p in client.get("/api/v1/projects", headers=h).json()] == [project]
    assert client.get(f"/api/v1/projects/{second}", headers=h).status_code == 404
    assert client.post(f"/api/v1/projects/{project}/context", headers=h, json={"kind": "note", "title": "a", "body": "b"}).status_code == 403
    assert client.post(f"/api/v1/projects/{project}/generations", headers={**h, "Idempotency-Key": "k"}, json={"prompt": "x", **FIXTURE}).status_code == 403
    assert client.post("/api/v1/tokens", headers=h, json={"name": "x", "scopes": ["generate"]}).status_code == 403
    assert client.put("/api/v1/providers/openai/key", headers=h, json={"key": "sk-1234567890"}).status_code == 403


# Provider keys

def test_refused_key_is_not_stored_and_saved_key_is_encrypted(client, monkeypatch):
    from lumenos.providers.openai import OpenAIAdapter

    def refuse(self, key):
        raise ProviderError("invalid_credentials", "no")

    monkeypatch.setattr(OpenAIAdapter, "validate_key", refuse)
    assert client.put("/api/v1/providers/openai/key", json={"key": "sk-wrong-key"}).status_code == 409
    monkeypatch.setattr(OpenAIAdapter, "validate_key", lambda self, key: None)
    assert client.put("/api/v1/providers/openai/key", json={"key": "sk-right-key-9876"}).json()["status"] == "valid"
    listed = client.get("/api/v1/providers").text
    assert "sk-right" not in listed and "9876" in listed
    with session_scope() as db:
        assert "sk-right" not in db.scalar(select(Credential.ciphertext))


# Generation

def test_generation_end_to_end_with_provenance(client, project):
    r = generate(client, project, "Mira in the foundry, low light", params={"aspect_ratio": "16:9", "seed": 4})
    assert r.status_code == 202 and r.json()[0]["status"] == "queued"
    drain()
    g = status(client, r.json()[0]["id"])
    assert g["status"] == "succeeded" and g["outputs"][0]["origin"] == "fixture"
    aid = g["outputs"][0]["id"]
    m = client.get(f"/api/v1/assets/{aid}/manifest").json()
    assert m["generation"]["params"]["seed"] == 4 and "Test fixture" in m["reproducibility"]
    assert "Mira" in {e["title"] for e in m["context_package"]["included"]}
    assert m["generation"]["final_prompt"] == m["context_package"]["final_prompt"]
    image = client.get(f"/api/v1/assets/{aid}/file")
    assert image.headers["content-type"] == "image/png" and Image.open(io.BytesIO(image.content)).size == (1344, 752)
    thumb = client.get(f"/api/v1/assets/{aid}/file?thumb=true")
    assert max(Image.open(io.BytesIO(thumb.content)).size) == 640
    lineage = client.get(f"/api/v1/assets/{aid}/lineage").json()
    assert {"asset", "generation", "context"} == {n["type"] for n in lineage["nodes"]}


def test_compare_pair_changes_only_context(client, project):
    a, b = generate(client, project, compare_bare=True).json()
    assert {a["context_mode"], b["context_mode"]} == {"assembled", "none"} and a["group_id"] == b["group_id"]
    c = client.get(f"/api/v1/generations/{a['id']}/compare/{b['id']}").json()
    assert list(c["changed"]) == ["context_mode"] and c["controlled"]


def test_revision_is_linked_and_foreign_parent_refused(client, project):
    a = generate(client, project).json()[0]["id"]
    b = generate(client, project, "Another", parent_id=a).json()[0]
    assert b["parent_id"] == a
    second = client.post("/api/v1/projects", json={"name": "Second"}).json()["id"]
    assert generate(client, second, parent_id=a).status_code == 404


def test_repeat_with_same_key_is_one_job(client, project, paid):
    a = run_paid(client, project, key="same").json()
    assert run_paid(client, project, key="same").json()[0]["id"] == a[0]["id"]
    assert run_paid(client, project, key="same", prompt="Different").status_code == 409
    drain()
    assert paid.calls == ["submit"]


def test_costly_and_unpriced_runs_need_approval(client, paid):
    pid = client.post("/api/v1/projects", json={"name": "No budget"}).json()["id"]
    for model in ("dear", "unpriced"):
        r = run_paid(client, pid, model)
        assert r.status_code == 409 and r.json()["error"]["code"] == "approval_required"
        assert run_paid(client, pid, model, approved=True).status_code == 202


def test_budget_counts_jobs_in_flight(client, paid):
    pid = client.post("/api/v1/projects", json={"name": "Tight", "budget_usd": 0.12}).json()["id"]
    assert [run_paid(client, pid).status_code for _ in range(3)] == [202, 202, 402]
    assert run_paid(client, pid, "unpriced", approved=True).status_code == 402


def test_budget_holds_under_parallel_requests(client, paid):
    pid = client.post("/api/v1/projects", json={"name": "Race", "budget_usd": 0.12}).json()["id"]
    codes = []
    threads = [threading.Thread(target=lambda: codes.append(run_paid(client, pid).status_code)) for _ in range(6)]
    [t.start() for t in threads]
    [t.join() for t in threads]
    assert sorted(codes) == [202, 202, 402, 402, 402, 402]


def test_safe_failures_retry_and_ambiguous_ones_do_not(client, project, paid, monkeypatch):
    monkeypatch.setattr(jobs, "timedelta", lambda seconds: timedelta(seconds=0 if seconds < 61 else seconds))
    paid.steps = [ProviderError("rate_limited", "slow", retryable=True), Result(images=[png()])]
    gid = run_paid(client, project).json()[0]["id"]
    drain()
    assert status(client, gid)["status"] == "succeeded" and paid.calls == ["submit", "submit"]
    paid.steps, paid.calls = [ProviderError("timeout", "maybe billed")], []
    gid = run_paid(client, project).json()[0]["id"]
    drain()
    assert status(client, gid)["status"] == "interrupted" and paid.calls == ["submit"]


def test_restart_resumes_a_paid_task_but_never_repeats_a_call(client, project, paid):
    paid.steps = [Result(task="t1")]
    gid = run_paid(client, project).json()[0]["id"]
    jobs.run(jobs.claim())
    lost = run_paid(client, project, prompt="Second").json()[0]["id"]
    with session_scope() as db:
        for row in db.scalars(select(Generation)):  # both workers died mid-step
            row.status, row.lease_until = "running", now() - timedelta(seconds=1)
    assert jobs.recover() == 2
    drain()
    assert status(client, gid)["status"] == "succeeded" and paid.calls == ["submit", "poll"]
    assert status(client, lost)["status"] == "interrupted"


def test_one_job_is_claimed_once(client, project):
    generate(client, project)
    won = []
    threads = [threading.Thread(target=lambda: won.append(jobs.claim())) for _ in range(5)]
    [t.start() for t in threads]
    [t.join() for t in threads]
    assert len([w for w in won if w]) == 1


def test_cancel(client, project, paid):
    gid = run_paid(client, project).json()[0]["id"]
    assert client.post(f"/api/v1/generations/{gid}/cancel").json()["status"] == "cancelled"
    drain()
    assert paid.calls == [] and client.post(f"/api/v1/generations/{gid}/cancel").status_code == 409


def test_garbage_from_a_provider_is_reported(client, project, paid):
    paid.steps = [Result(images=[b"<html>oops"])]
    gid = run_paid(client, project).json()[0]["id"]
    drain()
    g = status(client, gid)
    assert g["status"] == "interrupted" and g["outputs"] == [] and "not a readable" in g["error_message"]


def test_missing_key_is_explained(client, project):
    r = generate(client, project, provider="openai", model="gpt-image-2.6-flare")
    assert r.status_code == 400 and "API key" in r.json()["error"]["message"]


# Assets

@pytest.mark.parametrize("data", [b"", b"<svg onload=alert(1)>", b"GIF89a" + b"\0" * 50, png()[:60]])
def test_bad_uploads_are_refused(client, project, data):
    r = client.post(f"/api/v1/projects/{project}/assets", files={"file": ("a.png", data, "image/png")})
    assert r.status_code == 400


def test_upload_limits_and_safe_names(client, project, monkeypatch):
    r = client.post(f"/api/v1/projects/{project}/assets", files={"file": ("../../etc/passwd.png", png(), "image/png")})
    assert r.status_code == 201 and r.json()["origin"] == "imported"
    root = get_settings().asset_dir.resolve()
    assert all(root in p.resolve().parents for p in root.rglob("*"))
    monkeypatch.setattr(get_settings(), "max_image_megapixels", 0)
    assert client.post(f"/api/v1/projects/{project}/assets", files={"file": ("b.png", png(), "image/png")}).status_code == 400


def test_shared_file_survives_until_last_copy_is_deleted(client, project):
    a, b = (client.post(f"/api/v1/projects/{project}/assets", files={"file": ("a.png", png(), "image/png")}).json()["id"] for _ in range(2))
    client.delete(f"/api/v1/assets/{a}")
    assert client.get(f"/api/v1/assets/{b}/file").status_code == 200
    client.delete(f"/api/v1/assets/{b}")
    assert not list((get_settings().asset_dir / project).rglob("*.png"))


def test_search_and_export(client, project):
    generate(client, project, "A copper kettle")
    generate(client, project, "A wooden boat")
    drain()
    found = client.get(f"/api/v1/projects/{project}/assets", params={"q": "kettles"}).json()
    assert [a["title"] for a in found] == ["A copper kettle"]
    z = zipfile.ZipFile(io.BytesIO(client.get(f"/api/v1/projects/{project}/export").content))
    assert sum(n.startswith("manifests/") for n in z.namelist()) == 2 and "project.json" in z.namelist()


# Memory

def make_asset(client, project, prompt="The car, low golden light"):
    gid = generate(client, project, prompt).json()[0]["id"]
    drain()
    return status(client, gid)["outputs"][0]["id"]


def test_feedback_waits_for_approval_before_it_reaches_a_prompt(client, project):
    aid = make_asset(client, project)
    p = client.post(f"/api/v1/assets/{aid}/feedback", json={"verdict": "accept", "aspect": "lighting"}).json()["proposal"]
    assert p["text"] == "Prefer this lighting: low golden light."
    compiled = lambda: client.post(f"/api/v1/projects/{project}/context/compile", json={"prompt": "The car"}).json()["final_prompt"]  # noqa: E731
    assert "golden" not in compiled()
    assert client.post(f"/api/v1/memory/{p['id']}/decision", json={"approve": True}).json()["status"] == "approved"
    assert "golden" in compiled()
    assert client.post(f"/api/v1/memory/{p['id']}/decision", json={"approve": False}).status_code == 400


def test_rejected_memory_stays_rejected(client, project):
    aid = make_asset(client, project)
    say = lambda: client.post(f"/api/v1/assets/{aid}/feedback", json={"verdict": "reject", "note": "too empty"}).json()["proposal"]  # noqa: E731
    client.post(f"/api/v1/memory/{say()['id']}/decision", json={"approve": False})
    assert say() is None


def test_memory_goes_stale_when_the_user_changes_direction(client, project):
    aid = make_asset(client, project)
    p = client.post(f"/api/v1/assets/{aid}/feedback", json={"verdict": "accept", "aspect": "style", "note": "glossy paint"}).json()["proposal"]
    client.post(f"/api/v1/memory/{p['id']}/decision", json={"approve": True})
    assert client.get(f"/api/v1/projects/{project}/memory").json()["stale"] == {}
    client.post(f"/api/v1/projects/{project}/context", json={"kind": "style", "title": "New finish", "body": "Everything is matte now."})
    stale = client.get(f"/api/v1/projects/{project}/memory").json()["stale"]
    assert len(stale) == 1 and "New finish" in next(iter(stale.values()))
    assert client.delete(f"/api/v1/projects/{project}/memory").json()["removed"] >= 2


def test_editing_context_keeps_history(client, project):
    i = client.get(f"/api/v1/projects/{project}/context").json()[0]
    e = client.patch(f"/api/v1/context/{i['id']}", json={"body": "New"}).json()
    assert e["version"] == 2 and e["history"][0]["body"] == i["body"]
    assert client.patch(f"/api/v1/context/{i['id']}", json={"pinned": True}).json()["version"] == 2


# Router

def test_router_uses_real_history_and_never_recommends_a_fixture(client, project, paid):
    r = client.post(f"/api/v1/projects/{project}/route", json={"mode": "cost"}).json()
    assert r[0]["model"] == "m" and r[-1]["model"] == "fixture-card" and not r[-1]["eligible"]
    assert any("could not be verified" in t for row in r if row["model"] == "unpriced" for t in row["reasons"])
    gid = run_paid(client, project, "dear", approved=True).json()[0]["id"]
    drain()
    aid = status(client, gid)["outputs"][0]["id"]
    for _ in range(3):
        client.post(f"/api/v1/assets/{aid}/feedback", json={"verdict": "accept"})
    best = client.post(f"/api/v1/projects/{project}/route", json={"mode": "quality"}).json()[0]
    assert best["model"] == "dear" and "accepted 3 of 3" in " ".join(best["reasons"])
    blocked = client.post(f"/api/v1/projects/{project}/route", json={"needs_seed": True, "references": 5}).json()
    assert not any(x["eligible"] for x in blocked)
