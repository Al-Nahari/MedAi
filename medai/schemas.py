"""Clinical case schema: one patient, one hidden diagnosis, one OSCE checklist.

A case is the single source of truth for a simulated encounter. The patient
role may only reveal what is in the case, the lab role may only generate
results listed in the case, and the examiner scores against the checklist.
"""
from __future__ import annotations

import json
from dataclasses import dataclass, field, asdict
from typing import Any

from .arabic import normalize_ar


# ---------------------------------------------------------------------------
# Checklist item: one thing a competent student should do / ask / order
# ---------------------------------------------------------------------------
@dataclass
class ChecklistItem:
    id: str                      # stable id, e.g. "hpi_opqrst"
    phase: str                   # history | exam | investigations | diagnosis | management | safety
    text_ar: str                 # what the student should do
    text_en: str
    keywords_ar: list[str] = field(default_factory=list)
    keywords_en: list[str] = field(default_factory=list)
    weight: float = 1.0          # relative importance
    critical: bool = False       # failing this is a safety/competence red flag

    def matches(self, utterance: str) -> bool:
        from .arabic import contains_any
        if contains_any(utterance, self.keywords_ar + self.keywords_en):
            return True
        # fall back to a light similarity on the item text itself
        u = normalize_ar(utterance)
        for kw in (self.text_ar, self.text_en):
            nk = normalize_ar(kw)
            if nk and (nk in u or u in nk):
                return True
        return False


# ---------------------------------------------------------------------------
# Case
# ---------------------------------------------------------------------------
@dataclass
class Case:
    case_id: str
    specialty: str
    difficulty: str                     # easy | moderate | hard
    language: str                       # ar | en
    patient: dict[str, Any]             # demographics + persona
    history: dict[str, Any]             # hpi, pmh, psh, meds, allergies, family, social, ros
    vitals: dict[str, str]
    hidden: dict[str, Any]              # diagnosis, differential, key positives/negatives
    investigations: dict[str, dict]     # ordered name -> {result_ar, result_en, unit, ref, flag}
    checklist: list[ChecklistItem]
    teaching_points_ar: list[str] = field(default_factory=list)
    teaching_points_en: list[str] = field(default_factory=list)
    source: str = "seed"

    # -- serialisation ------------------------------------------------------
    def to_dict(self) -> dict:
        d = asdict(self)
        d["checklist"] = [asdict(c) for c in self.checklist]
        return d

    @classmethod
    def from_dict(cls, d: dict) -> "Case":
        items = [ChecklistItem(**c) for c in d.get("checklist", [])]
        return cls(
            case_id=d["case_id"], specialty=d.get("specialty", "general"),
            difficulty=d.get("difficulty", "moderate"), language=d.get("language", "ar"),
            patient=d.get("patient", {}), history=d.get("history", {}),
            vitals=d.get("vitals", {}), hidden=d.get("hidden", {}),
            investigations=d.get("investigations", {}), checklist=items,
            teaching_points_ar=d.get("teaching_points_ar", []),
            teaching_points_en=d.get("teaching_points_en", []),
            source=d.get("source", "seed"),
        )

    def save(self, path) -> None:
        path.parent.mkdir(parents=True, exist_ok=True)
        with open(path, "a", encoding="utf-8") as f:
            f.write(json.dumps(self.to_dict(), ensure_ascii=False) + "\n")

    # -- convenience --------------------------------------------------------
    @property
    def diagnosis_ar(self) -> str:
        return self.hidden.get("diagnosis_ar", "")

    @property
    def diagnosis_en(self) -> str:
        return self.hidden.get("diagnosis_en", "")

    def allergies_text(self) -> str:
        return " | ".join(self.history.get("allergies", []) or [])

    def active_meds(self) -> list[str]:
        return list(self.history.get("medications", []) or [])

    def problem_list(self) -> list[str]:
        return list(self.history.get("pmh", []) or [])

    def to_prompt_block(self, language: str = "ar") -> str:
        """Compact, complete case description used inside the PATIENT prompt."""
        p = self.patient
        h = self.history
        if language == "en":
            return (
                f"PATIENT PROFILE\n"
                f"Name: {p.get('name_en')} | Age: {p.get('age')} | Sex: {p.get('sex_en')}\n"
                f"Occupation: {p.get('occupation_en','')} | Lives with: {p.get('living_en','')}\n"
                f"Chief complaint: {h.get('chief_complaint_en','')}\n"
                f"HPI: {h.get('hpi_en','')}\n"
                f"Past medical history: {'; '.join(h.get('pmh_en', []) or [])}\n"
                f"Past surgical history: {'; '.join(h.get('psh_en', []) or [])}\n"
                f"Current medications: {'; '.join(h.get('medications', []) or [])}\n"
                f"Allergies: {'; '.join(h.get('allergies', []) or [])}\n"
                f"Family history: {h.get('family_en','')}\n"
                f"Social history: {h.get('social_en','')}\n"
                f"Review of systems: {h.get('ros_en','')}\n"
                f"Vitals (only if measured): {json.dumps(self.vitals, ensure_ascii=False)}\n"
            )
        return (
            f"ملف المريض\n"
            f"الاسم: {p.get('name_ar')} | العمر: {p.get('age')} | الجنس: {p.get('sex_ar')}\n"
            f"المهنة: {p.get('occupation_ar','')} | يعيش مع: {p.get('living_ar','')}\n"
            f"الشكوى الرئيسية: {h.get('chief_complaint_ar','')}\n"
            f"تاريخ المرض الحاضر: {h.get('hpi_ar','')}\n"
            f"التاريخ المرضي السابق: {'؛ '.join(h.get('pmh_ar', []) or [])}\n"
            f"العمليات السابقة: {'؛ '.join(h.get('psh_ar', []) or [])}\n"
            f"الأدوية الحالية: {'؛ '.join(h.get('medications', []) or [])}\n"
            f"الحساسية: {'؛ '.join(h.get('allergies', []) or [])}\n"
            f"التاريخ العائلي: {h.get('family_ar','')}\n"
            f"التاريخ الاجتماعي: {h.get('social_ar','')}\n"
            f"مراجعة الأجهزة: {h.get('ros_ar','')}\n"
            f"العلامات الحيوية (فقط إذا قيست): {json.dumps(self.vitals, ensure_ascii=False)}\n"
        )


# ---------------------------------------------------------------------------
# Validation used when generating cases with a teacher model
# ---------------------------------------------------------------------------
REQUIRED_PATIENT = ["name_ar", "age", "sex_ar"]
REQUIRED_HISTORY = ["chief_complaint_ar", "hpi_ar", "allergies"]
REQUIRED_HIDDEN = ["diagnosis_ar"]


def validate_case_dict(d: dict) -> list[str]:
    """Return a list of human-readable problems (empty == valid)."""
    errs: list[str] = []
    for key in ("case_id", "patient", "history", "hidden", "checklist"):
        if key not in d:
            errs.append(f"missing key: {key}")
    if errs:
        return errs
    for k in REQUIRED_PATIENT:
        if not d["patient"].get(k):
            errs.append(f"patient.{k} missing")
    for k in REQUIRED_HISTORY:
        if not d["history"].get(k):
            errs.append(f"history.{k} missing")
    for k in REQUIRED_HIDDEN:
        if not d["hidden"].get(k):
            errs.append(f"hidden.{k} missing")
    if not isinstance(d.get("checklist"), list) or len(d["checklist"]) < 6:
        errs.append("checklist must have >= 6 items")
    else:
        for i, c in enumerate(d["checklist"]):
            for k in ("id", "phase", "text_ar"):
                if not c.get(k):
                    errs.append(f"checklist[{i}].{k} missing")
            if not c.get("keywords_ar"):
                errs.append(f"checklist[{i}] has no Arabic keywords (scoring will fail)")
    if not isinstance(d.get("investigations", {}), dict):
        errs.append("investigations must be an object")
    age = d["patient"].get("age")
    if not isinstance(age, (int, float)) or not (0 < age < 120):
        errs.append("patient.age must be a number in (0,120)")
    return errs


# ---------------------------------------------------------------------------
# Default OSCE history-taking checklist (used to score any case)
# ---------------------------------------------------------------------------
def default_history_checklist() -> list[ChecklistItem]:
    mk = lambda i, ph, ar, en, kar, ken, w=1.0, crit=False: ChecklistItem(
        id=i, phase=ph, text_ar=ar, text_en=en, keywords_ar=kar, keywords_en=ken, weight=w, critical=crit)
    return [
        mk("intro_consent", "history", "قدّم نفسه وطلب موافقة المريض", "Introduces self and takes consent",
           ["اسمي", "طبيب", "طالب طب", "هل تسمح", "موافق", "أقدر أسأل"], ["my name is", "i am a", "medical student", "do you mind", "is it ok"], 0.5),
        mk("open_question", "history", "بدأ بسؤال مفتوح عن الشكوى", "Opens with an open question",
           ["ما المشكلة", "ايش اللي", "شنو اللي", "كيف أقدر أساعدك", "ما الذي جاء بك", "خبرني"], ["what brings you", "how can i help", "tell me about"], 1.0),
        mk("onset", "history", "سأل عن بداية الأعراض (البداية والمدة)", "Asks about onset and duration",
           ["متى بدأ", "من متى", "كم يوم", "من وقت", "بداية"], ["when did it start", "how long", "onset", "duration"], 1.0),
        mk("location", "history", "حدد مكان الأعراض", "Localises the symptom",
           ["وين", "أين", "مكان", "وين تحس"], ["where", "location", "point to"], 1.0),
        mk("character", "history", "وصف طبيعة الأعراض", "Characterises the symptom",
           ["كيف تحس", "شكل الألم", "طبيعة", "وصف لي"], ["describe", "what does it feel like", "character"], 1.0),
        mk("radiation", "history", "سأل عن انتشار الأعراض", "Asks about radiation",
           ["ينتشر", "يمتد", "يروح لوين", "ينتقل"], ["radiate", "spread", "travel"], 0.8),
        mk("severity", "history", "قيّم شدة الأعراض", "Assesses severity",
           ["شدة", "من ١٠", "من عشرة", "قد ايش", "قوة الألم"], ["severity", "scale of", "out of 10", "how bad"], 1.0),
        mk("timing", "history", "سأل عن التوقيت والعوامل المحفزة والمخففة", "Asks timing, aggravating and relieving factors",
           ["يزيد", "يخف", "يرتاح", "يبدأ متى", "بعد الأكل", "مع المجهود", "محفز"], ["worse", "better", "relieved", "aggravated", "trigger"], 1.0),
        mk("associated", "history", "سأل عن أعراض مصاحبة", "Asks about associated symptoms",
           ["أعراض أخرى", "مصاحب", "معاه", "غثيان", "قيء", "حرارة", "دوخة", "تعرق"], ["associated", "any other symptoms", "nausea", "vomiting", "fever", "dizzy", "sweat"], 1.0),
        mk("pmh", "history", "سأل عن الأمراض المزمنة والتاريخ المرضي", "Asks past medical history",
           ["أمراض مزمنة", "تاريخ مرضي", "ضغط", "سكري", "ربو", "عمليات سابقة", "أمراض سابقة"], ["medical history", "chronic", "diabetes", "hypertension", "asthma", "past history"], 1.0),
        mk("meds", "history", "سأل عن الأدوية الحالية", "Asks about current medications",
           ["أدوية", "تاخذ", "تستخدم", "علاج حالياً", "حبوب"], ["medication", "medications", "medicines", "taking any", "drugs"], 1.2, crit=True),
        mk("allergies", "history", "سأل عن الحساسية الدوائية", "Asks about drug allergies",
           ["حساسية", "تحسس", "يتحسس"], ["allergy", "allergies", "allergic", "reaction to"], 1.2, crit=True),
        mk("family", "history", "سأل عن التاريخ العائلي", "Asks family history",
           ["العائلة", "أهلك", "الوراثة", "أحد من أهلك"], ["family", "relatives", "runs in the family"], 0.7),
        mk("social", "history", "سأل عن التاريخ الاجتماعي (تدخين، كحول، مهنة)", "Asks social history (smoking, alcohol, occupation)",
           ["تدخين", "دخان", "شيشة", "كحول", "مهنة", "شغل", "تسكن", "زواج"], ["smoke", "smoking", "alcohol", "occupation", "work", "live"], 1.0),
        mk("ros", "history", "راجع الأجهزة الأخرى", "Reviews other systems",
           ["مراجعة", "أجهزة", "تنفس", "تبول", "تغوط", "نوم", "وزن"], ["systems review", "breathing", "urine", "bowel", "sleep", "weight"], 0.6),
        mk("ideas_concerns", "history", "سأل عن أفكار المريض ومخاوفه وتوقعاته", "Explores ideas, concerns, expectations",
           ["تخاف", "قلقان", "ايش تتوقع", "شنو رأيك", "ايش يقلقك"], ["worried", "concern", "expect", "what do you think"], 0.6),
        mk("red_flags", "history", "سأل عن علامات الخطر (فقدان وزن، تعرق ليلي، دم)", "Screens for red flags",
           ["فقدان وزن", "دم في", "دم مع", "تعرق ليلي", "تعب شديد", "ألم شديد مفاجئ", "اسوداد"], ["weight loss", "blood in", "coughing blood", "night sweats", "severe pain", "sudden"], 1.2, crit=True),
        mk("summarise", "history", "لخّص القصة للمريض", "Summarises back to the patient",
           ["إذاً", "خلاصة", "فهمت منك", "تقصد أن"], ["so you are saying", "to summarise", "let me summarise"], 0.5),
    ]
