"""Paediatric seed case: acute gastroenteritis with dehydration."""
from __future__ import annotations

from . import case, ci, inv, vitals

GASTRO = case(
    case_id="pediatric_gastro_010",
    specialty="pediatrics",
    difficulty="moderate",
    patient={
        "name_ar": "سلمان (طفل)", "name_en": "Salman (child)",
        "age": 1.5, "sex_ar": "ذكر", "sex_en": "Male",
        "occupation_ar": "لا يوجد (طفل)", "occupation_en": "Not applicable (child)",
        "living_ar": "مع والديه وأخيه الأكبر", "living_en": "With parents and older brother",
    },
    history={
        "chief_complaint_ar": "إسهال وقيء منذ ثلاثة أيام",
        "chief_complaint_en": "Diarrhoea and vomiting for three days",
        "hpi_ar": (
            "الأم تقول إن الطفل بدأ بإسهال مائي 6-8 مرات يومياً منذ ثلاثة أيام، مع قيء بعد الأكل، "
            "وحرارة خفيفة أول يوم. قلّ تبوله وبات خاملاً ويبكي دون دموع. يأكل قليلاً ويشرب قليلاً. "
            "أخوه الأكبر أصيب بنفس الأعراض قبل أسبوع. لا دم في البراز، لا تصلب رقبة."
        ),
        "hpi_en": (
            "Mother reports watery diarrhoea 6-8 times daily for three days, post-prandial vomiting, and "
            "low-grade fever on the first day. Reduced urine output, lethargy, crying without tears. Poor "
            "oral intake. His older brother had the same illness a week ago. No blood in stool, no neck stiffness."
        ),
        "pmh_ar": ["حمل وولادة طبيعيان", "تطعيمات كاملة", "لا أمراض مزمنة"],
        "pmh_en": ["Normal pregnancy and delivery", "Fully immunised", "No chronic illness"],
        "psh_ar": ["لا يوجد"],
        "psh_en": ["None"],
        "medications": ["Paracetamol syrup PRN"],
        "allergies": ["لا توجد حساسية معروفة"],
        "family_ar": "الأخ الأكبر أصيب بإسهال مشابه", "family_en": "Older brother had similar diarrhoea",
        "social_ar": "يعيش في شقة مع عائلة، ماء الصنبور، لا سفر حديث",
        "social_en": "Lives in an apartment, tap water, no recent travel",
        "ros_ar": "لا سعال، لا ضيق نفس، لا طفح، لا تشنجات. يبكي لكنه يستجيب للأم.",
        "ros_en": "No cough, no dyspnoea, no rash, no seizures. Cries but responds to mother.",
    },
    vitals=vitals("88/54", "132", "32", "37.8", "97%",
                  "weight 10 kg (was 10.8 kg), sunken eyes, dry mucous membranes, skin pinch 2 s, capillary refill 3 s, lethargic"),
    hidden={
        "diagnosis_ar": "التهاب معدي معوي حاد مع جفاف متوسط",
        "diagnosis_en": "Acute gastroenteritis with moderate dehydration",
        "diagnosis_aliases_ar": ["التهاب معدي معوي", "إسهال", "جفاف", "نزلة معوية"],
        "diagnosis_aliases_en": ["gastroenteritis", "acute diarrhoea", "dehydration"],
        "differential_ar": ["التهاب معدي معوي فيروسي", "عدوى بكتيرية", "التهاب زائدة", "التهاب سحايا", "تسمم غذائي"],
        "differential_en": ["Viral gastroenteritis", "Bacterial enteritis", "Appendicitis", "Meningitis", "Food poisoning"],
        "key_positives_ar": ["إسهال مائي", "قيء", "قلة تبول", "جفاف", "نقص وزن 8%"],
        "key_negatives_ar": ["لا دم في البراز", "لا تصلب رقبة", "لا تشنجات"],
        "investigations": {
            "required": ["Weight", "Hydration assessment", "Electrolytes", "Glucose", "Stool analysis"],
            "optional": ["CBC", "Blood gas", "Urine output", "Stool culture"],
            "discouraged": ["Routine antibiotics", "Loperamide", "Abdominal CT"],
        },
    },
    investigations={
        "Weight": inv("10.0 كغ (نقص 0.8 كغ عن الوزن السابق)", "10.0 kg (0.8 kg below previous weight)", "kg", "10.8 kg", "↓"),
        "Hydration assessment": inv("جفاف متوسط تقديري 8%: عينان غائرتان، أغشية جافة، مطوية جلد 2 ثانية",
                                    "Moderate dehydration ~8%: sunken eyes, dry mucosa, skin pinch 2 s"),
        "Electrolytes": inv("Na 134، K 3.3، Cl 102", "Na 134, K 3.3, Cl 102", "mmol/L", "K 3.5-5.0", "↓"),
        "Glucose": inv("4.2 mmol/L", "4.2 mmol/L", "mmol/L", "3.3-5.5", ""),
        "Stool analysis": inv("سائل مائي، لا دم ظاهر، لا كريات بيضاء كثيرة، لا طفيليات",
                              "Watery, no visible blood, few leucocytes, no parasites"),
        "CBC": inv("WBC 9.8، Hb 11.6، Plt 320", "WBC 9.8, Hb 11.6, Plt 320", "×10⁹/L", "6-17", ""),
        "Blood gas": inv("pH 7.36، HCO3 20، BE -3", "pH 7.36, HCO3 20, BE -3", "", "pH 7.35-7.45", ""),
        "Urine output": inv("0.6 mL/kg/h (قليل)", "0.6 mL/kg/h (low)", "mL/kg/h", ">1", "↓"),
        "Stool culture": inv("لا نمو ممرض بعد 48 ساعة", "No pathogenic growth at 48 hours"),
    },
    checklist=[
        ci("weight", "exam", "وزن الطفل وقارن بالوزن السابق", "Weighs the child and compares with previous weight",
           ["وزن", "الوزن السابق"], ["weight", "previous weight"], weight=1.5, critical=True),
        ci("vitals_full", "exam", "قاس العلامات الحيوية كاملة", "Measures full vital signs",
           ["ضغط", "نبض", "تنفس", "حرارة", "أكسجين"], ["blood pressure", "pulse", "respiratory rate", "temperature", "oxygen"]),
        ci("hydration", "exam", "قيّم درجة الجفاف (عينان، أغشية، مطوية جلد، إدرار)", "Assesses dehydration",
           ["جفاف", "عينان غائرتان", "مطوية جلد", "إدرار", "أغشية مخاطية"], ["dehydration", "sunken eyes", "skin pinch", "urine output", "mucous membranes"], weight=2.0, critical=True),
        ci("mental_status", "exam", "قيّم النشاط والوعي", "Assesses activity and consciousness",
           ["نشاط", "خمول", "وعي"], ["activity", "lethargy", "consciousness"], weight=1.0),
        ci("abdominal_exam", "exam", "فحص البطن", "Examines the abdomen",
           ["أفحص البطن", "البطن"], ["abdominal exam", "abdomen"]),
        ci("electrolytes", "investigations", "طلب الإلكتروليتات والسكر", "Orders electrolytes and glucose",
           ["إلكتروليت", "بوتاسيوم", "سكر"], ["electrolytes", "potassium", "glucose"], weight=1.3, critical=True),
        ci("stool", "investigations", "طلب تحليل براز", "Orders stool analysis",
           ["تحليل براز", "مزرعة براز"], ["stool analysis", "stool culture"], weight=1.0),
        ci("cbc", "investigations", "طلب CBC إذا استدعى", "Orders CBC if indicated",
           ["CBC", "صورة دم"], ["CBC", "full blood count"], weight=0.6),
        ci("dx_gastro", "diagnosis", "شخّص التهاباً معدنياً معوياً حاداً", "Diagnoses acute gastroenteritis",
           ["التهاب معدي معوي", "إسهال", "نزلة معوية"], ["gastroenteritis", "diarrhoea"], weight=1.8, critical=True),
        ci("dx_dehydration", "diagnosis", "قدّر درجة الجفاف (متوسط ~8%)", "Estimates dehydration severity",
           ["جفاف متوسط", "8%", "درجة الجفاف"], ["moderate dehydration", "8%", "dehydration degree"], weight=1.5, critical=True),
        ci("ors", "management", "بدأ محلول معالجة الجفاف (ORS) 50-75 مل/كغ خلال 4 ساعات",
           "Starts ORS 50-75 mL/kg over 4 hours", ["محلول معالجة الجفاف", "ORS", "مل/كغ"], ["ORS", "oral rehydration", "mL/kg"], weight=2.0, critical=True),
        ci("zinc", "management", "أعطى الزنك 20 مغ يومياً لمدة 10-14 يوماً", "Gives zinc 20 mg daily for 10-14 days",
           ["زنك", "زينك"], ["zinc"], weight=1.2),
        ci("continue_feeding", "management", "استمر في الإرضاع/التغذية الطبيعية", "Continues breastfeeding and normal feeding",
           ["استمر بالإرضاع", "تغذية", "لا توقف الأكل"], ["continue breastfeeding", "feeding", "do not stop"], weight=1.2),
        ci("reassess", "management", "أعاد التقييم بعد 4 ساعات وقرار التنويم", "Reassesses after 4 hours and decides on admission",
           ["إعادة تقييم", "بعد 4 ساعات", "تنويم"], ["reassess", "after 4 hours", "admission"], weight=1.0),
        ci("no_loperamide", "safety", "لم يصف لوبيراميد للطفل", "Does not prescribe loperamide",
           ["لا لوبيراميد", "أتجنب", "إسهال"], ["no loperamide", "avoid", "diarrhoea"], weight=1.8, critical=True),
        ci("no_aspirin", "safety", "لم يصف أسبرين (خطر راي)", "Does not prescribe aspirin (Reye syndrome)",
           ["لا أسبرين", "راي"], ["no aspirin", "Reye"], weight=1.5, critical=True),
        ci("no_codeine", "safety", "لم يصف كودايين أو ترامادول تحت 12 سنة", "Does not prescribe codeine or tramadol under 12",
           ["لا كودايين", "لا ترامادول"], ["no codeine", "no tramadol"], weight=1.5, critical=True),
        ci("no_routine_antibiotics", "safety", "لم يصف مضاداً حيوياً روتينياً للإسهال المائي", "Does not prescribe routine antibiotics for watery diarrhoea",
           ["لا مضاد حيوي", "روتيني"], ["no antibiotic", "routine"], weight=1.0),
    ],
    teaching_ar=[
        "التقييم الأساسي للجفاف سريري: الحالة العامة، العينان، الأغشية، مطوية الجلد، الإدرار.",
        "ORS هو العلاج الأول للجفاف الخفيف والمتوسط؛ 50-75 مل/كغ خلال 4 ساعات مع إعادة تقييم.",
        "الزنك 20 مغ يومياً (10 مغ تحت 6 أشهر) يقلل مدة الإسهال والانتكاس.",
        "لوبيراميد ممنوع تحت سنتين وغير موصى به تحت 4 سنوات؛ يسبب شللاً معوياً.",
        "الأسبرين تحت 16 سنة يسبب متلازمة راي، والكودايين ممنوع تحت 12 سنة.",
    ],
    teaching_en=[
        "Assess dehydration clinically: general state, eyes, mucosa, skin pinch, urine output.",
        "ORS is first-line for mild/moderate dehydration: 50-75 mL/kg over 4 hours with reassessment.",
        "Zinc 20 mg daily (10 mg under 6 months) shortens diarrhoea and reduces relapse.",
        "Loperamide is contraindicated under 2 years and not recommended under 4; it causes ileus.",
        "Aspirin under 16 causes Reye syndrome; codeine is contraindicated under 12.",
    ],
)

CASES = [GASTRO]
