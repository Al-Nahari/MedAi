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

## المصادر (تم التحقق من أعمدتها)

| المصدر | اللغة | الأعمدة المستخدمة | ملاحظات |
|---|---|---|---|
| `Ahmed-Selem/Shifaa_Arabic_Medical_Consultations` | عربية | `Question`, `Answer` | استشارات طبية حقيقية بإجابات أطباء |
| `Gheras/Medical_Reasoning_Arabic_Dataset` | عربية | `Question`, `Response` | أسئلة تفكير سريري |
| `MKamil/arabic_medical_50k` | عربية | `input_text`, `target_text` | حوارات قصيرة، تُفلتر حسب الطول |
| `GBaker/MedQA-USMLE-4-options` | إنجليزية | `question`, `options`, `answer` | أسئلة USMLE بخيارات |
| `Mahmoud22/medical-o1-reasoning-SFT-Arabic` | إنجليزية | `Question`, `Response` | استدلال سريري |

> **تجّنب** مجموعة `Mars203020/arabic_medical_dialogue`: حقل النص فيها فارغ.
> ومجموعات MBZUAI مقيّدة (gated) وتحتاج موافقة، لذا لا تعتمد عليها في مسار آلي.

## قواعد الجودة

- حذف HTML والروابط والتكرار، وتوحيد المسافات.
- رفض السؤال/الجواب القصير جداً أو الفارغ، ورفض النص العربي الذي لا يحتوي حروفاً عربية كافية.
- إزالة التكرار על أساس السؤال + الجواب بعد التطبيع العربي.
- الحفاظ على توزيع 70/30 بين العربية والإنجليزية.
- اختياري: ترجمة عيّنة من أسئلة USMLE إلى العربية بواسطة المعلم (مع كاش وإعادة محاولة).

## المخرج

```text
data/sft/knowledge.jsonl      # كل السجلات
data/sft/knowledge_stats.json # إحصاءات المصادر واللغات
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
## 1) إعدادات البناء

`QUICK_TEST = True` يبني عيّنة صغيرة (مناسبة لأول تجربة أو Colab بطيء)،
وإلا فسيبني عدة آلاف من الأمثلة. الترجمة بالمعلم اختيارية وتستهلك رصيد API.
'''),
        code(r'''
# @title 4. إعدادات بناء المعرفة { display-mode: "form" }
QUICK_TEST = True          # @param {type:"boolean"}
MAX_PER_SOURCE = 2500 if not QUICK_TEST else 120   # @param {type:"integer"}
MIN_ANSWER_WORDS = 5       # @param {type:"integer"}
TRANSLATE_ROWS = 80 if not QUICK_TEST else 6       # @param {type:"integer"}
TARGET_TOTAL = 8000 if not QUICK_TEST else 400     # @param {type:"integer"}

print("QUICK_TEST:", QUICK_TEST, "| TARGET_TOTAL:", TARGET_TOTAL,
      "| MAX_PER_SOURCE:", MAX_PER_SOURCE)
print("المعلم متاح:", teacher_ready())
'''),

        md(r'''
## 2) التحميل والتنظيف

نستخدم `streaming=True` حتى لا ننزّل مجموعات ضخمة إلى القرص. كل مصدر يُقرأ
حتى `MAX_PER_SOURCE` سجلاً، ثم يُنظّف ويُفلتر. إذا فشل مصدر (شبكة/تغيير
اسquema) نكمل بالبقية ولا نُسقط الدفتر.
'''),
        code(r'''
# @title 5. تحميل المصادر وتنظيفها { display-mode: "form" }
import re
from collections import Counter
from datasets import load_dataset
from medai.arabic import is_arabic, normalize_ar
from medai.formatting import knowledge_sample, write_jsonl

SOURCES = {
    "shifaa_ar": dict(repo="Ahmed-Selem/Shifaa_Arabic_Medical_Consultations",
                      q="Question", a="Answer", lang="ar"),
    "gheras_ar": dict(repo="Gheras/Medical_Reasoning_Arabic_Dataset",
                      q="Question", a="Response", lang="ar"),
    "arabic_50k": dict(repo="MKamil/arabic_medical_50k",
                       q="input_text", a="target_text", lang="ar"),
    "medqa_en": dict(repo="GBaker/MedQA-USMLE-4-options",
                     q="question", a="answer", lang="en"),
    "medical_o1_en": dict(repo="Mahmoud22/medical-o1-reasoning-SFT-Arabic",
                          q="Question", a="Response", lang="en"),
}

_TAG = re.compile(r"<[^>]{1,200}>")
_URL = re.compile(r"https?://\S+|www\.\S+")
_WS = re.compile(r"[ \t]+")
_NL = re.compile(r"\n{3,}")

def clean_text(value) -> str:
    s = str(value or "")
    s = _TAG.sub(" ", s)
    s = _URL.sub(" ", s)
    s = s.replace("\u200f", " ").replace("\u200e", " ").replace("\ufeff", " ")
    s = s.replace("\r\n", "\n").replace("\r", "\n")
    s = _WS.sub(" ", s)
    s = _NL.sub("\n\n", s)
    return s.strip()

def word_count(text: str) -> int:
    return len((text or "").split())

def format_medqa(row: dict) -> tuple[str, str]:
    question = clean_text(row.get("question", ""))
    options = row.get("options") or {}
    answer = clean_text(row.get("answer", ""))
    letter = clean_text(row.get("answer_idx", ""))
    if isinstance(options, dict) and options:
        opts = "\n".join(f"{k}) {clean_text(v)}" for k, v in sorted(options.items()))
        question = f"{question}\n\nالخيارات:\n{opts}"
    ans = f"الإجابة الصحيحة: {letter + ') ' if letter else ''}{answer}."
    return question, ans

def read_source(name: str, spec: dict, limit: int):
    try:
        ds = load_dataset(spec["repo"], split="train", streaming=True)
    except Exception as exc:                      # noqa: BLE001 - network/dataset changes
        print(f"  ⚠️ {name}: تعذر التحميل ({type(exc).__name__}: {exc})")
        return
    kept = 0
    for row in ds:
        if kept >= limit:
            break
        if name == "medqa_en":
            q, a = format_medqa(row)
        else:
            q = clean_text(row.get(spec["q"], ""))
            a = clean_text(row.get(spec["a"], ""))
        if len(q) < 25 or len(a) < 25:
            continue
        if word_count(a) < MIN_ANSWER_WORDS:
            continue
        if len(q) > 5000 or len(a) > 8000:
            continue
        lang = spec["lang"]
        if lang == "ar" and not is_arabic(q + " " + a):
            continue
        sample = knowledge_sample(q, a, lang)
        if not sample:
            continue
        sample["source"] = name
        yield sample
        kept += 1
    print(f"  {name}: {kept} سجلاً مقبولاً")

raw_samples: list[dict] = []
for name, spec in SOURCES.items():
    print(f"→ {name}")
    raw_samples.extend(read_source(name, spec, MAX_PER_SOURCE))

print("\nالإجمالي قبل إزالة التكرار:", len(raw_samples))
'''),

        md(r'''
## 3) الترجمة الاختيارية إلى العربية

أسئلة USMLE الإنجليزية قيّمة جداً، لكن الأولوية للعربية. إذا توفّر مفتاح المعلم
نترجم عيّنة صغيرة (وليست كل شيء) إلى العربية، مع طلب تفسير موجز. كل استدعاء
يُحفظ في `data/synthetic/cache`، لذا إعادة التشغيل مجانية.
'''),
        code(r'''
# @title 6. ترجمة عيّنة من الأسئلة الإنجليزية { display-mode: "form" }
TRANSLATE_SYSTEM = """أنت مترجم طبي محترف. ترجم سؤال الاختبار الطبي والخيارات والإجابة إلى العربية الفصيحة الواضحة.
حافظ على دقة المصطلحات الطبية، واكتب أسماء الأدوية بين قوسين بالإنجليزية عند الحاجة.
أعد JSON فقط، بلا أي شرح خارج JSON."""

TRANSLATE_USER = """ترجم المحتوى التالي وأعد كائناً JSON بالمفاتيح:
question_ar (نص السؤال مع الخيارات مرقمة)، answer_ar (الإجابة الصحيحة)، explanation_ar (جملتان إلى ثلاث).

السؤال والخيارات:
{question}

الإجابة الصحيحة:
{answer}
"""

translated = 0
if teacher_ready() and TRANSLATE_ROWS > 0:
    pool = [s for s in raw_samples if s["lang"] == "en" and s["source"] in ("medqa_en", "medical_o1_en")]
    pool = pool[:TRANSLATE_ROWS]
    prompts = [[{"role": "system", "content": TRANSLATE_SYSTEM},
                {"role": "user", "content": TRANSLATE_USER.format(
                    question=s["messages"][1]["content"],
                    answer=s["messages"][-1]["content"])}] for s in pool]
    results = TEACHER.map(prompts, fn=lambda raw, i: extract_json(raw),
                          workers=3, max_items=len(prompts))
    for item, obj in zip(pool, results):
        if isinstance(obj, Exception) or not obj:
            continue
        q_ar = clean_text(obj.get("question_ar", ""))
        a_ar = clean_text(obj.get("answer_ar", ""))
        why = clean_text(obj.get("explanation_ar", ""))
        if len(q_ar) < 25 or len(a_ar) < 5:
            continue
        answer_text = f"الإجابة الصحيحة: {a_ar}." + (f"\n{why}" if why else "")
        sample = knowledge_sample(q_ar, answer_text, "ar")
        if sample:
            sample["source"] = "teacher_translation"
            raw_samples.append(sample)
            translated += 1
    print("ترجمات مقبولة:", translated)
    print("كاش المعلم:", TEACHER.cache.stats() if TEACHER.cache else "معطّل")
else:
    print("لا يوجد معلم أو الترجمة معطلة — سنكمل بالمصادر الأصلية.")
'''),

        md(r'''
## 4) إزالة التكرار والموازنة

نُزيل التكرار على أساس (السؤال + الجواب) بعد التطبيع العربي، ثم نقصّ إلى
`TARGET_TOTAL` مع الحفاظ على نسبة تقريبية 70/30 عربي/إنجليزي. لا نستخدم
قصاً عشوائياً أعمى: نأخذ من كل مصدر حصته ثم نخلط.
'''),
        code(r'''
# @title 7. إزالة التكرار + موازنة اللغات + الحفظ { display-mode: "form" }
import random

rng = random.Random(SEED)
seen: set[str] = set()
unique: list[dict] = []
for s in raw_samples:
    q = s["messages"][1]["content"]
    a = s["messages"][-1]["content"]
    key = normalize_ar(q)[:220] + "|" + normalize_ar(a)[:160]
    if key in seen:
        continue
    seen.add(key)
    unique.append(s)

ar = [s for s in unique if s["lang"] == "ar"]
en = [s for s in unique if s["lang"] != "ar"]
print(f"فريد: {len(unique)} (عربي {len(ar)} / إنجليزي {len(en)})")

n_ar = min(len(ar), int(round(TARGET_TOTAL * 0.70)))
n_en = min(len(en), TARGET_TOTAL - n_ar)
# if one language is short, backfill from the other
if n_ar + n_en < TARGET_TOTAL:
    n_ar = min(len(ar), TARGET_TOTAL - n_en)
    n_en = min(len(en), TARGET_TOTAL - n_ar)

chosen = rng.sample(ar, n_ar) + rng.sample(en, n_en)
rng.shuffle(chosen)

out_path = SFT_DIR / "knowledge.jsonl"
write_jsonl(chosen, out_path)

stats = {
    "total": len(chosen),
    "by_lang": dict(Counter(s["lang"] for s in chosen)),
    "by_source": dict(Counter(s.get("source", "?") for s in chosen)),
    "avg_chars": round(sum(len(s["messages"][-1]["content"]) for s in chosen) / max(1, len(chosen)), 1),
    "quick_test": QUICK_TEST,
}
with open(SFT_DIR / "knowledge_stats.json", "w", encoding="utf-8") as f:
    json.dump(stats, f, ensure_ascii=False, indent=2)

print(json.dumps(stats, ensure_ascii=False, indent=2))
print("✅ حُفظ:", out_path)
'''),

        md(r'''
## 5) فحص العينات والرسم

لا تنتقل إلى الدفتر التالي قبل قراءة 3–4 عينات بعينك. ابحث عن: إجابة مبتورة،
سؤال بلا معنى، لغة مختلطة بلا داعٍ، أو تسريب هوية مريض حقيقي.
'''),
        code(r'''
# @title 8. معاينة العينات { display-mode: "form" }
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
# @title 9. رسم توزيع المصادر واللغات { display-mode: "form" }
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
- إذا كانت النتائج قليلة: ارفع `MAX_PER_SOURCE` أو أضف مصادر عربية موثوقة.
- إذا ظهرت إجابات ركيكة من `MKamil/arabic_medical_50k`، ارفع `MIN_ANSWER_WORDS` أو استبعد المصدر.

### ملاحظات مهنية

- هذه بيانات تعليمية عامة وليست سجلات مرضى. لا تُضف أي ملف يحتوي بيانات شخصية.
- راجع ترخيص كل مصدر قبل النشر التجاري؛ بعضها لأغراض البحث/التعليم.
- الترجمة الآلية قد تخطئ في المصطلحات؛ عاين عيّنة قبل الاعتماد عليها.
'''),
    ]
