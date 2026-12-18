"""Headless equivalent of notebook 03 (deterministic mode, no teacher API).

Builds ``data/kb/drug_kb.json`` (curated + DDInter + optional RxNorm), validates
brand/DDI matching, runs the safety engine over all cases and writes the
``pharmacist.jsonl``, ``examiner.jsonl`` and ``drug_names.jsonl`` SFT files.

Run on the Colab VM with:

    python scripts/build_drug_kb.py --project /content/MedAi
"""
from __future__ import annotations

import argparse
import json
import os
import re
import shutil
import sys
import zipfile
from collections import Counter
from pathlib import Path


def _flag(value: str) -> bool:
    return str(value).strip().lower() not in ("0", "false", "no", "off")


parser = argparse.ArgumentParser()
parser.add_argument("--project", default=os.environ.get("MEDAI_DIR", "/content/MedAi"))
parser.add_argument("--download-ddinter", type=_flag, default=True)
parser.add_argument("--min-level", default="minor", choices=["minor", "moderate", "major"])
parser.add_argument("--use-rxnorm", type=_flag, default=True)
parser.add_argument("--rxnorm-limit", type=int, default=30)
parser.add_argument("--exam-variants", type=int, default=6)
args = parser.parse_args()
os.environ["MEDAI_DIR"] = str(Path(args.project).resolve())
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from medai.arabic import is_arabic, normalize_ar  # noqa: E402
from medai.authoring import (ordered_tests_for_profile, patient_from_case,  # noqa: E402
                             prescription_scenarios, render_examiner_report,
                             render_safety_report, rx_for_profile,
                             scripted_student_transcript)
from medai.config import CASES_DIR, KB_DIR, RAW_DIR, SFT_DIR, ensure_dirs  # noqa: E402
from medai.drug_data import DRUGS  # noqa: E402
from medai.drug_kb import (DDINTER_CODES, DDINTER_URL, DrugKB, download_ddinter,  # noqa: E402
                           rxnorm_brands)
from medai.formatting import (dedupe_samples, examiner_sample, knowledge_sample,  # noqa: E402
                              pharmacist_sample, write_jsonl)
from medai.medsafety import MedSafetyEngine, Patient  # noqa: E402
from medai.schemas import Case  # noqa: E402
from medai.scoring import evaluate  # noqa: E402

ensure_dirs()
DOWNLOAD_DDINTER = args.download_ddinter
MIN_LEVEL = args.min_level
USE_RXNORM = args.use_rxnorm
RXNORM_LIMIT = args.rxnorm_limit
N_EXAM_VARIANTS = args.exam_variants

# ---------------------------------------------------------------------------
# 1) DDInter files
# ---------------------------------------------------------------------------
DD_DIR = RAW_DIR / "ddinter"
DD_DIR.mkdir(parents=True, exist_ok=True)

if DOWNLOAD_DDINTER:
    got = download_ddinter(DD_DIR, codes=DDINTER_CODES, retries=2)
    print(f"DDInter downloaded: {len(got)}/{len(DDINTER_CODES)}", flush=True)
else:
    print("DDInter download skipped; using files already on disk", flush=True)

zips = list(DD_DIR.glob("*.zip")) + list(RAW_DIR.glob("*ddinter*.zip")) + list(Path("/content").glob("*.zip"))
for z in zips:
    try:
        with zipfile.ZipFile(z) as zf:
            for name in zf.namelist():
                if name.lower().endswith(".csv") and ("ddinter" in name.lower() or "code_" in name.lower()):
                    target = DD_DIR / Path(name).name
                    if not target.exists():
                        with zf.open(name) as src, open(target, "wb") as dst:
                            shutil.copyfileobj(src, dst)
                        print("extracted:", target.name, flush=True)
    except Exception as exc:  # noqa: BLE001
        print("could not open", z.name, exc, flush=True)

for f in list(DD_DIR.glob("*.csv")):
    m = re.search(r"code[_-]([A-Za-z])(?:\.csv)?$", f.name, re.I)
    if m:
        target = DD_DIR / f"ddinter_{m.group(1).upper()}.csv"
        if f != target and not target.exists():
            f.rename(target)
            print("renamed:", target.name, flush=True)

dd_files = sorted(DD_DIR.glob("ddinter_*.csv"))
print("DDInter files ready:", [f.name for f in dd_files], flush=True)
if not dd_files:
    raise SystemExit(f"No DDInter CSV files found in {DD_DIR}; run with DOWNLOAD_DDINTER=True")

# ---------------------------------------------------------------------------
# 2) DrugKB
# ---------------------------------------------------------------------------
kb = DrugKB()
loaded_rows: dict[str, int] = {}
for f in dd_files:
    try:
        n = kb.load_ddinter(f, min_level=MIN_LEVEL)
        loaded_rows[f.name] = n
        print(f"  {f.name}: +{n} pairs", flush=True)
    except Exception as exc:  # noqa: BLE001
        print(f"  FAILED {f.name}: {exc}", flush=True)

if USE_RXNORM:
    common_list = [
        "paracetamol", "ibuprofen", "diclofenac", "aspirin", "warfarin", "apixaban",
        "rivaroxaban", "clopidogrel", "atorvastatin", "rosuvastatin", "metformin",
        "glimepiride", "insulin glargine", "lisinopril", "losartan", "bisoprolol",
        "amlodipine", "furosemide", "spironolactone", "omeprazole", "pantoprazole",
        "amoxicillin", "azithromycin", "ciprofloxacin", "ceftriaxone", "metronidazole",
        "fluoxetine", "sertraline", "escitalopram", "tramadol", "gabapentin",
        "pregabalin", "levothyroxine", "methotrexate", "allopurinol", "digoxin",
        "amiodarone", "prednisolone", "salbutamol", "theophylline",
    ]
    cache: dict[str, list[str]] = {}
    for g in common_list[:RXNORM_LIMIT]:
        if g in DRUGS:
            brands = rxnorm_brands(g, cache)
            if brands:
                kb.rxnorm[g] = brands[:12]
    print("RxNorm brands:", sum(len(v) for v in kb.rxnorm.values()), flush=True)

kb.save(KB_DIR / "drug_kb.json")
print("\nKB stats:", json.dumps(kb.stats(), ensure_ascii=False), flush=True)
print("saved:", KB_DIR / "drug_kb.json", flush=True)

# ---------------------------------------------------------------------------
# 3) Cases and engine
# ---------------------------------------------------------------------------
case_path = CASES_DIR / "all_cases.jsonl"
if not case_path.exists():
    raise SystemExit("data/cases/all_cases.jsonl missing; run build_case_data.py first")
cases: list[Case] = []
with open(case_path, encoding="utf-8") as f:
    for line in f:
        if line.strip():
            cases.append(Case.from_dict(json.loads(line)))
print("cases loaded:", len(cases), flush=True)

eng = MedSafetyEngine(kb)

# ---------------------------------------------------------------------------
# 4) Brand matching table + regression probes
# ---------------------------------------------------------------------------
examples = ["Panadol", "بنادول", "Augmentin", "أوجمنتين", "Glucophage 500 mg",
            "Crestor", "Xarelto", "Tramal", "Cipralex", "Eltroxin", "Voltaren",
            "Brufen", "Losec", "Concor", "Aldactone"]
print("\nBrand normalization table:")
for name in examples:
    m = kb.normalize(name)
    print(f"  {name:22s} -> {m.generic or '-':24s} [{m.method}] {m.confidence:.2f}")
unknown_examples = [n for n in examples if not kb.normalize(n).generic]
print("unknown examples:", unknown_examples or "none")

BRAND_TESTS = [
    ("Panadol", "paracetamol"), ("بنادول", "paracetamol"),
    ("Augmentin", "amoxicillin/clavulanate"), ("أوجمنتين", "amoxicillin/clavulanate"),
    ("Glucophage", "metformin"), ("جلوكوفاج", "metformin"),
    ("Brufen", "ibuprofen"), ("Voltaren", "diclofenac"),
    ("Crestor", "rosuvastatin"), ("Concor", "bisoprolol"),
    ("Xarelto", "rivaroxaban"), ("Losec", "omeprazole"),
    ("Eltroxin", "levothyroxine"), ("Cipralex", "escitalopram"),
    ("Aldactone", "spironolactone"), ("Tramal", "tramadol"),
]
brand_ok, brand_bad = 0, []
for written, expected in BRAND_TESTS:
    got = kb.normalize(written).generic
    if got == expected:
        brand_ok += 1
    else:
        brand_bad.append((written, expected, got))

DDI_TESTS = [
    ("warfarin", "ibuprofen", {"major", "contraindicated"}),
    ("warfarin", "clarithromycin", {"major", "moderate"}),
    ("digoxin", "amiodarone", {"major", "moderate"}),
    ("simvastatin", "clarithromycin", {"major", "contraindicated"}),
    ("tramadol", "fluoxetine", {"major", "moderate"}),
    ("lisinopril", "spironolactone", {"major", "moderate"}),
    ("clopidogrel", "omeprazole", {"moderate", "major"}),
    ("methotrexate", "ibuprofen", {"major", "contraindicated"}),
]
ddi_ok, ddi_bad = 0, []
print("\nDDI probes:")
for a, b, allowed in DDI_TESTS:
    rec = kb.lookup(a, b)
    sev = rec["severity"] if rec else "none"
    src = rec.get("source") if rec else "-"
    print(f"  {a} + {b}: {sev} ({src})")
    if sev in allowed:
        ddi_ok += 1
    else:
        ddi_bad.append((a, b, sev, sorted(allowed)))
print(f"brand tests: {brand_ok}/{len(BRAND_TESTS)} | DDI tests: {ddi_ok}/{len(DDI_TESTS)}")
if brand_bad:
    print("brand failures:", brand_bad)
if ddi_bad:
    print("DDI failures:", ddi_bad)

# ---------------------------------------------------------------------------
# 5) Pharmacist reviews (deterministic)
# ---------------------------------------------------------------------------
pharm_samples: list[dict] = []
for case in cases:
    patient = patient_from_case(case)
    for scenario in prescription_scenarios(case):
        for language in ("ar", "en"):
            try:
                report = eng.check(patient, scenario["drugs"])
            except Exception as exc:  # noqa: BLE001
                print("  engine error:", case.case_id, scenario["name"], exc)
                continue
            block = report.to_engine_block(language)
            fallback = render_safety_report(report, language, case)
            sample = pharmacist_sample(case, scenario["drugs"], block, fallback, language)
            if sample:
                sample["source"] = "deterministic"
                sample["severity"] = report.clinical_max_severity
                sample["scenario"] = scenario["name"]
                pharm_samples.append(sample)
print(f"\npharmacist reviews accepted: {len(pharm_samples)}", flush=True)

# ---------------------------------------------------------------------------
# 6) Examiner reports (deterministic)
# ---------------------------------------------------------------------------
exam_samples: list[dict] = []
for case in cases:
    patient = patient_from_case(case)
    for profile in ("excellent", "average", "weak"):
        for language in ("ar", "en"):
            ordered = ordered_tests_for_profile(case, profile)
            rx = rx_for_profile(case, profile, eng)
            report = eng.check(patient, rx)
            for variant in range(N_EXAM_VARIANTS):
                transcript = scripted_student_transcript(
                    case, profile, language, variant=variant)
                score = evaluate(case, transcript, ordered, rx, report,
                                 student_diagnosis=case.diagnosis_ar if language == "ar" else case.diagnosis_en)
                fallback = render_examiner_report(case, score, language)
                sample = examiner_sample(case, transcript, ordered, rx,
                                         report.to_engine_block(language), score, fallback, language)
                if sample:
                    sample["source"] = "deterministic"
                    sample["profile"] = profile
                    sample["variant"] = variant
                    sample["severity"] = report.clinical_max_severity
                    exam_samples.append(sample)
print(f"examiner reports accepted: {len(exam_samples)}", flush=True)

# ---------------------------------------------------------------------------
# 7) Drug name questions
# ---------------------------------------------------------------------------
name_samples: list[dict] = []
for generic, rec in DRUGS.items():
    ar_name = rec["ar"][0] if rec.get("ar") else generic
    cls = rec.get("cls", "")
    brands = [b for b in rec.get("brands", []) if b][:4]
    if not brands:
        continue

    for brand in brands[:2]:
        if is_arabic(brand):
            q = f"ما المادة الفعالة (الاسم العلمي) للدواء {brand}؟"
            a = f"{brand} يحتوي على {generic} ({ar_name}). الفئة الدوائية: {cls}."
            lang = "ar"
        else:
            q = f"What is the active ingredient (generic name) in {brand}?"
            a = (f"{brand} contains {generic} ({ar_name}). Drug class: {cls}.")
            lang = "en"
        s = knowledge_sample(q, a, lang)
        if s:
            s["source"] = "drug_names"
            name_samples.append(s)

    brand_list_ar = "، ".join(brands[:3])
    s = knowledge_sample(
        f"اذكر أسماء تجارية لدواء {generic} ({ar_name}).",
        f"من الأسماء التجارية الشائعة: {brand_list_ar}. الاسم العلمي: {generic}.",
        "ar")
    if s:
        s["source"] = "drug_names"
        name_samples.append(s)

    s = knowledge_sample(
        f"Name common brand names for {generic} ({ar_name}).",
        f"Common brands include: {', '.join(brands[:3])}. Generic: {generic}.",
        "en")
    if s:
        s["source"] = "drug_names"
        name_samples.append(s)

    if cls:
        s = knowledge_sample(f"ما الفئة الدوائية لدواء {generic}؟",
                             f"{generic} ({ar_name}) ينتمي إلى فئة: {cls}.", "ar")
        if s:
            s["source"] = "drug_names"
            name_samples.append(s)
print("drug name samples accepted:", len(name_samples), flush=True)

# ---------------------------------------------------------------------------
# 8) Engine smoke over all cases
# ---------------------------------------------------------------------------
smoke_rows = []
unsafe_no_alert = []
for case in cases:
    patient = patient_from_case(case)
    for scenario in prescription_scenarios(case):
        rep = eng.check(patient, scenario["drugs"])
        row = {
            "case_id": case.case_id,
            "scenario": scenario["name"],
            "intent": scenario["intent"],
            "drugs": scenario["drugs"],
            "severity": rep.clinical_max_severity,
            "categories": sorted({f.category for f in rep.findings}),
            "findings": len(rep.findings),
            "unknown": rep.unknown,
        }
        smoke_rows.append(row)
        if scenario["intent"] == "unsafe" and rep.clinical_max_severity in ("none", "info", "minor", "moderate"):
            unsafe_no_alert.append((case.case_id, scenario["name"], rep.clinical_max_severity))

sev_counts = Counter(r["severity"] for r in smoke_rows)
cat_counts = Counter(c for r in smoke_rows for c in r["categories"])
no_finding_cases = sorted({r["case_id"] for r in smoke_rows}
                          - {r["case_id"] for r in smoke_rows if r["findings"]})
all_unknown = Counter(u for r in smoke_rows for u in r["unknown"])
print("\nengine scenarios:", len(smoke_rows))
print("severity distribution:", dict(sev_counts))
print("top categories:", dict(cat_counts.most_common(10)))
print("cases with no finding in any scenario:", no_finding_cases or "none")
print("unsafe scenarios without strong alert:", unsafe_no_alert or "none")
print("unknown drug names in scenarios:", dict(all_unknown))

with open(KB_DIR / "engine_smoke.json", "w", encoding="utf-8") as f:
    json.dump({"rows": smoke_rows, "severity": dict(sev_counts),
               "categories": dict(cat_counts), "no_finding_cases": no_finding_cases},
              f, ensure_ascii=False, indent=2)

with open(KB_DIR / "kb_verify.json", "w", encoding="utf-8") as f:
    json.dump({
        "brand_ok": brand_ok, "brand_total": len(BRAND_TESTS), "brand_failures": brand_bad,
        "ddi_ok": ddi_ok, "ddi_total": len(DDI_TESTS), "ddi_failures": ddi_bad,
        "unknown_examples": unknown_examples,
        "unknown_in_scenarios": dict(all_unknown),
        "severity": dict(sev_counts),
        "unsafe_no_alert": unsafe_no_alert,
        "no_finding_cases": no_finding_cases,
        "ddinter_files": {f.name: loaded_rows.get(f.name, 0) for f in dd_files},
    }, f, ensure_ascii=False, indent=2)

# ---------------------------------------------------------------------------
# 9) Dedupe, save, stats
# ---------------------------------------------------------------------------
pharm_samples = dedupe_samples(pharm_samples)
exam_samples = dedupe_samples(exam_samples)
name_samples = dedupe_samples(name_samples)

write_jsonl(pharm_samples, SFT_DIR / "pharmacist.jsonl")
write_jsonl(exam_samples, SFT_DIR / "examiner.jsonl")
write_jsonl(name_samples, SFT_DIR / "drug_names.jsonl")

kb_stats = {
    "kb": kb.stats(),
    "ddinter_files": {f.name: loaded_rows.get(f.name, 0) for f in dd_files},
    "pharmacist_samples": len(pharm_samples),
    "pharmacist_by_lang": dict(Counter(s["lang"] for s in pharm_samples)),
    "pharmacist_by_severity": dict(Counter(s.get("severity") for s in pharm_samples)),
    "examiner_samples": len(exam_samples),
    "examiner_variants": N_EXAM_VARIANTS,
    "examiner_by_lang": dict(Counter(s["lang"] for s in exam_samples)),
    "drug_name_samples": len(name_samples),
    "engine_smoke": dict(sev_counts),
}
with open(KB_DIR / "kb_stats.json", "w", encoding="utf-8") as f:
    json.dump(kb_stats, f, ensure_ascii=False, indent=2)
print("\n" + json.dumps(kb_stats, ensure_ascii=False, indent=2))
print("KB_BUILD_DONE", {"verify": str(KB_DIR / "kb_verify.json")})
