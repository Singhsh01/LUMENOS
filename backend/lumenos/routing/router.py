"""Ranks models for a task and says why. It recommends; it never submits and never switches a model by itself."""

from ..providers.base import Model

WEIGHTS = {
    "quality": {"quality": 0.7, "cost": 0.15, "speed": 0.15},
    "cost": {"quality": 0.15, "cost": 0.7, "speed": 0.15},
    "speed": {"quality": 0.15, "cost": 0.15, "speed": 0.7},
    "balanced": {"quality": 0.4, "cost": 0.35, "speed": 0.25},
}


def recommend(models: list[Model], configured: set[str], evidence: dict[str, dict], *, mode: str = "balanced",
              aspect_ratio: str | None = None, references: int = 0, needs_seed: bool = False,
              max_cost: float | None = None) -> list[dict]:
    """evidence holds this user's own history per model: accepted, rejected, latencies."""
    weights = WEIGHTS[mode]
    rows = []
    for m in models:
        blockers = []
        if m.provider not in configured:
            blockers.append("No API key saved for this provider.")
        if aspect_ratio and aspect_ratio not in m.aspect_ratios:
            blockers.append(f"Does not support {aspect_ratio}.")
        if references > m.max_references:
            blockers.append(f"Takes at most {m.max_references} references.")
        if needs_seed and "seed" not in m.params:
            blockers.append("Has no seed setting.")
        price = m.unit_price({k: s["default"] for k, s in m.params.items()})
        if max_cost is not None and price is not None and price > max_cost:
            blockers.append(f"Costs ${price:.3f} an image, above your limit.")
        seen = evidence.get(f"{m.provider}/{m.id}", {})
        latencies = sorted(seen.get("latencies", []))
        rows.append(
            {
                "model": m, "price": price, "blockers": blockers,
                "latency": latencies[len(latencies) // 2] if latencies else None,
                "votes": (seen.get("accepted", 0), seen.get("rejected", 0)),
            }
        )
    prices = [r["price"] for r in rows if r["price"] is not None and not r["model"].is_fixture]
    speeds = [r["latency"] for r in rows if r["latency"] is not None and not r["model"].is_fixture]
    out = []
    for r in rows:
        m, (good, bad) = r["model"], r["votes"]
        parts, reasons = {}, []
        # One virtual vote each way, so a single acceptance does not count as perfection.
        parts["quality"] = (good + 1) / (good + bad + 2)
        reasons.append(
            f"You accepted {good} of {good + bad} rated results." if good + bad else "No rated results yet, so quality counts as average."
        )
        if r["price"] is None:
            parts["cost"] = 0.25
            reasons.append("Price could not be verified, which counts against it.")
        else:
            parts["cost"] = _inverse(r["price"], prices)
            reasons.append(f"${r['price']:.3f} an image at default settings.")
        if r["latency"] is None:
            parts["speed"] = 0.5
            reasons.append("Speed not measured yet on this installation.")
        else:
            parts["speed"] = _inverse(r["latency"], speeds)
            reasons.append(f"Median {r['latency']:.1f} s in your own runs.")
        score = sum(weights[k] * parts[k] for k in weights)
        out.append(
            {
                "provider": m.provider, "model": m.id, "name": m.name, "eligible": not r["blockers"] and not m.is_fixture,
                "score": round(score, 3), "parts": {k: round(v, 3) for k, v in parts.items()}, "price": r["price"],
                "reasons": reasons, "blockers": r["blockers"] + (["Test fixture, never recommended."] if m.is_fixture else []),
            }
        )
    return sorted(out, key=lambda o: (not o["eligible"], o["provider"] == "fixture", -o["score"], o["model"]))


def _inverse(value: float, values: list[float]) -> float:
    """1 for the cheapest or fastest, 0 for the most expensive or slowest."""
    if not values or max(values) == min(values):
        return 0.5
    return 1 - (min(max(value, min(values)), max(values)) - min(values)) / (max(values) - min(values))
