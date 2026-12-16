"""02_case_data — expand seed cases, dialogues and lab reports."""
from __future__ import annotations

from ..nbgen import code, md
from . import common


def cells() -> list[dict]:
    return [
        md(r'''
# 02 — الحالات الاصطناعية وحوارات المريض

هذا الدفتر يوسّع 11 حالة بذرية مكتوبة يدوياً إلى مجموعة تدريب كبيرة:

```text
حالات بذرية (11)  +  حالات مولّدة بالمعلم  →  data/cases/all_cases.jsonl
        │
        ├── حوارات طالب/مريض (3 مستويات × لغتين) → data/sft/patient.jsonl
        └── تقارير مخبرية وأشعة (طلبات مختلفة)   → data/sft/lab.jsonl
```

## قواعد الأمان في دور المريض

1. **عالم مغلق:** المريض لا يعرف إلا ما في ملف الحالة.
2. **لا تشخيص:** لا يذكر اسم المرض ولا يقول «أعتقد أن عندي...».
3. **لا نتائج مخبرية:** إن طلب الطالب تحاليل يقول «ما أدري» ولا يخترع رقماً.
4. **الكشف التدريجي:** الحساسية والأدوية والأمراض المزمنة لا تُذكر إلا عند السؤال.
5. **فحص التسريب:** كل حوار يُفحص آلياً؛ أي جملة تكشف التشخيص تُستبدل بردّ قالبي آمن.

## مصادر الحالات

- 11 حالة بذرية خبيرة في `medai/seeds/` (قلبية، حادة، خاصة، أطفال، مزمنة).
- حالات إضافية يولّدها المعلم وفق مخطط JSON صارم، ثم تُفحص بـ`validate_case_dict`.
- إذا لم يكن هناك مفتاح معلم، يعمل الدفتر على الحالات البذرية فقط — وهذا كافٍ للمعاينة.

## المخرج

```text
data/cases/seed_cases.jsonl
data/cases/generated_cases.jsonl
data/cases/all_cases.jsonl
data/sft/patient.jsonl
data/sft/lab.jsonl
data/cases/case_stats.json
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

- `N_NEW_CASES`: عدد الحالات التي يولّدها المعلم (0 = بذور فقط).
- `TEACHER_DIALOGUES`: عدد الحالات التي نولّد لها حوارات بالمعلم (كل حالة × 3 مستويات × لغتين).
- `N_DIALOGUE_VARIANTS`: تنويعات ترتيب الأسئلة وتغطيتها لكل حالة ومستوى.
- `TEACHER_LAB`: عدد طلبات المخبر التي نولّدها بالمعلم.
- `QUICK_TEST`: يقلّص كل شيء لاختبار سريع.
'''),
        code(r'''
# @title 4. إعدادات التوليد { display-mode: "form" }
QUICK_TEST = True            # @param {type:"boolean"}
N_NEW_CASES = 24 if not QUICK_TEST else 3       # @param {type:"integer"}
TEACHER_DIALOGUES = 4 if not QUICK_TEST else 1  # @param {type:"integer"}
TEACHER_LAB = 8 if not QUICK_TEST else 2        # @param {type:"integer"}
N_DIALOGUE_VARIANTS = 6 if not QUICK_TEST else 1  # @param {type:"integer"}
MAX_CHECKLIST = 16           # @param {type:"integer"}
MIN_CHECKLIST = 10           # @param {type:"integer"}

print("QUICK_TEST:", QUICK_TEST, "| N_NEW_CASES:", N_NEW_CASES,
      "| المعلم متاح:", teacher_ready())
'''),

        md(r'''
## 2) تحميل الحالات البذرية

كل حالة تحتوي على شخصية المريض، التاريخ، العلامات الحيوية، التشخيص المخفي،
الفحوصات المسموح بها، وقائمة تحقق OSCE. هذه هي «الحقيقة» التي لا يخرج عنها
أي دور.
'''),
        code(r'''
# @title 5. تحميل الحالات البذرية وحفظها { display-mode: "form" }
from collections import Counter
from medai.schemas import Case, ChecklistItem, validate_case_dict
from medai.seeds import all_seed_cases, save_seed_cases

seed_cases = all_seed_cases()
save_seed_cases(CASES_DIR / "seed_cases.jsonl")
print(f"الحالات البذرية: {len(seed_cases)}")
for c in seed_cases:
    print(f"  {c.case_id:26s} | {c.specialty:18s} | {c.difficulty:8s} | "
          f"{c.diagnosis_ar[:40]:40s} | checklist={len(c.checklist)}")
'''),

        md(r'''
## 3) توليد حالات جديدة (اختياري)

المعلم يكتب حالة كاملة بصيغة JSON. نرفض أي حالة:
- تفقد حقولاً مطلوبة أو كلمات مفتاحية عربية (سي فشل التقييم).
- عمرها غير منطقي أو قائمة التحقق أقل من 6 بنود.
- تكرر تشخيص حالة موجودة.

ثم نضيف مرادفات التشخيص إذا لم يكتبها، لأن فحص التسريب والتقييم يعتمدان عليها.
'''),
        code(r'''
# @title 6. توليد حالات بالمعلم { display-mode: "form" }
import json, re

SPECIALTIES = ["cardiology", "endocrinology", "pulmonology", "nephrology",
               "gastroenterology", "neurology", "infectious_disease",
               "obstetrics", "pediatrics", "psychiatry", "geriatrics", "rheumatology"]
DIFFICULTIES = ["easy", "moderate", "hard"]

CASE_SYSTEM = """أنت أستاذ طب سريري خبير في كتابة محطات OSCE عربية. تكتب حالة مريض واحدة واقعية ومتسقة، بصيغة JSON صالحة فقط.
الشروط:
- العربية أولاً، مع ترجمة إنجليزية لكل حقل نصي.
- الحالة مختلفة تماماً عن الحالات الشائعة السطحية، وتحتوي على خطر دوائي حقيقي (تداخل، حساسية، كلى، حمل، شيخوخة، أطفال، أو تكرار علاجي).
- الأدوية الحالية والمقترحة بأسماء علمية إنجليزية (generic) كلما أمكن.
- لا تكتب أي شرح أو Markdown خارج كائن JSON واحد.

مخطط JSON المطلوب (التزم به حرفياً):
{
  "case_id": "gen_xxx_001",
  "specialty": "cardiology",
  "difficulty": "moderate",
  "language": "ar",
  "patient": {"name_ar": "...", "name_en": "...", "age": 55, "sex_ar": "أنثى", "sex_en": "Female",
              "occupation_ar": "...", "occupation_en": "...", "living_ar": "...", "living_en": "..."},
  "history": {
    "chief_complaint_ar": "...", "chief_complaint_en": "...",
    "hpi_ar": "فقرة غنية: البداية، المكان، الطبيعة، الانتشار، الشدة، التوقيت، المحفزات، الأعراض المصاحبة",
    "hpi_en": "...",
    "pmh_ar": ["..."], "pmh_en": ["..."], "psh_ar": ["..."], "psh_en": ["..."],
    "medications": ["warfarin", "..."],
    "allergies": ["بنسلين (طفح)", "..."],
    "family_ar": "...", "family_en": "...", "social_ar": "...", "social_en": "...",
    "ros_ar": "...", "ros_en": "..."
  },
  "vitals": {"BP": "150/92", "HR": "96", "RR": "20", "Temp": "37.2", "SpO2": "96%"},
  "hidden": {
    "diagnosis_ar": "...", "diagnosis_en": "...",
    "diagnosis_aliases_ar": ["..."], "diagnosis_aliases_en": ["..."],
    "differential_ar": ["..."], "differential_en": ["..."],
    "key_positives_ar": ["..."], "key_negatives_ar": ["..."]
  },
  "investigations": {
    "CBC": {"result_ar": "...", "result_en": "...", "unit": "...", "ref": "...", "flag": "↑"},
    "ECG": {"result_ar": "وصف موجز", "result_en": "brief description", "unit": "", "ref": "", "flag": ""}
  },
  "checklist": [
    {"id": "hx_onset", "phase": "history", "text_ar": "يسأل عن بداية الأعراض", "text_en": "Asks about onset",
     "keywords_ar": ["متى بدأ", "من متى"], "keywords_en": ["when did it start", "how long"], "weight": 1.0, "critical": false}
  ],
  "teaching_points_ar": ["..."], "teaching_points_en": ["..."]
}

قواعد إضافية:
- investigations: 6 إلى 10 فحوصات، بينها الفحوصات الأساسية للحالة.
- checklist: 12 إلى 16 بنداً، موزعة على history/exam/investigations/diagnosis/management/safety، مع keywords_ar فعلية يقولها الطالب.
- اجعل 2–4 بنود critical للأخطاء الخطيرة (مثل عدم سؤال الحساسية، أو وصف دواء ممنوع).
"""

CASE_USER = """اكتب حالة جديدة في تخصص {specialty} بمستوى صعوبة {difficulty}.
أضف مشكلة دوائية حقيقية ومناسبة للتخصص، واجعل ملف المريض يحفّز الطالب على سؤال الحساسية والأدوية الحالية ووظائف الكلى عند اللزوم.
أعد JSON فقط."""

def _slug(text: str) -> str:
    s = re.sub(r"[^a-z0-9]+", "_", text.lower()).strip("_")
    return (s or "general")[:14]

def _add_dx_aliases(obj: dict) -> None:
    h = obj.setdefault("hidden", {})
    ar = (h.get("diagnosis_ar") or "").strip()
    en = (h.get("diagnosis_en") or "").strip()
    if ar and not h.get("diagnosis_aliases_ar"):
        h["diagnosis_aliases_ar"] = [ar]
    if en and not h.get("diagnosis_aliases_en"):
        h["diagnosis_aliases_en"] = [en]

ITEM_KEYS = {"id", "phase", "text_ar", "text_en", "keywords_ar", "keywords_en", "weight", "critical"}

def _sanitize_case(obj: dict) -> None:
    """Drop extra keys the dataclass would reject and coerce basic types."""
    items = []
    for item in obj.get("checklist", []) or []:
        if not isinstance(item, dict):
            continue
        clean = {k: v for k, v in item.items() if k in ITEM_KEYS}
        clean["weight"] = float(clean.get("weight", 1.0) or 1.0)
        clean["critical"] = bool(clean.get("critical", False))
        for key in ("keywords_ar", "keywords_en"):
            if not isinstance(clean.get(key), list):
                clean[key] = []
        items.append(clean)
    obj["checklist"] = items

def generate_case(specialty: str, difficulty: str, index: int, tries: int = 2):
    messages = [{"role": "system", "content": CASE_SYSTEM},
                {"role": "user", "content": CASE_USER.replace("{specialty}", specialty)
                                                    .replace("{difficulty}", difficulty)}]
    last_errors: list[str] = []
    for attempt in range(tries):
        try:
            obj = TEACHER.json_chat(messages, temperature=0.7, max_tokens=4096,
                                    required_keys=["case_id", "patient", "history", "hidden", "checklist"])
        except Exception as exc:                  # noqa: BLE001 - one bad case must not stop the run
            last_errors = [f"teacher: {type(exc).__name__}: {exc}"]
            continue
        obj["case_id"] = f"gen_{_slug(specialty)}_{index:03d}"
        obj["specialty"] = specialty
        obj["difficulty"] = difficulty
        obj["language"] = "ar"
        _add_dx_aliases(obj)
        _sanitize_case(obj)
        errs = validate_case_dict(obj)
        if len(obj.get("checklist", [])) < MIN_CHECKLIST:
            errs.append(f"checklist too short ({len(obj.get('checklist', []))})")
        if len(obj.get("checklist", [])) > MAX_CHECKLIST:
            obj["checklist"] = obj["checklist"][:MAX_CHECKLIST]
        if not errs:
            return Case.from_dict(obj), []
        last_errors = errs
        messages = messages + [
            {"role": "user", "content": "رُفضت الحالة للأسباب التالية: " + "; ".join(errs[:8]) +
                                        ". أعد كتابة JSON كامل وصالح فقط."}
        ]
    return None, last_errors

generated: list[Case] = []
if teacher_ready() and N_NEW_CASES > 0:
    seen_dx = {normalize_ar(c.diagnosis_ar) for c in seed_cases}
    for i in range(N_NEW_CASES):
        specialty = SPECIALTIES[i % len(SPECIALTIES)]
        difficulty = DIFFICULTIES[(i // len(SPECIALTIES)) % len(DIFFICULTIES)]
        case, errs = generate_case(specialty, difficulty, i + 1)
        if case is None:
            print(f"  ✗ {specialty}/{difficulty}: {errs[:3]}")
            continue
        ndx = normalize_ar(case.diagnosis_ar)
        if ndx in seen_dx:
            print(f"  ↺ {case.case_id}: تشخيص مكرر ({case.diagnosis_ar})")
            continue
        seen_dx.add(ndx)
        generated.append(case)
        print(f"  ✓ {case.case_id}: {case.diagnosis_ar[:60]}")
else:
    print("لا يوجد معلم أو N_NEW_CASES=0 — سنستخدم الحالات البذرية فقط.")

print(f"\nحالات مولّدة: {len(generated)}")
if generated:
    g = generated[0]
    print("\nمثال (للمراجعة فقط — لا يُعرض للطالب):")
    print("  التشخيص:", g.diagnosis_ar, "/", g.diagnosis_en)
    print("  الشكوى:", g.history.get("chief_complaint_ar"))
    print("  الأدوية:", ", ".join(g.active_meds()))
    print("  بنود التحقق:", len(g.checklist))
'''),

        md(r'''
## 4) دمج الحالات وحفظ الفهرس

نحفظ البذور والحالات المولّدة في ملف واحد. أي حالة لا تمرّ من `Case.from_dict`
أو لا تحتوي على فحوصات وتشخيص تُستبعد. هذا الملف هو المرجع لبقية الدفاتر.
'''),
        code(r'''
# @title 7. دمج الحالات وحفظ all_cases.jsonl { display-mode: "form" }
from medai.schemas import validate_case_dict as _validate

cases: list[Case] = []
for c in seed_cases + generated:
    d = c.to_dict()
    errs = _validate(d)
    if errs:
        print("  ✗ استُبعدت", c.case_id, errs[:3])
        continue
    if not d.get("investigations"):
        print("  ✗ استُبعدت (لا فحوصات)", c.case_id)
        continue
    cases.append(c)

# unique ids only
by_id = {c.case_id: c for c in cases}
cases = list(by_id.values())
cases.sort(key=lambda c: (c.source != "seed_expert", c.specialty, c.case_id))

with open(CASES_DIR / "all_cases.jsonl", "w", encoding="utf-8") as f:
    for c in cases:
        f.write(json.dumps(c.to_dict(), ensure_ascii=False) + "\n")
with open(CASES_DIR / "generated_cases.jsonl", "w", encoding="utf-8") as f:
    for c in generated:
        f.write(json.dumps(c.to_dict(), ensure_ascii=False) + "\n")

print("إجمالي الحالات:", len(cases))
print("بالتخصص:", dict(Counter(c.specialty for c in cases)))
print("بالمصدر:", dict(Counter(c.source for c in cases)))
'''),

        md(r'''
## 5) حوارات المريض

### المستويات الثلاثة

| المستوى | التغطية | السلوك |
|---|---|---|
| `excellent` | ~95% | يسأل كل شيء تقريباً، بما فيها الأدوية والحساسية |
| `average` | ~62% | ينسى بنداً أو بندين، قد لا يسأل عن الأدوية |
| `weak` | ~32% | يقفز إلى التشخيص، ينسى الحساسية والأدوية |

كل مستوى يولّد نصاً مختلفاً. الحوار الناتج يُستخدم في تدريب دور `PATIENT`
وفي تدريب الممتحن لاحقاً.

### الفحص الآلي

- **تسريب التشخيص:** إذا ذكر المريض اسماً محمياً من `diagnosis_aliases_*` نستبدل الجملة.
- **كسر الشخصية:** رفض عبارات مثل «كذكاء اصطناعي» أو «as an AI».
- **الطول:** الردود القصيرة (جملة إلى ثلاث) أفضل؛ نرفض الردود الفارغة.
'''),
        code(r'''
# @title 8. توليد حوارات المريض (قالبي + معلم) { display-mode: "form" }
from medai.authoring import (breaks_character, leaks_diagnosis,
                             scripted_patient_dialogue)
from medai.formatting import patient_sample

DIALOGUE_SYSTEM = """أنت مريض في عيادة خارجية. التزم بملف الحالة حرفياً:
{case_block}

قواعد إضافية لهذه المهمة:
- أعد JSON فقط: {"answers": ["رد المريض على السؤال الأول", "..."]} بنفس عدد الأسئلة وترتيبها.
- كل رد جملة إلى ثلاث جمل، بلغة إنسان عادي.
- لا تذكر التشخيص ولا أي اسم مرض محتمل، ولا أرقام تحاليل.
- لا تذكر الأدوية أو الحساسية إلا إذا سأل الطالب عنها صراحة.
"""

DIALOGUE_USER = """هذه أسئلة الطالب بالترتيب. أجب كمريض لكل سؤال:
{questions}
"""

def teacher_dialogue(case: Case, language: str, profile: str,
                     variant: int = 0) -> list[dict] | None:
    base = scripted_patient_dialogue(case, language=language, profile=profile,
                                     variant=variant)
    questions = [t["content"] for t in base if t["role"] == "user"]
    if not questions:
        return None
    system = DIALOGUE_SYSTEM.replace("{case_block}", case.to_prompt_block(language))
    user = DIALOGUE_USER.replace("{questions}", "\n".join(f"{i+1}. {q}" for i, q in enumerate(questions)))
    try:
        obj = TEACHER.json_chat([{"role": "system", "content": system},
                                 {"role": "user", "content": user}],
                                temperature=0.75, max_tokens=2048, required_keys=["answers"])
        answers = obj.get("answers") or []
        if not isinstance(answers, list) or len(answers) != len(questions):
            return None
    except Exception as exc:                      # noqa: BLE001
        print(f"  ⚠️ teacher dialogue {case.case_id}/{language}/{profile}: {exc}")
        return None

    fallback = {t["content"]: t["content"] for t in base}
    fallback_answers = [t["content"] for t in base if t["role"] == "assistant"]
    turns: list[dict] = []
    for i, (q, a) in enumerate(zip(questions, answers)):
        ans = str(a or "").strip()
        if not ans or leaks_diagnosis(ans, case) or breaks_character(ans) or len(ans) < 3:
            ans = fallback_answers[i] if i < len(fallback_answers) else "ما أدري، ممكن توضح؟"
        turns.append({"role": "user", "content": q})
        turns.append({"role": "assistant", "content": ans})
    return turns

patient_samples: list[dict] = []
leaked = 0
teacher_used = 0

teacher_case_ids = {c.case_id for c in cases[:TEACHER_DIALOGUES]} if teacher_ready() else set()

for case in cases:
    for language in ("ar", "en"):
        for profile in ("excellent", "average", "weak"):
            for variant in range(N_DIALOGUE_VARIANTS):
                dialogue = scripted_patient_dialogue(
                    case, language=language, profile=profile, variant=variant)
                if variant == 0 and case.case_id in teacher_case_ids:
                    better = teacher_dialogue(case, language, profile, variant)
                    if better:
                        dialogue = better
                        teacher_used += 1
                sample = patient_sample(case, dialogue, language)
                if sample:
                    patient_samples.append(sample)

# leakage audit on the final samples
for s in patient_samples:
    case = by_id.get(s["case_id"])
    if not case:
        continue
    if any(leaks_diagnosis(m["content"], case) for m in s["messages"] if m["role"] == "assistant"):
        leaked += 1

print(f"حوارات مقبولة: {len(patient_samples)} | منها بالمعلم: {teacher_used} | تسريبات: {leaked}")
if leaked:
    print("⚠️ توجد تسريبات — راجع الدالة leaks_diagnosis قبل المتابعة.")
'''),

        md(r'''
## 6) التقارير المخبرية والأشعة

دور `LAB` لا يشرح ولا يشخّص؛ يعطي النتيجة والوحدة والمدى المرجعي وعلامة الارتفاع
أو الانخفاض. لكل حالة نولّد عدة طلبات:

1. **الفحوصات الأساسية كاملة** — لتعليم الطالب الطلب الصحيح.
2. **مجموعة جزئية** — لتعليمه أن النتائج تصل تدريجياً.
3. **لوحة كاملة** — إذا طلب الطالب «كل الفحوصات».
4. **فحص غير مناسب** — يجب أن يخرج طبيعياً مع ملاحظة مهنية.

الافتراضي قالبي وحتمي (سريع وموثوق)، ويمكن للمعلم إعادة صياغة عدد محدود.
'''),
        code(r'''
# @title 9. توليد تقارير مخبرية { display-mode: "form" }
from medai.authoring import render_lab_panel
from medai.formatting import lab_sample
from medai.prompts import lab_prompt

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
    # unique, keep order
    seen, uniq = set(), []
    for r in out:
        if r and r not in seen:
            seen.add(r)
            uniq.append(r)
    return uniq

LAB_USER_AR = "أخرج تقريراً مخبرياً/أشعة للفحوصات المطلوبة: {request}"
LAB_USER_EN = "Produce the laboratory/imaging report for: {request}"

lab_samples: list[dict] = []
lab_teacher_used = 0
lab_teacher_budget = TEACHER_LAB if teacher_ready() else 0

for case in cases:
    for language in ("ar", "en"):
        for request in requests_for_case(case, language):
            report = render_lab_panel(case, request, language)
            if lab_teacher_budget > 0:
                system = lab_prompt(case, language)
                ask = (LAB_USER_AR if language == "ar" else LAB_USER_EN).replace("{request}", request)
                try:
                    better = TEACHER.chat([{"role": "system", "content": system},
                                           {"role": "user", "content": ask}],
                                          temperature=0.55, max_tokens=1200)
                    if better and not leaks_diagnosis(better, case) and len(better) >= 40:
                        report = better.strip()
                        lab_teacher_used += 1
                        lab_teacher_budget -= 1
                except Exception as exc:          # noqa: BLE001
                    print(f"  ⚠️ lab {case.case_id}: {exc}")
            sample = lab_sample(case, request, report, language)
            if sample:
                lab_samples.append(sample)

print(f"تقارير مخبرية مقبولة: {len(lab_samples)} | منها بالمعلم: {lab_teacher_used}")
'''),

        md(r'''
## 7) الحفظ والفحص النهائي

قبل الحفظ نتحقق من:
- عدم تكرار (نفس الحوار/التقرير).
- وجود الحقول `task/lang/case_id`.
- خلطة لغوية قريبة من 70/30.
- عدم تسريب التشخيص في أي دور غير الممتحن.
'''),
        code(r'''
# @title 10. إزالة التكرار والحفظ { display-mode: "form" }
from medai.formatting import dedupe_samples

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

print(json.dumps(case_stats, ensure_ascii=False, indent=2))
'''),
        code(r'''
# @title 11. معاينة حوار وتقرير { display-mode: "form" }
if patient_samples:
    s = next((x for x in patient_samples if x["lang"] == "ar"), patient_samples[0])
    print("=== حوار ===")
    for m in s["messages"][:8]:
        print(f"[{m['role']}] {m['content'][:180]}")
if lab_samples:
    s = next((x for x in lab_samples if x["lang"] == "ar"), lab_samples[0])
    print("\n=== تقرير مخبري ===")
    print("الطلب:", s["messages"][1]["content"])
    print(s["messages"][-1]["content"][:600])
'''),
        code(r'''
# @title 12. رسم إحصاءات الحالات { display-mode: "form" }
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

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
plt.show()
print("✅", png)
'''),

        md(r'''
## ماذا بعد؟

- انتقل إلى **`03_drug_knowledge_base.ipynb`** لبناء قاعدة الأدوية وتوليد بيانات السلامة.
- إذا كانت الحالات المولّدة ضعيفة: ارفع جودة المخطط في `CASE_SYSTEM` أو قلّل `N_NEW_CASES`.
- إذا ظهرت تسريبات: لا تدرّب على `patient.jsonl` قبل إصلاحها؛ التسريب يعلّم النموذج
  أن يكشف التشخيص، وهو أخطر خطأ في محاكي المرضى.

### ملاحظة مهنية

الحالات المولّدة بالمعلم تحتاج **مراجعة بشرية** قبل استخدامها في تقييم حقيقي.
الدفتر يفحص البنية والاتساق الآلي، لكنه لا يضمن الدقة السريرية.
'''),
    ]
