"""Google Gemini API, generateContent. Contract and prices checked 2026-12-27 against ai.google.dev."""

import base64
import binascii

from .base import Model, ProviderAdapter, ProviderError, ProviderRequest, Result
from .http import call, json_body

BASE = "https://generativelanguage.googleapis.com/v1beta"
RATIOS = ("1:1", "3:2", "2:3", "4:3", "3:4", "4:5", "5:4", "16:9", "9:16", "21:9")
SIZE = {"type": "choice", "options": ["1K", "2K", "4K"], "default": "1K"}
PRICING = "https://ai.google.dev/gemini-api/docs/pricing"
LIMITS = ("No seed, so results cannot be reproduced exactly.", "Every image carries Google's SynthID watermark.")


class GeminiAdapter(ProviderAdapter):
    id, name, key_url = "gemini", "Google Gemini", "https://aistudio.google.com/apikey"

    def models(self):
        shared = dict(provider=self.id, aspect_ratios=RATIOS, params={"image_size": SIZE}, limits=LIMITS,
                      price_param="image_size", price_source=PRICING, price_checked="2026-12-27")
        return [
            Model(id="gemini-3.1-flash-image", name="Nano Banana 2", max_references=8,
                  summary="Generalist with strong multi-reference handling",
                  prices={"1K": 0.067, "2K": 0.101, "4K": 0.151}, **shared),
            Model(id="gemini-3-pro-image", name="Nano Banana Pro", max_references=8,
                  summary="Complex scenes and accurate text",
                  prices={"1K": 0.134, "2K": 0.134, "4K": 0.24}, **shared),
            Model(id="gemini-nano-banana-3", name="Nano Banana 3", max_references=8,
                  summary="Newest Gemini image model",
                  # The pricing page read on the check date did not list this model.
                  prices=None, **shared),
        ]

    def validate_key(self, key):
        call("GET", f"{BASE}/models", headers={"x-goog-api-key": key}, params={"pageSize": 1}, timeout=20)

    def submit(self, key: str, request: ProviderRequest) -> Result:
        parts = [{"text": request.prompt}]
        parts += [
            {"inline_data": {"mime_type": r.mime, "data": base64.b64encode(r.data).decode()}}
            for r in request.references
        ]
        body = json_body(
            call(
                "POST", f"{BASE}/models/{request.model.id}:generateContent", headers={"x-goog-api-key": key},
                json={
                    "contents": [{"parts": parts}],
                    "generationConfig": {
                        "responseModalities": ["TEXT", "IMAGE"],
                        "imageConfig": {
                            "aspectRatio": request.params["aspect_ratio"], "imageSize": request.params["image_size"],
                        },
                    },
                },
            )
        )
        if reason := (body.get("promptFeedback") or {}).get("blockReason"):
            raise ProviderError("moderated", f"Gemini blocked this prompt ({reason}).")
        try:
            candidate = body["candidates"][0]
            images = []
            for part in (candidate.get("content") or {}).get("parts", []):
                blob = part.get("inlineData") or part.get("inline_data")
                if blob and not part.get("thought"):
                    images.append(base64.b64decode(blob["data"], validate=True))
        except (KeyError, IndexError, TypeError, AttributeError, binascii.Error) as exc:
            raise ProviderError("malformed_response", "Gemini answered in an unexpected shape.") from exc
        if not images:
            reason = candidate.get("finishReason", "no reason given")
            raise ProviderError("no_image", f"Gemini returned no image ({reason}).")
        return Result(images=images, meta={"usage": body.get("usageMetadata"), "version": body.get("modelVersion")})
