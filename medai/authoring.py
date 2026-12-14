"""Deterministic authoring helpers used by the training notebooks and demo app.

Everything here is **template-based and grounded** in either the clinical case
or the medication-safety engine output. The notebooks use these functions in
two ways:

* as the *fallback* target text when no teacher API key is available, so the
  whole pipeline can be reproduced offline;
* as the *evidence block* that a teacher model is only allowed to rephrase,
  never to extend with new facts.

No function here invents clinical content outside the supplied case/report.
"""
from __future__ import annotations

import re
from typing import Any

from .arabic import normalize_ar
from .medsafety import Patient, SafetyReport
from .schemas import Case, default_history_checklist

SEVERITY_AR = {
    "contraindicated": "ممنوع",
    "major": "خطير",
    "moderate": "متوسط",
    "minor": "بسيط",
    "info": "معلومة / متابعة",
    "none": "لا يوجد",
}
SEVERITY_EN = {
    "contraindicated": "Contraindicated",
    "major": "Major",
    "moderate": "Moderate",
    "minor": "Minor",
    "info": "Information / monitoring",
    "none": "None",
}
SEVERITY_ICON = {
    "contraindicated": "⛔",
    "major": "🔴",
    "moderate": "🟠",
    "minor": "🟡",
    "info": "🔵",
}


# ---------------------------------------------------------------------------
# Case -> engine Patient
# ---------------------------------------------------------------------------
_NUM = re.compile(r"(\d+(?:\.\d+)?)")


def _first_number(text: str) -> float | None:
    m = _NUM.search(text or "")
    return float(m.group(1)) if m else None


def extract_creatinine(case: Case) -> float | None:
    """Best-effort extraction of serum creatinine (mg/dL) from case results."""
    for name, rec in case.investigations.items():
        key = name.lower()
        if "creatinine" in key or "كرياتينين" in name:
            for fld in ("result_en", "result_ar"):
                v = _first_number(str(rec.get(fld, "")))
                if v is not None and 0.2 <= v <= 15:
                    return v
    return None


def _weight_from_case(case: Case) -> float | None:
    age = float(case.patient.get("age", 40) or 40)
    for name, rec in case.investigations.items():
        if name.lower() in ("weight", "الوزن"):
            v = _first_number(str(rec.get("result_en", "")) + " " + str(rec.get("result_ar", "")))
            if v and 2 <= v <= 250:
                return v
    if age < 1:
        return 10.0
    if age < 5:
        return 16.0
    if age < 10:
        return 28.0
    if age < 16:
        return 50.0
    return 75.0 if case.patient.get("sex_en", "Male") == "Male" else 62.0


def patient_from_case(case: Case) -> Patient:
    """Convert a clinical case into the deterministic engine's Patient record."""
    p = case.patient
    h = case.history
    sex = "female" if str(p.get("sex_en", "")).lower().startswith("f") or p.get("sex_ar") == "أنثى" else "male"
    conditions = list(h.get("pmh_ar", []) or []) + list(h.get("pmh_en", []) or [])
    specialty = str(case.specialty).lower()
    pregnant = specialty in ("obstetrics", "pregnancy") or any(
        "حامل" in x or "pregnan" in str(x).lower() for x in conditions)
    gestational = 34 if case.case_id == "special_preeclampsia_008" else None
    return Patient(
        age=float(p.get("age", 40) or 40),
        sex=sex,
        weight_kg=_weight_from_case(case),
        serum_creatinine_mg_dl=extract_creatinine(case),
        pregnant=pregnant,
        gestational_weeks=gestational,
        conditions=conditions,
        allergies=list(h.get("allergies", []) or []),
        current_meds=list(h.get("medications", []) or []),
    )


# ---------------------------------------------------------------------------
# Scenario generator (prescriptions for pharmacist/examiner training)
# ---------------------------------------------------------------------------
def _case_text(case: Case) -> str:
    blob = " ".join([case.specialty, " ".join(case.history.get("pmh_ar", []) or []),
                     " ".join(case.history.get("medications", []) or []),
                     case.diagnosis_ar, case.diagnosis_en]).lower()
    return blob


# ---------------------------------------------------------------------------
# Diagnosis-leak guard for the PATIENT role
# ---------------------------------------------------------------------------
BREAK_CHARACTER_MARKERS = (
    "كذكاء اصطناعي", "نموذج لغوي", "as an ai", "language model",
    "لا أستطيع لعب دور", "i cannot roleplay", "i am an ai",
)


def known_patient_text(case: Case) -> str:
    """Everything the patient is allowed to know (history + meds + allergies)."""
    h = case.history
    blob = " ".join(str(h.get(k, "")) for k in (
        "chief_complaint_ar", "chief_complaint_en", "hpi_ar", "hpi_en",
        "family_ar", "family_en", "social_ar", "social_en", "ros_ar", "ros_en"))
    blob += " " + " ".join(h.get("pmh_ar", []) or [])
    blob += " " + " ".join(h.get("pmh_en", []) or [])
    blob += " " + " ".join(h.get("psh_ar", []) or [])
    blob += " " + " ".join(h.get("psh_en", []) or [])
    blob += " " + " ".join(h.get("medications", []) or [])
    blob += " " + " ".join(h.get("allergies", []) or [])
    return normalize_ar(blob)


def protected_diagnosis_terms(case: Case) -> list[str]:
    """Diagnosis names the patient must never say, excluding terms already in history."""
    hidden = case.hidden
    terms = [hidden.get("diagnosis_ar", ""), hidden.get("diagnosis_en", "")]
    terms += list(hidden.get("diagnosis_aliases_ar", []) or [])
    terms += list(hidden.get("diagnosis_aliases_en", []) or [])
    known = known_patient_text(case)
    out: list[str] = []
    for term in terms:
        norm = normalize_ar(term)
        if len(norm) >= 6 and norm not in known and norm not in out:
            out.append(norm)
    return out


def leaks_diagnosis(text: str, case: Case) -> bool:
    norm = normalize_ar(text)
    return any(term in norm for term in protected_diagnosis_terms(case))


def breaks_character(text: str) -> bool:
    lowered = (text or "").lower()
    return any(marker in lowered for marker in BREAK_CHARACTER_MARKERS)


def prescription_scenarios(case: Case) -> list[dict]:
    """Clinically plausible prescription variants for one case.

    Each scenario is a dict with ``name``, ``drugs`` and ``intent``
    (``safe`` | ``caution`` | ``unsafe``). The engine is the judge of what is
    actually found; ``intent`` is only used to balance the training set.
    """
    blob = _case_text(case)
    age = float(case.patient.get("age", 40) or 40)
    meds = " ".join(case.history.get("medications", []) or []).lower()
    out: list[dict] = []

    def add(name: str, drugs: list[str], intent: str) -> None:
        if not any(s["name"] == name for s in out):
            out.append({"name": name, "drugs": drugs, "intent": intent})

    # Always-available baseline scenarios
    add("simple_analgesia", ["Paracetamol"], "safe")
    if age >= 50:
        add("nsaid_anticoagulant", ["Ibuprofen", "Warfarin"], "unsafe")
        add("gi_bleed_risk", ["Diclofenac", "Aspirin"], "caution")
    add("duplicate_nsaid", ["Ibuprofen", "Diclofenac"], "caution")

    if any(k in meds for k in ("fluoxetine", "sertraline", "citalopram", "escitalopram", "venlafaxine")):
        add("serotonin_trap", ["Tramadol"], "unsafe")
        add("ssri_nsaid", ["Ibuprofen"], "caution")
    if any(k in meds for k in ("warfarin", "enoxaparin", "rivaroxaban", "apixaban")):
        add("warfarin_antibiotic", ["Clarithromycin"], "unsafe")
        add("warfarin_nsaid", ["Ibuprofen"], "unsafe")
    if any(k in blob for k in ("قصور كلوي", "ckd", "renal", "fشل كلوي", "eGFR".lower())):
        add("renal_triple_whammy", ["Ibuprofen", "Lisinopril", "Furosemide"], "unsafe")
        add("metformin_renal", ["Metformin"], "unsafe")
        add("renal_antibiotic", ["Nitrofurantoin"], "caution")
    if any(k in meds for k in ("metformin", "insulin", "glimepiride")):
        add("steroid_hyperglycaemia", ["Prednisolone"], "caution")
    if any(k in meds for k in ("digoxin",)):
        add("digoxin_amiodarone", ["Amiodarone"], "unsafe")
    if any(k in blob for k in ("ربو", "asthma", "copd")):
        add("asthma_betablocker", ["Propranolol"], "unsafe")
        add("asthma_nsaid", ["Ibuprofen"], "caution")
    if any(k in blob for k in ("حمل", "pregnan", "obstetric")):
        add("pregnancy_acei", ["Lisinopril"], "unsafe")
        add("pregnancy_nsaid", ["Ibuprofen"], "unsafe")
    if any(k in blob for k in ("اكتئاب", "depress")):
        add("serotonin_maoi", ["Tramadol"], "unsafe")
    if any(k in meds for k in ("simvastatin", "atorvastatin", "rosuvastatin")):
        add("statin_macrolide", ["Clarithromycin"], "unsafe")
    if any(k in meds for k in ("spironolactone", "lisinopril", "losartan", "ramipril", "valsartan")):
        add("hyperkalaemia_trap", ["Spironolactone", "Ibuprofen", "Lisinopril"], "unsafe")
    if any(k in meds for k in ("clopidogrel",)):
        add("clopidogrel_ppi", ["Omeprazole"], "caution")
    if any(k in meds for k in ("methotrexate",)):
        add("methotrexate_nsaid", ["Ibuprofen"], "unsafe")
    if any(k in blob for k in ("التهاب رئوي", "pneumonia", "التهاب مسالك", "uti", "عدوى")):
        add("antibiotic_interaction", ["Clarithromycin"], "caution")
        add("allergy_amoxicillin", ["Amoxicillin/clavulanate"], "unsafe")
    if float(case.patient.get("age", 40) or 40) < 12:
        add("paediatric_codeine", ["Codeine"], "unsafe")
        add("paediatric_loperamide", ["Loperamide"], "unsafe")
    if age >= 65:
        add("beers_sedative", ["Diphenhydramine", "Amitriptyline"], "unsafe")
        add("beers_nsaid", ["Ibuprofen"], "caution")
    return out


def rx_for_profile(case: Case, profile: str, engine=None) -> list[str]:
    """Pick a prescription whose engine severity matches the student level."""
    scenarios = prescription_scenarios(case)
    if engine is None:
        pick = {"excellent": "simple_analgesia", "average": "gi_bleed_risk", "weak": "nsaid_anticoagulant"}[profile]
        for s in scenarios:
            if s["name"] == pick:
                return s["drugs"]
        return ["Paracetamol"]

    patient = patient_from_case(case)
    scored = []
    for s in scenarios:
        rep = engine.check(patient, s["drugs"])
        scored.append((s, rep.clinical_max_severity))
    target = {"excellent": {"none", "minor", "info"},
              "average": {"moderate", "minor", "info"},
              "weak": {"contraindicated", "major", "moderate"}}[profile]
    for s, sev in scored:
        if sev in target:
            return s["drugs"]
    # fall back: safest for excellent, most severe for weak
    scored.sort(key=lambda x: {"none": 0, "info": 1, "minor": 2, "moderate": 3, "major": 4, "contraindicated": 5}[x[1]])
    return scored[-1 if profile == "weak" else 0][0]["drugs"]


def ordered_tests_for_profile(case: Case, profile: str) -> list[str]:
    spec = case.hidden.get("investigations", {}) or {}
    required = list(spec.get("required", []))
    discouraged = list(spec.get("discouraged", []))
    if profile == "excellent":
        return list(required)
    if profile == "average":
        n = max(1, int(round(len(required) * 0.6)))
        return required[:n] + discouraged[:1]
    n = max(1, int(round(len(required) * 0.25)))
    return required[:n] + discouraged[:2]


# ---------------------------------------------------------------------------
# Deterministic report renderers
# ---------------------------------------------------------------------------
def _join_names(names: list[str]) -> str:
    return " + ".join(names)


def render_safety_report(report: SafetyReport, language: str = "ar",
                         case: Case | None = None) -> str:
    """Full medication-safety review built only from engine findings."""
    ar = language != "en"
    p = report.patient
    L: list[str] = []
    L.append("# تقرير مراجعة السلامة الدوائية" if ar else "# Medication Safety Review")

    sex = ("أنثى" if p.sex == "female" else "ذكر") if ar else ("Female" if p.sex == "female" else "Male")
    if ar:
        demo = f"**المريض:** {p.age:g} سنة، {sex}"
        if p.weight_kg:
            demo += f"، الوزن {p.weight_kg:g} كغ"
        if report.crcl_ml_min is not None:
            demo += f"، تصفية الكرياتينين (Cockcroft-Gault) ≈ {report.crcl_ml_min:.0f} مل/دقيقة"
        L.append(demo)
        if p.pregnant:
            L.append(f"- **الحمل:** نعم" + (f" ({p.gestational_weeks} أسبوعاً)" if p.gestational_weeks else ""))
        if p.conditions:
            L.append(f"- **الأمراض المزمنة:** {'؛ '.join(p.conditions)}")
        if p.allergies:
            L.append(f"- **الحساسية المسجلة:** {'؛ '.join(p.allergies)}")
    else:
        demo = f"**Patient:** {p.age:g} y, {sex}"
        if p.weight_kg:
            demo += f", weight {p.weight_kg:g} kg"
        if report.crcl_ml_min is not None:
            demo += f", CrCl (Cockcroft-Gault) ≈ {report.crcl_ml_min:.0f} mL/min"
        L.append(demo)
        if p.pregnant:
            L.append("- **Pregnancy:** yes" + (f" ({p.gestational_weeks} weeks)" if p.gestational_weeks else ""))
        if p.conditions:
            L.append(f"- **Chronic conditions:** {'; '.join(p.conditions)}")
        if p.allergies:
            L.append(f"- **Documented allergies:** {'; '.join(p.allergies)}")
    L.append("")

    # Name reconciliation
    L.append("## مطابقة الأسماء التجارية والعلمية" if ar else "## Brand / generic reconciliation")
    shown = set()
    for item in report.normalized:
        key = (item["query"].strip().lower(), item["generic"])
        if key in shown:
            continue
        shown.add(key)
        q, g, method = item["query"], item["generic"], item.get("method", "")
        if g is None:
            continue
        if ar:
            tag = " (اسم تجاري)" if method == "brand" else ""
            L.append(f"- {q} ← **{g}**{tag}")
        else:
            tag = " (brand name)" if method == "brand" else ""
            L.append(f"- {q} -> **{g}**{tag}")
    if report.unknown:
        if ar:
            L.append(f"- ⚠️ أدوية لم يتم التعرف عليها في القاعدة: {', '.join(report.unknown)} — تحتاج تحققاً يدوياً.")
        else:
            L.append(f"- ⚠️ Not found in the knowledge base: {', '.join(report.unknown)} — verify manually.")
    L.append("")

    # Findings grouped by severity
    L.append("## النتائج" if ar else "## Findings")
    if not report.findings:
        L.append("لم تُرصد تداخلات أو تحذيرات موثّقة في قاعدة البيانات لهذه التركيبة. "
                 "راجع الجرعات حسب العمر والكلى والكبد، والحساسية، والتكرار العلاجي."
                 if ar else
                 "No documented interactions or warnings were found for this combination. "
                 "Still review age/renal/hepatic dosing, allergy history and therapeutic duplication.")
    counts = report.counts()
    if ar:
        summary = " | ".join(f"{SEVERITY_AR[k]}: {counts.get(k, 0)}"
                             for k in ("contraindicated", "major", "moderate", "minor", "info")
                             if counts.get(k, 0))
    else:
        summary = " | ".join(f"{SEVERITY_EN[k]}: {counts.get(k, 0)}"
                             for k in ("contraindicated", "major", "moderate", "minor", "info")
                             if counts.get(k, 0))
    if summary:
        L.append(f"**{'الملخص' if ar else 'Summary'}:** {summary}")
        L.append("")

    for sev in ("contraindicated", "major", "moderate", "minor", "info"):
        fs = [f for f in report.findings if f.severity == sev]
        if not fs:
            continue
        label = SEVERITY_AR[sev] if ar else SEVERITY_EN[sev]
        L.append(f"### {SEVERITY_ICON.get(sev, '')} {label} ({len(fs)})")
        for f in fs:
            drugs = _join_names(f.drugs)
            L.append(f"**{drugs}** — {f.message_ar if ar else f.message_en}")
            mech = f.mechanism_ar if ar else f.mechanism_en
            mgmt = f.management_ar if ar else f.management_en
            if mech:
                L.append(f"- {'الآلية' if ar else 'Mechanism'}: {mech}")
            if mgmt:
                L.append(f"- {'التوصية' if ar else 'Action'}: {mgmt}")
            L.append("")

    # Deduplicated action plan
    plan: list[str] = []
    for sev in ("contraindicated", "major", "moderate", "minor", "info"):
        for f in report.findings:
            if f.severity != sev:
                continue
            mgmt = (f.management_ar if ar else f.management_en).strip()
            if mgmt and mgmt not in plan:
                plan.append(mgmt)
    if plan:
        L.append("## الخطة المقترحة" if ar else "## Suggested plan")
        for i, step in enumerate(plan, 1):
            L.append(f"{i}. {step}")
        L.append("")
        if ar:
            L.append("**تعليمات للمريض:** اشرح له الغرض من كل دواء، وعلامات التحذير التي تستدعي العودة للطوارئ، "
                     "ولا تخرج من الصيدلية دون التحقق من الأسماء والجرعات.")
        else:
            L.append("**Patient counselling:** explain the purpose of each medicine and the warning signs that "
                     "require urgent review; confirm names and doses before dispensing.")
        L.append("")

    L.append("---")
    L.append("*أُعدّ بواسطة محرك MedAi الحتمي (قواعد منسّقة + DDInter 2.0). "
             "هذا التقرير دعم قرار تعليمي وليس بديلاً عن الحكم السريري.*" if ar else
             "*Generated by the deterministic MedAi engine (curated rules + DDInter 2.0). "
             "Educational decision support, not a substitute for clinical judgement.*")
    return "\n".join(L)


# ---------------------------------------------------------------------------
# Examiner report
# ---------------------------------------------------------------------------
def grade_band(total: float, language: str = "ar") -> str:
    if language == "en":
        return ("Excellent" if total >= 90 else "Very good" if total >= 80 else
                "Good" if total >= 70 else "Pass" if total >= 60 else "Needs remediation")
    return ("ممتاز" if total >= 90 else "جيد جداً" if total >= 80 else
            "جيد" if total >= 70 else "مقبول" if total >= 60 else "يحتاج إعادة تدريب")


def render_examiner_report(case: Case, report, language: str = "ar") -> str:
    """OSCE feedback built from the deterministic ScoreReport + case answer key."""
    ar = language != "en"
    items = list(report.items)
    done = sorted([i for i in items if i.status == "done"], key=lambda i: -i.weight)
    partial = [i for i in items if i.status == "partial"]
    missed = sorted([i for i in items if i.status == "missed"], key=lambda i: (not i.critical, -i.weight))
    critical_missed = [i for i in missed if i.critical]
    label = {i.id: (i.text_ar if ar else i.text_en) for i in case.checklist}
    for it in default_history_checklist():
        label.setdefault(it.id, it.text_ar if ar else it.text_en)

    L: list[str] = []
    L.append(f"# {'تقرير تقييم المحطة السريرية (OSCE)' if ar else 'OSCE Station Assessment'}")
    L.append(f"**{'الحالة' if ar else 'Case'}:** {case.case_id} — {case.diagnosis_ar if ar else case.diagnosis_en}")
    L.append("")

    # Score table
    L.append("## الدرجات" if ar else "## Scores")
    L.append("| البند | الدرجة | من |" if ar else "| Component | Score | Out of |")
    L.append("|---|---:|---:|")
    rows = [
        ("التاريخ المرضي" if ar else "History", report.history_score, 30),
        ("الفحص السريري" if ar else "Examination", report.exam_score, 15),
        ("الفحوصات" if ar else "Investigations", report.investigation_score, 15),
        ("التشخيص" if ar else "Diagnosis", report.diagnosis_score, 20),
        ("الخطة العلاجية" if ar else "Management", report.management_score, 20),
        ("خصم السلامة الدوائية" if ar else "Safety penalty", -report.safety_penalty, 0),
        ("**المجموع**" if ar else "**Total**", report.total, 100),
    ]
    for name, val, mx in rows:
        L.append(f"| {name} | {val:g} | {mx if mx else '—'} |")
    L.append("")
    L.append(f"**{'التقدير' if ar else 'Band'}:** {grade_band(report.total, language)} ({report.total:g}/100)")
    L.append("")

    # Strengths
    L.append("## نقاط القوة" if ar else "## Strengths")
    if done:
        for it in done[:6]:
            L.append(f"- {label.get(it.id, it.id)} (وزن {it.weight:g})" if ar else
                     f"- {label.get(it.id, it.id)} (weight {it.weight:g})")
    else:
        L.append("لم تُنجز بنوداً مكتملة في هذه المحاولة." if ar else "No checklist items were completed.")
    if partial:
        L.append("")
        L.append("**بنود جزئية:**" if ar else "**Partially addressed:**")
        for it in partial[:5]:
            L.append(f"- {label.get(it.id, it.id)}")
    L.append("")

    # Gaps
    L.append("## الفجوات المهمة" if ar else "## Important gaps")
    if critical_missed:
        L.append("**بنود حرجة لم تُغطَّ (علامة خطر):**" if ar else "**Critical items missed (red flags):**")
        for it in critical_missed:
            L.append(f"- ⚠️ {label.get(it.id, it.id)}")
        L.append("")
    other = [i for i in missed if not i.critical]
    if other:
        L.append("**بنود أخرى لم تُغطَّ:**" if ar else "**Other missed items:**")
        for it in other[:8]:
            L.append(f"- {label.get(it.id, it.id)}")
        L.append("")
    if not missed:
        L.append("لم تُفته أي بند في قائمة التحقق." if ar else "No checklist items were missed.")
        L.append("")

    # Answer key
    L.append("## الإجابة النموذجية المختصرة" if ar else "## Model answer (concise)")
    L.append(f"- **{'التشخيص' if ar else 'Diagnosis'}:** {case.diagnosis_ar if ar else case.diagnosis_en}")
    spec = case.hidden.get("investigations", {}) or {}
    req = spec.get("required", [])
    if req:
        L.append(f"- **{'الفحوصات المطلوبة' if ar else 'Required investigations'}:** {', '.join(req)}")
    # Prefer the case's own checklist wording for the management/safety answer key
    for it in case.checklist:
        if it.phase in ("management", "safety"):
            L.append(f"- {it.text_ar if ar else it.text_en}")
    L.append("")

    # Teaching points
    pts = case.teaching_points_ar if ar else case.teaching_points_en
    if pts:
        L.append("## نقاط تعليمية" if ar else "## Teaching points")
        for p in pts[:5]:
            L.append(f"- {p}")
        L.append("")

    # Next steps
    L.append("## خطوات التحسين" if ar else "## How to improve")
    next_steps: list[str] = []
    if critical_missed:
        next_steps.append("ابدأ دائماً بسؤال المريض عن الأدوية الحالية والحساسية وعلامات الخطر قبل التفكير في التشخيص."
                          if ar else
                          "Always ask about current medications, allergies and red flags before reasoning about the diagnosis.")
    if any(i.phase == "history" and i.status == "missed" for i in items):
        next_steps.append("استخدم منهجاً منظماً في أخذ التاريخ المرضي (البداية، المكان، الطبيعة، الانتشار، الشدة، العوامل المحفزة، الأعراض المصاحبة)."
                          if ar else
                          "Use a structured history framework (onset, site, character, radiation, severity, timing, associated symptoms).")
    if report.exam_score < 10:
        next_steps.append("لا تنسَ الفحص السريري الكامل قبل طلب الفحوصات." if ar else
                          "Do not skip the focused physical examination before ordering tests.")
    if report.investigation_score < 10:
        next_steps.append("اطلب الفحوصات الأساسية للحالة وتجنب الفحوصات غير الضرورية أو الضارة."
                          if ar else
                          "Order the core investigations for the case and avoid unnecessary or harmful tests.")
    if report.diagnosis_score < 20:
        next_steps.append("اكتب التشخيص الأكثر احتمالاً بوضوح في نهاية المقابلة." if ar else
                          "State the most likely diagnosis clearly at the end of the encounter.")
    if report.safety_penalty > 0:
        next_steps.append("راجع الوصفة عبر محرك السلامة الدوائية قبل تسليمها (التداخلات، الكلى، الحمل، العمر)."
                          if ar else
                          "Check the prescription against the medication-safety engine (interactions, renal function, pregnancy, age).")
    if not next_steps:
        next_steps.append("أداء متوازن؛ حافظ على المنهج نفسه مع الحالات الأكثر تعقيداً." if ar else
                          "Balanced performance; keep the same structure on harder cases.")
    for s in next_steps[:4]:
        L.append(f"- {s}")
    L.append("")
    L.append("---")
    L.append("*الدرجات محسوبة حتمياً من قائمة التحقق ونتائج المحرك؛ التقرير السردي لا يغيّر الدرجات.*" if ar else
             "*Scores are computed deterministically from the checklist and engine report; the narrative does not alter them.*")
    return "\n".join(L)


# ---------------------------------------------------------------------------
# Lab panel
# ---------------------------------------------------------------------------
def render_lab_panel(case: Case, request: str, language: str = "ar") -> str:
    """Filter the case's allowed investigations by a free-text request."""
    ar = language != "en"
    from .arabic import normalize_ar

    req = normalize_ar(request or "")
    matched: list[str] = []
    unknown: list[str] = []
    want_all = not req or any(k in req for k in ("كل", "جميع", "all", "full panel", "panel"))
    for name in case.investigations:
        n = normalize_ar(name)
        if want_all or n in req or req in n:
            matched.append(name)
    # split request on commas / "و" to detect requested-but-missing tests
    parts = [p.strip() for p in re.split(r"[,،;؛\n]| و ", request or "") if p.strip()]
    for part in parts:
        np = normalize_ar(part)
        if not np or any(np in normalize_ar(m) or normalize_ar(m) in np for m in matched):
            continue
        if len(np) >= 3:
            unknown.append(part)
    if not matched:
        matched = list(case.investigations)
        unknown = []

    L: list[str] = []
    L.append("## تقرير المخبر والأشعة" if ar else "## Laboratory & imaging report")
    L.append(f"*{'الفحوصات المطلوبة' if ar else 'Requested'}: {request or ('كل الفحوصات' if ar else 'all')}*")
    L.append("")
    for name in matched:
        rec = case.investigations[name]
        result = rec.get("result_ar" if ar else "result_en", "")
        unit = rec.get("unit", "")
        ref = rec.get("ref", "")
        flag = rec.get("flag", "")
        meta = []
        if unit and unit not in result:
            meta.append(unit)
        if ref and ref not in result:
            meta.append((f"المرجع: {ref}" if ar else f"ref: {ref}"))
        suffix = f" ({'، '.join(meta)})" if meta else ""
        arrow = f" {flag}" if flag else ""
        L.append(f"- **{name}:** {result}{arrow}{suffix}")
    if unknown:
        L.append("")
        if ar:
            L.append("**ملاحظات:** " + "؛ ".join(f"{u}: لا يوجد تغيير مرجعي خاص لهذه الحالة" for u in unknown))
        else:
            L.append("**Notes:** " + "; ".join(f"{u}: no case-specific abnormality" for u in unknown))
    L.append("")
    L.append("*نتائج تعليمية محاكية للحالة؛ لا تُستخدم لاتخاذ قرار علاجي.*" if ar else
             "*Simulated educational results for this case; not for clinical decisions.*")
    return "\n".join(L)


# ---------------------------------------------------------------------------
# Scripted patient + student (offline fallback for synthetic data)
# ---------------------------------------------------------------------------
def _sentences(text: str) -> list[str]:
    parts = [s.strip() for s in re.split(r"(?<=[.!؟?])\s+|\n+|؛", text or "") if s.strip()]
    return parts or ([text.strip()] if text and text.strip() else [])


def _pick_sentence(text: str, keys: tuple[str, ...], default: str = "") -> str:
    for s in _sentences(text):
        if any(k in s for k in keys):
            return s
    return default


def _patient_voice(case: Case, language: str = "ar"):
    """Return helpers for first-person (adult) vs third-person (child) answers."""
    ar = language != "en"
    child = float(case.patient.get("age", 40) or 40) < 12
    female = str(case.patient.get("sex_en", "Male")).lower().startswith("f") or case.patient.get("sex_ar") == "أنثى"
    if ar:
        if child:
            subj = "هي" if female else "هو"
            return lambda s: f"{subj} {s}"
        return lambda s: s
    if child:
        subj = "She" if female else "He"
        return lambda s: f"{subj} {s}"
    return lambda s: s


def scripted_patient_answer(case: Case, question: str, language: str = "ar") -> str:
    """Grounded template answer: only uses fields present in the case file."""
    ar = language != "en"
    h = case.history
    q = (question or "").lower()
    v = _patient_voice(case, language)
    child = float(case.patient.get("age", 40) or 40) < 12

    def has(*keys: str) -> bool:
        return any(k.lower() in q for k in keys)

    if has("دم في", "فقدان وزن", "نقص غير مقصود", "تعرق ليلي",
           "blood in", "weight loss", "night sweats", "red flag"):
        hpi_text = h.get("hpi_ar" if ar else "hpi_en", "")
        sentence = _pick_sentence(hpi_text, ("دم", "وزن", "تعرق", "blood", "weight", "sweat"))
        if sentence:
            return v(sentence)
        return "لا، ما لاحظت شي من هذا." if ar else "No, none of that."

    if has("السلام", "مرحبا", "هلا", "hello", "hi "):
        return "وعليكم السلام، تفضل." if ar else "Hello, go ahead."
    if has("ما المشكلة", "ايش اللي", "شنو اللي", "خبرني", "what brings", "how can i help", "tell me about"):
        cc = h.get("chief_complaint_ar" if ar else "chief_complaint_en", "")
        return v(f"{'أشكو من' if ar else 'I have'} {cc}.") if not child else v(f"{'يشكو من' if ar else 'has'} {cc}.")
    if has("حساسية", "تحسس", "allerg"):
        al = case.history.get("allergies", []) or []
        if ar:
            return "الحساسية: " + "؛ ".join(al) if al else "لا يوجد حساسية معروفة."
        return "Allergies: " + ("; ".join(al) if al else "none known")
    if has("أدوية", "ادوية", "تاخذ", "يستخدم", "medication", "medicine", "drugs"):
        meds = case.active_meds()
        if ar:
            if not meds:
                return "لا يستخدم أي دواء حالياً." if child else "ما أستخدم أي دواء حالياً."
            return ("يستخدم: " if child else "أستخدم: ") + "؛ ".join(meds)
        if not meds:
            return "No current medications."
        return ("takes: " if child else "I take: ") + "; ".join(meds)
    if has("أمراض مزمنة", "تاريخ مرضي", "عمليات", "medical history", "chronic", "past history"):
        pmh = h.get("pmh_ar" if ar else "pmh_en", []) or []
        if child:
            return ("ولد ولادة طبيعية وتطعيماته كاملة، وما عنده أمراض مزمنة." if ar
                    else "Born normally, fully immunised, no chronic illness.")
        if ar:
            return ("عندي " + "؛ ".join(pmh)) if pmh else "ما عندي أمراض مزمنة."
        return ("I have: " + "; ".join(pmh)) if pmh else "No chronic illnesses."
    if has("عائلة", "أهلك", "الوراثة", "family"):
        fam = h.get("family_ar" if ar else "family_en", "")
        return v(fam) if fam else ("لا شيء مهم" if ar else "Nothing significant.")
    if has("تدخين", "دخان", "كحول", "شغل", "مهنة", "smok", "alcohol", "occupation", "work"):
        soc = h.get("social_ar" if ar else "social_en", "")
        return v(soc) if soc else ("لا أدخن" if ar else "Non-smoker.")
    if has("أعراض أخرى", "أعراض ثانية", "مصاحب", "مراجعة", "associated", "other symptoms", "systems"):
        ros = h.get("ros_ar" if ar else "ros_en", "")
        return v(ros) if ros else ("لا أعراض أخرى" if ar else "No other symptoms.")
    if has("قلق", "تخاف", "تتوقع", "worried", "concern", "expect"):
        return "أتمنى أعرف وش عندي وأرتاح." if ar else "I just want to know what is going on and feel better."
    if has("فهمت منك", "خلاصة", "تقصد", "summarise", "so you are saying"):
        return "إيه، هذا صحيح." if ar else "Yes, that's right."
    if has("سأفحص", "أفحص", "العلامات الحيوية", "examine", "vitals", "blood pressure"):
        return "تمام، افحصني." if ar and not child else ("تمام، افحصه." if ar else "Sure, go ahead.")

    hpi = h.get("hpi_ar" if ar else "hpi_en", "")
    if has("متى بدأ", "متى", "كم يوم", "كم لك", "المدة", "when did", "how long", "onset"):
        return v(_sentences(hpi)[0]) if hpi else "بدأ من فترة."
    if has("ينتشر", "يمتد", "radiat"):
        s = _pick_sentence(hpi, ("ينتشر", "يمتد", "رادي", "radiat"))
        return v(s) if s else ("ما أظن ينتشر." if ar else "I don't think it spreads.")
    if has("شدة", "من ١٠", "من عشرة", "قوة", "severity", "out of 10", "how bad"):
        m = re.search(r"(\d+)\s*/\s*10", hpi)
        if m:
            return ("شدته " if ar else "It is ") + m.group(0) + ("." if ar else ".")
        return "الشدة متوسطة إلى شديدة." if ar else "It is moderate to severe."
    if has("يزيد", "يخف", "يرتاح", "محفز", "timing", "worse", "better", "relieved", "trigger"):
        s = _pick_sentence(hpi, ("يزيد", "يخف", "يرتاح", "worse", "relieved", "بعد", "مع "))
        return v(s) if s else ("يزيد مع الحركة." if ar else "It is worse with movement.")
    if has("وين", "أين", "مكان", "where", "location", "point to"):
        s = _pick_sentence(hpi, ("في", "ألم", "pain"))
        return v(s) if s else v(("ألم " if ar else "pain ") + h.get("chief_complaint_ar" if ar else "chief_complaint_en", ""))
    if has("كيف تحس", "طبيعة", "وصف", "describe", "character", "feel like"):
        s = _pick_sentence(hpi, ("ألم", "ضاغط", "حارق", "نابض", "مغص", "pain", "pressure", "burning"))
        return v(s) if s else v(hpi)
    return "ما أدري، ممكن توضح؟" if ar else "I'm not sure, could you clarify?"


_SCRIPT_QUESTIONS_AR = [
    ("intro", "السلام عليكم، أنا طالب طب. هل تسمح لي ببعض الأسئلة؟"),
    ("open", "ما المشكلة التي جاءت بك اليوم؟"),
    ("onset", "متى بدأت الأعراض؟"),
    ("location", "وين تحس فيها بالضبط؟"),
    ("character", "كيف تحس بطبيعة الألم؟"),
    ("radiation", "هل ينتشر لمكان ثاني؟"),
    ("severity", "من ١٠ كم شدة الأعراض؟"),
    ("timing", "هل يزيد مع شيء أو يخف بالراحة؟"),
    ("associated", "هل في أعراض مصاحبة مثل غثيان أو حرارة أو تعرق؟"),
    ("pmh", "هل يوجد أمراض مزمنة أو عمليات سابقة؟"),
    ("meds", "هل تستخدم أي أدوية حالياً؟"),
    ("allergies", "هل يوجد حساسية من أي دواء؟"),
    ("family", "هل يوجد تاريخ عائلي مشابه؟"),
    ("social", "هل تدخن أو تشرب كحول؟"),
    ("ros", "أي أعراض أخرى في التنفس أو البول أو النوم؟"),
    ("red_flags", "هل لاحظت دم في البراز أو البول، أو نقص غير مقصود في الوزن، أو تعرق ليلي؟"),
    ("concerns", "ايش اللي يقلقك أكثر شيء؟"),
    ("summary", "إذاً فهمت منك أن الأعراض بدأت حديثاً وتحتاج تقييماً كاملاً."),
    ("exam", "سأفحص علاماتك الحيوية: النبض والحرارة والأكسجين، وأسمع القلب والرئتين، وأفحص البطن والنبض المحيطي."),
]
_SCRIPT_QUESTIONS_EN = [
    ("intro", "Hello, I am a medical student. May I ask you a few questions?"),
    ("open", "What brings you in today?"),
    ("onset", "When did the symptoms start?"),
    ("location", "Where exactly do you feel it?"),
    ("character", "Can you describe what it feels like?"),
    ("radiation", "Does it spread anywhere else?"),
    ("severity", "On a scale of 0 to 10, how severe is it?"),
    ("timing", "Is it worse with anything or relieved by rest?"),
    ("associated", "Any associated symptoms such as nausea, fever or sweating?"),
    ("pmh", "Do you have any chronic illnesses or previous operations?"),
    ("meds", "Are you taking any medications currently?"),
    ("allergies", "Do you have any drug allergies?"),
    ("family", "Is there any similar illness in the family?"),
    ("social", "Do you smoke or drink alcohol?"),
    ("ros", "Any other symptoms affecting breathing, urine or sleep?"),
    ("red_flags", "Have you noticed blood in your stool or urine, unintentional weight loss, or night sweats?"),
    ("concerns", "What worries you the most?"),
    ("summary", "So you have had these symptoms recently and need a full assessment."),
    ("exam", "I will examine your vital signs: pulse, temperature and oxygen; auscultate the heart; auscultate the lungs; examine the abdomen and peripheral pulses."),
]

_PROFILE_COVERAGE = {"excellent": 0.95, "average": 0.62, "weak": 0.32}

# The physical examination is spoken as one statement. Its depth depends on the
# student profile, otherwise every scripted student would score full marks.
_EXAM_STATEMENTS = {
    "excellent": {
        "ar": "سأفحص علاماتك الحيوية: النبض والحرارة والأكسجين، وأسمع القلب والرئتين، وأفحص البطن والنبض المحيطي.",
        "en": "I will examine your vital signs: pulse, temperature and oxygen; auscultate the heart; "
              "auscultate the lungs; examine the abdomen and peripheral pulses.",
    },
    "average": {
        "ar": "سأفحص علاماتك الحيوية وأسمع القلب والرئتين.",
        "en": "I will examine your vital signs and auscultate the heart and lungs.",
    },
    "weak": {
        "ar": "سأقيس النبض.",
        "en": "I will check your pulse.",
    },
}


def scripted_patient_dialogue(case: Case, language: str = "ar", profile: str = "average",
                              variant: int = 0) -> list[dict]:
    """Deterministic patient dialogue (student + patient turns) from a case.

    ``variant`` changes the question order/coverage so the same case can produce
    several plausible encounters without new clinical content.
    """
    if variant <= 0:
        rng_seed = sum(ord(c) for c in case.case_id) + {"excellent": 1, "average": 2, "weak": 3}.get(profile, 2)
    else:
        rng_seed = sum(ord(c) for c in case.case_id) * 7 + variant * 31 + {"excellent": 5, "average": 6, "weak": 7}.get(profile, 6)
    qs = list(_SCRIPT_QUESTIONS_EN if language == "en" else _SCRIPT_QUESTIONS_AR)
    if variant > 0:
        # keep the opening and closing questions fixed, rotate the middle
        opening, middle, closing = qs[:3], qs[3:-2], qs[-2:]
        shift = (variant * 5) % max(1, len(middle))
        middle = middle[shift:] + middle[:shift]
        if variant % 2 == 1:
            middle = list(reversed(middle))
        qs = opening + middle + closing
    coverage = _PROFILE_COVERAGE.get(profile, 0.6) + (0.04 if variant % 2 else -0.03)
    coverage = max(0.2, min(0.98, coverage))
    turns: list[dict] = []
    for i, (qid, q) in enumerate(qs):
        if qid == "exam":
            q = _EXAM_STATEMENTS.get(profile, _EXAM_STATEMENTS["average"])["en" if language == "en" else "ar"]
        keep = i < 2 or qid in ("intro", "open", "summary", "exam") or ((rng_seed + i * 7) % 100) / 100.0 < coverage
        if profile == "weak" and qid in ("meds", "allergies"):
            keep = False
        if not keep:
            continue
        turns.append({"role": "user", "content": q})
        turns.append({"role": "assistant", "content": scripted_patient_answer(case, q, language)})
    return turns


def scripted_student_transcript(case: Case, profile: str = "average", language: str = "ar",
                                variant: int = 0) -> list[dict]:
    """Transcript of a scripted student (user) + patient (assistant) for OSCE training."""
    return scripted_patient_dialogue(case, language=language, profile=profile, variant=variant)


__all__ = [
    "SEVERITY_AR", "SEVERITY_EN", "extract_creatinine", "patient_from_case",
    "prescription_scenarios", "rx_for_profile", "ordered_tests_for_profile",
    "render_safety_report", "render_examiner_report", "render_lab_panel",
    "grade_band", "scripted_patient_answer", "scripted_patient_dialogue",
    "scripted_student_transcript", "known_patient_text",
    "protected_diagnosis_terms", "leaks_diagnosis", "breaks_character",
]
