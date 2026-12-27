"""Black Forest Labs FLUX.2. Contract and prices checked 2026-12-27 against docs.bfl.ai and bfl.ai/pricing.

Asynchronous: the returned polling URL is stored, so a restarted worker resumes the same paid task.
"""

import base64
from urllib.parse import urlparse

from .base import Model, ProviderAdapter, ProviderError, ProviderRequest, Result
from .http import MAX_IMAGE_BYTES, call, json_body

BASE = "https://api.bfl.ai/v1"
SIZES = {
    "1:1": (1024, 1024), "3:2": (1216, 816), "2:3": (816, 1216), "4:3": (1152, 864), "3:4": (864, 1152),
    "16:9": (1344, 752), "9:16": (752, 1344), "21:9": (1536, 656),
}
PARAMS = {
    "seed": {"type": "int", "min": 0, "max": 2**31 - 1, "default": None},
    "output_format": {"type": "choice", "options": ["png", "jpeg", "webp"], "default": "png"},
}
LIMITS = ("Sizes stay at or below about one megapixel so that the verified price applies.",
          "Reference images are billed on top of the estimate.")


def _trusted(url: str) -> str:
    """Only follow URLs on BFL's own domain, so a bad response cannot point the server at an internal host."""
    parsed = urlparse(url or "")
    host = parsed.hostname or ""
    if parsed.scheme != "https" or not (host == "bfl.ai" or host.endswith(".bfl.ai")):
        raise ProviderError("malformed_response", "FLUX returned a link outside its own domain; it was not followed.")
    return url


class BFLAdapter(ProviderAdapter):
    id, name, key_url, resumable = "bfl", "Black Forest Labs", "https://dashboard.bfl.ai", True

    def models(self):
        return [
            Model(
                id=mid, provider=self.id, name=name, summary=summary, aspect_ratios=tuple(SIZES), params=PARAMS,
                max_references=refs, prices={"any": price}, price_source="https://bfl.ai/pricing",
                price_checked="2026-12-27", limits=LIMITS,
            )
            for mid, name, summary, price, refs in (
                ("flux-2-pro", "FLUX.2 pro", "Production images with a reproducible seed", 0.03, 8),
                ("flux-2-max", "FLUX.2 max", "Highest FLUX fidelity", 0.07, 8),
            )
        ]

    def validate_key(self, key):
        call("GET", f"{BASE}/credits", headers={"x-key": key}, timeout=20)

    def submit(self, key: str, request: ProviderRequest) -> Result:
        width, height = SIZES[request.params["aspect_ratio"]]
        payload = {
            "prompt": request.prompt, "width": width, "height": height,
            "output_format": request.params["output_format"],
        }
        if request.params.get("seed") is not None:
            payload["seed"] = request.params["seed"]
        for n, ref in enumerate(request.references, 1):
            payload["input_image" if n == 1 else f"input_image_{n}"] = base64.b64encode(ref.data).decode()
        body = json_body(call("POST", f"{BASE}/{request.model.id}", headers={"x-key": key}, json=payload))
        task = _trusted(body.get("polling_url"))
        return Result(task=task, meta={"provider_id": body.get("id"), "credits": body.get("cost")})

    def poll(self, key: str, task: str) -> Result:
        body = json_body(call("GET", _trusted(task), headers={"x-key": key}, timeout=30))
        status = body.get("status")
        if status == "Ready":
            sample = _trusted((body.get("result") or {}).get("sample"))
            image = call("GET", sample, timeout=60).content
            if len(image) > MAX_IMAGE_BYTES:
                raise ProviderError("malformed_response", "FLUX returned a file that is too large.")
            return Result(images=[image], meta={"seed": (body.get("result") or {}).get("seed")})
        if status in ("Request Moderated", "Content Moderated"):
            raise ProviderError("moderated", "FLUX declined this request under its content policy.")
        if status in ("Error", "Failed", "Task not found"):
            raise ProviderError("provider_error", f"FLUX reported: {status}.")
        return Result(task=task)
