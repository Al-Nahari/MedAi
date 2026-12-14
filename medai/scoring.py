"""Deterministic OSCE scoring.

The examiner LLM writes the narrative feedback, but the *scores* come from here
so they are reproducible and auditable. Scoring is bilingual and works on the
student's own utterances only (never on the patient's replies).

Score layout (total 100)
------------------------
history        30
examination    15
investigations 15
diagnosis      20
management     20
safety penalty up to -10 (contraindicated/major prescribing errors)
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field, asdict

from .arabic import normalize_ar, contains_any
from .schemas import Case, ChecklistItem, default_history_checklist


# ---------------------------------------------------------------------------
@dataclass
class ItemResult:
    id: str
    phase: str
    status: str          # done | partial | missed
    weight: float
    critical: bool
    evidence: str = ""


@dataclass
class ScoreReport:
    history_score: float
    exam_score: float
    investigation_score: float
    diagnosis_score: float
    management_score: float
    safety_penalty: float
    total: float
    items: list[ItemResult] = field(default_factory=list)
    missed_critical: list[str] = field(default_factory=list)
    investigations: dict = field(default_factory=dict)
    notes: list[str] = field(default_factory=list)

    def to_dict(self) -> dict:
        d = asdict(self)
        d["items"] = [asdict(i) for i in self.items]
        return d

    def checklist_block(self, language: str = "ar") -> str:
        """Compact table injected into the EXAMINER prompt."""
        rows = []
        for it in self.items:
            rows.append(f"- [{it.status}] ({it.phase}, w={it.weight:g}{', CRITICAL' if it.critical else ''}) {it.id}")
        return "\n".join(rows)


# ---------------------------------------------------------------------------
def student_utterances(transcript: list[dict]) -> list[str]:
    """Extract the doctor/student turns from a transcript."""
    out = []
    for turn in transcript:
        role = turn.get("role", "")
        if role in ("user", "doctor", "student"):
            out.append(turn.get("content", ""))
    return out


def _status_for(item: ChecklistItem, utterances: list[str]) -> ItemResult:
    hits = [u for u in utterances if item.matches(u)]
    if not hits:
        return ItemResult(item.id, item.phase, "missed", item.weight, item.critical)
    # "partial": a single short keyword hit with no follow-up detail
    if len(hits) == 1 and len(normalize_ar(hits[0])) < 25 and not item.critical:
        return ItemResult(item.id, item.phase, "partial", item.weight, item.critical, hits[0][:160])
    return ItemResult(item.id, item.phase, "done", item.weight, item.critical, hits[0][:160])


def score_history(case: Case, utterances: list[str], checklist: list[ChecklistItem] | None = None) -> tuple[float, list[ItemResult]]:
    items = (checklist or default_history_checklist()) + [c for c in case.checklist if c.phase == "history"]
    results = [_status_for(it, utterances) for it in items]
    total_w = sum(it.weight for it in items) or 1.0
    earned = sum(it.weight * (1.0 if r.status == "done" else 0.5 if r.status == "partial" else 0.0)
                 for it, r in zip(items, results))
    return 30.0 * earned / total_w, results


def score_examination(case: Case, utterances: list[str]) -> float:
    exam_items = [c for c in case.checklist if c.phase == "exam"]
    if not exam_items:
        # fall back to generic exam keywords
        generic = ["أفحص", "الفحص السريري", "أسمع", "أضغط", "أتحسس", "النبض", "التنفس", "الصدر", "البطن",
                   "examine", "auscultate", "palpate", "percuss", "inspect", "vitals", "blood pressure"]
        asked = any(contains_any(u, generic) for u in utterances)
        return 15.0 if asked else 0.0
    results = [_status_for(it, utterances) for it in exam_items]
    earned = sum(it.weight * (1.0 if r.status == "done" else 0.5 if r.status == "partial" else 0.0)
                 for it, r in zip(exam_items, results))
    total_w = sum(it.weight for it in exam_items) or 1.0
    return 15.0 * earned / total_w


def score_investigations(case: Case, ordered: list[str]) -> tuple[float, dict]:
    """Compare ordered tests with the case's required / optional / discouraged sets."""
    spec = case.hidden.get("investigations", {}) if isinstance(case.hidden, dict) else {}
    required = {normalize_ar(x) for x in spec.get("required", [])}
    optional = {normalize_ar(x) for x in spec.get("optional", [])}
    discouraged = {normalize_ar(x) for x in spec.get("discouraged", [])}

    norm_ordered = [normalize_ar(o) for o in ordered]
    matched_required = [r for r in required if any(r in o or o in r for o in norm_ordered if o)]
    extra = [o for o in norm_ordered if o and not any(o in r or r in o for r in required | optional)]
    harmful = [o for o in norm_ordered if any(d in o for d in discouraged)]

    score = 0.0
    if required:
        score = 15.0 * len(matched_required) / len(required)
    elif ordered:
        score = 12.0
    score -= 2.0 * len(harmful)
    score -= 0.5 * max(0, len(extra) - 2)
    score = max(0.0, min(15.0, score))
    detail = {
        "required": sorted(required),
        "ordered": ordered,
        "matched": matched_required,
        "missing": sorted(set(required) - set(matched_required)),
        "unnecessary": extra,
        "discouraged_ordered": harmful,
    }
    return score, detail


def _diagnosis_candidates(case: Case) -> list[str]:
    h = case.hidden
    cands = [h.get("diagnosis_ar", ""), h.get("diagnosis_en", "")]
    cands += h.get("diagnosis_aliases_ar", []) or []
    cands += h.get("diagnosis_aliases_en", []) or []
    return [normalize_ar(c) for c in cands if c]


def score_diagnosis(case: Case, student_diagnosis: str) -> tuple[float, str]:
    """Return (score 0-20, status). Deterministic string match first."""
    if not student_diagnosis or not student_diagnosis.strip():
        return 0.0, "not_stated"
    sd = normalize_ar(student_diagnosis)
    cands = _diagnosis_candidates(case)
    if any(c and (c in sd or sd in c) for c in cands):
        return 20.0, "correct"
    # partial credit: same disease family / overlapping words
    words = set(sd.split())
    for c in cands:
        cw = set(c.split())
        if cw and len(words & cw) >= max(1, len(cw) // 2):
            return 12.0, "partial"
    return 0.0, "incorrect"


def score_management(case: Case, report, student_plan_text: str = "") -> tuple[float, list[str]]:
    """Management score from the safety report + whether a plan was stated."""
    notes: list[str] = []
    if report is None:
        return (10.0 if student_plan_text.strip() else 0.0), ["no prescription recorded"]
    sev = report.clinical_max_severity
    base = 20.0
    if sev == "contraindicated":
        base = 4.0
        notes.append("contraindicated drug in the prescription")
    elif sev == "major":
        base = 10.0
        notes.append("major interaction / contraindication in the prescription")
    elif sev == "moderate":
        base = 16.0
        notes.append("moderate interaction requiring monitoring")
    elif sev == "minor":
        base = 18.0
    if not report.prescription:
        base = min(base, 6.0)
        notes.append("no drug prescribed")
    return base, notes


def safety_penalty(report) -> float:
    if report is None:
        return 0.0
    counts = report.counts()
    penalty = 4.0 * counts.get("contraindicated", 0) + 1.5 * counts.get("major", 0)
    return min(10.0, penalty)


# ---------------------------------------------------------------------------
def evaluate(case: Case, transcript: list[dict], ordered: list[str],
             prescription: list[str], safety_report, student_diagnosis: str = "",
             student_plan_text: str = "") -> ScoreReport:
    utt = student_utterances(transcript)
    history, items = score_history(case, utt)
    exam = score_examination(case, utt)
    inv, inv_detail = score_investigations(case, ordered)
    dx, dx_status = score_diagnosis(case, student_diagnosis)
    mgmt, mgmt_notes = score_management(case, safety_report, student_plan_text)
    penalty = safety_penalty(safety_report)
    total = max(0.0, min(100.0, history + exam + inv + dx + mgmt - penalty))
    missed_critical = [it.id for it in items if it.critical and it.status == "missed"]
    return ScoreReport(
        history_score=round(history, 1), exam_score=round(exam, 1),
        investigation_score=round(inv, 1), diagnosis_score=round(dx, 1),
        management_score=round(mgmt, 1), safety_penalty=round(penalty, 1),
        total=round(total, 1), items=items, missed_critical=missed_critical,
        investigations=inv_detail, notes=mgmt_notes + [f"diagnosis: {dx_status}"],
    )


# ---------------------------------------------------------------------------
# Student simulation (used to create examiner training data)
# ---------------------------------------------------------------------------
STUDENT_PROFILES = {
    "excellent": {"coverage": 0.95, "miss_allergies": False, "miss_meds": False, "orders_extra": False,
                  "correct_dx": 0.9, "safe_rx": 0.95},
    "average": {"coverage": 0.65, "miss_allergies": False, "miss_meds": True, "orders_extra": True,
                "correct_dx": 0.55, "safe_rx": 0.7},
    "weak": {"coverage": 0.35, "miss_allergies": True, "miss_meds": True, "orders_extra": True,
             "correct_dx": 0.2, "safe_rx": 0.4},
}
