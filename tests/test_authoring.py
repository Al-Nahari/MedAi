"""Checks for deterministic authoring helpers across every seed case.

Run:  python -m tests.test_authoring
"""
from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from medai.authoring import (breaks_character, known_patient_text, leaks_diagnosis,
                             ordered_tests_for_profile, patient_from_case, prescription_scenarios,
                             protected_diagnosis_terms, render_examiner_report, render_lab_panel,
                             render_safety_report, rx_for_profile, scripted_patient_answer,
                             scripted_patient_dialogue, scripted_student_transcript)
from medai.drug_kb import DrugKB
from medai.medsafety import MedSafetyEngine
from medai.scoring import evaluate
from medai.seeds import all_seed_cases

failures: list[str] = []


def expect(cond: bool, msg: str) -> None:
    if not cond:
        failures.append(msg)
        print(f"  FAIL: {msg}")


cases = all_seed_cases()
kb = DrugKB()
eng = MedSafetyEngine(kb)

for c in cases:
    p = patient_from_case(c)
    expect(p.age > 0 and p.sex in ("male", "female"), f"{c.case_id}: bad patient {p.age} {p.sex}")
    expect(bool(p.current_meds), f"{c.case_id}: no current meds parsed")

    scenarios = prescription_scenarios(c)
    expect(len(scenarios) >= 2, f"{c.case_id}: too few scenarios ({len(scenarios)})")
    finding_scenarios = 0
    for s in scenarios:
        rep = eng.check(p, s["drugs"])
        if rep.findings:
            finding_scenarios += 1
        txt = render_safety_report(rep, "ar", c)
        expect("تقرير مراجعة السلامة" in txt, f"{c.case_id}/{s['name']}: report header missing")
        expect(txt.count("**") % 2 == 0, f"{c.case_id}/{s['name']}: unbalanced bold markers")
    expect(finding_scenarios >= 1, f"{c.case_id}: no scenario triggers any engine finding")

    for lang in ("ar", "en"):
        for profile in ("excellent", "average", "weak"):
            tr = scripted_student_transcript(c, profile, lang)
            expect(len(tr) >= 4, f"{c.case_id}/{profile}/{lang}: empty transcript")
            ordered = ordered_tests_for_profile(c, profile)
            rx = rx_for_profile(c, profile, eng)
            rep = eng.check(p, rx)
            sr = evaluate(c, tr, ordered, rx, rep, student_diagnosis=c.diagnosis_ar if lang == "ar" else c.diagnosis_en)
            txt = render_examiner_report(c, sr, lang)
            expect(("المجموع" in txt) or ("Total" in txt), f"{c.case_id}/{profile}/{lang}: total row missing")
            expect(f"{sr.total:g}" in txt, f"{c.case_id}/{profile}/{lang}: total value {sr.total:g} not in report")
            if profile == "excellent" and lang == "ar":
                expect(sr.total >= 60, f"{c.case_id}: excellent scripted student scored {sr.total}")

    lab_req = ", ".join((c.hidden.get("investigations", {}) or {}).get("required", [])[:3])
    lab = render_lab_panel(c, lab_req, "ar")
    expect("تقرير المخبر" in lab, f"{c.case_id}: lab report header missing")
    lab_none = render_lab_panel(c, "Complete blood count, CRP, Lipase", "en")
    expect("Notes" in lab_none or "CBC" in lab_none, f"{c.case_id}: lab unknown-test handling broken")

    for lang in ("ar", "en"):
        dlg = scripted_patient_dialogue(c, lang, "average")
        expect(len(dlg) >= 6, f"{c.case_id}/{lang}: dialogue too short")
        for turn in dlg:
            if turn["role"] == "assistant":
                expect(not leaks_diagnosis(turn["content"], c),
                       f"{c.case_id}/{lang}: diagnosis leaked in patient dialogue: {turn['content'][:60]}")

    # Leak guards must stay silent for the patient's own history and answers,
    # otherwise a correct reply would be rejected at inference time.
    expect(not leaks_diagnosis(known_patient_text(c), c),
           f"{c.case_id}: patient history wrongly flagged as a diagnosis leak")
    expect(len(protected_diagnosis_terms(c)) >= 1, f"{c.case_id}: no protected diagnosis terms")
    for lang in ("ar", "en"):
        questions = [t["content"] for t in scripted_student_transcript(c, "average", lang)
                     if t["role"] == "user"]
        answers = [scripted_patient_answer(c, q, lang) for q in questions]
        expect(len(answers) >= 4, f"{c.case_id}/{lang}: no scripted patient answers")
        for answer in answers:
            expect(not leaks_diagnosis(answer, c),
                   f"{c.case_id}/{lang}: diagnosis leak in scripted answer: {answer[:60]}")

expect(breaks_character("As an AI language model, I cannot roleplay."), "English AI disclaimer not caught")
expect(breaks_character("كذكاء اصطناعي لا أستطيع لعب دور المريض"), "Arabic AI disclaimer not caught")
expect(not breaks_character("ألم ضاغط في منتصف الصدر منذ ساعتين."), "normal patient reply flagged as OOC")

print(f"Checked {len(cases)} cases")
print("\nSample safety report (pre-eclampsia, unsafe):")
from medai.seeds import seed_cases_by_id
pe = seed_cases_by_id()["special_preeclampsia_008"]
rep = eng.check(patient_from_case(pe), ["Lisinopril", "Ibuprofen"])
print(render_safety_report(rep, "ar", pe)[:600])

print("\nRESULT:", "ALL PASSED" if not failures else f"{len(failures)} FAILURES")
sys.exit(1 if failures else 0)
