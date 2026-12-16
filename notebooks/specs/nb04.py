"""04_finetune_generalist — patient simulator + lab reports adapter."""
from __future__ import annotations

from ..nbgen import code, md
from . import common, train_common


def cells() -> list[dict]:
    return [
        md(r'''
# 04 — تدريب محول «المريض والمختبر» (Generalist)

هذا الدفتر يدرّب **المحول العام** الذي يشغّل دورين في المنصة:

1. **المريض الافتراضي** — حوار سريري عربي يلتزم بملف الحالة ولا يكشف التشخيص.
2. **المختبر والأشعة** — تقارير منظمة (نتيجة، وحدة، مدى مرجعي، علامة ارتفاع/انخفاض).

نضيف 10% من أسئلة المعرفة الطبية العامة لمنع *النسيان الكارثي* (catastrophic
forgetting) أثناء التخصص.

## لماذا محولان وليس واحداً؟

| النهج | المشكلة |
|---|---|
| محول واحد لكل المهام | تداخل مهام: أسلوب «المريض البسيط» يتسرب إلى «الصيدلي الدقيق»، والعكس |
| **محول عام + محول سلامة** | كل محول يتخصص في أسلوب واحد، والتدريب يناسب جلسة Colab واحدة |

هذا الدفتر = **المحول العام**. المحول الدوائي في `05_finetune_safety.ipynb`.

## خلطة البيانات

| المهمة | الوزن | المصدر |
|---|---:|---|
| `patient` | 72% | `data/sft/patient.jsonl` |
| `lab` | 18% | `data/sft/lab.jsonl` |
| `knowledge` | 10% | `knowledge.jsonl` + `drug_names.jsonl` |

العربية ≈70% والإنجليزية ≈30%. اللغتان في نفس المحول لأن المريض قد يتكلم
الإنجليزية، ولأن الترجمة المتبادلة تحسّن العربية.

## العتاد

| البيئة | النموذج | التحميل | السياق |
|---|---|---|---|
| Colab A100 40/80GB | Qwen3.5-9B | bf16 LoRA | 4096 |
| Colab L4 24GB | Qwen3.5-9B | bf16 LoRA | 2048 |
| Colab T4 15GB (لا يدعم BF16) | Qwen3-8B | 4-bit QLoRA | 2048 |
| GPU يدعم BF16 بذاكرة ≥14GB | Qwen3.5-4B | bf16 LoRA | 2048 |

> Qwen3.5 يحتاج `transformers v5` وGPU يدعم BF16؛ T4 يختار Qwen3-8B QLoRA تلقائياً.
> إذا طلبت Colab إعادة التشغيل، اختر **Restart session** ثم أعد التنفيذ من الخلية 1.

## المخرجات

```text
data/sft/generalist/train.jsonl | eval.jsonl | mix_stats.json
outputs/generalist/adapter_config.json | adapter_model.safetensors
outputs/generalist/training_summary.json | loss.png
```
'''),

        *train_common.setup_cells(),
        train_common.runtime_cell(),

        md(r'''
## 0) مرحلة المعرفة

الحوارات والتقارير مبنية على 11 حالة فقط، لذلك تكتفي خلطة الأدوار بعشرات من سجلات
المعرفة. المجموعة الكبيرة تُدرَّب هنا **أولاً** في مرحلة مستقلة، ثم يكمل محوّلا
الأدوار من ناتجها.

المرحلة أطول من جلسة واحدة: أعد تشغيل الخلية في كل جلسة وستستأنف من آخر نقطة حفظ.
'''),
        code(r'''
# @title 4ب. تدريب المعرفة القابل للاستئناف { display-mode: "form" }
import subprocess, sys

RUN_KNOWLEDGE_STAGE = False  # @param {type:"boolean"}
MAX_HOURS = 3.5              # @param {type:"number"}

if RUN_KNOWLEDGE_STAGE:
    subprocess.run([sys.executable, str(PROJECT_DIR / "scripts" / "train_stage.py"),
                    "--name", "knowledge",
                    "--train", str(SFT_DIR / "knowledge" / "train.jsonl"),
                    "--eval", str(SFT_DIR / "knowledge" / "eval.jsonl"),
                    "--out", str(OUTPUT_DIR), "--profile", profile.key,
                    "--mirror", str(PROJECT_DIR / "checkpoints"),
                    "--max-hours", str(MAX_HOURS)], check=True)
'''),

        md(r'''
## 1) البيانات

نقرأ ملفات SFT التي بناها الدفتران 02 و01. إن كان `drug_names.jsonl` موجوداً
(الدفتر 03) نضيفه إلى المعرفة، لأن معرفة الاسم التجاري ↔ العلمي تخدم دور
المريض أيضاً عندما يذكر دواءه باسمه التجاري.

`QUICK_TEST=True` يبني خلطة صغيرة (≈300 سجل) و30 خطوة تدريب — مناسبة للتأكد
من أن كل شيء يعمل قبل تشغيل تدريب كامل.
'''),
        train_common.data_cell(
            weights={"patient": 0.72, "lab": 0.18, "knowledge": 0.10},
            files={"patient": ["patient.jsonl"],
                   "lab": ["lab.jsonl"],
                   "knowledge": ["knowledge/train.jsonl", "drug_names.jsonl"]},
            adapter_data="generalist",
        ),
        *train_common.model_and_lora_cells(),
        train_common.dataset_cell("generalist"),

        md(r'''
## 2) إعداد التدريب

- **LoRA r=16..32** حسب الملف الشخصي: يكفي لمهمتين متقاربتين ويمنع الحفظ الأعمى.
- **Learning rate 2e-4** مع cosine decay وwarmup 3%.
- **قناع الردود (response-only):** لا ندرّب على كلام الطالب/النظام، بل على رد
  المريض وتقرير المختبر فقط. الخلية تتحقق من نسبة الرموز المدرَّبة؛ إذا كانت
  خارج 5–95% تُعيد بناء المدرب بدون قناع بدل إنتاج `loss=nan`.
- **Packing=False:** كل حوار يبقى مستقلاً حتى لا تختلط الأدوار.
'''),
        train_common.trainer_cell("generalist"),
        train_common.train_cell("generalist"),

        md(r'''
## 3) اختبار الاستدلال

نضع النموذج في وضع الاستدلال ونسأله سؤالين حقيقيين: سؤال مريض بالعربية، وطلب
تحاليل. المطلوب أن يكون الرد **قصيراً، بالعربية، وبلا تشخيص**.

إذا ظهرت جملة مثل «أنت مصاب بـ…» فالمشكلة في بيانات `patient.jsonl` وليست في
التدريب؛ راجع فحص التسريب في الدفتر 02.
'''),
        code(r'''
# @title 11أ. تحضير حالات الاختبار السريع { display-mode: "form" }
from medai.prompts import lab_prompt, patient_prompt
from medai.schemas import Case

cases: list[Case] = []
case_path = CASES_DIR / "all_cases.jsonl"
if case_path.exists():
    with open(case_path, encoding="utf-8") as f:
        cases = [Case.from_dict(json.loads(line)) for line in f if line.strip()]
if not cases:
    from medai.seeds import all_seed_cases
    cases = all_seed_cases()

case = next((c for c in cases if c.case_id == "cardio_acs_001"), cases[0])
print("حالة الاختبار:", case.case_id, "|", case.diagnosis_ar)

SMOKE_CASES = [
    ("المريض — عربي", patient_prompt(case, "ar"),
     "متى بدأ الألم في صدرك؟ وهل ينتشر إلى مكان ثاني؟"),
    ("المريض — English", patient_prompt(case, "en"),
     "Does the pain spread anywhere else?"),
    ("المختبر — عربي", lab_prompt(case, "ar"), "أريد ترمبونين وتخطيط قلب"),
]
'''),
        train_common.smoke_cell(),
        train_common.export_cell(),
        train_common.train_tips(),

        md(r'''
## ماذا بعد؟

- انتقل إلى **`05_finetune_safety.ipynb`** لتدريب محول السلامة الدوائية والممتحن.
- ثم **`06_evaluate.ipynb`** لمقارنة المحولين بالخط الأساسي الحتمي.
- ثم **`07_demo_app.ipynb`** لتشغيل الواجهة العربية.

### ملاحظات مهنية

- هذا المحول **لا يقدّم تشخيصاً** ولا يعطي جرعات؛ المريض الافتراضي أداة تدريب.
- لا تنشر المحول على Hugging Face إن احتوى بيانات مرضى حقيقية من مصادر غير مرخّصة.
- أعد تقييم التسريب بعد أي تعديل على `patient_prompt` أو بيانات الحوار.
'''),
    ]
