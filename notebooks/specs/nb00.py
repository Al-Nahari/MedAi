"""00_start_here — orientation, environment, self-test."""
from __future__ import annotations

from ..nbgen import code, md
from . import common


def cells() -> list[dict]:
    return [
        md(r'''
# MedAi — منصة تدريب طبي عربية

**محاكي مريض افتراضي + محرك سلامة دوائية + ممتحن OSCE** — مبنية على نماذج مفتوحة
(Qwen3.5) تُدرَّب على Google Colab، وبالعربية أولاً.

> الهدف ليس بوتاً يجيب عن الأسئلة الطبية، بل **بيئة تدريب سريري**: مريض يتصرف كإنسان،
> صيدلي لا يخترع التداخلات، وممتحن يقيّم الطالب بقائمة تحقق حتمية.

## ماذا تبني في هذا المستودع؟

| القدرة | الدور (Role) | المصدر الذي يجعله موثوقاً |
|---|---|---|
| مقابلة مريض افتراضي | `PATIENT` | ملف حالة مغلق + قواعد عدم كشف التشخيص |
| تقارير مخبرية وأشعة | `LAB` | نتائج الحالة المسموح بها فقط |
| مراجعة وصفة وسلامة دوائية | `PHARMACIST` | محرك حتمي (20 عائلة فحص + DDInter 2.0) |
| تقييم OSCE وملاحظات | `EXAMINER` | قائمة تحقق + درجات محسوبة في الكود |

## المعمارية

```text
                    ┌────────────────────────────┐
                    │  MedAi package (Python)     │
                    │  cases · engine · scoring   │
                    └────────────┬───────────────┘
                                 │ facts only
        ┌────────────────────────┼────────────────────────┐
        │                        │                        │
  Virtual patient          Pharmacist                Examiner
  (Qwen3.5 + LoRA)         (Qwen3.5 + LoRA)          (Qwen3.5 + LoRA)
        │                        │                        │
   case JSON              engine report             deterministic score
```

المبدأ الحاكم: **المحرك يحسب، النموذج يشرح.** لا يُسمح للنموذج باختراع تداخل دوائي
أو درجة OSCE.

## العتاد: أي ملف تدريب يناسبك؟

| البيئة | الذاكرة | الملف | النموذج | السياق |
|---|---:|---|---|---|
| Colab مجاني (T4، بلا BF16) | ~15 GB | `t4_qwen3_8b_qlora` | Qwen3-8B (4-bit QLoRA) | 2k |
| Colab Pro (L4) | ~24 GB | `l4_qwen35_9b` | Qwen3.5-9B (bf16 LoRA) | 2k |
| Colab Pro+ (A100) | 40/80 GB | `a100_qwen35_9b` | Qwen3.5-9B (bf16 LoRA) | 4k |
| GPU يدعم BF16 وذاكرته ≥14 GB | ≥14 GB | `t4_qwen35_4b` | Qwen3.5-4B (bf16 LoRA) | 2k |

> T4 لا يدعم BF16؛ فيحوّل Unsloth Qwen3.5 إلى FP32، لذلك يختار الدفتر تلقائياً
> نموذج Qwen3-8B QLoRA المتوافق. لا نستخدم QLoRA لعائلة Qwen3.5.

## خريطة الدفاتر

| # | الدفتر | المخرج الرئيسي | الوقت التقريبي |
|---|---|---|---|
| 00 | ابدأ هنا | فحص البيئة والمحرك | 2 دقائق |
| 01 | أساس البيانات | `data/sft/knowledge.jsonl` | 10–20 د |
| 02 | الحالات والمريض | `data/cases/all_cases.jsonl` + `patient.jsonl` + `lab.jsonl` | 20–60 د |
| 03 | قاعدة الأدوية | `data/kb/drug_kb.json` + `pharmacist.jsonl` + `examiner.jsonl` + `drug_names.jsonl` | 20–60 د |
| 04 | تدريب المحول العام | `outputs/generalist/` | 30–120 د |
| 05 | تدريب السلامة والممتحن | `outputs/safety/` | 30–120 د |
| 06 | التقييم | `outputs/eval/report.md` | 15–40 د |
| 07 | تطبيق العرض | Gradio App | 5 د |

## قبل أن تبدأ

1. ارفع مجلد `MedAi` كاملاً إلى **Google Drive/MedAi** (أو استنسخه إلى `/content/MedAi`).
2. افتح الدفتر في Colab، واختر **Runtime → Change runtime type → GPU**.
3. شغّل الخلايا بالترتيب. كل دفتر مستقل، لكنه يحتاج مخرجات الدفاتر السابقة.
4. مفتاح المعلم (اختياري): `OPENROUTER_API_KEY` في Colab Secrets. بدونه يعمل النظام
   بالوضع الحتمي (بيانات قوالب) — أقل تنوعاً لكنه صالح للتدريب والتجربة.

> **الأخلاق والحدود:** هذه منصة تعليمية وليست جهازاً طبياً. لا تدخلها بيانات مرضى
> حقيقيين. قاعدة DDInter مرخّصة CC BY-NC-SA 4.0 (بحث وتعليم فقط). النموذج قد يخطئ،
> والمحرك دعم قرار وليس بديلاً عن الصيدلي أو الطبيب.
'''),

        code(common.bootstrap()),
        code(common.install_core()),

        md(r'''
## 1) فحص سريع للحزمة والمحرك

هذه الخلية تتأكد أن الكود يعمل قبل إنفاق أي وقت على التدريب. سترى عدد الحالات
الجاهزة، إحصاءات قاعدة الأدوية، وتقرير سلامة تجريبياً.
'''),
        code(r'''
# @title 5. فحص الحزمة + تجربة محرك السلامة { display-mode: "form" }
from medai.seeds import all_seed_cases
from medai.drug_kb import DrugKB
from medai.medsafety import MedSafetyEngine, Patient
from medai.authoring import render_safety_report

cases = all_seed_cases()
kb = DrugKB()
eng = MedSafetyEngine(kb)

print(f"الحالات الجاهزة: {len(cases)}")
print("قاعدة الأدوية:", kb.stats())

patient = Patient(
    age=72, sex="female", weight_kg=60, serum_creatinine_mg_dl=1.6,
    conditions=["قصور كلوي مزمن", "ارتفاع ضغط الدم", "التهاب مفاصل"],
    allergies=["بنسلين (طفح)"],
    current_meds=["Warfarin", "Aspirin", "Lisinopril"],
)
report = eng.check(patient, ["Brufen", "Augmentin"])
print("\nأقصى شدة سريرية:", report.clinical_max_severity, "| عدد النتائج:", len(report.findings))
for f in report.findings[:6]:
    print(f"- [{f.severity}] {' + '.join(f.drugs)} :: {f.message_ar[:90]}")

print("\n--- نموذج تقرير (أول 900 حرف) ---")
print(render_safety_report(report, "ar")[:900])
'''),

        md(r'''
## 2) المفاتيح (اختياري)

- `OPENROUTER_API_KEY`: لتوليد حالات وحوارات متنوعة في الدفترين 02 و03.
- `HF_TOKEN`: فقط للرفع إلى Hugging Face أو تحميل مستودعات مقيّدة.

لا تُكتب المفاتيح داخل الدفتر. استخدم **Colab → 🔑 Secrets** أو متغيرات البيئة.
'''),
        code(common.secrets_cell()),

        md(r'''
## 3) حالة التقدم

هذه الخلية تخبرك أي مخرجات موجودة فعلاً. شغّلها في أي وقت.
'''),
        code(r'''
# @title 6. لوحة حالة المخرجات { display-mode: "form" }
from medai.config import DATA_DIR, OUTPUT_DIR

checks = {
    "01 · معرفة طبية": DATA_DIR / "sft" / "knowledge.jsonl",
    "02 · كل الحالات": DATA_DIR / "cases" / "all_cases.jsonl",
    "02 · حوارات المريض": DATA_DIR / "sft" / "patient.jsonl",
    "02 · التقارير المخبرية": DATA_DIR / "sft" / "lab.jsonl",
    "03 · قاعدة الأدوية": DATA_DIR / "kb" / "drug_kb.json",
    "03 · نماذج الصيدلي": DATA_DIR / "sft" / "pharmacist.jsonl",
    "03 · نماذج الممتحن": DATA_DIR / "sft" / "examiner.jsonl",
    "04 · محول المريض": OUTPUT_DIR / "generalist" / "adapter_config.json",
    "05 · محول السلامة": OUTPUT_DIR / "safety" / "adapter_config.json",
    "06 · تقرير التقييم": OUTPUT_DIR / "eval" / "report.md",
}
for label, path in checks.items():
    print(("✅" if path.exists() else "⬜"), label, "→", path)
'''),

        md(r'''
## ماذا بعد؟

- اذهب إلى **`01_knowledge_data.ipynb`** لبناء المعرفة الطبية العامة، ثم
  **`02_case_data.ipynb`** للحالات وحوارات المريض.
- إذا واجهت خطأ «لم أجد مجلد medai»: أعد رفع المجلد إلى Drive/MedAi، أو اضبط
  `MEDAI_DIR` في متغيرات البيئة.

### استكشاف الأخطاء

| العرض | الحل |
|---|---|
| `No module named medai` | المجلد غير مرفوع كاملاً أو لم يُضف `sys.path` — أعد تشغيل خلية 1 |
| Drive لا يُركّب | اسمح بالنوافذ المنبثقة، أو ارفع المشروع إلى `/content/MedAi` |
| `CUDA out of memory` في 04/05 | خفّض `max_seq_length` إلى 1024 أو `PROFILE_OVERRIDE` إلى `t4_qwen3_8b_qlora` |
| بطء غريب على T4 | Qwen3.5 يترجم نوى Mamba عند أول تشغيل؛ انتظر أو استخدم `t4_qwen3_8b_qlora` |
| تعارض حزم بعد التثبيت | Runtime → Restart session، ثم أعد التنفيذ من الخلية 1 |
'''),
    ]
