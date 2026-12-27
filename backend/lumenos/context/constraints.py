"""Finds explicit rules in free text and spots contradictions between them. Deterministic by design."""

import re
from dataclasses import asdict, dataclass

from .text import STOP, sentences, stem, words

_FORBID = re.compile(
    r"\b(?:no|never|avoid|without|exclude|do not|don't|must not|mustn't|not)\b\s+(.+)", re.I
)
_REQUIRE = re.compile(r"\b(?:must|always|only|required?|ensure|keep)\b", re.I)
_FILLER = set("use using show showing include including have has add adding any ever feature depict be it them".split())
_NEGATORS = {"no", "not", "never", "avoid", "without", "exclude", "don't", "mustn't"}

# Opposites that cannot both hold in one frame.
AXES = {
    "time of day": ({"day", "daylight", "noon", "midday", "morning"}, {"night", "midnight", "nocturnal", "nighttime"}),
    "colour temperature": ({"warm"}, {"cold", "cool", "icy"}),
    "finish": ({"matte", "matt"}, {"glossy", "gloss", "shiny"}),
    "density": ({"minimal", "minimalist", "sparse"}, {"ornate", "cluttered", "maximalist", "busy"}),
    "colour": ({"monochrome", "greyscale", "grayscale"}, {"colourful", "colorful", "vibrant", "rainbow"}),
    "medium": (
        {"photorealistic", "photographic", "photograph", "photo"},
        {"illustration", "cartoon", "watercolour", "watercolor", "anime", "sketch"},
    ),
}


@dataclass
class Constraint:
    kind: str  # forbid | require
    text: str
    source: str  # item id, or "prompt"
    subjects: list[list[str]]


@dataclass
class Conflict:
    about: str
    left: str
    left_text: str
    right: str
    right_text: str
    resolution: str = "unresolved"
    winner: str | None = None

    def dict(self):
        return asdict(self)


def _content(text: str) -> list[str]:
    return [stem(w) for w in words(text) if w not in STOP and w not in _FILLER and len(w) > 2]


def extract(text: str, source: str) -> list[Constraint]:
    found = []
    for sentence in sentences(text):
        if match := _FORBID.search(sentence):
            # "no neon, lens flare or people" forbids three separate things
            parts = re.split(r",|\bor\b|\band\b|\bnor\b", re.split(r"\b(?:unless|except|because)\b", match[1])[0])
            subjects = [c for p in parts if (c := _content(p))]
            if subjects:
                found.append(Constraint("forbid", sentence, source, subjects))
        elif _REQUIRE.search(sentence):
            found.append(Constraint("require", sentence, source, [_content(sentence)]))
    return found


def affirmed(text: str) -> set[str]:
    """Terms the text asks for, leaving out whatever follows a negation within the same clause."""
    asked = set()
    for sentence in sentences(text):
        negated = False
        for chunk in re.split(r"([,:]|\bbut\b|\bwith\b)", sentence):
            if chunk in ("but", "with", ":"):
                negated = False
                continue
            for word in words(chunk):
                if word in _NEGATORS:
                    negated = True
                elif not negated:
                    asked.add(stem(word))
    return asked


def find_conflicts(prompt: str, items: list) -> list[Conflict]:
    sources = [("prompt", prompt)] + [(i.id, i.body) for i in items]
    asked = {sid: affirmed(text) for sid, text in sources}
    conflicts: list[Conflict] = []
    seen = set()

    def add(about, a, atext, b, btext):
        key = (about, *sorted((a, b)))
        if a != b and key not in seen:
            seen.add(key)
            conflicts.append(Conflict(about, a, atext, b, btext))

    for sid, text in sources:
        for rule in extract(text, sid):
            if rule.kind != "forbid":
                continue
            for subject in rule.subjects:
                for other, other_text in sources:
                    if other != sid and set(subject) <= asked[other]:
                        add(" ".join(subject), sid, rule.text, other, _sentence_with(other_text, subject))
    stems = {axis: tuple({stem(w) for w in side} for side in sides) for axis, sides in AXES.items()}
    for n, (sid, text) in enumerate(sources):
        for other, other_text in sources[n + 1 :]:
            for axis, (one, two) in stems.items():
                a, b = asked[sid], asked[other]
                for x, y in ((one, two), (two, one)):
                    # A source that asks for both sides describes a contrast, not a contradiction.
                    if a & x and b & y and not a & y and not b & x:
                        add(axis, sid, _sentence_with(text, a & x), other, _sentence_with(other_text, b & y))
    return conflicts


def _sentence_with(text: str, wanted) -> str:
    for sentence in sentences(text):
        if set(wanted) & {stem(w) for w in words(sentence)}:
            return sentence
    return sentences(text)[0] if text.strip() else ""
