"""Small Python client for the LUMENOS REST API.

    from lumenos_sdk import Lumenos

    studio = Lumenos("http://localhost:8400", token="lma_...")
    project = studio.create_project("Poster series")
    studio.add_context(project["id"], "style", "Look", "Risograph print, two inks.")
    done = studio.generate(project["id"], "A lighthouse", provider="gemini", model="gemini-3.1-flash-image")
    studio.download(done["outputs"][0]["id"], "lighthouse.png")
"""

import time
import uuid
from pathlib import Path

import httpx

__all__ = ["Lumenos", "LumenosAPIError"]


class LumenosAPIError(Exception):
    def __init__(self, status: int, code: str, message: str):
        super().__init__(message)
        self.status, self.code, self.message = status, code, message


class Lumenos:
    def __init__(self, base_url: str, token: str, *, transport: httpx.BaseTransport | None = None):
        self._http = httpx.Client(
            base_url=f"{base_url.rstrip('/')}/api/v1", headers={"Authorization": f"Bearer {token}"}, timeout=30, transport=transport
        )

    def _call(self, method: str, path: str, **kw) -> httpx.Response:
        response = self._http.request(method, path, **kw)
        if response.is_error:
            try:
                error = response.json().get("error") or {}
            except ValueError:
                error = {}
            raise LumenosAPIError(response.status_code, error.get("code", "http_error"), error.get("message", response.text[:300]))
        return response

    def projects(self) -> list[dict]:
        return self._call("GET", "/projects").json()

    def create_project(self, name: str, description: str = "", budget_usd: float | None = None) -> dict:
        return self._call("POST", "/projects", json={"name": name, "description": description, "budget_usd": budget_usd}).json()

    def context(self, project_id: str) -> list[dict]:
        return self._call("GET", f"/projects/{project_id}/context").json()

    def add_context(self, project_id: str, kind: str, title: str, body: str, pinned: bool = False) -> dict:
        body_ = {"kind": kind, "title": title, "body": body, "pinned": pinned}
        return self._call("POST", f"/projects/{project_id}/context", json=body_).json()

    def compile(self, project_id: str, prompt: str, strategy: str = "task", budget: int = 600) -> dict:
        return self._call("POST", f"/projects/{project_id}/context/compile", json={"prompt": prompt, "strategy": strategy, "budget": budget}).json()

    def plan(self, project_id: str, prompt: str, provider: str, model: str, **options) -> dict:
        """What would be sent and what it would cost. Sends nothing."""
        return self._call("POST", f"/projects/{project_id}/plan", json={"prompt": prompt, "provider": provider, "model": model, **options}).json()

    def submit(self, project_id: str, prompt: str, provider: str, model: str, *, idempotency_key: str | None = None, **options) -> list[dict]:
        """Queue a generation. Pass the same idempotency_key when you repeat a call after a network error."""
        return self._call(
            "POST", f"/projects/{project_id}/generations", headers={"Idempotency-Key": idempotency_key or uuid.uuid4().hex},
            json={"prompt": prompt, "provider": provider, "model": model, **options},
        ).json()

    def generation(self, generation_id: str) -> dict:
        return self._call("GET", f"/generations/{generation_id}").json()

    def generate(self, project_id: str, prompt: str, provider: str, model: str, *, timeout: float = 300, **options) -> dict:
        """Submit and wait. Raises when the generation does not succeed."""
        job = self.submit(project_id, prompt, provider, model, **options)[0]
        deadline = time.monotonic() + timeout
        while job["status"] in ("queued", "running"):
            if time.monotonic() > deadline:
                raise TimeoutError(f"Generation {job['id']} is still {job['status']}.")
            time.sleep(1)
            job = self.generation(job["id"])
        if job["status"] != "succeeded":
            raise LumenosAPIError(0, job["error_code"] or job["status"], job["error_message"] or f"The generation {job['status']}.")
        return job

    def assets(self, project_id: str, query: str = "") -> list[dict]:
        return self._call("GET", f"/projects/{project_id}/assets", params={"q": query}).json()

    def manifest(self, asset_id: str) -> dict:
        return self._call("GET", f"/assets/{asset_id}/manifest").json()

    def download(self, asset_id: str, path: str | Path) -> Path:
        path = Path(path)
        path.write_bytes(self._call("GET", f"/assets/{asset_id}/file").content)
        return path
