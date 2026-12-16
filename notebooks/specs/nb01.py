"""01_knowledge_data — public medical QA corpora -> knowledge.jsonl."""
from __future__ import annotations

from ..nbgen import code, md
from . import common


def cells() -> list[dict]:
    return [
        md(r'''
# 01 — أساس البيانات الطبية (Knowledge Foundation)

هذا الدفتر يبني **طبقة المعرفة العامة** التي تمنع النموذج من نسيان الطب أثناء
تخصصه في الحوار والتقييم. المخرج هو `data/sft/knowledge.jsonl` بصيغة ChatML
جاهزة للتدريب، عربية أولاً (≈70%) وإنجليزية (≈30%).

## لماذا نحتاج هذه الطبقة؟

لو دربنا النموذج على الحالات والحوارات فقط، فسيتحسن في الأسلوب لكنه قد ينسى
المعرفة الطبية الأساسية (ظاهرة *catastrophic forgetting*). خلط 10–15% من أسئلة
طبية عامة مع بيانات الأدوار يحافظ على القدرة المعرفية.

## المصادر

المصادر وإصداراتها المثبتة وتراخيصها وحصصها معرّفة في `medai/corpus.py`:

| المصدر | اللغة | الأصل |
|---|---|---|
| Shifaa | عربية | إجابات أطباء على استشارات عامة |
| MedQuAD | إنجليزية | صفحات NIH وCDC |
| MedQA | إنجليزية | أسئلة على نمط USMLE |
| MedMCQA | إنجليزية | امتحانات طبية مع شروح |
| PubMedQA | إنجليزية | ملخصات PubMed وخلاصة مؤلفيها |
| PMC-Patients | إنجليزية | تقارير حالات منشورة |

المصادر **المستبعدة** وأسباب استبعادها في `EXCLUDED` بالملف نفسه.

## قواعد الجودة

- حذف الأسماء والتحيات، ورفض أي نص فيه وسيلة اتصال.
- رفض الإجابات العربية التي تعطي جرعة فردية أو وصفة غير مبنية على دليل.
- رفض السؤال الذي يناقض شرحُه مفتاحَ إجابته، أو يحتاج صورة، أو نصه تالف.
- إزالة التكرار، واستبعاد كل ما يتقاطع مع معايير التقييم (13 كلمة متتالية).
- التقسيم على مستوى الوثيقة حتى لا يتسرب التقييم إلى التدريب.

> هذه فحوص آلية، **وليست مراجعة سريرية**.

## المخرج

```text
data/sft/knowledge.jsonl              # كل السجلات
data/sft/knowledge/{train,eval}.jsonl # التقسيم المستخدم في التدريب
data/eval/*.jsonl                     # معايير محجوبة عن التدريب
data/sft/corpus_manifest.json         # المصادر والتراخيص وأسباب الرفض
data/sft/knowledge_stats.png  # رسم توزيع
```
'''),

        code(common.bootstrap()),
        code(common.install_core()),
        code(common.secrets_cell()),
        code(common.teacher_cell()),
        code(common.data_helpers()),
        code(common.eval_helpers()),

        md(r'''
## 1) بناء المجموعة

`QUICK_TEST = True` يقرأ 500 صف من كل ملف فقط. الملفات الخام نحو 1.6 GB وتُحفظ
في `RAW` خارج Drive لأنها قابلة للتنزيل من جديد بالإصدار نفسه.
'''),
        code(r'''
# @title 4. تنزيل المصادر وتصفيتها وتقسيمها { display-mode: "form" }
import subprocess, sys
from collections import Counter
from medai.formatting import load_jsonl

QUICK_TEST = True          # @param {type:"boolean"}
RAW = "/content/raw"       # @param {type:"string"}

cmd = [sys.executable, str(PROJECT_DIR / "scripts" / "build_corpus.py"),
       "--out", str(DATA_DIR), "--raw", RAW]
if QUICK_TEST:
    cmd += ["--limit", "500"]
subprocess.run(cmd, check=True)

chosen = load_jsonl(SFT_DIR / "knowledge.jsonl")
stats = json.loads((SFT_DIR / "corpus_manifest.json").read_text(encoding="utf-8"))
for key, rep in stats["sources"].items():
    print(f"{key}: قُرئ {rep['read']} | قُبل {rep['accepted']} | استُخدم {rep['used']} | رُفض {rep['rejected']}")
'''),

        md(r'''
## 2) فحص العينات والرسم

لا تنتقل إلى الدفتر التالي قبل قراءة 3–4 عينات بعينك. ابحث عن: إجابة مبتورة،
سؤال بلا معنى، لغة مختلطة بلا داعٍ، أو تسريب هوية مريض حقيقي.
'''),
        code(r'''
# @title 5. معاينة العينات { display-mode: "form" }
import textwrap

for i, s in enumerate(chosen[:6], 1):
    q = s["messages"][1]["content"]
    a = s["messages"][-1]["content"]
    print(f"\n--- عينة {i} | {s['lang']} | {s.get('source')} ---")
    print("س:", textwrap.shorten(q.replace("\n", " "), 220))
    print("ج:", textwrap.shorten(a.replace("\n", " "), 220))

bad = [s for s in chosen if len(s["messages"][-1]["content"]) < 20]
print("\nعينات بإجابة قصيرة جداً:", len(bad))
'''),
        code(r'''
# @title 6. رسم توزيع المصادر واللغات { display-mode: "form" }
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

fig, axes = plt.subplots(1, 2, figsize=(11, 4))
src = stats["by_source"]
axes[0].barh(list(src.keys()), list(src.values()), color="#2b6cb0")
axes[0].set_title("Samples per source")
axes[0].set_xlabel("count")
lang = stats["by_lang"]
axes[1].pie(list(lang.values()), labels=[f"{k} ({v})" for k, v in lang.items()],
            autopct="%1.1f%%", colors=["#2f855a", "#dd6b20"])
axes[1].set_title("Language mix")
plt.tight_layout()
png = SFT_DIR / "knowledge_stats.png"
plt.savefig(png, dpi=140)
plt.show()
print("✅", png)
'''),

        md(r'''
## ماذا بعد؟

- انتقل إلى **`02_case_data.ipynb`** لبناء الحالات وحوارات المريض والتقارير المخبرية.
- لتغيير الحصص أو إضافة مصدر موثق: عدّل `SOURCES` في `medai/corpus.py` وأضف له محوّلاً واختباراً.

### ملاحظات مهنية

- هذه بيانات تعليمية عامة وليست سجلات مرضى. لا تُضف أي ملف يحتوي بيانات شخصية.
- راجع ترخيص كل مصدر قبل النشر التجاري؛ بعضها لأغراض البحث/التعليم.
- PMC-Patients غير تجاري (CC BY-NC-SA)، لذا النموذج الناتج للبحث فقط.
'''),
    ]
