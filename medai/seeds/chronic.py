"""Chronic disease seed case: advanced CKD with NSAID and metformin traps."""
from __future__ import annotations

from . import case, ci, inv, vitals

CKD_NSAID = case(
    case_id="chronic_ckd_011",
    specialty="nephrology",
    difficulty="hard",
    patient={
        "name_ar": "منى العبدلي", "name_en": "Mona Al-Abdali",
        "age": 62, "sex_ar": "أنثى", "sex_en": "Female",
        "occupation_ar": "موظفة إدارية", "occupation_en": "Administrative officer",
        "living_ar": "مع زوجها", "living_en": "With her husband",
    },
    history={
        "chief_complaint_ar": "ألم في الركبة اليمنى منذ أسبوعين",
        "chief_complaint_en": "Right knee pain for two weeks",
        "hpi_ar": (
            "ألم في الركبة اليمنى يزداد مع المشي، دون تورم حاد أو حرارة. تريد مسكناً قوياً لأن "
            "الباراسيتامول لا يكفي. لديها قصور كلوي مزمن متقدم وسكري نوع 2 وارتفاع ضغط. "
            "تشكو من تعب خفيف وفقدان شهية منذ شهر، ولا انتفاخ في الساقين هذه المرة."
        ),
        "hpi_en": (
            "Right knee pain worse on walking, no acute swelling or heat. Wants a stronger painkiller "
            "because paracetamol is insufficient. Known advanced CKD, type 2 diabetes and hypertension. "
            "Mild fatigue and anorexia for a month, no leg swelling this time."
        ),
        "pmh_ar": ["قصور كلوي مزمن درجة 4 (eGFR ~20)", "سكري النوع الثاني منذ 15 سنة", "ارتفاع ضغط الدم",
                   "فرط بوتاسيوم سابق", "خشونة ركبة"],
        "pmh_en": ["CKD stage 4 (eGFR ~20)", "Type 2 diabetes for 15 years", "Hypertension",
                   "Previous hyperkalaemia", "Knee osteoarthritis"],
        "psh_ar": ["لا يوجد"],
        "psh_en": ["None"],
        "medications": ["Metformin 1 g BID", "Lisinopril 20 mg OD", "Furosemide 40 mg OD",
                        "Atorvastatin 20 mg OD", "Calcium carbonate 500 mg TID", "Paracetamol PRN"],
        "allergies": ["لا توجد حساسية معروفة"],
        "family_ar": "أمها كانت على غسيل الكلى",
        "family_en": "Mother was on dialysis",
        "social_ar": "غير مدخنة، لا كحول، قليلة الحركة",
        "social_en": "Non-smoker, no alcohol, sedentary",
        "ros_ar": "لا ألم صدري، لا ضيق نفس، لا قيء، لا إسهال، لا بيلة دموية. حكة جلدية خفيفة. شهية ضعيفة.",
        "ros_en": "No chest pain, no dyspnoea, no vomiting, no diarrhoea, no haematuria. Mild pruritus. Poor appetite.",
    },
    vitals=vitals("158/92", "84", "18", "36.7", "97%", "BMI 27, mild pallor, no leg oedema"),
    hidden={
        "diagnosis_ar": "قصور كلوي مزمن متقدم مع تفاقم وظائف الكلى وخطر الأدوية الكلوية",
        "diagnosis_en": "Advanced CKD with risk of nephrotoxic prescribing",
        "diagnosis_aliases_ar": ["قصور كلوي مزمن", "فشل كلوي", "CKD", "أذية كلوية"],
        "diagnosis_aliases_en": ["chronic kidney disease", "CKD", "renal failure"],
        "differential_ar": ["قصور كلوي مزمن", "أذية كلوية حادة على مزمن", "خشونة ركبة", "اعتلال مفصلي"],
        "differential_en": ["CKD", "Acute-on-chronic kidney injury", "Osteoarthritis", "Inflammatory arthritis"],
        "key_positives_ar": ["eGFR 20", "فرط بوتاسيوم", "حماض استقلابي", "ميتفورمين بجرعة غير مناسبة", "ألم ركبة ميكانيكي"],
        "key_negatives_ar": ["لا وذمة", "لا بيلة دموية", "لا حرارة"],
        "investigations": {
            "required": ["Creatinine/eGFR", "Electrolytes", "CBC", "Bicarbonate", "Urine albumin/creatinine", "Renal ultrasound"],
            "optional": ["PTH", "Vitamin D", "Iron studies", "ECG"],
            "discouraged": ["NSAID trial", "Contrast CT", "Metformin continuation"],
        },
    },
    investigations={
        "Creatinine/eGFR": inv("Creatinine 3.1 mg/dL، eGFR 20 mL/min/1.73m²", "Creatinine 3.1 mg/dL, eGFR 20 mL/min/1.73m²",
                               "mg/dL", "0.6-1.1", "↑"),
        "Electrolytes": inv("K 5.6، Na 136، HCO3 19", "K 5.6, Na 136, HCO3 19", "mmol/L", "K 3.5-5.0", "↑"),
        "CBC": inv("Hb 9.8، Plt 220، WBC 6.4", "Hb 9.8, Plt 220, WBC 6.4", "g/dL", "12-16", "↓"),
        "Bicarbonate": inv("19 mmol/L (حماض استقلابي)", "19 mmol/L (metabolic acidosis)", "mmol/L", "22-29", "↓"),
        "Urine albumin/creatinine": inv("420 mg/g (بيلة ألبومينية شديدة)", "420 mg/g (severely increased albuminuria)", "mg/g", "<30", "↑"),
        "Renal ultrasound": inv("كليتان صغيرتان 8.2 و8.5 سم، زيادة صدى القشرة، لا انسداد",
                                "Small kidneys 8.2 and 8.5 cm, increased cortical echogenicity, no obstruction"),
        "PTH": inv("180 pg/mL", "180 pg/mL", "pg/mL", "15-65", "↑"),
        "Vitamin D": inv("12 ng/mL", "12 ng/mL", "ng/mL", "30-50", "↓"),
        "Iron studies": inv("Ferritin 80، TSAT 18%", "Ferritin 80, TSAT 18%", "", "TSAT 20-50%", "↓"),
        "ECG": inv("نظم جيبي، موجة T مدببة في V3-V4", "Sinus rhythm, peaked T waves in V3-V4"),
    },
    checklist=[
        ci("vitals_full", "exam", "قاس العلامات الحيوية", "Measures vital signs",
           ["ضغط", "نبض", "تنفس", "أكسجين"], ["blood pressure", "pulse", "respiratory rate", "oxygen"]),
        ci("volume_status", "exam", "قيّم حالة السوائل والوذمة", "Assesses volume status and oedema",
           ["وذمة", "السوائل", "أسماع"], ["oedema", "volume status", "crackles"]),
        ci("knee_exam", "exam", "فحص الركبة (حركة، ألم، تورم)", "Examines the knee",
           ["فحص الركبة", "حركة", "تورم"], ["knee exam", "range of motion", "swelling"], weight=0.8),
        ci("renal_labs", "investigations", "طلب الكرياتينين وeGFR والإلكتروليتات", "Orders creatinine, eGFR and electrolytes",
           ["كرياتينين", "eGFR", "إلكتروليت", "بوتاسيوم"], ["creatinine", "eGFR", "electrolytes", "potassium"], weight=1.8, critical=True),
        ci("cbc_bicarb", "investigations", "طلب CBC والبيكربونات", "Orders CBC and bicarbonate",
           ["CBC", "بيكربونات"], ["CBC", "bicarbonate"], weight=1.0),
        ci("urine_acr", "investigations", "طلب نسبة الألبومين/الكرياتينين في البول", "Orders urine albumin/creatinine ratio",
           ["ألبومين", "ACR", "بول"], ["albumin", "ACR", "urine"], weight=1.0),
        ci("renal_us", "investigations", "طلب سونار الكلى", "Orders a renal ultrasound",
           ["سونار الكلى", "أشعة الكلى"], ["renal ultrasound", "kidney ultrasound"], weight=1.0),
        ci("dx_ckd", "diagnosis", "شخّص قصوراً كلوياً مزمناً متقدماً", "Diagnoses advanced CKD",
           ["قصور كلوي مزمن", "CKD", "eGFR 20"], ["CKD", "chronic kidney disease", "eGFR 20"], weight=1.8, critical=True),
        ci("dx_hyperkalaemia", "diagnosis", "شخّص فرط البوتاسيوم", "Diagnoses hyperkalaemia",
           ["فرط بوتاسيوم", "بوتاسيوم مرتفع", "K 5.6"], ["hyperkalaemia", "high potassium"], weight=1.5, critical=True),
        ci("stop_metformin", "management", "أوقف الميتفورمين (eGFR <30)", "Stops metformin (eGFR <30)",
           ["أوقف الميتفورمين", "لا ميتفورمين", "eGFR"], ["stop metformin", "no metformin", "eGFR"], weight=1.8, critical=True),
        ci("avoid_nsaid", "management", "تجنب مضادات الالتهاب واختار باراسيتامول/موضعي", "Avoids NSAIDs and chooses paracetamol/topical therapy",
           ["أتجنب الديكلوفيناك", "لا إيبوبروفين", "باراسيتامول", "موضعي"], ["avoid diclofenac", "no ibuprofen", "paracetamol", "topical"], weight=2.0, critical=True),
        ci("potassium_plan", "management", "خطة لخفض البوتاسيوم (غذاء، ربط، مراجعة RAAS)", "Has a potassium-lowering plan",
           ["بوتاسيوم", "غذاء", "ربط", "ليزينوبريل"], ["potassium", "diet", "binder", "lisinopril"], weight=1.3),
        ci("review_raas", "management", "راجع فوروسيميد وليزينوبريل مع الوظيفة المتدهورة", "Reviews furosemide and lisinopril",
           ["فوروسيميد", "ليزينوبريل", "مراجعة الأدوية"], ["furosemide", "lisinopril", "medication review"], weight=1.0),
        ci("refer_nephrology", "management", "أحال لطبيب كلى", "Refers to nephrology",
           ["إحالة", "طبيب كلى", "نيفرولوجي"], ["referral", "nephrology"], weight=0.8),
        ci("no_contrast", "safety", "تجنب الصبغة والتصوير بالتباين إن أمكن", "Avoids iodinated contrast if possible",
           ["صبغة", "تباين", "تجنب"], ["contrast", "avoid"], weight=1.0),
        ci("sick_day_rules", "safety", "شرح قواعد المرض (إيقاف الميتفورمين والـRAAS عند الجفاف)", "Explains sick-day rules",
           ["قواعد المرض", "جفاف", "أوقف"], ["sick day", "dehydration", "hold"], weight=0.8),
    ],
    teaching_ar=[
        "الميتفورمين يُوقف عند eGFR <30 بسبب خطر الحماض اللاكتيكي، ويُقلل عند 30-45.",
        "الثلاثي الخطير: NSAID + مثبط RAAS + مدر يسبب فشل كلوي حاداً، خصوصاً في CKD.",
        "فرط البوتاسيوم مع ليزينوبريل وفشل كلوي قد يهدد الحياة؛ راجع الأدوية والغذاء.",
        "الباراسيتامول والعلاج الموضعي والفيزيوترابيا هي الخط الأول لخشونة الركبة في CKD.",
        "قواعد اليوم المريض: أوقف الميتفورمين ومثبطات RAAS والمدرات مؤقتاً عند القيء أو الجفاف.",
    ],
    teaching_en=[
        "Stop metformin at eGFR <30 because of lactic acidosis risk; reduce it at 30-45.",
        "Triple whammy: NSAID + RAAS blocker + diuretic causes AKI, especially in CKD.",
        "Hyperkalaemia with lisinopril and renal failure can be life-threatening; review drugs and diet.",
        "Paracetamol, topical therapy and physiotherapy are first-line for knee osteoarthritis in CKD.",
        "Sick-day rules: temporarily hold metformin, RAAS blockers and diuretics during vomiting or dehydration.",
    ],
)

CASES = [CKD_NSAID]
