"""Splits a prompt into visual components with a small lexicon. No model call, so it is instant and free."""

import difflib
import re

from ..context.text import stem, words

LEXICON = {
    "lighting": "light lighting lit sunlight moonlight backlit rim glow shadow shadows golden-hour chiaroscuro softbox "
    "neon candlelight volumetric dusk dawn overcast sunset sunrise",
    "camera": "camera handheld drone aerial tracking dolly macro telephoto wide-angle fisheye polaroid film 35mm 50mm "
    "85mm 24mm lens bokeh depth-of-field f/1.4 f/1.8 f/2.8 shallow anamorphic",
    "composition": "composition centred centered symmetrical asymmetrical rule-of-thirds close-up closeup wide framing "
    "foreground background negative-space portrait landscape low-angle high-angle overhead top-down eye-level",
    "palette": "palette red orange amber gold yellow green teal blue indigo violet purple pink black white grey gray "
    "charcoal ivory monochrome pastel muted saturated copper",
    "materials": "concrete glass steel brass copper wood oak walnut marble stone leather linen silk ceramic crystal "
    "velvet chrome aluminium aluminum fabric matte glossy brushed polished",
    "atmosphere": "mist fog haze rain snow dust smoke moody serene calm tense dreamy melancholic quiet dramatic "
    "stormy humid dusty cinematic",
    "style": "style photorealistic photograph photo illustration watercolour watercolor oil painting render sketch "
    "editorial brutalist art-deco bauhaus minimalist concept-art cinematic documentary",
    "motion": "motion moving running flying falling swirling drifting blur blurred explosion floating suspended",
    "environment": "interior exterior studio street city forest desert ocean beach mountain room hall atrium gallery "
    "kitchen office garden workshop rooftop museum station",
}
_LEX = {name: {stem(w) for w in words(v)} - {"of", "the"} for name, v in LEXICON.items()}
SUGGEST = {
    "lighting": "Where the light comes from, and how hard it is",
    "composition": "How the subject sits in the frame",
    "environment": "Where this takes place",
    "style": "The medium: photograph, illustration, render",
}


def decompose(prompt: str) -> dict:
    """Return clauses labelled by component, plus the components the prompt leaves to the model."""
    clauses = [c.strip(" .") for c in re.split(r",|;|\.\s|\n|\s(?=with\s)", prompt) if c.strip(" .")]
    parts: dict[str, list[str]] = {}
    for n, clause in enumerate(clauses):
        found = {stem(w) for w in words(clause)}
        hits = {name: len(found & lex) for name, lex in _LEX.items() if found & lex}
        if n == 0:
            parts["subject"] = [clause]
        elif not hits:
            parts.setdefault("detail", []).append(clause)
        # A clause can speak for several components ("neon light on wet concrete"); keep it under each.
        for name in hits:
            parts.setdefault(name, []).append(clause)
    return {"components": parts, "missing": {k: v for k, v in SUGGEST.items() if k not in parts}}


def diff(before: str, after: str) -> list[dict]:
    a, b = re.findall(r"\s+|\S+", before), re.findall(r"\s+|\S+", after)
    out = []
    for op, i1, i2, j1, j2 in difflib.SequenceMatcher(None, a, b, autojunk=False).get_opcodes():
        if op == "equal":
            out.append({"op": "same", "text": "".join(a[i1:i2])})
        else:
            if i2 > i1:
                out.append({"op": "removed", "text": "".join(a[i1:i2])})
            if j2 > j1:
                out.append({"op": "added", "text": "".join(b[j1:j2])})
    return out
