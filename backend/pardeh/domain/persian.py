"""Deterministic Persian text normaliser applied to every translation provider's output.

Pure and idempotent: normalize(normalize(x)) == normalize(x). Latin/math/code runs (LTR runs) are masked first and
restored byte for byte at the end, so no rule can ever alter them.
"""
from __future__ import annotations

import re
from typing import Literal

ZWNJ = "‌"
DigitMode = Literal["keep", "persian", "latin"]

_MASK = ""  # private-use char standing in for one protected run (always replaced back in order)
_PL = "ء-يً-ْٰ-ۓە"  # Persian/Arabic letters and diacritics (no digits, no punctuation)
_LETTER = f"[{_PL}]"
_NOT_LETTER = f"(?![{_PL}])"
_AFTER_NON_JOINER = f"(?<=[{_PL}])"

# LTR runs: code spans, URLs/e-mails, and Latin words / numbers-with-units / math joined by operators, spaces or brackets.
_ATOM = r"(?:[A-Za-z][A-Za-z0-9_'’]*(?:\.[A-Za-z0-9_]+)*|\d+(?:[.,]\d+)*[A-Za-z%]*)"
_OP = r"[+\-*/=^<>≤≥≈≠×÷±∑∫√π]"
_RUN = rf"{_ATOM}(?:[ ]?{_OP}[ ]?(?:{_ATOM}|\([^()\n]*\))|[ ](?=[A-Za-z0-9]){_ATOM}|\([^()\n]*\)|\^\{{[^}}\n]*\}}|_\{{[^}}\n]*\}})*"
_PROTECTED = re.compile(rf"`[^`\n]*`|https?://[^\s«»]*[^\s.,;:!?)»،؛؟]|www\.[^\s«»]*[^\s.,;:!?)»،؛؟]|[A-Za-z0-9_.+-]+@[A-Za-z0-9-]+\.[A-Za-z0-9.-]+|\$[^$\n]+\$|{_RUN}")
_HAS_LATIN_OR_OP = re.compile(r"[A-Za-z+*/=^<>≤≥≈≠×÷±∑∫√π]")

_ARABIC_TO_PERSIAN = str.maketrans({"ي": "ی", "ى": "ی", "ك": "ک", "ـ": None, "ة": "ه"})
_PERSIAN_DIGITS = "۰۱۲۳۴۵۶۷۸۹"
_TO_PERSIAN = str.maketrans({**{str(i): d for i, d in enumerate(_PERSIAN_DIGITS)}, **{chr(0x660 + i): d for i, d in enumerate(_PERSIAN_DIGITS)}})
_TO_LATIN = str.maketrans({**{d: str(i) for i, d in enumerate(_PERSIAN_DIGITS)}, **{chr(0x660 + i): str(i) for i in range(10)}})

# Compounds the standard orthography writes with a half space (spaced or joined forms are both corrected).
_COMPOUNDS = ["نرم افزار", "سخت افزار", "برنامه نویسی", "برنامه نویس", "پیش فرض", "پیش نمایش", "دانش آموز", "دانش جو", "کتاب خانه",
              "به روز رسانی", "به روزرسانی", "به روز", "بی نهایت", "غیر قابل", "غیر ممکن"]
_COMPOUND_RE = re.compile("(?<![" + _PL + "])(" + "|".join(re.escape(c) for c in sorted(_COMPOUNDS, key=len, reverse=True)) + ")" + _NOT_LETTER)
_SUFFIXES = "ها|های|هایی|هایم|هایت|هایش|هایمان|هایتان|هایشان|تر|تری|ترین"
_MI = re.compile(rf"(?<![{_PL}])(ن?می)[ \t]+(?={_LETTER})")
_SUFFIX = re.compile(rf"(?<={_LETTER})[ \t]+({_SUFFIXES}){_NOT_LETTER}")
_EZAFE_YE = re.compile(rf"(?<=[هة])[ \t]+(ی|ای){_NOT_LETTER}")  # خانه ی / خانه ای -> خانه‌ی / خانه‌ای

_SPACE_BEFORE = re.compile(r"[ \t]+(?=[،؛؟!:,;?)\]»…]|\.(?![A-Za-z\ue000]))")
_SPACE_AFTER_OPEN = re.compile(r"(?<=[(\[«])[ \t]+")
_MULTI_SPACE = re.compile(r"[ \t ]{2,}")
_AROUND_NL = re.compile(r"[ \t]*\n[ \t]*")
_ZWNJ_BEFORE_BREAK = re.compile(rf"{ZWNJ}+(?=\s|$|{_MASK}|[،؛؟!.:)\]»])")
_ZWNJ_AFTER_BREAK = re.compile(rf"(?:^|(?<=\s)|(?<={_MASK})|(?<=[(\[«])){ZWNJ}+")
_MULTI_ZWNJ = re.compile(f"{ZWNJ}{{2,}}")
_AFTER_PUNCT = re.compile(rf"([،؛؟!])(?=[{_PL}\d{_MASK}«(\[])")
_AFTER_DOT = re.compile(rf"(?<={_LETTER})([.:])(?={_LETTER})")
_STRAIGHT_QUOTES = re.compile(r'"([^"\n]+)"')
_CURLY_QUOTES = re.compile(r"[“”„]([^“”„\n]+)[“”„]")


def _mask(text: str) -> tuple[str, list[str]]:
    runs: list[str] = []

    def take(m: re.Match) -> str:
        s = m.group(0)
        special = s[0] in "`$" or s.startswith(("http", "www")) or "@" in s
        if not special and not _HAS_LATIN_OR_OP.search(s):
            return s  # a plain number (or range): handled by the digit mode, not protected
        runs.append(s)
        return _MASK

    return _PROTECTED.sub(take, text.replace(_MASK, "")), runs


def _unmask(text: str, runs: list[str]) -> str:
    it = iter(runs)
    return re.sub(_MASK, lambda _: next(it), text)


def _digits(text: str, mode: DigitMode) -> str:
    if mode == "persian":
        text = re.sub(r"(?<=\d)\.(?=\d)", "٫", text)
        text = re.sub(r"(?<=\d),(?=\d{3}(?!\d))", "٬", text)
        return text.translate(_TO_PERSIAN)
    if mode == "latin":
        return text.translate(_TO_LATIN).replace("٫", ".").replace("٬", ",")
    return text


def _compound(m: re.Match) -> str:
    return m.group(1).replace(" ", ZWNJ)


def normalize(text: str, digits: DigitMode = "keep") -> str:
    """Letters, half spaces, punctuation and spacing in the Persian typographic standard; digits only if asked."""
    if not text or not text.strip():
        return text.strip() if text else text
    masked, runs = _mask(text.replace("\r\n", "\n").replace("\r", "\n"))
    masked = masked.translate(_ARABIC_TO_PERSIAN)
    persian = re.search(_LETTER, masked) is not None
    if persian:
        masked = _COMPOUND_RE.sub(_compound, masked)
        masked = _MI.sub(lambda m: m.group(1) + ZWNJ, masked)
        masked = _SUFFIX.sub(lambda m: ZWNJ + m.group(1), masked)
        masked = _EZAFE_YE.sub(lambda m: ZWNJ + m.group(1), masked)
        masked = re.sub(r"(?<!\d),|,(?!\d)", "،", masked)
        masked = masked.replace(";", "؛").replace("?", "؟")
        masked = _STRAIGHT_QUOTES.sub(r"«\1»", masked)
        masked = _CURLY_QUOTES.sub(r"«\1»", masked)
        masked = _AFTER_DOT.sub(r"\1 ", masked)
        masked = _AFTER_PUNCT.sub(r"\1 ", masked)
    masked = _digits(masked, digits)
    masked = _SPACE_BEFORE.sub("", masked)
    masked = _SPACE_AFTER_OPEN.sub("", masked)
    masked = _MULTI_ZWNJ.sub(ZWNJ, masked)
    masked = _ZWNJ_AFTER_BREAK.sub("", _ZWNJ_BEFORE_BREAK.sub("", masked))
    masked = _MULTI_SPACE.sub(" ", masked)
    masked = _AROUND_NL.sub("\n", masked)
    return _unmask(masked.strip(), runs)
