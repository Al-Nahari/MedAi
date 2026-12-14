"""Deterministic medication-safety engine.

Why deterministic: an LLM must never be the authority on whether two drugs
interact. This engine applies explicit rules to a patient + prescription and
returns findings with severity and provenance. The LLM then *explains* those
findings in Arabic/English (grounded generation), which is both safer and
easier to audit.

Check families
--------------
 1. name resolution (brand/Arabic -> generic, unknown-drug flag)
 2. pairwise DDI (curated mechanism table + DDInter severity)
 3. therapeutic duplication
 4. cumulative QT prolongation
 5. serotonergic burden
 6. CNS depression (opioid + benzodiazepine + others)
 7. bleeding risk (anticoagulant + antiplatelet/NSAID/SSRI)
 8. hyperkalaemia risk
 9. nephrotoxic combinations ("triple whammy" etc.)
10. hepatotoxic combinations
11. renal dose adjustment (Cockcroft-Gault)
12. hepatic impairment notes
13. pregnancy
14. lactation
15. paediatric age restrictions
16. elderly Beers + anticholinergic burden
17. allergy and cross-reactivity
18. drug-disease contraindications
19. drug-food counselling
20. therapeutic drug monitoring reminders
"""
from __future__ import annotations

from dataclasses import dataclass, field, asdict
from typing import Iterable

from .drug_data import (
    SEVERITY_ORDER, SEVERITY_AR, DUPLICATE_CLASSES, CYP3A4_SUBSTRATES, RENAL_RULES,
    NSAID_RENAL, PREGNANCY_RULES, LACTATION_RULES, PEDIATRIC_RULES, BEERS_SPECIFIC,
    BEERS_GENERIC_MSG, CONDITIONS, DISEASE_RULES, ALLERGY_GROUPS, ALLERGY_CROSS,
    FOOD_RULES, TDM_TARGETS,
)
from .drug_kb import DrugKB, DrugMatch


# ---------------------------------------------------------------------------
@dataclass
class Patient:
    age: float
    sex: str = "male"                     # male | female
    weight_kg: float | None = None
    serum_creatinine_mg_dl: float | None = None
    pregnant: bool = False
    gestational_weeks: int | None = None
    lactating: bool = False
    conditions: list[str] = field(default_factory=list)
    allergies: list[str] = field(default_factory=list)
    current_meds: list[str] = field(default_factory=list)

    def condition_keys(self) -> set[str]:
        from .arabic import contains_any
        found = set()
        blob = " | ".join(self.conditions)
        for key, syns in CONDITIONS.items():
            if contains_any(blob, syns) or contains_any(blob, [key]):
                found.add(key)
        return found


@dataclass
class Finding:
    category: str
    severity: str
    drugs: list[str]
    message_ar: str
    message_en: str
    management_ar: str = ""
    management_en: str = ""
    mechanism_ar: str = ""
    mechanism_en: str = ""
    source: str = "rule"

    @property
    def rank(self) -> int:
        return SEVERITY_ORDER.get(self.severity, 0)

    def as_dict(self) -> dict:
        d = asdict(self)
        d["severity_ar"] = SEVERITY_AR.get(self.severity, self.severity)
        return d

    def line_ar(self) -> str:
        drugs = " + ".join(self.drugs)
        base = f"[{SEVERITY_AR.get(self.severity, self.severity)}] {drugs}: {self.message_ar}"
        if self.mechanism_ar:
            base += f" — الآلية: {self.mechanism_ar}"
        if self.management_ar:
            base += f" — التوصية: {self.management_ar}"
        return base

    def line_en(self) -> str:
        drugs = " + ".join(self.drugs)
        base = f"[{self.severity}] {drugs}: {self.message_en}"
        if self.mechanism_en:
            base += f" - mechanism: {self.mechanism_en}"
        if self.management_en:
            base += f" - action: {self.management_en}"
        return base


@dataclass
class SafetyReport:
    normalized: list[dict]
    unknown: list[str]
    crcl_ml_min: float | None
    findings: list[Finding]
    patient: Patient
    prescription: list[str]

    @property
    def max_severity(self) -> str:
        if not self.findings:
            return "none"
        return max(self.findings, key=lambda f: f.rank).severity

    @property
    def clinical_max_severity(self) -> str:
        """Highest severity excluding counselling-only findings (food, TDM, name)."""
        clinical = [f for f in self.findings if f.category not in ("food", "tdm", "name")]
        if not clinical:
            return "none"
        return max(clinical, key=lambda f: f.rank).severity

    def by_category(self) -> dict[str, list[Finding]]:
        out: dict[str, list[Finding]] = {}
        for f in self.findings:
            out.setdefault(f.category, []).append(f)
        return out

    def counts(self) -> dict[str, int]:
        c = {k: 0 for k in SEVERITY_ORDER}
        for f in self.findings:
            c[f.severity] = c.get(f.severity, 0) + 1
        return c

    def to_engine_block(self, language: str = "ar", max_lines: int = 60) -> str:
        """Markdown block injected into the PHARMACIST prompt (source of truth)."""
        lines: list[str] = []
        if self.crcl_ml_min is not None:
            lines.append(f"CrCl (Cockcroft-Gault) = {self.crcl_ml_min:.0f} mL/min")
        if self.unknown:
            lines.append(("أدوية غير معروفة في القاعدة: " if language == "ar" else "Drugs not found in KB: ") + ", ".join(self.unknown))
        ordered = sorted(self.findings, key=lambda f: -f.rank)
        if not ordered:
            lines.append("لا توجد تحذيرات من المحرك." if language == "ar" else "No engine findings.")
        for f in ordered[:max_lines]:
            lines.append(f.line_ar() if language == "ar" else f.line_en())
        return "\n".join(f"- {x}" if not x.startswith("-") else x for x in lines)

    def to_dict(self) -> dict:
        return {
            "normalized": self.normalized,
            "unknown": self.unknown,
            "crcl_ml_min": self.crcl_ml_min,
            "max_severity": self.max_severity,
            "counts": self.counts(),
            "findings": [f.as_dict() for f in self.findings],
        }


# ---------------------------------------------------------------------------
class MedSafetyEngine:
    def __init__(self, kb: DrugKB | None = None) -> None:
        self.kb = kb or DrugKB()

    # -- helpers ------------------------------------------------------------
    @staticmethod
    def cockcroft_gault(age: float, weight_kg: float, scr_mg_dl: float, sex: str) -> float:
        crcl = ((140 - age) * weight_kg) / (72 * scr_mg_dl)
        return crcl * (0.85 if sex.lower().startswith("f") else 1.0)

    def _tags_of(self, generics: Iterable[str]) -> set[str]:
        out: set[str] = set()
        for g in generics:
            out |= self.kb.tags(g)
        return out

    @staticmethod
    def _selector_match(selector: str, generic: str, kb: DrugKB) -> bool:
        if selector.startswith("tag:"):
            return selector[4:] in kb.tags(generic)
        if selector.startswith("drug:"):
            return generic == selector[5:]
        if selector.startswith("cls:"):
            return kb.drug_class(generic) == selector[4:]
        return False

    # -- main ---------------------------------------------------------------
    def check(self, patient: Patient, prescription: list[str]) -> SafetyReport:
        kb = self.kb
        rx_matches: list[DrugMatch] = [kb.normalize(x) for x in prescription]
        cur_matches: list[DrugMatch] = [kb.normalize(x) for x in patient.current_meds]

        rx = [m.generic for m in rx_matches if m.generic]
        cur = [m.generic for m in cur_matches if m.generic]
        unknown = [m.query for m in rx_matches + cur_matches if not m.generic]
        all_drugs = list(dict.fromkeys(rx + cur))

        findings: list[Finding] = []

        # 1. unmatched names -------------------------------------------------
        for m in rx_matches + cur_matches:
            if not m.generic and m.query.strip():
                findings.append(Finding(
                    "name", "info", [m.query],
                    "الاسم غير موجود في قاعدة البيانات؛ تحقق من الإملاء أو استخدم الاسم العلمي.",
                    "Name not found in the knowledge base; check spelling or use the generic name.",
                    "إذا كان الاسم تجارياً محلياً، أضفه إلى قاموس الأسماء.",
                    "If it is a local brand, add it to the brand dictionary.",
                    source="kb"))

        # 2. pairwise DDI ----------------------------------------------------
        for i, a in enumerate(all_drugs):
            for b in all_drugs[i + 1:]:
                rec = kb.lookup(a, b)
                if rec and SEVERITY_ORDER.get(rec["severity"], 0) >= 1:
                    findings.append(Finding(
                        "ddi", rec["severity"], [a, b],
                        "تداخل دوائي مرصود في قاعدة البيانات.",
                        "Drug-drug interaction detected in the database.",
                        rec.get("management_ar", ""), rec.get("management_en", ""),
                        rec.get("mechanism_ar", ""), rec.get("mechanism_en", ""),
                        source=rec.get("source", "kb")))

        # 3. duplication -----------------------------------------------------
        by_class: dict[str, list[str]] = {}
        for g in rx + cur:
            cls = kb.drug_class(g)
            if cls in DUPLICATE_CLASSES:
                by_class.setdefault(cls, []).append(g)
        for cls, members in by_class.items():
            uniq = list(dict.fromkeys(members))
            if len(uniq) >= 2:
                ar, en = DUPLICATE_CLASSES[cls]
                findings.append(Finding(
                    "duplication", "moderate", uniq,
                    f"تكرار علاجي في نفس الفئة ({ar}) دون مبرر واضح.",
                    f"Therapeutic duplication within {en} without a clear indication.",
                    "اختر دواءً واحداً من الفئة واذكر المبرر إن كان هناك سبب للجمع.",
                    "Keep one agent from the class unless combination is specifically indicated.",
                    source="rule"))

        tags = self._tags_of(all_drugs)
        conds = patient.condition_keys()

        # 4. cumulative QT ---------------------------------------------------
        qt_known = [g for g in all_drugs if "qt_known" in kb.tags(g)]
        qt_possible = [g for g in all_drugs if "qt_possible" in kb.tags(g)]
        qt_risk = []
        if len(qt_known) >= 2:
            qt_risk = qt_known
            findings.append(Finding(
                "qt", "major", qt_known,
                "دواءان أو أكثر من المعروف أنها تطيل QT معاً: خطر رجفان بطيني (Torsades).",
                "Two or more known QT-prolonging drugs together: risk of torsades de pointes.",
                "افحص ECG وبوتاسيوم وماغنيسيوم قبل الاستمرار؛ تجنب الجمع إن أمكن.",
                "Check ECG, potassium and magnesium before continuing; avoid the combination if possible.",
                source="rule"))
        elif qt_known and qt_possible:
            qt_risk = qt_known + qt_possible
            findings.append(Finding(
                "qt", "moderate", qt_known + qt_possible,
                "دواء معروف بإطالة QT مع آخر قد يطيله: راقب ECG والشوارد.",
                "One known QT-prolonging drug with another possible contributor: monitor ECG and electrolytes.",
                "افحص ECG، وعالج نقص البوتاسيوم/الماغنيسيوم.",
                "Obtain ECG; correct hypokalaemia/hypomagnesaemia.",
                source="rule"))
        elif len(qt_possible) >= 3:
            qt_risk = qt_possible
            findings.append(Finding(
                "qt", "moderate", qt_possible,
                "تراكم عدة أدوية قد تطيل QT.",
                "Cumulative use of several possible QT-prolonging drugs.",
                "افحص ECG وأعد النظر في ضرورة كل دواء.",
                "Obtain ECG and reassess the need for each drug.",
                source="rule"))
        if qt_risk:
            modifiers = []
            if patient.sex.lower().startswith("f"):
                modifiers.append(("أنثى", "female"))
            if patient.age >= 65:
                modifiers.append(("عمر ≥65", "age >=65"))
            if "long_qt" in conds:
                modifiers.append(("متلازمة QT الطويلة", "long-QT syndrome"))
            if "heart_failure" in conds:
                modifiers.append(("فشل القلب", "heart failure"))
            if modifiers:
                ar = "، ".join(m[0] for m in modifiers)
                en = ", ".join(m[1] for m in modifiers)
                findings.append(Finding(
                    "qt", "moderate", qt_risk,
                    f"عوامل خطر إضافية لتورساد: {ar}.",
                    f"Additional torsades risk factors: {en}.",
                    "قلل الأدوية المطيلة، صحح الشوارد، وراقب ECG.",
                    "Minimise QT drugs, correct electrolytes, monitor ECG.",
                    source="rule"))

        # 5. serotonin -------------------------------------------------------
        serotonergic = [g for g in all_drugs if "serotonergic" in kb.tags(g)]
        sero_weak = [g for g in all_drugs if "serotonergic_weak" in kb.tags(g)]
        maois = [g for g in all_drugs if "maoi" in kb.tags(g)]
        if maois and (serotonergic or sero_weak):
            others = [g for g in serotonergic + sero_weak if g not in maois]
            if others:
                findings.append(Finding(
                    "serotonin", "contraindicated", maois + others,
                    "مثبط MAO مع دواء سيروتونيني: خطر متلازمة السيروتونين القاتلة.",
                    "MAOI with a serotonergic drug: risk of fatal serotonin syndrome.",
                    "ممنوع الجمع؛ يجب غسل دوائي 2-5 أسابيع حسب الدواء.",
                    "Contraindicated; observe a 2-5 week washout depending on the drug.",
                    source="rule"))
        elif len(set(serotonergic)) >= 2:
            findings.append(Finding(
                "serotonin", "major", sorted(set(serotonergic)),
                "دواءان سيروتونينيان أو أكثر: خطر متلازمة السيروتونين (هياج، رجفان، حمى).",
                "Two or more serotonergic drugs: serotonin syndrome risk (agitation, clonus, fever).",
                "راقب الأعراض، واخفض الجرعات، واشرح للمريض علامات التحذير.",
                "Monitor symptoms, minimise doses, counsel on warning signs.",
                source="rule"))
        elif serotonergic and sero_weak:
            findings.append(Finding(
                "serotonin", "moderate", sorted(set(serotonergic + sero_weak)),
                "دواء سيروتونيني مع دواء قد يزيد السيروتونين: راقب الأعراض.",
                "A serotonergic drug plus a possible contributor: monitor for serotonin toxicity.",
                "اشرح للمريض علامات التحذير (رجفان، تعرق، حمى).",
                "Counsel on warning signs (clonus, sweating, fever).",
                source="rule"))

        # 6. CNS depression --------------------------------------------------
        cns = [g for g in all_drugs if "cns_depressant" in kb.tags(g)]
        if len(set(cns)) >= 2:
            sev = "major" if ("opioid" in tags and "benzodiazepine" in tags) else "moderate"
            findings.append(Finding(
                "cns", sev, sorted(set(cns)),
                "تثبيط مركزي تراكمي: خطر تثبيط تنفسي وهبوط وعي، خصوصاً مع الأفيونات والبنزوديازيبينات.",
                "Additive CNS depression: respiratory depression and sedation risk, especially opioid + benzodiazepine.",
                "استخدم أقل جرعة فعالة، واشرح للمريض تجنب الكحول وعدم القيادة.",
                "Use the lowest effective dose; advise avoiding alcohol and driving.",
                source="rule"))

        # 7. bleeding --------------------------------------------------------
        anticoag = [g for g in all_drugs if "anticoagulant" in kb.tags(g)]
        antiplat = [g for g in all_drugs if "antiplatelet" in kb.tags(g)]
        nsaids = [g for g in all_drugs if "nsaid" in kb.tags(g) or "nsaid_aspirin" in kb.tags(g)]
        ssris = [g for g in all_drugs if "ssri" in kb.tags(g) or "snri" in kb.tags(g)]
        if len(anticoag) >= 2:
            findings.append(Finding(
                "bleeding", "major", sorted(set(anticoag)),
                "مضادا تخثر معاً: خطر نزيف شديد إلا إذا كان هناك مبرر ومراقبة متخصصة.",
                "Two anticoagulants: major bleeding risk unless specifically indicated and monitored.",
                "تأكد من وجود مبرر واضح (مثل جسر دوائي) وحدد مدة الجمع.",
                "Confirm a clear indication (e.g. bridging) and limit duration.",
                source="rule"))
        if anticoag and (antiplat or nsaids):
            partners = sorted(set(antiplat + nsaids))
            findings.append(Finding(
                "bleeding", "major", sorted(set(anticoag)) + partners,
                "مضاد تخثر مع مضاد صفائح أو مضاد التهاب: خطر نزيف هضمي/دموي مرتفع.",
                "Anticoagulant with an antiplatelet or NSAID: high GI/bleeding risk.",
                "أضف حماية معدة (PPI)، وقلل المدة، وراقب علامات النزيف.",
                "Add PPI cover, limit duration, monitor for bleeding.",
                source="rule"))
        elif anticoag and ssris:
            findings.append(Finding(
                "bleeding", "moderate", sorted(set(anticoag + ssris)),
                "مضاد تخثر مع SSRI/SNRI: يزيد خطر النزيف الهضمي.",
                "Anticoagulant with an SSRI/SNRI: increased GI bleeding risk.",
                "فكر في PPI، واشرح علامات النزيف.",
                "Consider a PPI and counsel on bleeding signs.",
                source="rule"))
        elif len(set(antiplat)) >= 2:
            findings.append(Finding(
                "bleeding", "info", sorted(set(antiplat)),
                "مضادا صفائح معاً: مقبول فقط بعد متلازمة إكليلية حادة/دعامة ومدة محددة.",
                "Dual antiplatelet therapy: appropriate only after ACS/stent and for a defined duration.",
                "حدد مدة العلاج المزدوج ومتى يتحول إلى أحادي.",
                "State the DAPT duration and when to drop to single therapy.",
                source="rule"))

        # 8. hyperkalaemia ---------------------------------------------------
        k_raise = [g for g in all_drugs if "k_raising" in kb.tags(g)]
        raas = [g for g in all_drugs if "raas" in kb.tags(g)]
        if len(set(k_raise)) >= 2 or (k_raise and raas):
            combo = sorted(set(k_raise + raas))
            sev = "major" if len(set(k_raise)) >= 2 and raas else "moderate"
            findings.append(Finding(
                "potassium", sev, combo,
                "أدوية ترفع البوتاسيوم معاً: خطر فرط بوتاسيوم واضطراب نظم.",
                "Potassium-raising drugs together: hyperkalaemia and arrhythmia risk.",
                "افحص K⁺ والكرياتينين بعد 3-7 أيام من البدء أو تعديل الجرعة.",
                "Check K+ and creatinine 3-7 days after starting or changing the dose.",
                source="rule"))
        if "hyperkalemia" in conds and (k_raise or raas):
            findings.append(Finding(
                "potassium", "major", sorted(set(k_raise + raas)),
                "المريض لديه فرط بوتاسيوم سابق: تجنب أي دواء رافع للبوتاسيوم.",
                "Patient has prior hyperkalaemia: avoid any potassium-raising drug.",
                "اختر بديلاً أو راقب البوتاسيوم يومياً.",
                "Choose an alternative or monitor potassium daily.",
                source="rule"))

        # 9. nephrotoxic combinations ---------------------------------------
        nephro = [g for g in all_drugs if "nephrotoxic" in kb.tags(g)]
        diuretics = [g for g in all_drugs if "diuretic" in kb.tags(g)]
        if nsaids and raas and diuretics:
            findings.append(Finding(
                "nephrotoxicity", "major", sorted(set(nsaids + raas + diuretics)),
                "الثلاثي الخطير (NSAID + مثبط RAAS + مدر): فشل كلوي حاد.",
                "Triple whammy (NSAID + RAAS blocker + diuretic): acute kidney injury.",
                "تجنب الجمع أو أوقف NSAID واستخدم بديلاً، وراقب الكرياتينين.",
                "Avoid the combination or stop the NSAID; monitor creatinine.",
                source="rule"))
        if len(set(nephro)) >= 2:
            findings.append(Finding(
                "nephrotoxicity", "major", sorted(set(nephro)),
                "دواءان سامان للكلى معاً: تآزر في الأذية الكلوية.",
                "Two nephrotoxic drugs together: additive kidney injury.",
                "راقب الكرياتينين والبول اليومي، وحافظ على الإماهة.",
                "Monitor creatinine and urine output; maintain hydration.",
                source="rule"))
        if nsaids and "lithium" in all_drugs:
            findings.append(Finding(
                "nephrotoxicity", "major", ["lithium"] + sorted(set(nsaids)),
                "مضاد التهاب مع الليثيوم: يقلل إطراحه ويرفع مستواه.",
                "NSAID with lithium: reduced clearance and lithium toxicity.",
                "تجنب أو راقب مستوى الليثيوم.",
                "Avoid or monitor the lithium level.",
                source="rule"))

        # 10. hepatotoxic combinations --------------------------------------
        hepato = [g for g in all_drugs if "hepatotoxic" in kb.tags(g)]
        if len(set(hepato)) >= 2:
            findings.append(Finding(
                "hepatotoxicity", "moderate", sorted(set(hepato)),
                "أكثر من دواء سام للكبد: راقب وظائف الكبد.",
                "More than one hepatotoxic drug: monitor liver function.",
                "افحص ALT/AST/Bilirubin قبل وبعد 2-4 أسابيع.",
                "Check ALT/AST/bilirubin at baseline and 2-4 weeks.",
                source="rule"))
        if "paracetamol" in all_drugs and "alcohol_use" in conds:
            findings.append(Finding(
                "hepatotoxicity", "moderate", ["paracetamol"],
                "استخدام كحول مزمن مع الباراسيتامول: خطر سمية كبدية بجرعات أقل.",
                "Chronic alcohol with paracetamol: hepatotoxicity at lower doses.",
                "لا تتجاوز 2 غ/يوم.",
                "Do not exceed 2 g/day.",
                source="rule"))

        # 11. renal dose adjustment -----------------------------------------
        crcl = None
        if patient.serum_creatinine_mg_dl and patient.weight_kg and patient.age:
            crcl = self.cockcroft_gault(patient.age, patient.weight_kg,
                                        patient.serum_creatinine_mg_dl, patient.sex)
        if crcl is not None:
            for g in rx:
                rules = RENAL_RULES.get(g)
                if not rules and ("nsaid" in kb.tags(g) or "nsaid_aspirin" in kb.tags(g)):
                    rules = [NSAID_RENAL]
                if not rules:
                    continue
                for below, sev, ar, en in sorted(rules, key=lambda r: r[0]):
                    if crcl < below:
                        findings.append(Finding(
                            "renal", sev, [g],
                            f"تصفية الكرياتينين {crcl:.0f} مل/دقيقة: {ar}",
                            f"CrCl {crcl:.0f} mL/min: {en}",
                            "أعد حساب الجرعة واختر بديلاً آمناً إن لزم.",
                            "Recalculate the dose and choose a safer alternative if needed.",
                            source="rule"))
                        break

        # 12. hepatic impairment --------------------------------------------
        if "liver_disease" in conds:
            for g in rx:
                if "hepatotoxic" in kb.tags(g):
                    findings.append(Finding(
                        "hepatic", "moderate", [g],
                        "مرض كبدي مع دواء سام للكبد: خفض الجرعة أو تجنبه.",
                        "Hepatic disease with a hepatotoxic drug: reduce the dose or avoid.",
                        "استخدم Child-Pugh لتعديل الجرعة.",
                        "Use Child-Pugh to adjust the dose.",
                        source="rule"))

        # 13. pregnancy (all drugs: current + prescribed) -------------------
        if patient.pregnant:
            for g in all_drugs:
                rule = PREGNANCY_RULES.get(g)
                if not rule:
                    if "acei" in kb.tags(g) or "arb" in kb.tags(g):
                        rule = PREGNANCY_RULES["_raas"]
                    elif "tetracycline" in kb.tags(g):
                        rule = PREGNANCY_RULES["_tetracycline"]
                    elif "nsaid" in kb.tags(g) or "nsaid_aspirin" in kb.tags(g):
                        rule = PREGNANCY_RULES["_nsaid_20w"]
                    elif "fluoroquinolone" in kb.tags(g):
                        rule = PREGNANCY_RULES["_fluoroquinolone"]
                    elif "statin" in kb.tags(g):
                        rule = PREGNANCY_RULES["_statin"]
                    elif "benzodiazepine" in kb.tags(g):
                        rule = PREGNANCY_RULES["_benzodiazepine"]
                if rule:
                    sev, ar, en = rule
                    findings.append(Finding(
                        "pregnancy", sev, [g],
                        f"الحمل: {ar}",
                        f"Pregnancy: {en}",
                        "راجع بدائل آمنة للحمل مع مرجع متخصص.",
                        "Review pregnancy-safe alternatives with a specialist reference.",
                        source="rule"))

        # 14. lactation ------------------------------------------------------
        if patient.lactating:
            for g in all_drugs:
                rule = LACTATION_RULES.get(g)
                if rule:
                    sev, ar, en = rule
                    findings.append(Finding(
                        "lactation", sev, [g],
                        f"الرضاعة: {ar}",
                        f"Lactation: {en}",
                        "تحقق من LactMed واختر بديلاً أو أوقف الرضاعة مؤقتاً.",
                        "Check LactMed; choose an alternative or interrupt breastfeeding.",
                        source="rule"))

        # 15. paediatrics ----------------------------------------------------
        if patient.age < 18:
            for g in rx:
                rule = PEDIATRIC_RULES.get(g)
                if rule:
                    below, sev, ar, en = rule
                    if patient.age < below:
                        findings.append(Finding(
                            "pediatric", sev, [g],
                            f"عمر {patient.age:g} سنة: {ar}",
                            f"Age {patient.age:g} y: {en}",
                            "اختر دواءً وتركيبة مناسبة للعمر والوزن.",
                            "Choose an age-appropriate drug and formulation.",
                            source="rule"))

        # 16. elderly --------------------------------------------------------
        if patient.age >= 65:
            for g in rx:
                if g in BEERS_SPECIFIC:
                    sev, ar, en = BEERS_SPECIFIC[g]
                    findings.append(Finding(
                        "elderly", sev, [g], f"كبار السن: {ar}", f"Elderly: {en}",
                        "أعد تقييم الفائدة مقابل الخطر وفكر في بديل.",
                        "Reassess benefit vs risk and consider an alternative.",
                        source="beers_2023"))
                elif "beers_avoid" in kb.tags(g):
                    sev, ar, en = BEERS_GENERIC_MSG
                    findings.append(Finding(
                        "elderly", sev, [g], f"كبار السن: {ar}", f"Elderly: {en}",
                        "فكر في بديل أقل تخديراً/مضاداً للكولين.",
                        "Consider a less sedating / less anticholinergic alternative.",
                        source="beers_2023"))
            acb_total = sum(kb.acb(g) for g in all_drugs)
            if acb_total >= 3:
                contributors = [g for g in all_drugs if kb.acb(g) > 0]
                findings.append(Finding(
                    "elderly", "major" if acb_total >= 5 else "moderate", contributors,
                    f"العبء المضاد للكولين التراكمي = {acb_total}: خطر هذيان وسقوط وتدهور إدراكي.",
                    f"Cumulative anticholinergic burden = {acb_total}: delirium, falls, cognitive decline.",
                    "قلل عدد الأدوية المضادة للكولين واختر بدائل.",
                    "Reduce the number of anticholinergic drugs; choose alternatives.",
                    source="acb"))

        # 17. allergy --------------------------------------------------------
        allergy_blob = " | ".join(patient.allergies)
        if allergy_blob.strip():
            from .arabic import contains_any
            for group, syns in ALLERGY_GROUPS.items():
                if not contains_any(allergy_blob, syns):
                    continue
                # direct match on the group's own drugs (tag or exact generic)
                direct: set[str] = set()
                for g in rx + cur:
                    if g == group or group in kb.tags(g):
                        direct.add(g)
                        findings.append(Finding(
                            "allergy", "contraindicated", [g],
                            f"المريض لديه حساسية مسجلة لهذا الدواء ({group}).",
                            f"Documented allergy to this drug ({group}).",
                            "أوقف الدواء واختر من فئة مختلفة تماماً.",
                            "Stop the drug and choose a structurally different class.",
                            source="allergy"))
                # cross-reactivity only for drugs that did not already match directly
                for selector, sev, ar, en in ALLERGY_CROSS.get(group, []):
                    for g in rx:
                        if g in direct:
                            continue
                        if self._selector_match(selector, g, kb):
                            findings.append(Finding(
                                "allergy", sev, [g],
                                f"حساسية {group}: {ar}",
                                f"{group} allergy: {en}",
                                "وثّق نوع التفاعل (تأق؟ طفح؟) قبل القرار.",
                                "Document the reaction type (anaphylaxis? rash?) before deciding.",
                                source="allergy"))

        # 18. drug-disease ---------------------------------------------------
        for cond, selector, sev, ar, en in DISEASE_RULES:
            if cond not in conds:
                continue
            for g in rx:
                if self._selector_match(selector, g, kb):
                    findings.append(Finding(
                        "disease", sev, [g],
                        f"في وجود {cond}: {ar}",
                        f"With {cond}: {en}",
                        "اختر بديلاً أو غيّر الخطة العلاجية.",
                        "Choose an alternative or change the plan.",
                        source="rule"))

        # 19. food -----------------------------------------------------------
        for drug_set, food_key, sev, food_ar, food_en, ar, en in FOOD_RULES:
            hit = [g for g in rx if g in drug_set]
            if hit:
                findings.append(Finding(
                    "food", sev, hit,
                    f"تداخل مع {food_ar}: {ar}",
                    f"Interaction with {food_en}: {en}",
                    "انصح المريض بذلك كتابياً.",
                    "Counsel the patient in writing.",
                    source="rule"))

        # 20. TDM ------------------------------------------------------------
        for g in rx:
            if "tdm" in kb.tags(g) and g in TDM_TARGETS:
                target_ar, target_en = TDM_TARGETS[g]
                findings.append(Finding(
                    "tdm", "info", [g],
                    f"يحتاج مراقبة دوائية. الهدف: {target_ar}",
                    f"Therapeutic drug monitoring required. Target: {target_en}",
                    "حدد موعد سحب العينة ووثّق المستوى.",
                    "Schedule sampling and document the level.",
                    source="rule"))

        # Exact duplicates can arise when a direct allergy match and a
        # cross-reactivity rule fire for the same drug; keep one copy so the
        # safety penalty is not double-counted.
        unique: dict[tuple, Finding] = {}
        for f in findings:
            key = (f.category, f.severity, tuple(sorted(f.drugs)), f.message_ar)
            unique.setdefault(key, f)
        findings = list(unique.values())

        normalized = [{"query": m.query, "generic": m.generic, "method": m.method,
                       "confidence": round(m.confidence, 2)} for m in rx_matches + cur_matches]
        findings.sort(key=lambda f: -f.rank)
        return SafetyReport(normalized=normalized, unknown=unknown, crcl_ml_min=crcl,
                            findings=findings, patient=patient, prescription=list(prescription))
