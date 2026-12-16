"""03_drug_knowledge_base — DDInter KB + pharmacist/examiner training data."""
from __future__ import annotations

from ..nbgen import code, md
from . import common


def cells() -> list[dict]:
    return [
        md(r'''
# 03 — قاعدة الأدوية ومحرك السلامة

هذا الدفتر هو **قلب المنصة الدوائي**. لا نسمح للنموذج بأن «يتذكر» التداخلات؛
بل نبني محركاً حتمياً (rules + DDInter 2.0)، ثم ندرّب النموذج على **شرح**
نتائج المحرك بلغة عربية دقيقة.

## لماذا محرك حتمي؟

- النموذج اللغوي قد يهلوس تداخلاً غير موجود، أو يخفّض شدة تداخل خطير.
- المحرك يعطي نتيجة قابلة للتكرار والتدقيق، ويمكن اختبارها آلياً.
- النموذج يضيف القيمة في: الشرح، الترتيب حسب الخطورة، البدائل، ونبرة التواصل.

## عائلات الفحص العشرون

| # | العائلة | مثال |
|---|---|---|
| 1 | مطابقة الأسماء | Panadol → paracetamol |
| 2 | تداخل ثنائي (DDI) | warfarin + clarithromycin |
| 3 | تكرار علاجي | ibuprofen + diclofenac |
| 4 | إطالة QT تراكمية | amiodarone + citalopram |
| 5 | الحمل السيروتونيني | tramadol + fluoxetine |
| 6 | تثبيط الجهاز العصبي | opioid + benzodiazepine |
| 7 | خطر النزيف | anticoagulant + NSAID |
| 8 | فرط البوتاسيوم | ACEI + spironolactone |
| 9 | السمية الكلوية | NSAID + ACEI + diuretic |
| 10 | السمية الكبدية | methotrexate + NSAID |
| 11 | تعديل الجرعة الكلوية | Cockcroft-Gault |
| 12 | القصور الكبدي | hepatotoxic drugs |
| 13 | الحمل | ACEI / isotretinoin |
| 14 | الرضاعة | lactation rules |
| 15 | الأطفال | codeine < 12 سنة |
| 16 | كبار السن | Beers 2023 + العبء المضاد للكولين |
| 17 | الحساسية والتفاعل المتصالب | penicillin → cephalosporin |
| 18 | دواء–مرض | NSAID + heart failure |
| 19 | دواء–غذاء | warfarin + vitamin K |
| 20 | مراقبة دوائية (TDM) | digoxin / lithium |

## قاعدة DDInter 2.0

- الموقع: `ddinter.scbdd.com`
- الترخيص: **CC BY-NC-SA 4.0** — بحث وتعليم فقط، وليس استخداماً تجارياً.
- الملفات: `ddinter_downloads_code_{A,B,D,H,L,P,R,V}.csv`
- الأعمدة: `DDInterID_A, Drug_A, DDInterID_B, Drug_B, Level`

> التحميل قد يفشل من بعض الشبكات. الدفتر يدعم رفع الملفات يدوياً إلى
> `data/raw/ddinter/` أو رفع ملف ZIP، ويستمر بقاعدة منسّقة إذا لم تتوفر DDInter.

## المخرج

```text
data/kb/drug_kb.json          # التسميات + أزواج DDI
data/kb/drug_aliases.tsv      # جدول قابل للقراءة
data/kb/engine_smoke.json     # فحص المحرك على كل الحالات
data/sft/pharmacist.jsonl     # مراجعات وصفات
data/sft/examiner.jsonl       # تقارير OSCE
data/sft/drug_names.jsonl     # أسئلة الأسماء التجارية/العلمية
```
'''),

        code(common.bootstrap()),
        code(common.install_core()),
        code(common.secrets_cell()),
        code(common.teacher_cell()),
        code(common.data_helpers()),
        code(common.eval_helpers()),

        md(r'''
## 1) الإعدادات

`DOWNLOAD_DDINTER=True` يحاول تنزيل الملفات الثمانية. إذا كنت على شبكة بطيئة،
اتركه `False` وارفع الملفات يدوياً. `MIN_LEVEL` يتحكم في أقل شدة تُحمّل من DDInter.
'''),
        code(r'''
# @title 4. إعدادات قاعدة الأدوية { display-mode: "form" }
QUICK_TEST = True             # @param {type:"boolean"}
DOWNLOAD_DDINTER = True       # @param {type:"boolean"}
MIN_LEVEL = "minor"           # @param ["minor", "moderate", "major"]
USE_RXNORM = True             # @param {type:"boolean"}
RXNORM_LIMIT = 30 if not QUICK_TEST else 5   # @param {type:"integer"}
TEACHER_PHARM = 60 if not QUICK_TEST else 4  # @param {type:"integer"}
TEACHER_EXAM = 30 if not QUICK_TEST else 3   # @param {type:"integer"}
N_EXAM_VARIANTS = 6 if not QUICK_TEST else 1  # @param {type:"integer"}
MAX_TEACHER_CALLS = 120 if not QUICK_TEST else 8  # @param {type:"integer"}

print("QUICK_TEST:", QUICK_TEST, "| DDInter:", DOWNLOAD_DDINTER, "| المعلم:", teacher_ready())
'''),

        md(r'''
## 2) تنزيل DDInter (مع بدائل يدوية)

إذا كان التنزيل بطيئاً، يمكنك:
1. فتح الروابط في المتصفح وتنزيل الملفات الثمانية.
2. رفعها إلى `data/raw/ddinter/` على Drive بنفس أسمائها الأصلية.
3. إعادة تشغيل هذا الدفتر؛ سيتعرّف عليها تلقائياً.

يمكن أيضاً رفع ملف ZIP واحد يحتوي CSV.
'''),
        code(r'''
# @title 5. تجهيز ملفات DDInter { display-mode: "form" }
import re, shutil, zipfile
from medai.drug_kb import DDINTER_CODES, DDINTER_URL, download_ddinter

DD_DIR = RAW_DIR / "ddinter"
DD_DIR.mkdir(parents=True, exist_ok=True)

if DOWNLOAD_DDINTER:
    got = download_ddinter(DD_DIR, codes=DDINTER_CODES, retries=2)
    print(f"نُزّل {len(got)}/{len(DDINTER_CODES)} ملفاً.")
else:
    print("تخطّي التنزيل؛ سنستخدم ما هو موجود على القرص.")

# extract any zip that contains ddinter csv files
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
                        print("استُخرج:", target.name)
    except Exception as exc:                      # noqa: BLE001
        print("تعذر فتح", z.name, exc)

# normalise original filenames: ddinter_downloads_code_A.csv -> ddinter_A.csv
for f in list(DD_DIR.glob("*.csv")):
    m = re.search(r"code[_-]([A-Za-z])(?:\.csv)?$", f.name, re.I)
    if m:
        target = DD_DIR / f"ddinter_{m.group(1).upper()}.csv"
        if f != target and not target.exists():
            f.rename(target)
            print("أُعيد تسميته:", target.name)

dd_files = sorted(DD_DIR.glob("ddinter_*.csv"))
print("ملفات DDInter الجاهزة:", [f.name for f in dd_files])
if not dd_files:
    print("\n⚠️ لا توجد ملفات DDInter. سنبني قاعدة منسّقة فقط.")
    print("   نزّل من:", DDINTER_URL.format(code="A"))
    print("   أو ارفع الملفات إلى:", DD_DIR)
'''),

        md(r'''
## 3) بناء قاعدة المعرفة

`DrugKB` يجمع:
- **الجداول المنسّقة** (179 مادة فعالة، 508 أسماء تجارية، مرادفات عربية).
- **DDInter** (آلاف الأزواج) بعد استبعاد `unknown` وتطبيق `MIN_LEVEL`.
- **RxNorm** (اختياري) لتوسيع الأسماء التجارية عبر RxNav.

نحفظ الناتج في JSON لتحميل فوري في التطبيق.
'''),
        code(r'''
# @title 6. بناء DrugKB وحفظه { display-mode: "form" }
from medai.drug_kb import DrugKB, rxnorm_brands
from medai.drug_data import DRUGS
from medai.schemas import Case

kb = DrugKB()
loaded_rows = {}
for f in dd_files:
    try:
        n = kb.load_ddinter(f, min_level=MIN_LEVEL)
        loaded_rows[f.name] = n
        print(f"  {f.name}: +{n} زوجاً")
    except Exception as exc:                      # noqa: BLE001
        print(f"  ✗ {f.name}: {exc}")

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
    print("RxNorm brands:", sum(len(v) for v in kb.rxnorm.values()))

kb.save(KB_DIR / "drug_kb.json")
print("\nإحصاءات القاعدة:", kb.stats())
print("حُفظت في:", KB_DIR / "drug_kb.json")

# load the case bank produced by notebook 02 (independent notebook run)
case_path = CASES_DIR / "all_cases.jsonl"
if not case_path.exists():
    raise SystemExit("لم أجد data/cases/all_cases.jsonl — شغّل 02_case_data.ipynb أولاً.")
cases: list[Case] = []
with open(case_path, encoding="utf-8") as f:
    for line in f:
        if line.strip():
            cases.append(Case.from_dict(json.loads(line)))
print("الحالات المحمّلة:", len(cases))

from medai.medsafety import MedSafetyEngine
eng = MedSafetyEngine(kb)
'''),

        md(r'''
## 4) اختبار مطابقة الأسماء

هذا أهم اختبار في المنصة: إذا لم يتعرّف المحرك على الاسم التجاري، فلن يرى
التداخل أصلاً. جرّب أسماء عربية وإنجليزية وأشكال جرعات.
'''),
        code(r'''
# @title 7. جدول مطابقة الأسماء { display-mode: "form" }
examples = ["Panadol", "بنادول", "Augmentin", "أوجمنتين", "Glucophage 500 mg",
            "Crestor", "Xarelto", "Tramal", "Cipralex", "Eltroxin", "Voltaren",
            "Brufen", "Losec", "Concor", "Aldactone"]

rows = []
for name in examples:
    m = kb.normalize(name)
    rows.append((name, m.generic or "—", m.method, f"{m.confidence:.2f}"))

print(f"{'المكتوب':22s} {'العلمي':24s} {'الطريقة':10s} الثقة")
print("-" * 70)
for r in rows:
    print(f"{r[0]:22s} {r[1]:24s} {r[2]:10s} {r[3]}")

unknown = [n for n in examples if not kb.normalize(n).generic]
print("\nغير معروف:", unknown or "لا شيء")
'''),

        md(r'''
## 5) أمثلة على التداخلات

نعرض شدة التداخل وآليته وتوصيته. لاحظ أن الشدة تأتي من الجدول المنسّق أولاً،
ثم من DDInter. الجدول المنسّق يتضمن آلية وتوصية عربية، أما DDInter فيعطي الشدة فقط.
'''),
        code(r'''
# @title 8. أمثلة DDI { display_mode: "form" }
pairs = [
    ("warfarin", "ibuprofen"),
    ("warfarin", "clarithromycin"),
    ("simvastatin", "clarithromycin"),
    ("digoxin", "amiodarone"),
    ("tramadol", "fluoxetine"),
    ("lisinopril", "spironolactone"),
    ("clopidogrel", "omeprazole"),
    ("methotrexate", "ibuprofen"),
    ("levothyroxine", "calcium carbonate"),
    ("ciprofloxacin", "ondansetron"),
]
for a, b in pairs:
    rec = kb.lookup(a, b)
    if not rec:
        print(f"{a} + {b}: لا يوجد سجل")
        continue
    print(f"\n{a} + {b} → [{rec.get('severity')}] ({rec.get('source')})")
    if rec.get("mechanism_ar"):
        print("  الآلية:", rec["mechanism_ar"])
    if rec.get("management_ar"):
        print("  التوصية:", rec["management_ar"])
'''),

        md(r'''
## 6) بيانات الصيدلي: من المحرك إلى الشرح

لكل حالة نولّد عدة سيناريوهات وصفة (آمنة، تحتاج مراقبة، خطيرة)، ونمرّرها
على المحرك. النموذج يتدرّب على **شرح نتيجة المحرك** لا على اختراعها.

| السيناريو | المستوى | الهدف |
|---|---|---|
| `simple_analgesia` | excellent | ألا يخترع تداخلاً عندما لا يوجد |
| `gi_bleed_risk` | average | تمييز خطر متوسط وتوصية مراقبة |
| `nsaid_anticoagulant` | weak | تداخل خطير/ممنوع وبديل آمن |

إذا لم يتوفر معلم، نستخدم `render_safety_report` الحتمي كنص هدف — وهو نص
كامل وقابل للتدريب، ليس مجرد رسالة خطأ.
'''),
        code(r'''
# @title 9. توليد مراجعات الصيدلي { display-mode: "form" }
from medai.authoring import (patient_from_case, prescription_scenarios,
                             render_safety_report)
from medai.formatting import pharmacist_sample, knowledge_sample
from medai.prompts import pharmacist_prompt
from medai.arabic import normalize_ar

if not cases:
    raise SystemExit("لا توجد حالات. شغّل 02_case_data.ipynb أولاً.")

ASK_AR = "راجع هذه الوصفة للمريض واذكر التداخلات والمخاطر والتوصيات."
ASK_EN = "Review this prescription for the patient: interactions, risks and recommendations."

def teacher_review_ok(text: str, report, language: str) -> bool:
    if not text or len(text) < 120:
        return False
    nt = normalize_ar(text)
    if not report.findings:
        # A safe prescription must not be turned into a fake interaction. Accept
        # clear "no interaction" wording, otherwise fall back to the template.
        safe_markers = ["لم ترصد", "لم يتم رصد", "لا يوجد", "لا توجد", "no major", "no documented",
                        "no significant", "not found"]
        return any(normalize_ar(m) in nt for m in safe_markers)
    drugs = {d for f in report.findings for d in f.drugs}
    if not any(normalize_ar(d) in nt for d in drugs):
        return False
    sev = report.clinical_max_severity
    words = {
        "contraindicated": ["ممنوع", "contraindicated", "يجب تجنب"],
        "major": ["خطير", "major", "شديد"],
        "moderate": ["متوسط", "moderate", "مراقبة"],
        "minor": ["بسيط", "minor"],
    }.get(sev, [])
    if words and not any(w in nt for w in words):
        return False
    return True

pharm_samples: list[dict] = []
pharm_teacher_used = 0

for case in cases:
    patient = patient_from_case(case)
    for scenario in prescription_scenarios(case):
        for language in ("ar", "en"):
            try:
                report = eng.check(patient, scenario["drugs"])
            except Exception as exc:              # noqa: BLE001
                print("  ✗ engine:", case.case_id, scenario["name"], exc)
                continue
            block = report.to_engine_block(language)
            fallback = render_safety_report(report, language, case)
            text = fallback
            source = "deterministic"
            if teacher_ready() and pharm_teacher_used < TEACHER_PHARM:
                system = pharmacist_prompt(case, scenario["drugs"], block, language)
                ask = ASK_AR if language == "ar" else ASK_EN
                try:
                    candidate = TEACHER.chat([{"role": "system", "content": system},
                                              {"role": "user", "content": ask}],
                                             temperature=0.35, max_tokens=1600)
                    if teacher_review_ok(candidate, report, language):
                        text = candidate.strip()
                        source = "teacher"
                        pharm_teacher_used += 1
                except Exception as exc:          # noqa: BLE001
                    print(f"  ⚠️ pharm {case.case_id}/{scenario['name']}: {exc}")
            sample = pharmacist_sample(case, scenario["drugs"], block, text, language)
            if sample:
                sample["source"] = source
                sample["severity"] = report.clinical_max_severity
                sample["scenario"] = scenario["name"]
                pharm_samples.append(sample)

print(f"مراجعات صيدلي مقبولة: {len(pharm_samples)} | بالمعلم: {pharm_teacher_used}")
'''),

        md(r'''
## 7) بيانات الممتحن: درجة حتمية + سرد

هنا الفصل الحاسم:
- **الدرجة** تُحسب في `medai.scoring` من قائمة التحقق (30/15/15/20/20 مع خصم سلامة).
- **السرد** يكتبه النموذج أو القالب الحتمي، ولا يغيّر الدرجة.

هذا يمنع «مجاملة» النموذج أو تناقض الدرجات بين تشغيلين.
'''),
        code(r'''
# @title 10. توليد تقارير الممتحن { display-mode: "form" }
from medai.authoring import (ordered_tests_for_profile, render_examiner_report,
                             rx_for_profile, scripted_student_transcript)
from medai.formatting import examiner_sample
from medai.prompts import examiner_prompt
from medai.scoring import evaluate

EXAM_ASK_AR = "هذا نص المقابلة:\n{transcript}\n\nقيّم أداء الطالب وأعطني تقريرك الكامل."
EXAM_ASK_EN = "Here is the encounter transcript:\n{transcript}\n\nAssess the student and give your full report."

exam_samples: list[dict] = []
exam_teacher_used = 0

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
                text = fallback
                source = "deterministic"
                if (variant == 0 and teacher_ready()
                        and exam_teacher_used < TEACHER_EXAM):
                    block = report.to_engine_block(language)
                    system = examiner_prompt(case, score.checklist_block(language), ordered, rx, block, language)
                    convo = "\n".join(f"{t['role']}: {t['content']}" for t in transcript)
                    ask = (EXAM_ASK_AR if language == "ar" else EXAM_ASK_EN).replace("{transcript}", convo)
                    try:
                        candidate = TEACHER.chat([{"role": "system", "content": system},
                                                  {"role": "user", "content": ask}],
                                                 temperature=0.3, max_tokens=2200)
                        if candidate and f"{score.total:g}" in candidate and len(candidate) > 250:
                            text = candidate.strip()
                            source = "teacher"
                            exam_teacher_used += 1
                    except Exception as exc:          # noqa: BLE001
                        print(f"  ⚠️ exam {case.case_id}/{profile}/{language}: {exc}")
                sample = examiner_sample(case, transcript, ordered, rx,
                                         report.to_engine_block(language), score, text, language)
                if sample:
                    sample["source"] = source
                    sample["profile"] = profile
                    sample["variant"] = variant
                    sample["severity"] = report.clinical_max_severity
                    exam_samples.append(sample)

print(f"تقارير ممتحن مقبولة: {len(exam_samples)} | بالمعلم: {exam_teacher_used}")
'''),

        md(r'''
## 8) أسئلة الأسماء الدوائية

معرفة الاسم التجاري ↔ العلمي ليست «حفظاً اختيارياً»: هي شرط لاكتشاف التداخل.
نولّد أسئلة عربية وإنجليزية من الجداول المنسّقة (179 مادة فعالة، 508 أسماء تجارية).
'''),
        code(r'''
# @title 11. توليد أسئلة الأسماء { display-mode: "form" }
from medai.arabic import is_arabic
from medai.drug_data import DRUGS

name_samples: list[dict] = []
for generic, rec in DRUGS.items():
    ar_name = rec["ar"][0] if rec.get("ar") else generic
    cls = rec.get("cls", "")
    brands = [b for b in rec.get("brands", []) if b][:4]
    if not brands:
        continue

    # brand -> generic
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

    # generic -> brands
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

    # class
    if cls:
        s = knowledge_sample(f"ما الفئة الدوائية لدواء {generic}؟",
                             f"{generic} ({ar_name}) ينتمي إلى فئة: {cls}.", "ar")
        if s:
            s["source"] = "drug_names"
            name_samples.append(s)

print("أسئلة أسماء مقبولة:", len(name_samples))
'''),

        md(r'''
## 9) فحص المحرك على كل الحالات

هذا اختبار انحدار (regression) قبل التدريب: كل حالة يجب أن يظهر لها سيناريو
واحد على الأقل بنتيجة، وأن تكون الشدات متنوعة. إذا كان المحرك لا يرى شيئاً
في حالة مصممة لتكون خطرة، فالمشكلة في البيانات أو المطابقة — وليست في النموذج.
'''),
        code(r'''
# @title 12. فحص المحرك الشامل { display-mode: "form" }
from collections import Counter
import json

smoke_rows = []
for case in cases:
    patient = patient_from_case(case)
    for scenario in prescription_scenarios(case):
        rep = eng.check(patient, scenario["drugs"])
        smoke_rows.append({
            "case_id": case.case_id,
            "scenario": scenario["name"],
            "intent": scenario["intent"],
            "drugs": scenario["drugs"],
            "severity": rep.clinical_max_severity,
            "categories": sorted({f.category for f in rep.findings}),
            "findings": len(rep.findings),
        })

sev_counts = Counter(r["severity"] for r in smoke_rows)
cat_counts = Counter(c for r in smoke_rows for c in r["categories"])
no_finding_cases = sorted({r["case_id"] for r in smoke_rows} - {r["case_id"] for r in smoke_rows if r["findings"]})
print("عدد السيناريوهات:", len(smoke_rows))
print("توزيع الشدة:", dict(sev_counts))
print("أكثر العائلات:", dict(cat_counts.most_common(10)))
print("حالات بلا أي نتيجة في أي سيناريو:", no_finding_cases or "لا شيء")

with open(KB_DIR / "engine_smoke.json", "w", encoding="utf-8") as f:
    json.dump({"rows": smoke_rows, "severity": dict(sev_counts),
               "categories": dict(cat_counts), "no_finding_cases": no_finding_cases},
              f, ensure_ascii=False, indent=2)
'''),

        md(r'''
## 10) الحفظ والإحصاءات

نحفظ ثلاثة ملفات SFT. دفتر التدريب 05 سيمزجها بنسب 55% صيدلي، 30% ممتحن،
15% معرفة (بما فيها أسئلة الأسماء).
'''),
        code(r'''
# @title 13. حفظ البيانات والإحصاءات { display-mode: "form" }
from medai.formatting import dedupe_samples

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
print(json.dumps(kb_stats, ensure_ascii=False, indent=2)[:3000])
'''),
        code(r'''
# @title 14. معاينة مراجعة صيدلي { display-mode: "form" }
if pharm_samples:
    s = next((x for x in pharm_samples if x["lang"] == "ar" and x.get("severity") in ("major", "contraindicated")),
             pharm_samples[0])
    print("الحالة:", s["case_id"], "| الشدة:", s.get("severity"), "| المصدر:", s.get("source"))
    print("الوصفة:", s["messages"][1]["content"][:200])
    print("\n--- الرد ---\n")
    print(s["messages"][-1]["content"][:1600])
'''),

        md(r'''
## ماذا بعد؟

- انتقل إلى **`04_finetune_patient.ipynb`** لتدريب محول المريض/المخبر.
- ثم **`05_finetune_pharmacist.ipynb`** لتدريب محول السلامة والممتحن.

### تحذيرات مهنية

- DDInter ترخيصها **غير تجاري**. لا تستخدم الناتج في منتج مدفوع دون ترخيص مناسب.
- المحرك يغطي 179 مادة فعالة فقط + ما تضيفه DDInter. إذا خرج الاسم عن القاعدة
  يظهر كـ`unknown` ويجب التحقق اليدوي.
- الجرعات في الجداول إرشادية تعليمية، وليست بديلاً عن المراجع الرسمية.
'''),
    ]
