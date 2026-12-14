"""Expert-written Arabic clinical seed cases.

Each case is a complete OSCE station: a patient persona, a hidden diagnosis,
case-specific investigations, and a checklist of what a competent student must
do. The seed set is deliberately small but clinically dense; the synthetic
pipeline expands it into hundreds of variants.

Cases are grouped by module to keep files readable:

* ``cardio``  - ACS, AF with digoxin/amiodarone, post-PCI clopidogrel
* ``acute``   - DKA, asthma with theophylline, community pneumonia
* ``special`` - elderly UTI, pre-eclampsia, depression, paediatric gastroenteritis, CKD

Every case is Arabic-first. English fields exist because the model is also
trained on English and because scoring needs bilingual keywords.
"""
from __future__ import annotations

from ..schemas import Case, ChecklistItem


# ---------------------------------------------------------------------------
# Builders (keep the case modules declarative)
# ---------------------------------------------------------------------------
def ci(item_id: str, phase: str, ar: str, en: str,
       kar: list[str] | None = None, ken: list[str] | None = None,
       weight: float = 1.0, critical: bool = False) -> ChecklistItem:
    return ChecklistItem(
        id=item_id, phase=phase, text_ar=ar, text_en=en,
        keywords_ar=kar or [], keywords_en=ken or [],
        weight=weight, critical=critical,
    )


def inv(ar: str, en: str, unit: str = "", ref: str = "", flag: str = "") -> dict:
    return {"result_ar": ar, "result_en": en, "unit": unit, "ref": ref, "flag": flag}


def case(*, case_id: str, specialty: str, difficulty: str,
         patient: dict, history: dict, vitals: dict, hidden: dict,
         investigations: dict, checklist: list[ChecklistItem],
         teaching_ar: list[str], teaching_en: list[str],
         language: str = "ar", source: str = "seed_expert") -> Case:
    return Case(
        case_id=case_id, specialty=specialty, difficulty=difficulty,
        language=language, patient=patient, history=history, vitals=vitals,
        hidden=hidden, investigations=investigations, checklist=checklist,
        teaching_points_ar=teaching_ar, teaching_points_en=teaching_en,
        source=source,
    )


def vitals(bp: str, hr: str, rr: str, temp: str, spo2: str, extra: str = "") -> dict:
    v = {"BP": bp, "HR": hr, "RR": rr, "Temp": temp, "SpO2": spo2}
    if extra:
        v["Other"] = extra
    return v


# ---------------------------------------------------------------------------
# Registry
# ---------------------------------------------------------------------------
def all_seed_cases() -> list[Case]:
    from . import acute, cardio, chronic, pediatric, special
    out: list[Case] = []
    for module in (cardio, acute, special, pediatric, chronic):
        out.extend(module.CASES)
    return out


def seed_cases_by_id() -> dict[str, Case]:
    return {c.case_id: c for c in all_seed_cases()}


def save_seed_cases(path) -> int:
    """Write all seed cases to a JSONL file (one case per line)."""
    from pathlib import Path
    import json

    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    cases = all_seed_cases()
    with open(path, "w", encoding="utf-8") as f:
        for c in cases:
            f.write(json.dumps(c.to_dict(), ensure_ascii=False) + "\n")
    return len(cases)


__all__ = ["ci", "inv", "case", "vitals", "all_seed_cases",
           "seed_cases_by_id", "save_seed_cases"]
