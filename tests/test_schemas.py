"""Validate every seed case against the schema and internal consistency rules.

Run:  python -m tests.test_schemas
"""
from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from medai.schemas import Case, default_history_checklist, validate_case_dict
from medai.seeds import all_seed_cases, save_seed_cases

VALID_PHASES = {"history", "exam", "investigations", "diagnosis", "management", "safety"}
failures: list[str] = []


def expect(cond: bool, msg: str) -> None:
    if not cond:
        failures.append(msg)
        print(f"  FAIL: {msg}")


cases = all_seed_cases()
print(f"Loaded {len(cases)} seed cases")
ids = [c.case_id for c in cases]
expect(len(ids) == len(set(ids)), "case ids are unique")

for c in cases:
    d = c.to_dict()
    errs = validate_case_dict(d)
    expect(not errs, f"{c.case_id}: schema errors: {errs}")
    expect(c.language == "ar", f"{c.case_id}: seed language should be ar")

    item_ids = [it.id for it in c.checklist]
    expect(len(item_ids) == len(set(item_ids)), f"{c.case_id}: duplicate checklist ids")
    for it in c.checklist:
        expect(it.phase in VALID_PHASES, f"{c.case_id}/{it.id}: bad phase {it.phase!r}")
        expect(bool(it.keywords_ar), f"{c.case_id}/{it.id}: no Arabic keywords")
        expect(bool(it.keywords_en), f"{c.case_id}/{it.id}: no English keywords")
        expect(it.weight > 0, f"{c.case_id}/{it.id}: weight must be positive")

    for phase in ("exam", "diagnosis", "management", "safety"):
        expect(any(it.phase == phase for it in c.checklist),
               f"{c.case_id}: no checklist item in phase {phase}")

    spec = c.hidden.get("investigations", {})
    required = spec.get("required", [])
    expect(len(required) >= 3, f"{c.case_id}: need at least 3 required investigations")
    have = {k.lower() for k in c.investigations}
    for req in required:
        expect(req.lower() in have, f"{c.case_id}: required investigation {req!r} missing from investigations dict")

    for k, v in c.investigations.items():
        for fld in ("result_ar", "result_en"):
            expect(bool(v.get(fld)), f"{c.case_id}: investigation {k!r} missing {fld}")

    expect(bool(c.diagnosis_ar) and bool(c.diagnosis_en), f"{c.case_id}: bilingual diagnosis required")
    expect(bool(c.hidden.get("diagnosis_aliases_ar")), f"{c.case_id}: no diagnosis aliases (scoring will be brittle)")
    expect(len(c.teaching_points_ar) >= 3, f"{c.case_id}: need >=3 Arabic teaching points")
    expect(len(c.teaching_points_en) >= 3, f"{c.case_id}: need >=3 English teaching points")

    # bilingual history keys used by to_prompt_block
    for key in ("chief_complaint_ar", "chief_complaint_en", "hpi_ar", "hpi_en",
                "family_ar", "family_en", "social_ar", "social_en", "ros_ar", "ros_en"):
        expect(bool(c.history.get(key)), f"{c.case_id}: history.{key} empty")
    for key in ("pmh_ar", "pmh_en", "psh_ar", "psh_en"):
        expect(isinstance(c.history.get(key), list), f"{c.case_id}: history.{key} must be a list")
    for key in ("name_en", "sex_en", "occupation_ar", "occupation_en", "living_ar", "living_en"):
        expect(bool(c.patient.get(key)), f"{c.case_id}: patient.{key} empty")
    expect(len(c.vitals) >= 5, f"{c.case_id}: vitals incomplete")
    expect(bool(c.to_prompt_block("ar")) and bool(c.to_prompt_block("en")), f"{c.case_id}: prompt block empty")

    # round trip
    c2 = Case.from_dict(d)
    expect(c2.to_dict() == d, f"{c.case_id}: to_dict/from_dict round trip failed")

print("\n== history checklist ==")
hist = default_history_checklist()
expect(len(hist) == 18, f"default history checklist should have 18 items, got {len(hist)}")
expect(all(it.phase == "history" for it in hist), "history checklist items must all be phase=history")
expect(len({it.id for it in hist}) == len(hist), "duplicate ids in default checklist")
expect(any(it.critical for it in hist), "at least one critical history item expected (meds/allergies/red flags)")

print("\n== prompt block sample (cardio_acs_001) ==")
acs = next(c for c in cases if c.case_id == "cardio_acs_001")
print(acs.to_prompt_block("ar")[:300].replace("\n", " | "))

print("\nRESULT:", "ALL PASSED" if not failures else f"{len(failures)} FAILURES")
sys.exit(1 if failures else 0)
