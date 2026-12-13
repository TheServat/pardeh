"""Lemma-lite: a tiny, deterministic normaliser for English words (no dictionaries, no network)."""
from __future__ import annotations

import re

_TOKEN = re.compile(r"[A-Za-z][A-Za-z'’-]*[A-Za-z]|[A-Za-z]")
_VOWELS = set("aeiou")
# Words whose ending looks inflected but is not.
_KEEP = {"this", "his", "is", "was", "has", "does", "us", "yes", "its", "always", "perhaps", "across", "less", "unless", "plus", "thus", "bus",
         "as", "gas", "pass", "class", "glass", "grass", "boss", "cross", "dress", "press", "guess", "miss", "kiss", "business", "success", "process",
         "need", "feed", "speed", "indeed", "seed", "bed", "red", "hundred", "sing", "bring", "king", "thing", "something", "anything", "nothing",
         "everything", "morning", "evening", "ring", "spring", "string", "wing", "during", "ceiling", "building", "ing", "news", "series", "means"}
_IRREGULAR = {"went": "go", "gone": "go", "was": "be", "were": "be", "been": "be", "am": "be", "are": "be", "is": "be", "had": "have", "has": "have",
              "did": "do", "done": "do", "does": "do", "said": "say", "made": "make", "took": "take", "taken": "take", "came": "come", "saw": "see",
              "seen": "see", "got": "get", "knew": "know", "known": "know", "thought": "think", "children": "child", "men": "man", "women": "woman",
              "people": "person", "going": "go", "doing": "do", "being": "be", "having": "have", "feet": "foot", "teeth": "tooth", "mice": "mouse"}


def words(text: str) -> list[str]:
    """English word tokens of a line (apostrophes and hyphens inside a word are kept)."""
    return _TOKEN.findall(text)


def lemma(word: str) -> str:
    """Lower-case, strip punctuation and apply simple plural / -ed / -ing / -ly rules."""
    w = re.sub(r"^[^a-z0-9]+|[^a-z0-9]+$", "", word.strip().lower().replace("’", "'"))
    if w.endswith("'s"):
        w = w[:-2]
    if w.endswith("n't"):
        w = w[:-3] + "n"  # "don't" -> "don": still one stable key
    if w in _IRREGULAR:
        return _IRREGULAR[w]
    if len(w) <= 3 or w in _KEEP or not w.isalpha():
        return w
    if w.endswith("ies") and len(w) > 4:
        return w[:-3] + "y"
    if w.endswith(("sses", "xes", "ches", "shes", "zes")):
        return w[:-2]
    if w.endswith("ied") and len(w) > 4:
        return w[:-3] + "y"
    for suf in ("ing", "ed"):
        if w.endswith(suf) and len(w) - len(suf) >= 3:
            stem = w[: -len(suf)]
            if not any(ch in _VOWELS or ch == "y" for ch in stem):
                return w
            if len(stem) > 2 and stem[-1] == stem[-2] and stem[-1] not in "lsz":
                return stem[:-1]  # stopped -> stop, running -> run
            if suf == "ed" and stem.endswith(("at", "iz", "us", "v", "c", "g")) or suf == "ing" and stem.endswith(("at", "iz", "v", "c", "u")):
                return stem + "e"  # created -> create, making -> make
            if len(stem) == 3 and stem[0] not in _VOWELS and stem[1] in _VOWELS and stem[2] not in _VOWELS and stem[2] not in "wxy":
                return stem + "e"  # making -> make, hoped -> hope
            return stem
    if w.endswith("ily") and len(w) > 5:
        return w[:-3] + "y"
    if w.endswith("ly") and len(w) > 5:
        return w[:-2]
    if w.endswith("s") and not w.endswith(("ss", "us", "is")) and len(w) > 3:
        return w[:-1]
    return w
