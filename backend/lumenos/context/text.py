"""Small, dependency-light text utilities shared by retrieval, search and constraint checks."""

import math
import re
import zlib
from collections import Counter

import numpy as np

STOP = set(
    "a an and are as at be been being but by can do does for from had has have he her his i if in into is it its "
    "me more most my of off on or our out over own she should so such than that the their them then there these "
    "they this those to too under up us very was we were what when where which while who will with would you your "
    "make create generate image picture show shows shot want need please".split()
)
_WORD = re.compile(r"[^\W_]+(?:[-'][^\W_]+)*", re.UNICODE)
_SENTENCE = re.compile(r"(?<=[.!?;])\s+|\n+")

DIM = 384


_KEEP = {"lens", "canvas", "atlas", "always", "aries", "series", "species"}


def stem(word: str) -> str:
    """Conservative suffix stripping: enough to match lights/light, kettles/kettle and glowing/glow."""
    if word in _KEEP or word.endswith("ss"):
        return word
    if word.endswith("ies") and len(word) > 5:
        return word[:-3] + "y"
    if word.endswith(("sses", "xes", "zes", "ches", "shes", "oes")) and len(word) > 4:
        return word[:-2]
    for suffix, keep in (("ing", 4), ("ed", 4), ("s", 3)):
        if word.endswith(suffix) and len(word) - len(suffix) >= keep:
            return word[: -len(suffix)]
    return word


def words(text: str) -> list[str]:
    out = []
    for match in _WORD.findall(text.lower()):
        out.extend(match.split("-") if "-" in match else [match])
    return out


def terms(text: str) -> list[str]:
    return [stem(w) for w in words(text) if w not in STOP and len(w) > 1]


def sentences(text: str) -> list[str]:
    return [s.strip() for s in _SENTENCE.split(text) if s.strip()]


def estimate_tokens(text: str) -> int:
    """Tokenizer-free estimate (about four characters a token). Shown as an estimate everywhere."""
    return math.ceil(len(text) / 4)


def subword_vector(text: str) -> np.ndarray:
    """Hashed character-trigram vector.

    This captures spelling overlap ("copper" and "coppery"), not meaning. It is deliberately not called semantic:
    a neural embedder can replace it behind the same function.
    """
    vec = np.zeros(DIM, dtype=np.float32)
    for term in terms(text):
        padded = f"^{term}$"
        for i in range(len(padded) - 2):
            code = zlib.crc32(padded[i : i + 3].encode())
            vec[code % DIM] += 1.0 if code & 0x10000 else -1.0
    norm = float(np.linalg.norm(vec))
    return vec / norm if norm else vec


def bm25(query: str, docs: list[str], k1: float = 1.4, b: float = 0.6) -> list[float]:
    tokenised = [terms(d) for d in docs]
    if not tokenised:
        return []
    avg = sum(map(len, tokenised)) / len(tokenised) or 1
    df = Counter(t for doc in tokenised for t in set(doc))
    q = set(terms(query))
    scores = []
    for doc in tokenised:
        tf = Counter(doc)
        score = 0.0
        for t in q & tf.keys():
            idf = math.log(1 + (len(docs) - df[t] + 0.5) / (df[t] + 0.5))
            score += idf * tf[t] * (k1 + 1) / (tf[t] + k1 * (1 - b + b * len(doc) / avg))
        scores.append(score)
    return scores
