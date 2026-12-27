"""Draws a labelled test card so the whole pipeline can run without a key. It is not an AI model."""

import hashlib
import io
import random

from PIL import Image, ImageDraw, ImageFont

from .base import Model, ProviderAdapter, ProviderRequest, Result

SIZES = {"1:1": (1024, 1024), "3:2": (1216, 816), "2:3": (816, 1216), "16:9": (1344, 752), "9:16": (752, 1344)}


class FixtureAdapter(ProviderAdapter):
    id, name, needs_key = "fixture", "Test fixture", False

    def models(self):
        return [
            Model(
                id="fixture-card", provider=self.id, name="Test card", summary="Draws a labelled card. Not an AI model.",
                aspect_ratios=tuple(SIZES), params={"seed": {"type": "int", "min": 0, "max": 2**31 - 1, "default": None}},
                max_references=4, max_outputs=4, prices={"any": 0.0}, price_source="local",
                price_checked="2026-12-27", limits=("Output ignores your prompt. It only proves the pipeline works.",),
                is_fixture=True,
            )
        ]

    def validate_key(self, key):
        return None

    def submit(self, key, request: ProviderRequest) -> Result:
        return Result(images=[self._draw(request, n) for n in range(request.params["count"])], meta={"fixture": True})

    def _draw(self, request, n) -> bytes:
        seed = request.params.get("seed")
        digest = hashlib.sha256(f"{request.prompt}|{seed}|{n}".encode()).hexdigest()
        rng = random.Random(digest)
        w, h = SIZES[request.params["aspect_ratio"]]
        image = Image.new("RGB", (w, h), (24, 26, 30))
        draw = ImageDraw.Draw(image)
        for i in range(26):
            y = h * (0.12 + 0.76 * i / 25)
            left, right = rng.uniform(0.05, 0.45) * w, rng.uniform(0.55, 0.95) * w
            amber = rng.random() < 0.5
            draw.line([(left, y), (right, y)], fill=(222, 154, 84) if amber else (138, 184, 222), width=rng.choice((1, 2, 4, 9)))
        band = max(56, h // 12)
        draw.rectangle([0, h - band, w, h], fill=(236, 231, 222))
        font = ImageFont.load_default(size=int(band * 0.38))
        draw.text((band * 0.5, h - band * 0.72), f"TEST FIXTURE, NOT AI OUTPUT   {digest[:8]}", fill=(24, 26, 30), font=font)
        out = io.BytesIO()
        image.save(out, "PNG")
        return out.getvalue()
