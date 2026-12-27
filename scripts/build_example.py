"""Runs the real context engine on the demo project and saves the result shown on the front page."""

import json
from pathlib import Path
from types import SimpleNamespace

from lumenos.context.engine import compile_package
from lumenos.services.demo import ITEMS

PROMPT = "Mira beside the car, soft rain on the glass roof"
items = [
    SimpleNamespace(id=str(n), kind=k, title=t, body=b, authority="explicit", pinned=p, excluded=False, version=1)
    for n, (k, t, b, p) in enumerate(ITEMS)
]
p = compile_package(items, PROMPT)
keep = ("kind", "title", "why", "text", "detail", "pinned", "tokens")
out = {
    "prompt": PROMPT, "final_prompt": p.final_prompt, "tokens": p.tokens,
    "included": [{k: e[k] for k in keep if k in e} for e in p.included],
    "excluded": [{k: e[k] for k in keep if k in e} for e in p.excluded], "conflicts": p.conflicts,
}
path = Path(__file__).resolve().parents[1] / "frontend/src/lib/example.json"
path.write_text(json.dumps(out, indent=2, ensure_ascii=False) + "\n")
print(p.final_prompt, "\n", [e["title"] for e in p.excluded], p.conflicts, p.tokens)
