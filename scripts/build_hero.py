"""Splits the supplied hero picture into layers so that the crystal can really swing.

    python scripts/build_hero.py source.png

Writes frontend/public/hero/{plate,crystal,poster}.webp. Needs pillow, numpy and opencv-python-headless.
Coordinates are pixels of the source picture (1914 x 822) and are repeated in frontend/src/lib/crystal.ts.
"""

import io
import sys
from pathlib import Path

import cv2
import numpy as np
from PIL import Image, ImageCms, ImageFilter

OUT = Path(__file__).resolve().parents[1] / "frontend/public/hero"
OUTLINE = [(1318, 246), (1339, 280), (1365, 320), (1415, 386), (1307, 585), (1252.5, 499), (1220.5, 439.5), (1252.5, 384), (1274, 337.5)]
CABLES = [(1269, 1280, 338), (1291, 1297, 298), (1315, 1321, 246), (1346, 1352, 297), (1383, 1393, 350)]  # left, right, bottom
PAD = 8
UPSCALE = 1.6  # adds no detail, but a sharpened Lanczos enlargement looks better than what the browser does


def load(path):
    image = Image.open(path)
    if profile := image.info.get("icc_profile"):
        image = ImageCms.profileToProfile(image.convert("RGB"), io.BytesIO(profile), ImageCms.createProfile("sRGB"))
    return image.convert("RGB")


def enlarge(array):
    image = Image.fromarray(array)
    size = tuple(round(v * UPSCALE) for v in image.size)
    return image.resize(size, Image.Resampling.LANCZOS).filter(ImageFilter.UnsharpMask(1.4, 45, 2))


def main(path):
    src = np.asarray(load(path)).copy()
    h, w = src.shape[:2]
    poly = np.array(OUTLINE)

    big = np.zeros((h * 4, w * 4), np.uint8)
    cv2.fillPoly(big, [np.round(poly * 4 + 2).astype(np.int32)], 255)
    alpha = cv2.resize(big, (w, h), interpolation=cv2.INTER_AREA)

    # Cables: blend each row across the gap, which keeps the diagonal ribs behind them intact
    clean = src.copy()
    for left, right, bottom in CABLES:
        t = np.linspace(0, 1, right - left + 1)[None, :, None]
        clean[:bottom, left : right + 1] = src[:bottom, left : left + 1] * (1 - t) + src[:bottom, right : right + 1] * t

    # Behind the crystal: mirror each row inwards. Only a narrow rim is ever uncovered by the swing.
    plate = clean.copy()
    hole = cv2.dilate((alpha > 0).astype(np.uint8), np.ones((9, 9)))
    for y in np.flatnonzero(hole.any(1)):
        xs = np.flatnonzero(hole[y])
        a, b = xs[0], xs[-1]
        x = np.arange(a, b + 1)
        t = np.clip((x - a) / max(b - a, 1), 0, 1)
        t = (t * t * (3 - 2 * t))[:, None]
        plate[y, a : b + 1] = clean[y, 2 * a - x - 1] * (1 - t) + clean[y, 2 * b - x + 1] * t

    OUT.mkdir(parents=True, exist_ok=True)
    enlarge(plate).save(OUT / "plate.webp", quality=86, method=6)
    enlarge(src).save(OUT / "poster.webp", quality=82, method=6)
    x0, y0 = np.floor(poly.min(0)).astype(int) - PAD
    x1, y1 = np.ceil(poly.max(0)).astype(int) + PAD
    crystal = enlarge(src[y0:y1, x0:x1])
    crystal.putalpha(Image.fromarray(alpha[y0:y1, x0:x1]).resize(crystal.size, Image.Resampling.LANCZOS))
    crystal.save(OUT / "crystal.webp", quality=92, method=6, exact=True)
    print("picture", (w, h), "crystal box", [int(v) for v in (x0, y0, x1, y1)])


if __name__ == "__main__":
    main(sys.argv[1])
