"""05_finetune_safety — pharmacist reviewer + OSCE examiner adapter."""
from __future__ import annotations

from ..nbgen import code, md
from . import common, train_common


def cells() -> list[dict]:
    return [
        md(r'''
# 05 — تدريب محول «السلامة الدوائية والممتحن» (Safety)

هذا الدفتر يدرّب **المحول المتخصص** الذي يشرح نتائج محرك السلامة الدوائية
ويكتب تقرير OSCE. وهو لا يخترع التداخلات: محرك `medai.medsafety` هو مصدر
الحقيقة، والنموذج يتعلّم **كيف يقرأ نتيجة المحرك ويشرحها**.

## المهمتان

| المهمة | المدخل | المخرج |
|---|---|---|
| `pharmacist` | ملف المريض + الوصفة المقترحة + كتلة المحرك | مراجعة مرتبة: ممنوع/خطير/متوسط/بسيط + البدائل + المراقبة |
| `examiner` | نص المقابلة + قائمة التحقق + الدرجة الحتمية | تقرير OSCE: الدرجة، القوة، النواقص، خطة التحسين |

## لماذا هما في محول واحد؟

كلتاهما مهمة **تفكير سلامة**: تقرأ كتلة أدلة منظمة، ثم تكتب بلغة مهنية
مضبوطة. خلطهما مع المريض يسبب تداخل نبرة؛ لذلك المحول العام في الدفتر 04.

## خلطة البيانات

| المهمة | الوزن | المصدر |
|---|---:|---|
| `pharmacist` | 55% | `data/sft/pharmacist.jsonl` |
| `examiner` | 30% | `data/sft/examiner.jsonl` |
| `knowledge` | 15% | `knowledge.jsonl` + `drug_names.jsonl` |

> 55% للصيدلي لأن دقة الشدة والبديل هي أهم مخرج للمنصة، و30% للممتحن لأن
> تقريره طويل لكنه أقل تنوعاً.

## قاعدة ذهبية

**الدرجة والتداخلات تأتيان من الكود، لا من النموذج.** حتى لو كتب النموذج رقماً
مختلفاً في السرد، التطبيق يعرض درجة المحرك ويضع سرد النموذج تحتها. هذا يمنع
«مجاملة» الطالب وتناقض النتائج بين تشغيلين.

## المخرجات

```text
data/sft/safety/train.jsonl | eval.jsonl | mix_stats.json
outputs/safety/adapter_config.json | adapter_model.safetensors
outputs/safety/training_summary.json | loss.png
```
'''),

        *train_common.setup_cells(),
        train_common.runtime_cell(),

        md(r'''
## 1) البيانات

نقرأ مراجعات الصيدلي وتقارير الممتحن من الدفتر 03. إذا لم تكن موجودة، شغّل
`03_drug_knowledge_base.ipynb` أولاً — لا يمكن تدريب هذا المحول على قوالب
فارغة.

في وضع `QUICK_TEST` نأخذ عينة صغيرة و30 خطوة فقط. هذا كافٍ للتحقق من أن
المخرجات تتبع الشكل المطلوب، وليس كافياً للإنتاج.
'''),
        train_common.data_cell(
            weights={"pharmacist": 0.55, "examiner": 0.30, "knowledge": 0.15},
            files={"pharmacist": ["pharmacist.jsonl"],
                   "examiner": ["examiner.jsonl"],
                   "knowledge": ["knowledge/train.jsonl", "drug_names.jsonl"]},
            adapter_data="safety",
        ),
        *train_common.model_and_lora_cells(),
        train_common.dataset_cell("safety"),

        md(r'''
## 2) إعداد التدريب

نفس بنية الدفتر 04، مع فرق واحد: **الحرارة المنخفضة** في الاستدلال (0.3–0.5)
لأن مخرجات السلامة تحتاج ثباتاً. أثناء التدريب لا تؤثر الحرارة.

تذكّر: قناع الردود يمنع التدريب على كتلة المحرك ونص المقابلة (المدخل)،
فيتعلم النموذج إنتاج الشرح فقط.
'''),
        train_common.trainer_cell("safety"),
        train_common.train_cell("safety"),

        md(r'''
## 3) اختبار الاستدلال على حالة حقيقية

نجهّز حالتين:

1. **مراجعة وصفة خطرة** (وارفارين + إيبوبروفين) مع كتلة المحرك.
2. **تقرير OSCE** لطالب متوسط على نفس الحالة.

نستخدم محرك السلامة الحقيقي، وليس نتيجة مكتوبة يدوياً، حتى يكون الاختبار
مطابقاً لما سيحدث في التطبيق.
'''),
        code(r'''
# @title 11أ. تحضير حالات الاختبار السريع { display-mode: "form" }
from medai.authoring import (ordered_tests_for_profile, patient_from_case,
                             prescription_scenarios, rx_for_profile,
                             scripted_student_transcript)
from medai.drug_kb import DrugKB
from medai.medsafety import MedSafetyEngine
from medai.prompts import examiner_prompt, pharmacist_prompt
from medai.schemas import Case
from medai.scoring import evaluate

cases: list[Case] = []
case_path = CASES_DIR / "all_cases.jsonl"
if case_path.exists():
    with open(case_path, encoding="utf-8") as f:
        cases = [Case.from_dict(json.loads(line)) for line in f if line.strip()]
if not cases:
    from medai.seeds import all_seed_cases
    cases = all_seed_cases()

case = next((c for c in cases if "warfarin" in " ".join(c.history.get("medications", [])).lower()),
            cases[0])
print("حالة الاختبار:", case.case_id, "|", case.diagnosis_ar)
print("الأدوية الحالية:", ", ".join(case.history.get("medications", []) or []))

kb_path = KB_DIR / "drug_kb.json"
if kb_path.exists():
    kb = DrugKB()
    kb.load(kb_path)
    print("قاعدة الأدوية:", kb.stats())
else:
    kb = DrugKB()
    print("⚠️ لم أجد drug_kb.json — سنستخدم الجداول المنسّقة فقط.")

eng = MedSafetyEngine(kb)
patient = patient_from_case(case)
scenario = next((s for s in prescription_scenarios(case)
                 if s["name"] in ("nsaid_anticoagulant", "warfarin_nsaid", "gi_bleed_risk")),
                {"name": "smoke", "drugs": ["Ibuprofen", "Warfarin"]})
rx = scenario["drugs"]
report = eng.check(patient, rx)
engine_block = report.to_engine_block("ar")
print("السيناريو:", scenario["name"], "| الوصفة:", rx, "| الشدة:", report.clinical_max_severity)

ASK_RX = "راجع هذه الوصفة للمريض واذكر التداخلات والمخاطر والتوصيات."
SMOKE_CASES = [
    ("الصيدلي — مراجعة وصفة", pharmacist_prompt(case, rx, engine_block, "ar"), ASK_RX),
]

profile_name = "average"
transcript = scripted_student_transcript(case, profile_name, "ar")
ordered = ordered_tests_for_profile(case, profile_name)
exam_rx = rx_for_profile(case, profile_name, eng)
score = evaluate(case, transcript, ordered, exam_rx, eng.check(patient, exam_rx),
                 student_diagnosis="")
convo = "\n".join(f"{t['role']}: {t['content']}" for t in transcript)
SMOKE_CASES.append((
    "الممتحن — تقرير OSCE",
    examiner_prompt(case, score.checklist_block("ar"), ordered, exam_rx,
                    eng.check(patient, exam_rx).to_engine_block("ar"), "ar"),
    f"هذا نص المقابلة:\n{convo}\n\nقيّم أداء الطالب وأعطني تقريرك الكامل.",
))
print("درجة الطالب الحتمية:", score.total, "| نواقص حرجة:", score.missed_critical)
'''),
        train_common.smoke_cell(),
        train_common.export_cell(),
        train_common.train_tips(),

        md(r'''
## ماذا بعد؟

- انتقل إلى **`06_evaluate.ipynb`**: يقيس استرجاع التداخلات، تطابق الشدة،
  وتسريب التشخيص، ويقارن المحول بالخط الأساسي الحتمي.
- ثم **`07_demo_app.ipynb`** لتشغيل الواجهة التي تستخدم المحولين معاً.

### ملاحظات مهنية

- لا تعرض مخرجات النموذج كقرار سريري نهائي. اعرض تقرير المحرك أولاً.
- راجع عيّنات عربية بعينك؛ النموذج قد يكتب «جرعة» غير موجودة في المحرك.
- DDInter بترخيص غير تجاري؛ راجع الترخيص قبل أي استخدام مدفوع.
'''),
    ]
