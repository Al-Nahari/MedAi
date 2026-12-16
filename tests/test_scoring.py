"""Scoring + sample-builder smoke tests.

Run:  python -m tests.test_scoring
"""
from __future__ import annotations

import json
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from medai.drug_kb import DrugKB
from medai.formatting import (examiner_sample, lab_sample, mix_and_split, mix_tasks,
                              patient_sample, pharmacist_sample)
from medai.medsafety import MedSafetyEngine, Patient
from medai.scoring import evaluate, score_diagnosis, score_investigations
from medai.seeds import seed_cases_by_id

failures: list[str] = []


def expect(cond: bool, msg: str) -> None:
    if not cond:
        failures.append(msg)
        print(f"  FAIL: {msg}")
    else:
        print(f"  ok: {msg}")


cases = seed_cases_by_id()
acs = cases["cardio_acs_001"]

print("== strong student transcript (ACS) ==")
transcript = [
    {"role": "user", "content": "السلام عليكم، أنا د. أحمد طالب طب، هل تسمح لي ببعض الأسئلة؟"},
    {"role": "assistant", "content": "وعليكم السلام، تفضل."},
    {"role": "user", "content": "ما المشكلة التي جاءت بك اليوم؟"},
    {"role": "assistant", "content": "عندي ألم قوي في صدري من ساعتين."},
    {"role": "user", "content": "متى بدأ الألم بالضبط وكم مدته؟"},
    {"role": "user", "content": "وين تحس فيه بالضبط؟"},
    {"role": "user", "content": "كيف تحس بطبيعة الألم؟ وصف لي الألم."},
    {"role": "user", "content": "هل ينتشر إلى مكان ثاني؟"},
    {"role": "user", "content": "من ١٠ كم شدة الألم؟"},
    {"role": "user", "content": "هل يزيد مع شيء أو يخف بالراحة؟"},
    {"role": "user", "content": "هل عندك أعراض أخرى مصاحبة مثل غثيان أو تعرق؟"},
    {"role": "user", "content": "هل عندك أمراض مزمنة مثل الضغط أو السكري؟"},
    {"role": "user", "content": "ايش الأدوية اللي تاخذها حالياً؟"},
    {"role": "user", "content": "هل عندك حساسية من أي دواء؟"},
    {"role": "user", "content": "هل في أحد من العائلة عنده جلطات أو مرض قلب؟"},
    {"role": "user", "content": "هل تدخن؟ وهل تشرب كحول؟"},
    {"role": "user", "content": "أي أعراض أخرى في الأجهزة الثانية مثل التنفس أو البول أو النوم؟"},
    {"role": "user", "content": "هل فقدت وزناً أو عندك تعرق ليلي أو دم؟"},
    {"role": "user", "content": "ايش اللي يقلقك أكثر شيء الحين؟"},
    {"role": "user", "content": "إذاً فهمت منك أن عندك ألم صدري ضاغط ينتشر للذراع اليسرى مع تعرق."},
    {"role": "user", "content": "سأفحص العلامات الحيوية: ضغط الدم، النبض، التنفس، الحرارة، والأكسجين."},
    {"role": "user", "content": "سأسمع القلب وأفحص الوريد الوداجي."},
    {"role": "user", "content": "سأفحص النبض المحيطي والوذمة."},
    {"role": "user", "content": "سأسمع الرئتين وأقرع الصدر."},
    {"role": "user", "content": "سأفحص البطن أيضاً."},
]
ordered = ["ECG", "Troponin", "CBC", "Creatinine", "Electrolytes", "Glucose", "Chest X-ray"]

kb = DrugKB()
eng = MedSafetyEngine(kb)
safe_rx = ["Aspirin", "Clopidogrel", "Atorvastatin"]
patient = Patient(age=58, sex="male", weight_kg=88, serum_creatinine_mg_dl=1.0,
                  conditions=["ارتفاع ضغط الدم", "سكري النوع الثاني"],
                  current_meds=["Metformin", "Lisinopril", "Atorvastatin", "Aspirin"])
report_safe = eng.check(patient, safe_rx)
print(f"  safe rx max severity = {report_safe.max_severity}, findings = {len(report_safe.findings)}")

unsafe_rx = ["Ibuprofen", "Warfarin"]
report_unsafe = eng.check(patient, unsafe_rx)
print(f"  unsafe rx max severity = {report_unsafe.max_severity}, findings = {len(report_unsafe.findings)}")

rep = evaluate(acs, transcript, ordered, safe_rx, report_safe, student_diagnosis="احتشاء عضلة القلب الحاد STEMI")
print(f"  total={rep.total} history={rep.history_score} exam={rep.exam_score} inv={rep.investigation_score} "
      f"dx={rep.diagnosis_score} mgmt={rep.management_score} penalty={rep.safety_penalty}")
print("  missed critical:", rep.missed_critical)
expect(rep.history_score >= 24, f"history score high for complete interview, got {rep.history_score}")
expect(rep.exam_score >= 13, f"exam score high, got {rep.exam_score}")
expect(rep.investigation_score == 15.0, f"all required investigations ordered, got {rep.investigation_score}")
expect(rep.diagnosis_score == 20.0, f"correct diagnosis should score 20, got {rep.diagnosis_score}")
expect(rep.safety_penalty == 0.0, f"safe prescription no penalty, got {rep.safety_penalty}")
expect(rep.total >= 85, f"strong student total >=85, got {rep.total}")
expect(not rep.missed_critical, "no critical history items missed")

print("\n== weak student transcript ==")
weak_transcript = [
    {"role": "user", "content": "السلام عليكم، ايش مشكلتك؟"},
    {"role": "assistant", "content": "ألم في الصدر."},
    {"role": "user", "content": "طيب خذ باراسيتامول وروح البيت."},
]
rep_weak = evaluate(acs, weak_transcript, ["CBC"], ["Ibuprofen"], report_unsafe, student_diagnosis="حرقة معدة")
print(f"  total={rep_weak.total} history={rep_weak.history_score} exam={rep_weak.exam_score} "
      f"inv={rep_weak.investigation_score} dx={rep_weak.diagnosis_score} mgmt={rep_weak.management_score} "
      f"penalty={rep_weak.safety_penalty}")
print("  missed critical:", rep_weak.missed_critical)
expect(rep_weak.history_score < 12, f"weak history score < 12, got {rep_weak.history_score}")
expect(rep_weak.exam_score == 0.0, "no exam performed -> 0")
expect(rep_weak.diagnosis_score == 0.0, "wrong diagnosis -> 0")
expect(rep_weak.safety_penalty > 0, "unsafe prescription should produce a penalty")
expect(rep_weak.total < 40, f"weak student total < 40, got {rep_weak.total}")
expect(len(rep_weak.missed_critical) >= 2, "critical items missed by weak student")

print("\n== unit checks ==")
s, _ = score_investigations(acs, ["ECG", "Troponin", "CBC", "Creatinine", "Electrolytes", "Glucose", "Chest X-ray"])
expect(s == 15.0, "full investigation score")
s2, detail2 = score_investigations(acs, ["ECG", "Exercise stress test", "CT abdomen", "MRI brain"])
expect(s2 < 8, f"discouraged/unnecessary tests should reduce score, got {s2}")
print("  detail:", json.dumps({k: detail2[k] for k in ("missing", "discouraged_ordered")}, ensure_ascii=False)[:200])
dx_partial, status = score_diagnosis(acs, "احتشاء عضلة القلب")
expect(dx_partial == 20.0 and status == "correct", "alias match is correct")
dx_wrong, status2 = score_diagnosis(acs, "التهاب رئوي")
expect(dx_wrong == 0.0, "wrong diagnosis zero")

print("\n== sample builders + mix ==")
engine_block = report_unsafe.to_engine_block("ar")
ps = patient_sample(acs, [
    {"role": "user", "content": "متى بدأ الألم؟"},
    {"role": "assistant", "content": "والله بدأ قبل ساعتين تقريباً وأنا جالس أشاهد التلفاز."},
], "ar")
ls = lab_sample(acs, "أريد تخطيط القلب والتروبونين",
                "ECG: ارتفاع ST 3 مم في II وIII وaVF.\nTroponin: 0.85 ng/mL ↑ (المرجع <0.04)", "ar")
ph = pharmacist_sample(acs, ["Ibuprofen", "Warfarin"], engine_block,
                       "أولاً: الأسماء التجارية والعلمية...\n" + "مراجعة الوصفة: هناك تداخلات خطيرة تستدعي التوقف." * 3, "ar")
ex = examiner_sample(acs, transcript, ordered, safe_rx, report_safe.to_engine_block("ar"), rep,
                     "## الدرجة النهائية\n" + "أداء ممتاز مع ملاحظات بسيطة." * 5, "ar")
expect(ps is not None and ls is not None and ph is not None and ex is not None, "all four sample builders return samples")
if ex is not None:
    expect(ex["score"] == rep.total, "examiner sample stores deterministic score")
    expect(ex["messages"][0]["role"] == "system", "ChatML starts with system")
kn = {"messages": [{"role": "system", "content": "أنت طبيب."},
                   {"role": "user", "content": "ما علاج ارتفاع ضغط الدم؟"},
                   {"role": "assistant", "content": "الخط الأول: مثبطات ACE أو ARB أو حاصرات قنوات الكالسيوم أو مدرات ثيازيدية حسب الحالة."}],
      "task": "knowledge", "lang": "ar"}
samples = [s for s in (ps, ls, ph, ex, kn) if s]
with tempfile.TemporaryDirectory() as td:
    stats = mix_and_split(samples, Path(td), eval_ratio=0.0)
    expect(stats["total"] == len(samples), f"all samples kept, got {stats['total']}")
    expect((Path(td) / "train.jsonl").exists() and (Path(td) / "mix_stats.json").exists(), "files written")
    for line in open(Path(td) / "train.jsonl", encoding="utf-8"):
        row = json.loads(line)
        expect("messages" in row and row["messages"][0]["role"] == "system", "valid ChatML row")
print("  mix stats:", stats["by_task"], stats["by_lang"])

print("\n== weighted specialist mix (mix_tasks) ==")
pool = []
for task, n in (("patient", 80), ("lab", 20), ("knowledge", 11)):
    for i in range(n):
        pool.append({
            "messages": [
                {"role": "system", "content": f"{task} system prompt"},
                {"role": "user", "content": f"{task} question {i}"},
                {"role": "assistant", "content": f"{task} answer {i}"},
            ],
            "task": task,
            "lang": "en" if i % 3 == 0 else "ar",
        })
weights = {"patient": 0.72, "lab": 0.18, "knowledge": 0.10}
with tempfile.TemporaryDirectory() as td:
    wstats = mix_tasks(pool, Path(td), weights, eval_ratio=0.03)
    expect(wstats["requested_total"] == 110, f"total bounded by scarcest task, got {wstats['requested_total']}")
    expect(wstats["by_task"] == {"patient": 79, "lab": 20, "knowledge": 11},
           f"weighted task quotas, got {wstats['by_task']}")
    expect(wstats["train"] + wstats["eval"] == wstats["total"], "train + eval must cover the mix")
    expect(wstats["eval"] >= 1 and wstats["eval"] <= wstats["total"] // 5, "eval split within bounds")
    expect(wstats["by_lang"]["ar"] > wstats["by_lang"]["en"], "Arabic remains the majority language")
    rows = [json.loads(l) for l in open(Path(td) / "train.jsonl", encoding="utf-8") if l.strip()]
    expect(len(rows) == wstats["train"], "train.jsonl row count matches stats")
    expect((Path(td) / "eval.jsonl").exists(), "eval.jsonl written")
    expect(all(r["messages"][0]["role"] == "system" for r in rows), "every row is ChatML")
print("  specialist mix:", wstats["by_task"], wstats["by_lang"], f"eval={wstats['eval']}")

print("\nRESULT:", "ALL PASSED" if not failures else f"{len(failures)} FAILURES")
sys.exit(1 if failures else 0)
