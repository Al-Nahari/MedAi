"""Smoke tests for the medication-safety engine and KB normalisation.

Run:  python -m tests.test_medsafety
"""
from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from medai.drug_kb import DrugKB
from medai.medsafety import MedSafetyEngine, Patient

kb = DrugKB()
eng = MedSafetyEngine(kb)
failures: list[str] = []


def expect(cond: bool, msg: str) -> None:
    if not cond:
        failures.append(msg)
        print(f"  FAIL: {msg}")
    else:
        print(f"  ok: {msg}")


print("== name normalisation ==")
for written, generic in [
    ("Panadol", "paracetamol"),
    ("بنادول", "paracetamol"),
    ("Augmentin", "amoxicillin/clavulanate"),
    ("أوجمنتين", "amoxicillin/clavulanate"),
    ("Glucophage 500 mg", "metformin"),
    ("جلوكوفاج", "metformin"),
    ("Losec", "omeprazole"),
    ("Concor", "bisoprolol"),
    ("Xarelto", "rivaroxaban"),
    ("Crestor", "rosuvastatin"),
    ("Flagyl", "metronidazole"),
    ("Zithromax", "azithromycin"),
    ("Tramal", "tramadol"),
    ("Cipralex", "escitalopram"),
    ("Eltroxin", "levothyroxine"),
]:
    m = kb.normalize(written)
    expect(m.generic == generic, f"{written!r} -> {m.generic!r} (expected {generic!r})")

print("\n== case 1: elderly CKD, warfarin + clarithromycin + simvastatin + ibuprofen ==")
p1 = Patient(
    age=72, sex="female", weight_kg=60, serum_creatinine_mg_dl=2.1,
    conditions=["ارتفاع ضغط الدم", "سكري نوع 2", "قصور كلوي مزمن", "قرحة معدية سابقة"],
    allergies=["بنسلين"],
    current_meds=["Warfarin", "Aspirin", "Metoprolol", "Furosemide"],
)
rx1 = ["Clarithromycin", "Simvastatin 40 mg", "Ibuprofen", "Spironolactone", "Amoxicillin"]
r1 = eng.check(p1, rx1)
cats1 = {f.category for f in r1.findings}
sev1 = {f.severity for f in r1.findings}
print(f"  CrCl = {r1.crcl_ml_min:.0f} mL/min, max severity = {r1.max_severity}")
print(f"  categories: {sorted(cats1)}")
for f in r1.findings[:12]:
    print("   ", f.line_en()[:160])
expect(r1.crcl_ml_min is not None and r1.crcl_ml_min < 30, "CrCl computed and < 30")
expect("ddi" in cats1, "pairwise DDI detected")
expect("contraindicated" in sev1, "a contraindicated finding exists (simvastatin+clarithromycin / penicillin allergy)")
expect("renal" in cats1, "renal dose adjustment flagged")
expect("bleeding" in cats1, "bleeding risk flagged (warfarin + aspirin)")
expect("allergy" in cats1, "penicillin allergy flagged")

print("\n== case 1a: allergy direct + cross-reactivity, no duplicate ==")
p1a = Patient(age=40, sex="female", allergies=["بنسلين (طفح)"])
r1a = eng.check(p1a, ["Augmentin", "Ceftriaxone"])
allergy = [f for f in r1a.findings if f.category == "allergy"]
by_drug = {}
for f in allergy:
    by_drug.setdefault(f.drugs[0], []).append(f)
expect(by_drug.get("amoxicillin/clavulanate") and len(by_drug["amoxicillin/clavulanate"]) == 1,
       "penicillin allergy flags Augmentin exactly once")
expect(any(f.severity == "contraindicated" for f in by_drug.get("amoxicillin/clavulanate", [])),
       "penicillin allergy is contraindicated")
expect(any(f.drugs[0] == "ceftriaxone" and f.severity == "moderate" for f in allergy),
       "cephalosporin cross-reactivity is moderate, not contraindicated")

print("\n== case 1b: therapeutic duplication ==")
p1b = Patient(age=55, sex="male", conditions=[], allergies=[], current_meds=["Ibuprofen"])
r1b = eng.check(p1b, ["Diclofenac"])
expect("duplication" in {f.category for f in r1b.findings}, "NSAID duplication flagged")

print("\n== case 2: pregnancy, ACE inhibitor + NSAID ==")
p2 = Patient(age=29, sex="female", pregnant=True, gestational_weeks=24,
             conditions=[], allergies=[], current_meds=["Enalapril"])
r2 = eng.check(p2, ["Ibuprofen", "Doxycycline"])
sev2 = {f.severity for f in r2.findings}
cats2 = {f.category for f in r2.findings}
print(f"  max severity = {r2.max_severity}; categories {sorted(cats2)}")
for f in r2.findings:
    print("   ", f.line_en()[:150])
expect("pregnancy" in cats2, "pregnancy warnings present")
expect("contraindicated" in sev2, "ACE inhibitor in pregnancy is contraindicated")

print("\n== case 3: serotonin syndrome risk ==")
p3 = Patient(age=34, sex="male", conditions=["اكتئاب"], allergies=[],
             current_meds=["Fluoxetine"])
r3 = eng.check(p3, ["Tramadol", "Sumatriptan"])
cats3 = {f.category for f in r3.findings}
print(f"  max severity = {r3.max_severity}; categories {sorted(cats3)}")
for f in r3.findings:
    print("   ", f.line_en()[:150])
expect("serotonin" in cats3, "serotonin toxicity flagged")

print("\n== case 4: elderly anticholinergic burden + Beers ==")
p4 = Patient(age=80, sex="female", conditions=["خرف", "سقوط متكرر"], allergies=[],
             current_meds=["Amitriptyline"])
r4 = eng.check(p4, ["Diphenhydramine", "Oxybutynin"])
cats4 = {f.category for f in r4.findings}
print(f"  max severity = {r4.max_severity}; categories {sorted(cats4)}")
for f in r4.findings:
    print("   ", f.line_en()[:150])
expect("elderly" in cats4, "Beers/anticholinergic findings present")
expect("disease" in cats4, "dementia drug-disease rule fired")

print("\n== case 5: triple whammy ==")
p5 = Patient(age=66, sex="male", weight_kg=80, serum_creatinine_mg_dl=1.3,
             conditions=["فشل القلب"], allergies=[], current_meds=["Lisinopril", "Furosemide"])
r5 = eng.check(p5, ["Diclofenac"])
cats5 = {f.category for f in r5.findings}
print(f"  max severity = {r5.max_severity}; categories {sorted(cats5)}")
for f in r5.findings:
    print("   ", f.line_en()[:150])
expect("nephrotoxicity" in cats5, "triple whammy detected")
expect("disease" in cats5, "NSAID in heart failure flagged")

print("\n== case 6: unknown drug ==")
r6 = eng.check(Patient(age=40, sex="male"), ["FancyNewDrugX"])
expect("name" in {f.category for f in r6.findings}, "unknown drug flagged")

print("\n== engine block rendering ==")
block = r1.to_engine_block("ar")
expect("CrCl" in block and "خطير" in block or "ممنوع" in block, "Arabic engine block renders")

print("\n== KB stats ==")
print(" ", kb.stats())

print("\nRESULT:", "ALL PASSED" if not failures else f"{len(failures)} FAILURES")
sys.exit(1 if failures else 0)
