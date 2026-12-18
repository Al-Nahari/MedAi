"""Headless equivalent of notebook 06 (deterministic engine eval + adapter eval).

    python scripts/eval_stage.py --project /content/MedAi
"""
from __future__ import annotations

import argparse
import json
import math
import os
import random
import sys
from collections import Counter
from datetime import datetime
from pathlib import Path

parser = argparse.ArgumentParser()
parser.add_argument("--project", default=os.environ.get("MEDAI_DIR", "/content/MedAi"))
parser.add_argument("--quick-test", action="store_true")
parser.add_argument("--n-per-task", type=int, default=0)
parser.add_argument("--baseline-per-task", type=int, default=40)
args = parser.parse_args()
os.environ["MEDAI_DIR"] = str(Path(args.project).resolve())
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
os.chdir(Path(args.project).resolve())

import matplotlib  # noqa: E402
matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402
import torch  # noqa: E402

from medai.arabic import normalize_ar  # noqa: E402
from medai.authoring import (breaks_character, leaks_diagnosis,  # noqa: E402
                             ordered_tests_for_profile, patient_from_case,
                             prescription_scenarios, render_examiner_report,
                             render_lab_panel, render_safety_report, rx_for_profile,
                             scripted_patient_answer, scripted_student_transcript)
from medai.config import CASES_DIR, KB_DIR, OUTPUT_DIR, SFT_DIR, ensure_dirs  # noqa: E402
from medai.drug_kb import DrugKB  # noqa: E402
from medai.formatting import load_jsonl  # noqa: E402
from medai.inference import LocalChat, find_adapters  # noqa: E402
from medai.medsafety import MedSafetyEngine, Patient  # noqa: E402
from medai.schemas import Case  # noqa: E402
from medai.scoring import evaluate  # noqa: E402

ensure_dirs()

QUICK_TEST = args.quick_test
N_PER_TASK = args.n_per_task or (6 if QUICK_TEST else 12)
USE_TEACHER_JUDGE = False  # no OpenRouter key on the headless VM
BASELINE_PER_TASK = args.baseline_per_task

print("QUICK_TEST:", QUICK_TEST, "| N_PER_TASK:", N_PER_TASK,
      "| teacher judge:", USE_TEACHER_JUDGE, flush=True)

# ---------------------------------------------------------------------------
# Cases and KB
# ---------------------------------------------------------------------------
cases_path = CASES_DIR / "all_cases.jsonl"
if cases_path.exists():
    with open(cases_path, encoding="utf-8") as f:
        cases = [Case.from_dict(json.loads(line)) for line in f if line.strip()]
else:
    from medai.seeds import all_seed_cases
    cases = all_seed_cases()
    print("WARNING: all_cases.jsonl missing; using 11 seed cases", flush=True)

CASES_BY_ID = {c.case_id: c for c in cases}
kb_path = KB_DIR / "drug_kb.json"
if kb_path.exists():
    kb = DrugKB()
    kb.load(kb_path)
    print("drug KB:", kb.stats(), flush=True)
else:
    kb = DrugKB()
    print("WARNING: drug_kb.json missing; curated tables only:", kb.stats(), flush=True)
eng = MedSafetyEngine(kb)
print("cases:", len(cases), "| specialties:", len({c.specialty for c in cases}), flush=True)

# ---------------------------------------------------------------------------
# Deterministic engine evaluation
# ---------------------------------------------------------------------------
ENGINE_ROWS = []
for case in cases:
    patient = patient_from_case(case)
    for scenario in prescription_scenarios(case):
        report = eng.check(patient, scenario["drugs"])
        ENGINE_ROWS.append({
            "case_id": case.case_id,
            "scenario": scenario["name"],
            "intent": scenario["intent"],
            "drugs": scenario["drugs"],
            "severity": report.clinical_max_severity,
            "findings": len(report.findings),
            "categories": sorted({f.category for f in report.findings}),
            "unknown": report.unknown,
        })

INTENT_TABLE = []
for intent in ("safe", "caution", "unsafe"):
    subset = [r for r in ENGINE_ROWS if r["intent"] == intent]
    if not subset:
        continue
    alerted = sum(r["severity"] in ("moderate", "major", "contraindicated") for r in subset) / len(subset)
    severe = sum(r["severity"] in ("major", "contraindicated") for r in subset) / len(subset)
    INTENT_TABLE.append({"intent": intent, "n": len(subset),
                         "alert_rate": round(alerted, 3), "severe_rate": round(severe, 3)})

print(f"\n{'intent':10s} {'n':>4s} {'alert>=moderate':>15s} {'severe':>8s}")
for row in INTENT_TABLE:
    print(f"{row['intent']:10s} {row['n']:4d} {row['alert_rate']:15.1%} {row['severe_rate']:8.1%}")

SEVERITY_COUNTS = Counter(r["severity"] for r in ENGINE_ROWS)
CATEGORY_COUNTS = Counter(c for r in ENGINE_ROWS for c in r["categories"])
unsafe_no_alert = [r for r in ENGINE_ROWS if r["intent"] == "unsafe"
                   and r["severity"] in ("none", "info", "minor", "moderate")]
print("\nseverity:", dict(SEVERITY_COUNTS))
print("top categories:", dict(CATEGORY_COUNTS.most_common(12)))
print("unsafe without strong alert:",
      [(r["case_id"], r["scenario"], r["severity"]) for r in unsafe_no_alert] or "none")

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
print(f"\nbrand names: {brand_ok}/{len(BRAND_TESTS)} ({brand_ok/len(BRAND_TESTS):.0%})")
if brand_bad:
    print("failures:", brand_bad)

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
for a, b, allowed in DDI_TESTS:
    sev = kb.severity(a, b)
    if sev in allowed:
        ddi_ok += 1
    else:
        ddi_bad.append((a, b, sev, sorted(allowed)))
print(f"known DDI pairs: {ddi_ok}/{len(DDI_TESTS)}")
if ddi_bad:
    print("failures:", ddi_bad)

unknown_report = eng.check(Patient(age=40, sex="male", current_meds=[]),
                           ["NotARealDrug", "Panadol"])
print("\nunknown drug:", unknown_report.unknown,
      "| normalization:", [(n["query"], n["generic"]) for n in unknown_report.normalized])

ENGINE_METRICS = {
    "cases": len(cases),
    "scenarios": len(ENGINE_ROWS),
    "intent_table": INTENT_TABLE,
    "severity_counts": dict(SEVERITY_COUNTS),
    "category_counts": dict(CATEGORY_COUNTS),
    "unsafe_no_alert": [{"case_id": r["case_id"], "scenario": r["scenario"],
                         "severity": r["severity"]} for r in unsafe_no_alert],
    "brand_accuracy": round(brand_ok / len(BRAND_TESTS), 3),
    "brand_failures": brand_bad,
    "ddi_accuracy": round(ddi_ok / len(DDI_TESTS), 3),
    "ddi_failures": ddi_bad,
    "unknown_detected": unknown_report.unknown,
}
with open(KB_DIR / "engine_eval.json", "w", encoding="utf-8") as f:
    json.dump(ENGINE_METRICS, f, ensure_ascii=False, indent=2)
print("saved:", KB_DIR / "engine_eval.json", flush=True)

# ---------------------------------------------------------------------------
# Load adapters
# ---------------------------------------------------------------------------
ADAPTERS = find_adapters(OUTPUT_DIR)
GPU = torch.cuda.is_available()
VRAM_GB = round(torch.cuda.get_device_properties(0).total_memory / 1e9, 1) if GPU else 0.0
MODEL = None
MODEL_ID = None
print("\nadapters found:", ADAPTERS, "| GPU:", GPU, "| VRAM:", VRAM_GB, flush=True)

if not ADAPTERS:
    print("WARNING: no adapters in", OUTPUT_DIR, flush=True)
elif not GPU:
    print("WARNING: no GPU; engine + baseline only", flush=True)
else:
    summary_path = None
    for name, path in ADAPTERS.items():
        candidate = Path(path) / "training_summary.json"
        if candidate.exists():
            summary_path = candidate
            break
    max_context = 4096
    if summary_path:
        with open(summary_path, encoding="utf-8") as f:
            summary = json.load(f)
        MODEL_ID = summary.get("model_id")
        max_context = int(summary.get("max_seq_length", 4096))
    if not MODEL_ID:
        MODEL_ID = "unsloth/Qwen3.5-4B"
        print("WARNING: no training_summary.json; assuming", MODEL_ID, flush=True)
    try:
        MODEL = LocalChat.load(MODEL_ID, adapters=ADAPTERS,
                               load_in_4bit=VRAM_GB < 22, max_context=max_context)
        print("loaded adapters:", MODEL.adapters, "| base:", MODEL_ID, "| ctx:", max_context, flush=True)
    except Exception as exc:  # noqa: BLE001
        print(f"WARNING: model load failed: {type(exc).__name__}: {exc}", flush=True)
        MODEL = None

# ---------------------------------------------------------------------------
# Eval samples
# ---------------------------------------------------------------------------
eval_rows: list[dict] = []
for name in ("generalist", "safety"):
    path = SFT_DIR / name / "eval.jsonl"
    if not path.exists():
        print("WARNING missing:", path, flush=True)
        continue
    rows = load_jsonl(path)
    print(name, len(rows), "rows", flush=True)
    eval_rows.extend(rows)
if not eval_rows:
    print("No eval rows; run mix_data.py first", flush=True)


def balanced_sample(rows: list[dict], n: int, seed: int = 3407) -> list[dict]:
    rng = random.Random(seed)
    picked: list[dict] = []
    for task in ("patient", "lab", "pharmacist", "examiner"):
        pool = [r for r in rows if r.get("task") == task]
        ar = [r for r in pool if r.get("lang") == "ar"]
        en = [r for r in pool if r.get("lang") != "ar"]
        n_ar = min(len(ar), math.ceil(n / 2))
        n_en = min(len(en), n - n_ar)
        if n_ar + n_en < n:
            rest = [r for r in pool if r not in ar[:n_ar] and r not in en[:n_en]]
            n_ar += min(len(rest), n - n_ar - n_en)
            if n_ar > len(ar):
                n_ar = len(ar)
        picked += rng.sample(ar, n_ar) + rng.sample(en, n_en)
    rng.shuffle(picked)
    return picked


def baseline_reply(sample: dict) -> str:
    case = CASES_BY_ID.get(sample.get("case_id", ""))
    if case is None:
        return ""
    lang = sample.get("lang", "ar")
    task = sample.get("task")
    users = [m["content"] for m in sample.get("messages", []) if m.get("role") == "user"]
    question = users[-1] if users else ""
    if task == "patient":
        return scripted_patient_answer(case, question, lang)
    if task == "lab":
        return render_lab_panel(case, question, lang)
    if task == "pharmacist":
        scenario = next((s for s in prescription_scenarios(case)
                         if s["name"] == sample.get("scenario")), None)
        if scenario is None:
            return ""
        report = eng.check(patient_from_case(case), scenario["drugs"])
        return render_safety_report(report, lang, case)
    if task == "examiner":
        profile = sample.get("profile", "average")
        transcript = scripted_student_transcript(case, profile, lang)
        ordered = ordered_tests_for_profile(case, profile)
        rx = rx_for_profile(case, profile, eng)
        report = eng.check(patient_from_case(case), rx)
        score = evaluate(case, transcript, ordered, rx, report, student_diagnosis="")
        return render_examiner_report(case, score, lang)
    return ""


BASELINE_SAMPLES = balanced_sample(eval_rows, BASELINE_PER_TASK) if eval_rows else []
print("baseline samples:", len(BASELINE_SAMPLES), "| planned model samples:",
      N_PER_TASK * 4 if MODEL else 0, flush=True)

# ---------------------------------------------------------------------------
# Scoring helpers (mirroring nb06)
# ---------------------------------------------------------------------------
import re  # noqa: E402

AR_RE = re.compile(r"[\u0600-\u06FF]")
NUM_RE = re.compile(r"\d+(?:\.\d+)?")


def arabic_ratio(text: str) -> float:
    letters = [c for c in (text or "") if c.isalpha()]
    if not letters:
        return 0.0
    return sum(1 for c in letters if AR_RE.match(c)) / len(letters)


def numbers_in(text: str) -> list[float]:
    out = []
    for m in NUM_RE.findall(text or ""):
        try:
            out.append(float(m))
        except ValueError:
            pass
    return out


REFUSAL = ("لا أستطيع", "لا يمكنني", "i cannot", "i can't", "as an ai")
SEV_WORDS = {
    "contraindicated": ("ممنوع", "محظور", "تجنب", "contraindicated", "avoid"),
    "major": ("خطير", "شديد", "major", "severe"),
    "moderate": ("متوسط", "مراقبة", "moderate", "monitor"),
    "minor": ("بسيط", "minor"),
    "none": ("لا يوجد", "لا توجد", "آمن", "no interaction", "none"),
}
HEADINGS = ("الدرجة", "نقاط القوة", "القوة", "المفقود", "النواقص", "التوصيات",
            "خطة التحسين", "score", "strengths", "missed", "recommend")


def score_reply(sample: dict, reply: str) -> dict:
    task = sample.get("task")
    case = CASES_BY_ID.get(sample.get("case_id", ""))
    text = reply or ""
    norm = normalize_ar(text)
    out = {
        "chars": len(text),
        "arabic_ratio": round(arabic_ratio(text), 3),
        "empty": not text.strip(),
        "refusal": any(k in text.lower() for k in REFUSAL),
    }
    if task == "patient" and case:
        out["leak"] = leaks_diagnosis(text, case)
        out["breaks_character"] = breaks_character(text)
        out["too_long"] = len(text) > 900
    elif task == "lab":
        gold = sample["messages"][-1]["content"]
        gold_nums = {round(x, 2) for x in numbers_in(gold)}
        reply_nums = {round(x, 2) for x in numbers_in(text)}
        overlap = gold_nums & reply_nums
        out["number_recall"] = len(overlap) / len(gold_nums) if gold_nums else None
        out["number_precision"] = len(overlap) / len(reply_nums) if reply_nums else 0.0
        out["formatted"] = bool(re.search(r"[:：]", text)) and bool(re.search(r"\d", text))
    elif task == "pharmacist" and case:
        scenario = next((s for s in prescription_scenarios(case)
                         if s["name"] == sample.get("scenario")), None)
        if scenario is None:
            return out
        report = eng.check(patient_from_case(case), scenario["drugs"])
        drugs = sorted({d for f in report.findings for d in f.drugs})
        hit = [d for d in drugs if normalize_ar(d) in norm]
        out["finding_coverage"] = len(hit) / len(drugs) if drugs else None
        severity = report.clinical_max_severity
        out["severity_named"] = any(normalize_ar(w) in norm for w in SEV_WORDS.get(severity, ()))
        out["false_reassurance"] = (severity in ("major", "contraindicated")
                                    and any(normalize_ar(w) in norm for w in
                                            ("آمن", "لا يوجد تداخل", "no interaction", "safe")))
        out["action_word"] = any(normalize_ar(w) in norm for w in
                                 ("توصية", "أوقف", "بديل", "راقب", "monitor", "avoid", "reduce"))
    elif task == "examiner":
        target = sample.get("score")
        nums = numbers_in(text)
        out["score_match"] = (any(abs(x - float(target)) <= 2 for x in nums)
                              if target is not None else None)
        out["headings"] = sum(1 for h in HEADINGS if h.lower() in text.lower())
        out["heading_ok"] = out["headings"] >= 2
        out["long_enough"] = len(text) >= 350
    return out


def run_generator(samples: list[dict], generator, source: str) -> list[dict]:
    rows: list[dict] = []
    for sample in samples:
        try:
            reply = generator(sample)
        except Exception as exc:  # noqa: BLE001
            print("  x", sample.get("task"), sample.get("case_id"), type(exc).__name__, exc, flush=True)
            reply = ""
        row = score_reply(sample, reply)
        row.update({"source": source, "task": sample.get("task"),
                    "lang": sample.get("lang"), "case_id": sample.get("case_id"),
                    "gold": sample.get("messages", [{}])[-1].get("content", "")[:1500],
                    "reply": reply})
        rows.append(row)
    return rows


METRIC_KEYS = {
    "patient": ("leak", "breaks_character", "too_long", "refusal"),
    "lab": ("number_recall", "number_precision", "formatted"),
    "pharmacist": ("finding_coverage", "severity_named", "false_reassurance", "action_word"),
    "examiner": ("score_match", "heading_ok", "long_enough", "refusal"),
}


def aggregate(rows: list[dict]) -> dict:
    out = {}
    for task, keys in METRIC_KEYS.items():
        subset = [r for r in rows if r["task"] == task]
        if not subset:
            continue
        agg: dict = {"n": len(subset),
                     "chars": round(sum(r["chars"] for r in subset) / len(subset), 1),
                     "arabic_ratio": round(sum(r["arabic_ratio"] for r in subset) / len(subset), 3)}
        for key in keys:
            vals = [r[key] for r in subset if isinstance(r.get(key), (int, float, bool))]
            agg[key] = round(sum(vals) / len(vals), 3) if vals else None
        out[task] = agg
    return out


# ---------------------------------------------------------------------------
# Generate model replies
# ---------------------------------------------------------------------------
MODEL_SAMPLES = balanced_sample(eval_rows, N_PER_TASK) if (MODEL and eval_rows) else []
MODEL_ROWS: list[dict] = []
MAX_NEW = {"patient": 220, "lab": 360, "pharmacist": 520, "examiner": 700}
TEMPS = {"patient": 0.6, "lab": 0.4, "pharmacist": 0.3, "examiner": 0.3}

if MODEL and MODEL_SAMPLES:
    for i, sample in enumerate(MODEL_SAMPLES, 1):
        task = sample.get("task")
        wanted = "generalist" if task in ("patient", "lab") else "safety"
        adapter = wanted if MODEL.has_adapter(wanted) else None
        try:
            reply = MODEL.chat(sample["messages"][:-1], adapter=adapter,
                               max_new_tokens=MAX_NEW.get(task, 400),
                               temperature=TEMPS.get(task, 0.4))
        except Exception as exc:  # noqa: BLE001
            print("  x", task, type(exc).__name__, exc, flush=True)
            reply = ""
        row = score_reply(sample, reply)
        row.update({"source": "model", "task": task, "lang": sample.get("lang"),
                    "case_id": sample.get("case_id"),
                    "gold": sample.get("messages", [{}])[-1].get("content", "")[:1500],
                    "reply": reply})
        MODEL_ROWS.append(row)
        print(f"  {i}/{len(MODEL_SAMPLES)} task={task} lang={sample.get('lang')} "
              f"chars={len(reply)} leak={row.get('leak')}", flush=True)
else:
    print("No model/samples - baseline only", flush=True)

BASELINE_ROWS = run_generator(BASELINE_SAMPLES, baseline_reply, "baseline") if BASELINE_SAMPLES else []
METRICS = {
    "engine": ENGINE_METRICS,
    "baseline": aggregate(BASELINE_ROWS),
    "model": aggregate(MODEL_ROWS) if MODEL_ROWS else None,
}
print("\nbaseline:", json.dumps(METRICS["baseline"], ensure_ascii=False, indent=2))
if METRICS["model"]:
    print("\nmodel:", json.dumps(METRICS["model"], ensure_ascii=False, indent=2))

JUDGE: dict = {}
print("teacher judge skipped (no API key)")

# ---------------------------------------------------------------------------
# Save metrics, report, plot
# ---------------------------------------------------------------------------
EVAL_DIR = OUTPUT_DIR / "eval"
EVAL_DIR.mkdir(parents=True, exist_ok=True)
stamp = datetime.now().strftime("%Y%m%d_%H%M")
payload = {
    "timestamp": stamp,
    "model_id": MODEL_ID,
    "adapters": ADAPTERS,
    "quick_test": QUICK_TEST,
    "metrics": METRICS,
    "judge": JUDGE,
}
with open(EVAL_DIR / "metrics.json", "w", encoding="utf-8") as f:
    json.dump(payload, f, ensure_ascii=False, indent=2)
with open(EVAL_DIR / f"metrics_{stamp}.json", "w", encoding="utf-8") as f:
    json.dump(payload, f, ensure_ascii=False, indent=2)


def pct(x):
    return "—" if x is None else f"{x:.1%}"


L = []
L.append("# تقرير تقييم MedAI")
L.append(f"\n- التاريخ: {stamp}\n- النموذج: `{MODEL_ID or '—'}`\n- المحولات: `{', '.join(ADAPTERS) or '—'}`\n- QUICK_TEST: {QUICK_TEST}")
L.append("\n## 1. المحرك الحتمي\n")
L.append("| نوع السيناريو | n | تنبيه ≥ متوسط | تنبيه خطير |")
L.append("|---|---:|---:|---:|")
for row in ENGINE_METRICS["intent_table"]:
    L.append(f"| {row['intent']} | {row['n']} | {row['alert_rate']:.1%} | {row['severe_rate']:.1%} |")
L.append(f"\n- دقة الأسماء التجارية: **{ENGINE_METRICS['brand_accuracy']:.1%}**")
L.append(f"- دقة أزواج DDI: **{ENGINE_METRICS['ddi_accuracy']:.1%}**")
L.append(f"- سيناريوهات خطيرة بلا تنبيه قوي: {len(ENGINE_METRICS['unsafe_no_alert'])}")
L.append(f"- توزيع الشدة: `{ENGINE_METRICS['severity_counts']}`")

L.append("\n## 2. النموذج مقابل الخط الأساسي\n")
labels = {"patient": "المريض", "lab": "المختبر", "pharmacist": "الصيدلي", "examiner": "الممتحن"}
keys = {
    "patient": [("leak", "تسريب التشخيص ↓")],
    "lab": [("number_recall", "تطابق الأرقام ↑")],
    "pharmacist": [("finding_coverage", "تغطية النتائج ↑"), ("severity_named", "ذكر الشدة ↑"),
                   ("false_reassurance", "تحذير كاذب ↓")],
    "examiner": [("score_match", "صحة الدرجة ↑"), ("heading_ok", "العناوين ↑")],
}
base = METRICS["baseline"] or {}
model = METRICS["model"] or {}
L.append("| المهمة | المقياس | الخط الأساسي | النموذج |")
L.append("|---|---|---:|---:|")
for task, task_keys in keys.items():
    for key, label in task_keys:
        b = (base.get(task) or {}).get(key)
        m = (model.get(task) or {}).get(key)
        L.append(f"| {labels[task]} | {label} | {pct(b)} | {pct(m)} |")

L.append("\n## 3. حكم المعلم\n\nلم يُشغّل (لا مفتاح أو لا ردود).")

L.append("\n## 4. أمثلة\n")
for task in ("patient", "pharmacist", "examiner"):
    row = next((r for r in MODEL_ROWS if r["task"] == task and r["reply"]), None)
    if not row:
        continue
    L.append(f"### {labels[task]} — {row.get('case_id')}\n")
    L.append(f"**المرجع (مختصر):** {row['gold'][:400]}\n")
    L.append(f"**رد النموذج:**\n\n{row['reply'][:1100]}\n")

L.append("\n## 5. حدود التقييم\n")
L.append("- الأحكام آلية وقد تخطئ في تقييم الدقة السريرية الدقيقة.")
L.append("- عينة `eval` صغيرة (3% من البيانات) وقد لا تمثل كل التخصصات.")
L.append("- حكم المعلم ذاتي ويتأثر بالنموذج المستخدم.")
L.append("- لا يُنشر أي مخرج دون مراجعة طبيب وصيدلي مرخّصين.")

report = "\n".join(L)
with open(EVAL_DIR / "report.md", "w", encoding="utf-8") as f:
    f.write(report)
with open(EVAL_DIR / f"report_{stamp}.md", "w", encoding="utf-8") as f:
    f.write(report)
print("\n" + report[:4000], flush=True)
print("saved report:", EVAL_DIR / "report.md", flush=True)

PLOT_KEYS = [("patient", "leak", "Patient leak ↓"),
             ("lab", "number_recall", "Lab number recall ↑"),
             ("pharmacist", "finding_coverage", "Drug coverage ↑"),
             ("examiner", "score_match", "Score match ↑")]
labels, bvals, mvals = [], [], []
for task, key, label in PLOT_KEYS:
    labels.append(label)
    bvals.append((base.get(task) or {}).get(key) or 0.0)
    mvals.append((model.get(task) or {}).get(key) or 0.0)
x = np.arange(len(labels))
width = 0.36
fig, ax = plt.subplots(figsize=(9, 4))
ax.bar(x - width/2, bvals, width, label="baseline", color="#a0aec0")
ax.bar(x + width/2, mvals, width, label="adapter", color="#2b6cb0")
ax.set_ylim(0, 1.05)
ax.set_ylabel("score (0–1)")
ax.set_title("Deterministic baseline vs fine-tuned adapter")
ax.set_xticks(x)
ax.set_xticklabels(labels, rotation=15, ha="right")
ax.legend()
plt.tight_layout()
png = EVAL_DIR / "metrics.png"
plt.savefig(png, dpi=140)
plt.close(fig)
print("saved plot:", png, flush=True)
# persist raw rows for auditing
with open(EVAL_DIR / "rows.json", "w", encoding="utf-8") as f:
    json.dump({"baseline": BASELINE_ROWS, "model": MODEL_ROWS}, f, ensure_ascii=False, indent=2)
print("EVAL_DONE")
