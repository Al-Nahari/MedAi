"""Headless equivalent of notebook 02 (deterministic mode).

Builds the seed case bank, patient/lab SFT data and case statistics without a
teacher API key. Run on the Colab VM with:

    python scripts/build_case_data.py --project /content/MedAi
"""
from __future__ import annotations

import argparse
import json
import os
import sys
from collections import Counter
from pathlib import Path

parser = argparse.ArgumentParser()
parser.add_argument("--project", default=os.environ.get("MEDAI_DIR", "/content/MedAi"))
parser.add_argument("--variants", type=int, default=6,
                    help="N_DIALOGUE_VARIANTS (production notebook value: 6)")
args = parser.parse_args()
os.environ["MEDAI_DIR"] = str(Path(args.project).resolve())
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import matplotlib  # noqa: E402
matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402

from medai.authoring import (breaks_character, leaks_diagnosis,  # noqa: E402
                             render_lab_panel, scripted_patient_dialogue)
from medai.config import CASES_DIR, SFT_DIR, ensure_dirs  # noqa: E402
from medai.formatting import (dedupe_samples, lab_sample, patient_sample,  # noqa: E402
                              write_jsonl)
from medai.schemas import Case, validate_case_dict  # noqa: E402
from medai.seeds import all_seed_cases, save_seed_cases  # noqa: E402

ensure_dirs()
N_DIALOGUE_VARIANTS = int(args.variants)

# ---------------------------------------------------------------------------
# 1) Seed cases and case bank (deterministic mode: no teacher)
# ---------------------------------------------------------------------------
seed_cases = all_seed_cases()
save_seed_cases(CASES_DIR / "seed_cases.jsonl")
print(f"seed cases: {len(seed_cases)}")
for c in seed_cases:
    print(f"  {c.case_id:26s} | {c.specialty:18s} | {c.difficulty:8s} | "
          f"{c.diagnosis_ar[:40]:40s} | checklist={len(c.checklist)}")

generated: list[Case] = []
print("teacher key unavailable: using seed cases only (deterministic mode)")

cases: list[Case] = []
for c in seed_cases + generated:
    d = c.to_dict()
    errs = validate_case_dict(d)
    if errs:
        print("  excluded", c.case_id, errs[:3])
        continue
    if not d.get("investigations"):
        print("  excluded (no investigations)", c.case_id)
        continue
    cases.append(c)

by_id = {c.case_id: c for c in cases}
cases = list(by_id.values())
cases.sort(key=lambda c: (c.source != "seed_expert", c.specialty, c.case_id))

with open(CASES_DIR / "all_cases.jsonl", "w", encoding="utf-8") as f:
    for c in cases:
        f.write(json.dumps(c.to_dict(), ensure_ascii=False) + "\n")
with open(CASES_DIR / "generated_cases.jsonl", "w", encoding="utf-8") as f:
    for c in generated:
        f.write(json.dumps(c.to_dict(), ensure_ascii=False) + "\n")

print("total cases:", len(cases))
print("by specialty:", dict(Counter(c.specialty for c in cases)))
print("by source:", dict(Counter(c.source for c in cases)))


# ---------------------------------------------------------------------------
# 2) Patient dialogues
# ---------------------------------------------------------------------------
patient_samples: list[dict] = []
leaked = 0

for case in cases:
    for language in ("ar", "en"):
        for profile in ("excellent", "average", "weak"):
            for variant in range(N_DIALOGUE_VARIANTS):
                dialogue = scripted_patient_dialogue(
                    case, language=language, profile=profile, variant=variant)
                sample = patient_sample(case, dialogue, language)
                if sample:
                    patient_samples.append(sample)

for s in patient_samples:
    case = by_id.get(s["case_id"])
    if not case:
        continue
    if any(leaks_diagnosis(m["content"], case) for m in s["messages"] if m["role"] == "assistant"):
        leaked += 1
    if any(breaks_character(m["content"]) for m in s["messages"] if m["role"] == "assistant"):
        print("  character break in", s["case_id"], s["lang"])

print(f"patient dialogues accepted: {len(patient_samples)} | leaked: {leaked}")


# ---------------------------------------------------------------------------
# 3) Lab / imaging reports
# ---------------------------------------------------------------------------
def requests_for_case(case: Case, language: str) -> list[str]:
    spec = case.hidden.get("investigations", {}) or {}
    required = list(spec.get("required", []) or [])
    optional = list(spec.get("optional", []) or [])
    discouraged = list(spec.get("discouraged", []) or [])
    out: list[str] = []
    if required:
        out.append("، ".join(required[:4]) if language == "ar" else ", ".join(required[:4]))
        out.append("، ".join(required[:2]) if language == "ar" else ", ".join(required[:2]))
    if optional:
        out.append("، ".join(required[:2] + optional[:2]) if language == "ar" else ", ".join(required[:2] + optional[:2]))
    out.append("كل الفحوصات" if language == "ar" else "full panel")
    if discouraged:
        out.append("، ".join(discouraged[:2]) if language == "ar" else ", ".join(discouraged[:2]))
    seen, uniq = set(), []
    for r in out:
        if r and r not in seen:
            seen.add(r)
            uniq.append(r)
    return uniq


lab_samples: list[dict] = []
for case in cases:
    for language in ("ar", "en"):
        for request in requests_for_case(case, language):
            report = render_lab_panel(case, request, language)
            sample = lab_sample(case, request, report, language)
            if sample:
                lab_samples.append(sample)

print(f"lab reports accepted: {len(lab_samples)}")


# ---------------------------------------------------------------------------
# 4) Dedupe, save and stats
# ---------------------------------------------------------------------------
patient_samples = dedupe_samples(patient_samples)
lab_samples = dedupe_samples(lab_samples)

write_jsonl(patient_samples, SFT_DIR / "patient.jsonl")
write_jsonl(lab_samples, SFT_DIR / "lab.jsonl")

case_stats = {
    "cases": len(cases),
    "dialogue_variants": N_DIALOGUE_VARIANTS,
    "seeds": sum(1 for c in cases if c.source == "seed_expert"),
    "generated": sum(1 for c in cases if c.source == "teacher"),
    "by_specialty": dict(Counter(c.specialty for c in cases)),
    "patient_samples": len(patient_samples),
    "patient_by_lang": dict(Counter(s["lang"] for s in patient_samples)),
    "patient_by_case": len({s["case_id"] for s in patient_samples}),
    "lab_samples": len(lab_samples),
    "lab_by_lang": dict(Counter(s["lang"] for s in lab_samples)),
    "leaked_dialogues": leaked,
}
with open(CASES_DIR / "case_stats.json", "w", encoding="utf-8") as f:
    json.dump(case_stats, f, ensure_ascii=False, indent=2)

fig, axes = plt.subplots(1, 2, figsize=(11, 4))
spec = case_stats["by_specialty"]
axes[0].barh(list(spec.keys()), list(spec.values()), color="#2b6cb0")
axes[0].set_title("Cases by specialty")
axes[1].bar(["patient AR", "patient EN", "lab AR", "lab EN"],
            [case_stats["patient_by_lang"].get("ar", 0), case_stats["patient_by_lang"].get("en", 0),
             case_stats["lab_by_lang"].get("ar", 0), case_stats["lab_by_lang"].get("en", 0)],
            color=["#2f855a", "#68d391", "#dd6b20", "#f6ad55"])
axes[1].set_title("Samples by task and language")
plt.tight_layout()
png = CASES_DIR / "case_stats.png"
plt.savefig(png, dpi=140)
plt.close(fig)

print(json.dumps(case_stats, ensure_ascii=False, indent=2))
print("CASE_BUILD_DONE", {"png": str(png), "leaked": leaked})
if leaked:
    raise SystemExit("diagnosis leakage detected; refuse to ship patient data")
