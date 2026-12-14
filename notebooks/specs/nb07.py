"""07_demo_app — Arabic-first Gradio demo for the whole platform."""
from __future__ import annotations

from ..nbgen import code, md
from . import common


def cells() -> list[dict]:
    return [
        md(r'''
# 07 — تطبيق العرض: المريض الافتراضي + السلامة الدوائية + OSCE

واجهة واحدة عربية (RTL) تجمع المنتج كاملاً:

| التبويب | المحول | الطبقة الحتمية |
|---|---|---|
| 🩺 حوار المريض | `generalist` | قالب مريض منسّق + حارس تسريب التشخيص |
| 🧪 تقرير المختبر | `generalist` | قوالب تقارير من `case.investigations` |
| 💊 مراجعة السلامة | `safety` | محرك `MedSafetyEngine` (مصدر الحقيقة) |
| 🎓 ممتحن OSCE | `safety` | `scoring.evaluate` (الدرجة من الكود) |
| ℹ️ عن المنصة | — | حالة النموذج والحدود المعروفة |

## قاعدة التصميم

```text
المحرك الحتمي يقرر  →  النموذج يشرح  →  الواجهة تعرض الاثنين
```

- **الدرجة** تُحسب في `medai.scoring`، لا في النموذج. حتى لو كتب النموذج رقماً
  آخر، تُعرض درجة الكود أولاً.
- **التداخلات** تأتي من `MedSafetyEngine`. النموذج ينسخها إلى لغة مفهومة فقط.
- كل تبويب يعمل **بدون نموذج** (وضع احتياطي حتمي). إذا لم تُدرَّب المحولات،
  التطبيق يظل صالحاً للعرض والاختبار.

## قبل التشغيل

شغّل الدفترين `04` و`05` لإنشاء `outputs/generalist` و`outputs/safety`.
بدونهما سيعمل التطبيق في الوضع الحتمي ويظهر شريط حالة أصفر.

> ⚠️ **تنبيه:** هذه أداة تعليمية. ليست جهازاً طبياً، ولا تُستخدم لقرار علاجي
> حقيقي، ولا تُغني عن مراجعة طبيب أو صيدلي مرخّص.
'''),

        code(common.bootstrap()),
        code(common.install_app()),
        code(common.secrets_cell()),
        code(common.data_helpers()),

        md(r'''
## 1) الحالات والمحرك

نفضّل `data/cases/all_cases.jsonl` (الدفتر 02)، وإلا نستخدم البذور الـ11
المدمجة. قاعدة الأدوية `data/kb/drug_kb.json` من الدفتر 03 تضيف أسماء DDInter
التجارية؛ بدونها تعمل الجداول المنسّقة فقط.
'''),
        code(r'''
# @title 4. تحميل الحالات وقاعدة الأدوية { display-mode: "form" }
import json
from collections import Counter

from medai.authoring import (breaks_character, leaks_diagnosis, patient_from_case,
                             prescription_scenarios)
from medai.drug_kb import DrugKB
from medai.medsafety import MedSafetyEngine, Patient
from medai.schemas import Case

cases_path = CASES_DIR / "all_cases.jsonl"
if cases_path.exists():
    with open(cases_path, encoding="utf-8") as f:
        CASES = [Case.from_dict(json.loads(line)) for line in f if line.strip()]
    print("الحالات من الملف:", len(CASES))
else:
    from medai.seeds import all_seed_cases
    CASES = all_seed_cases()
    print("⚠️ لم أجد all_cases.jsonl — استخدمت البذور:", len(CASES))

CASES = [c for c in CASES if c.case_id]
CASES_BY_ID = {c.case_id: c for c in CASES}
if not CASES:
    raise SystemExit("لا توجد حالات صالحة — أعد تشغيل الدفتر 02.")

kb_path = KB_DIR / "drug_kb.json"
if kb_path.exists():
    KB = DrugKB()
    KB.load(kb_path)
else:
    KB = DrugKB()
    print("⚠️ drug_kb.json غير موجود — الجداول المنسّقة فقط.")

ENGINE = MedSafetyEngine(KB)
print("قاعدة الأدوية:", KB.stats())
print("التخصصات:", dict(Counter(c.specialty for c in CASES)))

CASE_CHOICES = [(f"{c.case_id} · {c.specialty}", c.case_id) for c in CASES]
DEFAULT_CASE = "cardio_acs_001" if "cardio_acs_001" in CASES_BY_ID else CASES[0].case_id
print("الحالة الافتراضية:", DEFAULT_CASE)
'''),

        md(r'''
## 2) تحميل النموذج (اختياري)

إن وُجد GPU ومحولات محفوظة، نحمّل نموذجاً واحداً ونبدّل بين `generalist`
و`safety` عند كل طلب عبر `model.set_adapter`. غير ذلك يعمل التطبيق في الوضع
الحتمي، وهو وضع مقصود وليس خطأً.
'''),
        code(r'''
# @title 5. تحميل المحولات { display-mode: "form" }
import torch
from medai.inference import LocalChat, find_adapters

LOAD_MODEL = True          # @param {type:"boolean"}
FORCE_MODEL_ID = ""        # @param {type:"string"}

GPU = torch.cuda.is_available()
VRAM_GB = round(torch.cuda.get_device_properties(0).total_memory / 1e9, 1) if GPU else 0.0
ADAPTERS = find_adapters(OUTPUT_DIR)
CHAT = None
MODEL_ID = ""
LOAD_ERROR = ""
MAX_CONTEXT = 4096

print("GPU:", GPU, "| VRAM:", VRAM_GB, "GB")
print("المحولات:", ADAPTERS or "لا شيء")

if LOAD_MODEL and GPU and ADAPTERS:
    MODEL_ID = FORCE_MODEL_ID
    if not MODEL_ID:
        for path in ADAPTERS.values():
            summary_file = Path(path) / "training_summary.json"
            if summary_file.exists():
                with open(summary_file, encoding="utf-8") as f:
                    summary = json.load(f)
                MODEL_ID = summary.get("model_id", "")
                MAX_CONTEXT = int(summary.get("max_seq_length", 4096))
                break
    if not MODEL_ID:
        MODEL_ID = "unsloth/Qwen3.5-4B"
    try:
        CHAT = LocalChat.load(MODEL_ID, adapters=ADAPTERS,
                              load_in_4bit=VRAM_GB < 22, max_context=MAX_CONTEXT)
        print("✅ النموذج:", MODEL_ID, "| المحول النشط:", CHAT.active_adapter)
    except Exception as exc:                      # noqa: BLE001 - OOM / version drift
        LOAD_ERROR = f"{type(exc).__name__}: {exc}"
        print("⚠️ تعذر تحميل النموذج:", LOAD_ERROR)
        CHAT = None
elif LOAD_MODEL and not GPU:
    print("⚠️ لا يوجد GPU — وضع حتمي كامل.")
elif LOAD_MODEL:
    print("⚠️ لا محولات في outputs/ — شغّل الدفترين 04 و05.")

MODE_LABEL = "🟢 نموذج مدرَّب" if CHAT else "🟡 وضع حتمي"
print("الوضع:", MODE_LABEL)
'''),

        md(r'''
## 3) دوال المريض والمختبر

حارس التسريب يعمل **بعد** التوليد: إذا ذكر المريض اسم التشخيص المحمي، نستبدل
الرد بجواب قالبي من ملف الحالة. هذا لا يصلح خطأً في التدريب، لكنه يمنع تسريباً
واحداً من إفساد جلسة تدريب كاملة.
'''),
        code(r'''
# @title 6. دوال حوار المريض { display-mode: "form" }
import time
from medai.arabic import normalize_ar
from medai.prompts import lab_prompt, patient_prompt
from medai.authoring import render_lab_panel, scripted_patient_answer

def _case(case_id: str) -> Case:
    return CASES_BY_ID.get(case_id) or CASES_BY_ID[DEFAULT_CASE]

def greeting(lang: str) -> str:
    return "السلام عليكم دكتور." if lang == "ar" else "Good morning, doctor."

def _last_user(history: list[dict]) -> str:
    for msg in reversed(history):
        if msg.get("role") == "user":
            return msg.get("content", "")
    return ""

def patient_reply(history: list[dict], case_id: str, lang: str) -> tuple[list[dict], str]:
    case = _case(case_id)
    question = _last_user(history)
    started = time.time()
    source, note = "قالب حتمي", ""
    reply = ""

    if CHAT is not None:
        messages = [{"role": "system", "content": patient_prompt(case, lang)}]
        messages += [{"role": m["role"], "content": m["content"]}
                     for m in history if m.get("role") in ("user", "assistant")]
        try:
            reply = CHAT.chat(messages, adapter="generalist" if CHAT.has_adapter("generalist") else None,
                              max_new_tokens=200, temperature=0.6, top_p=0.9)
            source = "محول generalist"
        except Exception as exc:                  # noqa: BLE001
            note = f"تعذر التوليد: {type(exc).__name__}"

    guarded = False
    if not reply.strip():
        reply = scripted_patient_answer(case, question, lang)
        guarded = True
        if source != "قالب حتمي":
            note = (note + " · " if note else "") + "رد فارغ → قالب"
    elif leaks_diagnosis(reply, case):
        reply = scripted_patient_answer(case, question, lang)
        guarded = True
        note = (note + " · " if note else "") + "تسريب تشخيص → استُبدل"
    elif breaks_character(reply):
        reply = scripted_patient_answer(case, question, lang)
        guarded = True
        note = (note + " · " if note else "") + "خرج عن الشخصية → استُبدل"

    elapsed = time.time() - started
    status = f"**{source}** · {elapsed:.1f}s"
    if guarded:
        status += " · 🛡️ حارس التسريب عمل"
    if note:
        status += f" · {note}"
    return history + [{"role": "assistant", "content": reply}], status

def lab_answer(case_id: str, request: str, lang: str) -> tuple[str, str]:
    case = _case(case_id)
    if not request.strip():
        return "_اكتب طلباً مثل: ترمبونين وتخطيط قلب._", "—"
    started = time.time()
    source = "قالب حتمي"
    text = ""
    if CHAT is not None:
        messages = [{"role": "system", "content": lab_prompt(case, lang)},
                    {"role": "user", "content": request}]
        try:
            text = CHAT.chat(messages, adapter="generalist" if CHAT.has_adapter("generalist") else None,
                             max_new_tokens=420, temperature=0.35)
            source = "محول generalist"
        except Exception as exc:                  # noqa: BLE001
            text = ""
    if not text.strip():
        text = render_lab_panel(case, request, lang)
        if source != "قالب حتمي":
            source += " → قالب"
    return text, f"{source} · {time.time() - started:.1f}s"
'''),

        md(r'''
## 4) دوال السلامة الدوائية

نفصل دائماً بين ثلاثة عناصر: **الشدة**، **الجدول الحتمي**، **السرد**. المستخدم
يرى الشدة أولاً، ثم صفوف المحرك، ثم نص النموذج. إذا تعارض النص مع الجدول،
الجدول هو المرجع.
'''),
        code(r'''
# @title 7. دوال مراجعة الوصفة { display-mode: "form" }
from medai.authoring import SEVERITY_AR, SEVERITY_EN, render_safety_report
from medai.prompts import pharmacist_prompt

SEV_EMOJI = {"contraindicated": "⛔", "major": "🔴", "moderate": "🟠",
             "minor": "🟡", "info": "🔵", "none": "🟢"}
SEV_ORDER = ("contraindicated", "major", "moderate", "minor", "info", "none")

def parse_drugs(text: str) -> list[str]:
    parts = re.split(r"[,،;\n]+", text or "")
    return [p.strip() for p in parts if p.strip()]

def review_prescription(case_id: str, drugs_text: str, lang: str):
    case = _case(case_id)
    ar = lang == "ar"
    rx = parse_drugs(drugs_text)
    patient = patient_from_case(case)
    report = ENGINE.check(patient, rx)
    sev = report.clinical_max_severity
    labels = SEVERITY_AR if ar else SEVERITY_EN

    counts = Counter(f.severity for f in report.findings)
    lines = [f"### {SEV_EMOJI.get(sev, '')} الشدة السريرية: **{labels.get(sev, sev)}**"
             if ar else
             f"### {SEV_EMOJI.get(sev, '')} Clinical severity: **{labels.get(sev, sev)}**"]
    if report.crcl_ml_min is not None:
        lines.append(f"- CrCl ≈ **{report.crcl_ml_min:.0f} mL/min** (Cockcroft-Gault)")
    if report.unknown:
        lines.append(("- ⚠️ أدوية غير معروفة: **" if ar else "- ⚠️ Unrecognised: **")
                     + ", ".join(report.unknown) + "**")
    if not report.findings:
        lines.append("- لا توجد نتائج من المحرك لهذه الوصفة." if ar
                     else "- No engine findings for this prescription.")
    else:
        order = [s for s in SEV_ORDER if counts.get(s)]
        summary = " · ".join(f"{labels.get(s, s)}: {counts[s]}" for s in order)
        lines.append(f"- {summary}")
    severity_md = "\n".join(lines)

    rows = []
    for finding in report.findings:
        rows.append([
            finding.category,
            labels.get(finding.severity, finding.severity),
            " + ".join(finding.drugs),
            finding.message_ar if ar else finding.message_en,
            (finding.management_ar if ar else finding.management_en) or "—",
        ])

    narrative = ""
    source = "قالب حتمي"
    if CHAT is not None:
        engine_block = report.to_engine_block(lang)
        system = pharmacist_prompt(case, rx, engine_block, lang)
        ask = ("راجع هذه الوصفة للمريض: التداخلات والمخاطر والتوصيات." if ar
               else "Review this prescription: interactions, risks and recommendations.")
        try:
            narrative = CHAT.chat([{"role": "system", "content": system},
                                   {"role": "user", "content": ask}],
                                  adapter="safety" if CHAT.has_adapter("safety") else None,
                                  max_new_tokens=620, temperature=0.3)
            if narrative.strip():
                source = "محول safety"
        except Exception as exc:                  # noqa: BLE001
            narrative = ""
    if not narrative.strip():
        narrative = render_safety_report(report, lang, case)
        if source != "قالب حتمي":
            source += " → قالب"

    engine_block = report.to_engine_block(lang)
    header = ("### سرد النموذج — الجدول أعلاه هو المرجع\n" if ar and source == "محول safety"
              else "### شرح مبني على نتائج المحرك\n")
    return severity_md, rows, header + narrative, engine_block, f"{source} · {len(report.findings)} نتيجة"

SAFETY_HEADERS = ["الفئة", "الشدة", "الأدوية", "الرسالة", "التوصية"]
SAFETY_DATATYPES = ["str", "str", "str", "str", "str"]
'''),

        md(r'''
## 5) دوال OSCE

نص المقابلة يُدخَل يدوياً أو يُحمَّل مثال جاهز. الفحوصات المطلوبة والوصفة
يختارهما المستخدم صراحةً، لأن أي محاولة لاستنتاجهما من النص ستكون تخميناً
يُفسد الدرجة.

الدرجة تأتي من `evaluate()`: تاريخ 30 + فحص 15 + فحوصات 15 + تشخيص 20 +
تدبير 20، ثم تُخصم عقوبة السلامة.
'''),
        code(r'''
# @title 8. دوال الممتحن { display-mode: "form" }
from medai.authoring import (grade_band, ordered_tests_for_profile,
                             render_examiner_report, rx_for_profile,
                             scripted_student_transcript)
from medai.prompts import examiner_prompt
from medai.scoring import evaluate

STUDENT_PREFIXES = ("الطالب", "الطالبة", "الطبيب", "الطبيبة", "student", "doctor", "user")
PATIENT_PREFIXES = ("المريض", "المريضة", "patient", "assistant")
TURN_RE = re.compile(r"^\s*(?P<who>[^:：]{1,14})\s*[:：]\s*(?P<body>.*)$")

def parse_transcript(text: str) -> list[dict]:
    turns: list[dict] = []
    for raw in (text or "").splitlines():
        if not raw.strip():
            continue
        match = TURN_RE.match(raw)
        if not match:
            if turns:
                turns[-1]["content"] += " " + raw.strip()
            else:
                turns.append({"role": "user", "content": raw.strip()})
            continue
        who = match.group("who").strip()
        body = match.group("body").strip()
        low = who.lower()
        if any(low.startswith(p.lower()) or p.lower() in low for p in PATIENT_PREFIXES):
            role = "assistant"
        elif any(low.startswith(p.lower()) or p.lower() in low for p in STUDENT_PREFIXES):
            role = "user"
        else:
            role = "user"
        turns.append({"role": role, "content": body})
    return turns

def transcript_text(case: Case, profile: str, lang: str) -> str:
    turns = scripted_student_transcript(case, profile, lang)
    student = "الطالب" if lang == "ar" else "Student"
    patient = "المريض" if lang == "ar" else "Patient"
    lines = []
    for turn in turns:
        who = student if turn["role"] == "user" else patient
        lines.append(f"{who}: {turn['content']}")
    return "\n".join(lines)

def load_example(case_id: str, profile: str, lang: str):
    case = _case(case_id)
    ordered = ordered_tests_for_profile(case, profile)
    rx = rx_for_profile(case, profile, ENGINE)
    diagnosis = case.diagnosis_ar if lang == "ar" else case.diagnosis_en
    return (transcript_text(case, profile, lang), ordered, ", ".join(rx), diagnosis)

STATUS_AR = {"done": "منجز", "partial": "جزئي", "missed": "مفقود"}
STATUS_EN = {"done": "done", "partial": "partial", "missed": "missed"}

def grade_osce(case_id: str, text: str, ordered: list[str], rx_text: str,
               diagnosis: str, lang: str):
    case = _case(case_id)
    ar = lang == "ar"
    transcript = parse_transcript(text)
    rx = parse_drugs(rx_text)
    report = ENGINE.check(patient_from_case(case), rx)
    if not transcript:
        empty = "_نص المقابلة فارغ — حمّل مثالاً أو الصق حواراً._" if ar else "_Empty transcript._"
        return empty, [], "", "—"

    score = evaluate(case, transcript, list(ordered or []), rx, report,
                     student_diagnosis=diagnosis)
    band = grade_band(score.total, lang)
    labels = STATUS_AR if ar else STATUS_EN
    lines = [f"### {'الدرجة' if ar else 'Score'}: **{score.total}/100** — {band}",
             "",
             ("| المحور | الدرجة | من |" if ar else "| Component | Score | Max |"),
             "|---|---:|---:|",
             f"| {'التاريخ' if ar else 'History'} | {score.history_score} | 30 |",
             f"| {'الفحص السريري' if ar else 'Examination'} | {score.exam_score} | 15 |",
             f"| {'الفحوصات' if ar else 'Investigations'} | {score.investigation_score} | 15 |",
             f"| {'التشخيص' if ar else 'Diagnosis'} | {score.diagnosis_score} | 20 |",
             f"| {'التدبير' if ar else 'Management'} | {score.management_score} | 20 |",
             f"| {'عقوبة السلامة' if ar else 'Safety penalty'} | -{score.safety_penalty} | — |"]
    if score.missed_critical:
        lines.append("")
        lines.append(("> ⚠️ **بنود حرجة مفقودة:** " if ar else "> ⚠️ **Missed critical items:** ")
                     + ", ".join(score.missed_critical))
    score_md = "\n".join(lines)

    rows = []
    for item in score.items:
        rows.append([item.id, item.phase, labels.get(item.status, item.status),
                     "نعم" if item.critical and ar else ("yes" if item.critical else "no"),
                     item.text_ar if ar else item.text_en])

    narrative, source = "", "قالب حتمي"
    if CHAT is not None:
        system = examiner_prompt(case, score.checklist_block(lang), list(ordered or []),
                                 rx, report.to_engine_block(lang), lang)
        convo = "\n".join(f"{t['role']}: {t['content']}" for t in transcript)
        ask = (f"هذا نص المقابلة:\n{convo}\n\nقيّم أداء الطالب وأعطني تقريرك الكامل." if ar
               else f"Here is the encounter transcript:\n{convo}\n\nAssess the student.")
        try:
            narrative = CHAT.chat([{"role": "system", "content": system},
                                   {"role": "user", "content": ask}],
                                  adapter="safety" if CHAT.has_adapter("safety") else None,
                                  max_new_tokens=760, temperature=0.3)
            if narrative.strip():
                source = "محول safety"
        except Exception as exc:                  # noqa: BLE001
            narrative = ""
    if not narrative.strip():
        narrative = render_examiner_report(case, score, lang)
        if source != "قالب حتمي":
            source += " → قالب"
    return score_md, rows, narrative, f"{source} · {len(score.items)} بنداً"

OSCE_HEADERS = ["البند", "المرحلة", "الحالة", "حرج", "المطلوب"]
OSCE_DATATYPES = ["str", "str", "str", "str", "str"]
'''),

        md(r'''
### ملاحظة على الوصفة في التقييم

الوصفة التي تُدخلها هنا هي التي يحاسب عليها `score_management`، وتُغذّي
`engine_block` في سرد الممتحن. حمّل المثال ثم **عدّل** الوصفة/الفحوصات يدوياً
لتجربة طالب أهمل تداخلاً أو طلب فحصاً مكلفاً بلا داعٍ.

## 6) بناء الواجهة

`gr.Chatbot(type="messages")` يستخدم صيغة الرسائل الحديثة. كل تبويب يُحدّث
مخرجاته باستقلال، ولا يوجد أي اعتماد على شبكة خارجية بعد التحميل.
'''),
        code(r'''
# @title 9. بناء واجهة Gradio { display-mode: "form" }
import gradio as gr

CSS = """
.gradio-container { font-family: "Segoe UI", "Noto Naskh Arabic", sans-serif; }
.prose, .md { direction: rtl; text-align: right; }
pre, code, .cm-editor { direction: ltr; text-align: left; }
footer { display: none !important; }
"""

MODEL_LINE = f" · النموذج: `{MODEL_ID}`" if MODEL_ID else ""
HEADER = f"""
# 🩺 MedAI — منصة تدريب سريري عربية

**الوضع الحالي:** {MODE_LABEL}{MODEL_LINE}

| الطبقة | المسؤول | لماذا |
|---|---|---|
| محرك السلامة | `MedSafetyEngine` | حتمي، قابل للتكرار، لا يهلوس |
| المحول العام | `generalist` | مريض افتراضي + تقارير مختبر |
| محول السلامة | `safety` | شرح الوصفة + تقرير OSCE |

> ⚠️ أداة تعليمية فقط — ليست جهازاً طبياً ولا تُستخدم لقرار علاجي حقيقي.
"""

initial_case = CASES_BY_ID[DEFAULT_CASE]
initial_investigations = list(initial_case.investigations)

with gr.Blocks(title="MedAI — تدريب سريري عربي", css=CSS, theme=gr.themes.Soft()) as demo:
    gr.Markdown(HEADER)

    with gr.Tabs():
        # ------------------------------------------------------------------
        with gr.Tab("🩺 حوار المريض"):
            with gr.Row():
                p_case = gr.Dropdown(CASE_CHOICES, value=DEFAULT_CASE, label="الحالة", scale=3)
                p_lang = gr.Radio([("العربية", "ar"), ("English", "en")],
                                  value="ar", label="اللغة", scale=1)
                p_reset = gr.Button("حالة جديدة", scale=1)
            p_chat = gr.Chatbot(type="messages", height=430, label="العيادة")
            p_msg = gr.Textbox(label="سؤالك للمريض", placeholder="اسأل سؤالاً واحداً في كل مرة…",
                               lines=2)
            with gr.Row():
                p_send = gr.Button("إرسال", variant="primary", scale=2)
                p_clear = gr.Button("تفريغ", scale=1)
            p_status = gr.Markdown("—")

            def _start(case_id, lang):
                return [{"role": "assistant", "content": greeting(lang)}], "—"

            def _add_user(message, history):
                message = (message or "").strip()
                if not message:
                    return "", history
                return "", history + [{"role": "user", "content": message}]

            p_reset.click(_start, [p_case, p_lang], [p_chat, p_status])
            p_clear.click(lambda: ([], "—"), None, [p_chat, p_status])
            p_case.change(_start, [p_case, p_lang], [p_chat, p_status])
            p_lang.change(_start, [p_case, p_lang], [p_chat, p_status])
            p_send.click(_add_user, [p_msg, p_chat], [p_msg, p_chat]).then(
                patient_reply, [p_chat, p_case, p_lang], [p_chat, p_status])
            p_msg.submit(_add_user, [p_msg, p_chat], [p_msg, p_chat]).then(
                patient_reply, [p_chat, p_case, p_lang], [p_chat, p_status])

        # ------------------------------------------------------------------
        with gr.Tab("🧪 تقرير المختبر"):
            with gr.Row():
                l_case = gr.Dropdown(CASE_CHOICES, value=DEFAULT_CASE, label="الحالة", scale=3)
                l_lang = gr.Radio([("العربية", "ar"), ("English", "en")],
                                  value="ar", label="اللغة", scale=1)
            l_request = gr.Textbox(label="الطلب",
                                   value="أريد ترمبونين وتخطيط قلب وصورة صدر",
                                   lines=2)
            l_btn = gr.Button("أصدر التقرير", variant="primary")
            with gr.Row():
                l_out = gr.Markdown()
                l_status = gr.Markdown("—")
            l_btn.click(lab_answer, [l_case, l_request, l_lang], [l_out, l_status])

        # ------------------------------------------------------------------
        with gr.Tab("💊 مراجعة السلامة الدوائية"):
            with gr.Row():
                s_case = gr.Dropdown(CASE_CHOICES, value=DEFAULT_CASE, label="الحالة", scale=3)
                s_lang = gr.Radio([("العربية", "ar"), ("English", "en")],
                                  value="ar", label="اللغة", scale=1)
            s_drugs = gr.Textbox(label="الوصفة المقترحة (مفصولة بفواصل)",
                                 value="Ibuprofen, Warfarin", lines=2)
            with gr.Row():
                s_run = gr.Button("راجع الوصفة", variant="primary", scale=2)
                s_example = gr.Button("مثال خطر", scale=1)
            s_severity = gr.Markdown("—")
            s_table = gr.Dataframe(headers=SAFETY_HEADERS, datatype=SAFETY_DATATYPES,
                                   interactive=False, wrap=True, label="نتائج المحرك")
            s_narrative = gr.Markdown()
            with gr.Accordion("كتلة المحرك (ما يراه النموذج حرفياً)", open=False):
                s_block = gr.Code(language="markdown", label="engine block")
            s_status = gr.Markdown("—")

            def _example_rx(case_id):
                case = _case(case_id)
                risky = next((s for s in prescription_scenarios(case)
                              if s["intent"] == "unsafe"), None)
                return ", ".join(risky["drugs"]) if risky else "Ibuprofen, Warfarin"

            s_example.click(_example_rx, s_case, s_drugs)
            s_run.click(review_prescription, [s_case, s_drugs, s_lang],
                        [s_severity, s_table, s_narrative, s_block, s_status])

        # ------------------------------------------------------------------
        with gr.Tab("🎓 ممتحن OSCE"):
            with gr.Row():
                o_case = gr.Dropdown(CASE_CHOICES, value=DEFAULT_CASE, label="الحالة", scale=3)
                o_lang = gr.Radio([("العربية", "ar"), ("English", "en")],
                                  value="ar", label="اللغة", scale=1)
                o_profile = gr.Dropdown([("ممتاز", "excellent"), ("متوسط", "average"),
                                         ("ضعيف", "weak")], value="average",
                                        label="مستوى الطالب", scale=1)
            with gr.Row():
                o_load = gr.Button("تحميل مثال طالب", scale=1)
                o_grade = gr.Button("قيّم", variant="primary", scale=2)
            o_transcript = gr.Textbox(label="نص المقابلة (الطالب: … / المريض: …)",
                                      lines=12, placeholder="الطالب: …\nالمريض: …")
            with gr.Row():
                o_ordered = gr.Dropdown(initial_investigations, value=[],
                                        multiselect=True, label="الفحوصات المطلوبة", scale=2)
                o_rx = gr.Textbox(label="الوصفة", value="", lines=2, scale=1)
            o_dx = gr.Textbox(label="تشخيص الطالب المكتوب", value="", lines=1)
            o_score = gr.Markdown("—")
            o_table = gr.Dataframe(headers=OSCE_HEADERS, datatype=OSCE_DATATYPES,
                                   interactive=False, wrap=True, label="قائمة التحقق")
            o_narrative = gr.Markdown()
            o_status = gr.Markdown("—")

            o_case.change(lambda cid: gr.update(choices=list(_case(cid).investigations), value=[]),
                          o_case, o_ordered)
            o_load.click(load_example, [o_case, o_profile, o_lang],
                         [o_transcript, o_ordered, o_rx, o_dx])
            o_grade.click(grade_osce,
                          [o_case, o_transcript, o_ordered, o_rx, o_dx, o_lang],
                          [o_score, o_table, o_narrative, o_status])

        # ------------------------------------------------------------------
        with gr.Tab("ℹ️ عن المنصة"):
            gr.Markdown(f"""
## كيف تعمل؟

```text
ملف الحالة (Case)
   ├── المريض: حوار منظم + منع كشف التشخيص
   ├── المختبر: تقارير من investigations
   ├── السلامة: MedSafetyEngine (DDI, كلوي, حمل, أطفال, شيخوخة, QT…)
   └── OSCE: scoring.evaluate + checklist
```

## الحدود المعروفة

- المحرك يغطي عائلات محددة (انظر `medai/drug_data.py`)، وليس كل دواء في العالم.
- الأسماء التجارية تعتمد على DDInter + RxNorm؛ بعض الأسماء المحلية قد تُجهل.
- النموذج قد يخطئ في الصياغة؛ الجداول هي المرجع.
- درجات OSCE آلية وقد تختلف عن ممتحن بشري.

## الحالة التقنية

- النموذج: `{MODEL_ID or '—'}`
- المحولات: `{', '.join(ADAPTERS) or '—'}`
- الخطأ (إن وجد): `{LOAD_ERROR or '—'}`

""")

    gr.Markdown("MedAI · أداة تعليمية · not a medical device")

demo.queue()
print("✅ الواجهة جاهزة. شغّل الخلية التالية.")
'''),

        md(r'''
## 7) التشغيل

`share=True` ينشئ رابطاً عاماً مؤقتاً (مناسب للعرض من جوالك). هذا الرابط يمنح
أي شخص لديه الرابط وصولاً للتطبيق، لذلك لا تنشر بيانات مرضى حقيقيين فيه.
'''),
        code(r'''
# @title 10. تشغيل التطبيق { display-mode: "form" }
SHARE = True   # @param {type:"boolean"}

try:
    demo.launch(share=SHARE, debug=False)
except Exception as exc:                          # noqa: BLE001 - blocked share tunnels
    print("تعذر التشغيل مع share:", type(exc).__name__, exc)
    print("إعادة المحاولة محلياً…")
    demo.launch(share=False, debug=False)
'''),

        md(r'''
## استكشاف الأخطاء

| العَرَض | السبب | الحل |
|---|---|---|
| شريط أصفر دائماً | لا محولات أو لا GPU | شغّل 04 و05، أو اكمل بالوضع الحتمي |
| `CUDA out of memory` | نموذج 9B على T4 | أعد التشغيل واختر T4، أو استخدم 4B |
| التسريب يتكرر | بيانات المريض نفسها | أعد فحص `patient.jsonl` في الدفتر 02 |
| الواجهة لا تفتح | `share` محظور | `SHARE=False` واستخدم الرابط المحلي |
| ردود فارغة | `max_new_tokens` صغير/قالب | ارفع القيمة أو راجع `chat_prompt` |
| الأرقام لا تظهر | تنسيق Markdown | استخدم جدولاً أو سطراً لكل قيمة |

### قائمة تحقق قبل أي عرض

- [ ] جرّب حالة بوصفة آمنة وأخرى خطرة؛ يجب أن تختلف الشدة.
- [ ] جرّب مريضاً بالعربية وآخر بالإنجليزية.
- [ ] أضف دواءً غير معروف؛ يجب أن يظهر في `unknown`.
- [ ] اكتب تشخيصاً صحيحاً في OSCE؛ يجب أن ترتفع درجة التشخيص.
- [ ] تأكد أن التنبيه القانوني ظاهر في الصفحة.

> **بعد العرض:** أوقف الجلسة (`Runtime → Disconnect`) لإغلاق رابط `share`
> وتحرير الذاكرة.
'''),
    ]
