"""Arabic text normalisation used for drug-name matching and checklist scoring."""
from __future__ import annotations

import re
import unicodedata

_DIACRITICS = re.compile(r"[ؐ-ًؚ-ٰٟۖ-ۭـ]")  # harakat + tatweel
_ALEF = re.compile(r"[إأآٱ]")
_NON_WORD = re.compile(r"[^\w\s]", re.UNICODE)
_SPACES = re.compile(r"\s+")
_ARABIC_DIGITS = str.maketrans("٠١٢٣٤٥٦٧٨٩۰۱۲۳۴۵۶۷۸۹", "01234567890123456789")


def normalize_ar(text: str) -> str:
    """Normalise Arabic/English text for robust matching.

    - removes diacritics and tatweel
    - unifies alef forms, ta marbuta -> ha, alef maqsura -> ya, hamza seats
    - converts Arabic-Indic digits, lowercases Latin, strips punctuation
    """
    if not text:
        return ""
    t = unicodedata.normalize("NFKC", str(text))
    t = _DIACRITICS.sub("", t)
    t = _ALEF.sub("ا", t)
    t = t.replace("ة", "ه").replace("ى", "ي").replace("ؤ", "و").replace("ئ", "ي")
    t = t.translate(_ARABIC_DIGITS).lower()
    t = _NON_WORD.sub(" ", t)
    return _SPACES.sub(" ", t).strip()


def contains_any(text: str, keywords: list[str]) -> bool:
    """True if any normalised keyword occurs in the normalised text."""
    nt = f" {normalize_ar(text)} "
    for kw in keywords:
        nk = normalize_ar(kw)
        if nk and nk in nt:
            return True
    return False


def is_arabic(text: str) -> bool:
    letters = [c for c in text if c.isalpha()]
    if not letters:
        return False
    ar = sum(1 for c in letters if "؀" <= c <= "ۿ")
    return ar / len(letters) > 0.5
