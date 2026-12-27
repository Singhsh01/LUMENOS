"""OpenAI Images API. Contract and prices checked 2026-12-27 against developers.openai.com."""

import base64
import binascii

from .base import Model, ProviderAdapter, ProviderError, ProviderRequest, Result
from .http import call, json_body

BASE = "https://api.openai.com/v1"
SIZES = {"1:1": "1024x1024", "3:2": "1536x1024", "2:3": "1024x1536", "16:9": "1536x864", "9:16": "864x1536"}
PARAMS = {
    "quality": {"type": "choice", "options": ["low", "medium", "high"], "default": "medium"},
    "output_format": {"type": "choice", "options": ["png", "webp", "jpeg"], "default": "png"},
}
SOURCE = "https://developers.openai.com/api/docs/guides/image-generation"
LIMITS = (
    "No seed, so results cannot be reproduced exactly.",
    "The estimate covers image output at 1024 x 1024. Prompt and reference tokens are billed on top.",
)
MAX_REFERENCES = 4


class OpenAIAdapter(ProviderAdapter):
    id, name, key_url = "openai", "OpenAI", "https://platform.openai.com/api-keys"

    def models(self):
        return [
            Model(
                id=f"gpt-image-2.6-{tier}", provider=self.id, name=f"GPT Image 2.6 {tier.title()}", summary=summary,
                aspect_ratios=tuple(SIZES), params=PARAMS, max_references=MAX_REFERENCES, max_outputs=4,
                prices={"low": 0.02472, "medium": 0.04347, "high": 0.05268}, price_param="quality",
                price_source=SOURCE, price_checked="2026-12-27", limits=LIMITS,
            )
            for tier, summary in (
                ("flare", "Fast iteration and everyday images"),
                ("sunburst", "Detailed work and precise edits"),
            )
        ]

    def validate_key(self, key):
        call("GET", f"{BASE}/models", headers=self._auth(key), timeout=20)

    def submit(self, key: str, request: ProviderRequest) -> Result:
        fields = {
            "model": request.model.id, "prompt": request.prompt, "n": request.params["count"],
            "size": SIZES[request.params["aspect_ratio"]], "quality": request.params["quality"],
            "output_format": request.params["output_format"],
        }
        if request.references:
            files = [
                ("image[]", (f"reference-{n}.{r.mime.split('/')[1]}", r.data, r.mime))
                for n, r in enumerate(request.references)
            ]
            data = {k: str(v) for k, v in fields.items()}
            response = call("POST", f"{BASE}/images/edits", headers=self._auth(key), data=data, files=files)
        else:
            response = call("POST", f"{BASE}/images/generations", headers=self._auth(key), json=fields)
        body = json_body(response)
        try:
            images = [base64.b64decode(entry["b64_json"], validate=True) for entry in body["data"]]
        except (KeyError, TypeError, binascii.Error) as exc:
            raise ProviderError("malformed_response", "OpenAI answered without image data.") from exc
        if not images:
            raise ProviderError("malformed_response", "OpenAI answered without any images.")
        return Result(images=images, meta={"usage": body.get("usage"), "size": body.get("size")})

    @staticmethod
    def _auth(key):
        return {"Authorization": f"Bearer {key}"}
