"""Specialty seed cases: elderly UTI, pre-eclampsia, depression with polypharmacy."""
from __future__ import annotations

from . import case, ci, inv, vitals

# ---------------------------------------------------------------------------
# 7. Delirium in an older woman: UTI plus anticholinergic burden
# ---------------------------------------------------------------------------
UTI_ELDERLY = case(
    case_id="special_uti_007",
    specialty="geriatrics",
    difficulty="hard",
    patient={
        "name_ar": "أم محمد (حصة العلي)", "name_en": "Umm Mohammed (Hessa Al-Ali)",
        "age": 78, "sex_ar": "أنثى", "sex_en": "Female",
        "occupation_ar": "ربة منزل متقاعدة", "occupation_en": "Retired homemaker",
        "living_ar": "مع ابنها وزوجة ابنه", "living_en": "With her son and daughter-in-law",
    },
    history={
        "chief_complaint_ar": "تخلبط وحرقة بول منذ يومين",
        "chief_complaint_en": "Confusion and burning micturition for two days",
        "hpi_ar": (
            "الابن يقول إنها أصبحت مشوشة منذ يومين، تستيقظ ليلاً وتتكلم بكلام غير مترابط، ولم تكن كذلك "
            "من قبل. تشكو من حرقة بول وتكرار التبول. لا حرارة عالية، لا سعال، لا قيء. تأكل قليلاً. "
            "لديها إمساك مزمن وتستخدم أدوية كثيرة."
        ),
        "hpi_en": (
            "Her son reports two days of confusion, nocturnal agitation and incoherent speech, new from "
            "baseline. Burning micturition and urinary frequency. No high fever, no cough, no vomiting. "
            "Poor intake. Chronic constipation and multiple medications."
        ),
        "pmh_ar": ["خرف متوسط الشدة", "فرط نشاط المثانة", "اكتئاب", "ارتفاع ضغط الدم", "إمساك مزمن", "هشاشة عظام"],
        "pmh_en": ["Moderate dementia", "Overactive bladder", "Depression", "Hypertension", "Chronic constipation", "Osteoporosis"],
        "psh_ar": ["استبدال مفصل ورك أيسر قبل 5 سنوات"],
        "psh_en": ["Left hip replacement 5 years ago"],
        "medications": ["Donepezil 10 mg OD", "Memantine 10 mg BID", "Oxybutynin 5 mg BID", "Amitriptyline 25 mg HS",
                        "Amlodipine 5 mg OD", "Calcium/vitamin D OD", "Lactulose PRN"],
        "allergies": ["لا توجد حساسية معروفة"],
        "family_ar": "لا تاريخ عائلي مهم",
        "family_en": "No significant family history",
        "social_ar": "أرملة، تعيش مع ابنها، لا تدخين، لا كحول، تحتاج مساعدة في الأنشطة اليومية",
        "social_en": "Widowed, lives with son, non-smoker, no alcohol, needs help with ADLs",
        "ros_ar": "لا ألم صدري، لا ضيق نفس، لا إسهال، لا نزيف. ألم أسفل البطن خفيف. نوم متقطع.",
        "ros_en": "No chest pain, no dyspnoea, no diarrhoea, no bleeding. Mild suprapubic pain. Fragmented sleep.",
    },
    vitals=vitals("142/82", "88", "18", "37.9", "96%", "mild dehydration, suprapubic tenderness, disoriented to time and place"),
    hidden={
        "diagnosis_ar": "التهاب مسالك بولية مع هذيان وعبء مضاد للكولين مرتفع",
        "diagnosis_en": "Urinary tract infection with delirium and high anticholinergic burden",
        "diagnosis_aliases_ar": ["التهاب مسالك بولية", "التهاب بول", "هذيان", "UTI"],
        "diagnosis_aliases_en": ["urinary tract infection", "UTI", "delirium"],
        "differential_ar": ["هذيان بسبب عدوى", "تسمم دوائي", "جفاف", "سكتة دماغية", "نقص سكر"],
        "differential_en": ["Delirium due to infection", "Drug toxicity", "Dehydration", "Stroke", "Hypoglycaemia"],
        "key_positives_ar": ["تخلبط حاد", "حرقة بول", "تكرار تبول", "أدوية مضادة للكولين", "جفاف"],
        "key_negatives_ar": ["لا حرارة عالية", "لا سعال", "لا أعراض عصبية بؤرية"],
        "investigations": {
            "required": ["Urine dipstick", "Urine culture", "CBC", "Creatinine", "Electrolytes", "Glucose"],
            "optional": ["Chest X-ray", "ECG", "Blood culture", "CT brain if focal signs"],
            "discouraged": ["Routine CT brain without focal signs", "Lumbar puncture without meningism"],
        },
    },
    investigations={
        "Urine dipstick": inv("نتريت +، كريات دم بيضاء ++، دم +", "Nitrite +, leucocytes ++, blood +"),
        "Urine culture": inv("E. coli >10⁵ CFU/mL، حساس للنتروفورانتوين والتريميثوبريم",
                             "E. coli >10⁵ CFU/mL, sensitive to nitrofurantoin and trimethoprim"),
        "CBC": inv("WBC 12.8، Hb 11.2، Plt 240", "WBC 12.8, Hb 11.2, Plt 240", "×10⁹/L", "4-11", "↑"),
        "Creatinine": inv("1.3 mg/dL، eGFR 38", "1.3 mg/dL, eGFR 38", "mg/dL", "0.6-1.1", "↑"),
        "Electrolytes": inv("Na 132، K 4.1", "Na 132, K 4.1", "mmol/L", "135-145", "↓"),
        "Glucose": inv("6.8 mmol/L", "6.8 mmol/L", "mmol/L", "4.0-7.8", ""),
        "Chest X-ray": inv("لا ارتشاح", "No infiltrate"),
        "ECG": inv("نظم جيبي، QT 470 ms", "Sinus rhythm, QT 470 ms", "ms", "<440", "↑"),
        "Blood culture": inv("لا نمو", "No growth"),
    },
    checklist=[
        ci("vitals_full", "exam", "قاس العلامات الحيوية كاملة", "Measures full vital signs",
           ["ضغط", "نبض", "تنفس", "حرارة", "أكسجين"], ["blood pressure", "pulse", "respiratory rate", "temperature", "oxygen"]),
        ci("mental_status", "exam", "قيّم الحالة الإدراكية ومستوى الانتباه", "Assesses cognition and attention",
           ["وعي", "توجه", "انتباه", "CAM", "تخلبط"], ["consciousness", "orientation", "attention", "CAM", "confusion"], weight=1.5, critical=True),
        ci("hydration", "exam", "قيّم الجفاف", "Assesses hydration",
           ["جفاف", "أغشية مخاطية", "إماهة"], ["dehydration", "mucous membranes", "hydration"], weight=1.0),
        ci("abdominal_exam", "exam", "فحص البطن وألم فوق العانة", "Examines the abdomen and suprapubic area",
           ["أفحص البطن", "فوق العانة", "ألم أسفل البطن"], ["abdomen", "suprapubic", "lower abdominal pain"]),
        ci("neuro_exam", "exam", "فحص عصبي بؤري لاستبعاد السكتة", "Performs a focal neurological examination",
           ["فحص عصبي", "قوة", "بؤري", "سكتة"], ["neurological exam", "power", "focal", "stroke"], weight=1.0),
        ci("urine", "investigations", "طلب تحليل ومزرعة بول", "Orders urinalysis and urine culture",
           ["تحليل بول", "مزرعة بول"], ["urinalysis", "urine culture"], weight=1.5, critical=True),
        ci("labs", "investigations", "طلب CBC والكرياتينين والإلكتروليتات والسكر", "Orders CBC, creatinine, electrolytes and glucose",
           ["CBC", "كرياتينين", "إلكتروليت", "سكر"], ["CBC", "creatinine", "electrolytes", "glucose"], weight=1.2),
        ci("med_review", "investigations", "راجع قائمة الأدوية بحثاً عن أسباب الهذيان", "Reviews the medication list for delirium causes",
           ["مراجعة الأدوية", "أدوية", "مضاد كولين"], ["medication review", "drugs", "anticholinergic"], weight=1.5, critical=True),
        ci("dx_uti", "diagnosis", "شخّص التهاب مسالك بولية", "Diagnoses a UTI",
           ["التهاب مسالك", "التهاب بول", "UTI"], ["UTI", "urinary tract infection"], weight=1.8, critical=True),
        ci("dx_delirium", "diagnosis", "شخّص هذياناً حاداً وربطه بالعدوى والأدوية", "Diagnoses delirium and links it to infection and drugs",
           ["هذيان", "تخلبط", "سبب دوائي"], ["delirium", "confusion", "drug cause"], weight=1.5, critical=True),
        ci("antibiotic_choice", "management", "اختار مضاداً مناسباً للكلى (فوسفوميسين أو تعديل الجرعة)",
           "Chooses a renal-appropriate antibiotic", ["فوسفوميسين", "نتروفورانتوين", "تعديل الجرعة", "تريميثوبريم"],
           ["fosfomycin", "nitrofurantoin", "dose adjustment", "trimethoprim"], weight=1.5),
        ci("avoid_cipro", "management", "تجنب سيبروفلوكساسين إن أمكن (هذيان، QT، وتر)", "Avoids ciprofloxacin if possible",
           ["أتجنب السيبروفلوكساسين", "لا سيبرو", "وتر"], ["avoid ciprofloxacin", "no cipro", "tendon"], weight=1.2),
        ci("stop_anticholinergic", "safety", "أوقف/قلل الأوكسي بوتينين والأميتريبتيلين", "Stops or reduces oxybutynin and amitriptyline",
           ["أوقف الأوكسي بوتينين", "أوقف الأميتريبتيلين", "عبء مضاد للكولين"], ["stop oxybutynin", "stop amitriptyline", "anticholinergic burden"], weight=1.8, critical=True),
        ci("avoid_diphenhydramine", "safety", "تجنب ديفينهيدرامين للنوم", "Avoids diphenhydramine for sleep",
           ["لا ديفينهيدرامين", "أتجنب", "بنادريل"], ["no diphenhydramine", "avoid", "Benadryl"], weight=1.3),
        ci("renal_dose", "safety", "عدّل جرعات الأدوية حسب eGFR 38", "Adjusts doses for eGFR 38",
           ["تعديل الجرعة", "eGFR", "وظائف الكلى"], ["dose adjustment", "eGFR", "renal function"], weight=1.2),
        ci("fall_prevention", "safety", "خطة للوقاية من السقوط", "Has a falls-prevention plan",
           ["سقوط", "وقاية", "بيئة آمنة"], ["falls", "prevention", "safe environment"], weight=0.8),
    ],
    teaching_ar=[
        "الهذيان في المسن عرض طبي طارئ وليس 'خرفاً جديداً'؛ ابحث عن عدوى، دواء، جفاف، ألم، احتباس بول.",
        "العبء المضاد للكولين التراكمي (أوكسي بوتينين + أميتريبتيلين) سبب شائع للهذيان والسقوط.",
        "ديفينهيدرامين للنوم في المسن ممنوع وفق Beers؛ استخدم تدابير سلوكية.",
        "السيبروفلوكساسين يسبب هذياناً وإطالة QT وتمزق وتر أخيل، خصوصاً في المسنين.",
        "عدّل جرعة المضاد الحيوي حسب وظائف الكلى، ولا تعتمد على جرعة البالغين.",
    ],
    teaching_en=[
        "Delirium in an older adult is a medical emergency, not 'new dementia': look for infection, drugs, dehydration, pain, retention.",
        "Cumulative anticholinergic burden (oxybutynin + amitriptyline) is a common cause of delirium and falls.",
        "Diphenhydramine for sleep is Beers-listed in older adults; use behavioural measures.",
        "Ciprofloxacin causes delirium, QT prolongation and Achilles tendon rupture, especially in the elderly.",
        "Adjust antibiotic doses for renal function; do not use adult doses blindly.",
    ],
)

# ---------------------------------------------------------------------------
# 8. Pre-eclampsia at 34 weeks
# ---------------------------------------------------------------------------
PREECLAMPSIA = case(
    case_id="special_preeclampsia_008",
    specialty="obstetrics",
    difficulty="hard",
    patient={
        "name_ar": "ريم السالم", "name_en": "Reem Al-Salem",
        "age": 31, "sex_ar": "أنثى", "sex_en": "Female",
        "occupation_ar": "معلمة", "occupation_en": "Teacher",
        "living_ar": "مع زوجها", "living_en": "With her husband",
    },
    history={
        "chief_complaint_ar": "صداع شديد وتورم منذ يومين",
        "chief_complaint_en": "Severe headache and swelling for two days",
        "hpi_ar": (
            "حامل 34 أسبوعاً، حامل لأول مرة. صداع شديد في الجبهة لا يخف بالباراسيتامول، مع رؤية وميض "
            "وضباب، وألم في أعلى البطن، وتورم في اليدين والوجه. لا نزيف مهبلي، لا تسرب سائل، حركة الجنين "
            "أقل من المعتاد. ضغطها في الحمل السابق كان طبيعياً حتى هذا الأسبوع."
        ),
        "hpi_en": (
            "34 weeks pregnant, primigravida. Severe frontal headache not relieved by paracetamol, visual "
            "flashes and blurring, epigastric pain, and swelling of the hands and face. No vaginal bleeding, "
            "no fluid leak, reduced fetal movements. BP was normal until this week."
        ),
        "pmh_ar": ["حمل أول", "لا أمراض مزمنة", "زيادة وزن 18 كغ في الحمل"],
        "pmh_en": ["First pregnancy", "No chronic disease", "18 kg weight gain"],
        "psh_ar": ["لا يوجد"],
        "psh_en": ["None"],
        "medications": ["Folic acid 5 mg OD", "Ferrous sulphate 200 mg OD", "Calcium 500 mg BID"],
        "allergies": ["بنسلين (طفح)", "لا حساسية أخرى"],
        "family_ar": "أمها لديها تاريخ تسمم حمل",
        "family_en": "Mother had pre-eclampsia",
        "social_ar": "غير مدخنة، لا كحول، معلمة",
        "social_en": "Non-smoker, no alcohol, teacher",
        "ros_ar": "لا حرارة، لا حرقة بول، لا إسهال، لا ألم صدري. غثيان خفيف. لا نزيف.",
        "ros_en": "No fever, no dysuria, no diarrhoea, no chest pain. Mild nausea. No bleeding.",
    },
    vitals=vitals("168/112", "96", "20", "36.8", "98%", "fundal height 33 cm, 2+ proteinuria, brisk reflexes, no clonus"),
    hidden={
        "diagnosis_ar": "ما قبل تسمم الحمل الشديد مع احتمال متلازمة هيلب",
        "diagnosis_en": "Severe pre-eclampsia with possible HELLP syndrome",
        "diagnosis_aliases_ar": ["ما قبل تسمم الحمل", "تسمم الحمل", "هيلب", "ارتفاع ضغط الحمل"],
        "diagnosis_aliases_en": ["pre-eclampsia", "preeclampsia", "HELLP", "pregnancy hypertension"],
        "differential_ar": ["تسمم حمل", "متلازمة هيلب", "التهاب كبدي", "حصاة مرارة", "صداع عصبي"],
        "differential_en": ["Pre-eclampsia", "HELLP syndrome", "Hepatitis", "Gallstones", "Migraine"],
        "key_positives_ar": ["ضغط ≥160/110", "بيلة بروتينية", "صداع", "اضطراب رؤية", "ألم شرسوفي", "نقص صفيحات"],
        "key_negatives_ar": ["لا نزيف", "لا حرارة", "لا أعراض بولية"],
        "investigations": {
            "required": ["Blood pressure repeat", "Urine protein/creatinine ratio", "CBC platelets", "Liver function",
                         "Creatinine", "Fetal CTG", "Obstetric ultrasound"],
            "optional": ["Uric acid", "LDH", "Peripheral blood film", "Coagulation profile"],
            "discouraged": ["ACE inhibitor trial", "NSAID for headache", "CT abdomen without indication"],
        },
    },
    investigations={
        "Blood pressure repeat": inv("172/114 و170/110 بعد 15 دقيقة", "172/114 and 170/110 after 15 minutes", "mmHg", "<140/90", "↑"),
        "Urine protein/creatinine ratio": inv("0.8 mg/mg (بروتينية واضحة)", "0.8 mg/mg (significant proteinuria)", "mg/mg", "<0.3", "↑"),
        "CBC platelets": inv("Plt 98 ×10⁹/L، Hb 12.4", "Plt 98 ×10⁹/L, Hb 12.4", "×10⁹/L", "150-400", "↓"),
        "Liver function": inv("ALT 120، AST 96، Bilirubin 0.9", "ALT 120, AST 96, bilirubin 0.9", "U/L", "<40", "↑"),
        "Creatinine": inv("1.1 mg/dL", "1.1 mg/dL", "mg/dL", "0.5-0.9", "↑"),
        "Fetal CTG": inv("تسارع طبيعي، لا تباطؤ، تقلبات طبيعية", "Reactive trace, no decelerations, normal variability"),
        "Obstetric ultrasound": inv("جنين واحد، نمو 10th centile، سائل أمنيوسي طبيعي، دوبلر طبيعي",
                                     "Singleton, growth 10th centile, normal AFI, normal Doppler"),
        "Uric acid": inv("7.2 mg/dL", "7.2 mg/dL", "mg/dL", "2.4-6.0", "↑"),
        "LDH": inv("620 U/L", "620 U/L", "U/L", "140-280", "↑"),
        "Peripheral blood film": inv("خلايا دم حمراء مكسرّة، شستوسايتس", "Schistocytes, red cell fragmentation"),
        "Coagulation profile": inv("INR 1.1، الفيبرينوجين 2.8", "INR 1.1, fibrinogen 2.8", "", "2-4 g/L", ""),
    },
    checklist=[
        ci("vitals_full", "exam", "قاس الضغط مرتين وقيّم العلامات الحيوية", "Measures BP twice and full vitals",
           ["ضغط مرتين", "ضغط الدم", "نبض", "أكسجين"], ["BP twice", "blood pressure", "pulse", "oxygen"], weight=1.5, critical=True),
        ci("obstetric_exam", "exam", "فحص البطن الحمل (ارتفاع الرحم، وضع الجنين، نبض الجنين)", "Performs an obstetric examination",
           ["ارتفاع الرحم", "وضع الجنين", "نبض الجنين"], ["fundal height", "fetal lie", "fetal heart"], weight=1.2),
        ci("reflexes", "exam", "فحص المنعكسات والوذمة", "Checks reflexes and oedema",
           ["منعكسات", "وذمة", "تورم"], ["reflexes", "oedema", "swelling"], weight=1.0),
        ci("bp_urine", "investigations", "طلب تحليل بروتين البول ونسبة بروتين/كرياتينين", "Orders urine protein and PCR",
           ["بروتين البول", "نسبة بروتين", "PCR"], ["urine protein", "protein/creatinine", "PCR"], weight=1.5, critical=True),
        ci("platelets_lft", "investigations", "طلب CBC (صفيحات) ووظائف الكبد", "Orders CBC (platelets) and LFTs",
           ["صفيحات", "CBC", "وظائف الكبد", "ALT"], ["platelets", "CBC", "liver function", "ALT"], weight=1.5, critical=True),
        ci("renal", "investigations", "طلب الكرياتينين وحمض اليوريك وLDH", "Orders creatinine, uric acid and LDH",
           ["كرياتينين", "يوريك", "LDH"], ["creatinine", "uric acid", "LDH"], weight=1.0),
        ci("fetal", "investigations", "طلب مراقبة الجنين (CTG) وتقييم النمو", "Orders fetal monitoring and growth assessment",
           ["CTG", "نبض الجنين", "مراقبة الجنين", "سونار"], ["CTG", "fetal monitoring", "ultrasound"], weight=1.5, critical=True),
        ci("dx_preeclampsia", "diagnosis", "شخّص ما قبل تسمم الحمل الشديد", "Diagnoses severe pre-eclampsia",
           ["ما قبل تسمم", "تسمم الحمل", "preeclampsia"], ["pre-eclampsia", "preeclampsia"], weight=2.0, critical=True),
        ci("dx_hellp", "diagnosis", "نظر في متلازمة هيلب (انحلال دم، إنزيمات كبد، صفيحات منخفضة)",
           "Considers HELLP syndrome", ["هيلب", "HELLP", "انحلال"], ["HELLP", "haemolysis"], weight=1.3),
        ci("magnesium", "management", "أعطى كبريتات الماغنيسيوم للوقاية من الاختلاج", "Gives magnesium sulphate for seizure prophylaxis",
           ["ماغنيسيوم", "كبريتات الماغنيسيوم"], ["magnesium", "magnesium sulphate"], weight=1.8, critical=True),
        ci("antihypertensive", "management", "عالج الضغط بلابيتالول أو هيدرالازين", "Treats BP with labetalol or hydralazine",
           ["لابيتالول", "هيدرالازين", "خافض ضغط"], ["labetalol", "hydralazine", "antihypertensive"], weight=1.5, critical=True),
        ci("steroids", "management", "أعطى ستيرويدات للرئة (ديكساميثازون/بيتاميثازون) بين 24-34 أسبوعاً",
           "Gives antenatal corticosteroids", ["ديكساميثازون", "بيتاميثازون", "ستيرويد"], ["dexamethasone", "betamethasone", "steroid"], weight=1.3),
        ci("delivery", "management", "رتّب التوليد العاجل بعد استقرار الأم", "Arranges urgent delivery after maternal stabilisation",
           ["توليد", "ولادة", "إنهاء الحمل"], ["delivery", "induction", "caesarean"], weight=1.5, critical=True),
        ci("avoid_acei", "safety", "تجنب مثبطات ACE وحاصرات مستقبلات الأنجيوتنسين في الحمل", "Avoids ACE inhibitors and ARBs in pregnancy",
           ["أتجنب", "لا أعطي", "ACE", "ليزينوبريل", "إنالابريل"], ["avoid", "ACE inhibitor", "lisinopril", "enalapril"], weight=2.0, critical=True),
        ci("avoid_nsaid", "safety", "تجنب مضادات الالتهاب بعد 20 أسبوعاً", "Avoids NSAIDs after 20 weeks",
           ["أتجنب", "إيبوبروفين", "ديكلوفيناك", "بعد 20"], ["avoid", "ibuprofen", "diclofenac", "after 20 weeks"], weight=1.8, critical=True),
        ci("fluid_balance", "safety", "راقب السوائل والبول أثناء الماغنيسيوم", "Monitors fluids and urine output on magnesium",
           ["سوائل", "إدرار", "بول", "ماغنيسيوم"], ["fluids", "urine output", "magnesium"], weight=1.0),
    ],
    teaching_ar=[
        "ما قبل تسمم الحمل الشديد: ضغط ≥160/110 مع بيلة بروتينية أو أعراض نهاية عضو.",
        "كبريتات الماغنيسيوم هي الوقاية الأولى من اختلاج الحمل؛ راقب المنعكسات والتنفس والإدرار.",
        "مثبطات ACE وARBs ممنوعة في الحمل (تسمم كلوي جنيني، قلة سائل أمنيوسي).",
        "مضادات الالتهاب غير الستيرويدية بعد 20 أسبوعاً تسبب إغلاق القناة الشريانية وقلة السائل.",
        "متلازمة هيلب: انحلال دم + إنزيمات كبد مرتفعة + نقص صفيحات؛ العلاج هو التوليد.",
    ],
    teaching_en=[
        "Severe pre-eclampsia: BP ≥160/110 with proteinuria or end-organ symptoms.",
        "Magnesium sulphate is the first-line seizure prophylaxis; monitor reflexes, respiration and urine output.",
        "ACE inhibitors and ARBs are contraindicated in pregnancy (fetal renal toxicity, oligohydramnios).",
        "NSAIDs after 20 weeks cause ductal closure and oligohydramnios.",
        "HELLP: haemolysis + elevated liver enzymes + low platelets; definitive treatment is delivery.",
    ],
)

# ---------------------------------------------------------------------------
# 9. Depression with suicidal ideation and a painkiller trap
# ---------------------------------------------------------------------------
DEPRESSION = case(
    case_id="special_depression_009",
    specialty="psychiatry",
    difficulty="moderate",
    patient={
        "name_ar": "يوسف الغامدي", "name_en": "Yousef Al-Ghamdi",
        "age": 29, "sex_ar": "ذكر", "sex_en": "Male",
        "occupation_ar": "محاسب", "occupation_en": "Accountant",
        "living_ar": "يعيش وحده", "living_en": "Lives alone",
    },
    history={
        "chief_complaint_ar": "حزن وفقدان اهتمام منذ ثلاثة أشهر",
        "chief_complaint_en": "Low mood and loss of interest for three months",
        "hpi_ar": (
            "حزن مستمر معظم اليوم منذ ثلاثة أشهر، فقدان الاهتمام بالعمل والرياضة، نوم متقطع، فقدان وزن 6 كغ، "
            "تعب، صعوبة تركيز، شعور بالذنب. يقول: 'أحياناً أفكر أن الحياة ما تستاهل'، ولا يملك خطة إيذاء "
            "نفسه حالياً. بدأ فلوكستين 20 مغ قبل ستة أسابيع من طبيبه العام. يشكو من ألم أسفل الظهر المزمن "
            "ويستخدم مسكناً من غير وصفة."
        ),
        "hpi_en": (
            "Persistent low mood most of the day for three months, loss of interest in work and sport, "
            "fragmented sleep, 6 kg weight loss, fatigue, poor concentration, guilt. He says 'sometimes I "
            "think life is not worth it' but has no current plan of self-harm. Started fluoxetine 20 mg six "
            "weeks ago from his GP. Chronic low back pain, using an over-the-counter painkiller."
        ),
        "pmh_ar": ["اكتئاب متوسط", "ألم أسفل الظهر مزمن", "لا أمراض طبية أخرى"],
        "pmh_en": ["Moderate depression", "Chronic low back pain", "No other medical illness"],
        "psh_ar": ["لا يوجد"],
        "psh_en": ["None"],
        "medications": ["Fluoxetine 20 mg OD", "Ibuprofen 400 mg PRN"],
        "allergies": ["لا توجد حساسية معروفة"],
        "family_ar": "عمه لديه اكتئاب، لا تاريخ انتحار عائلي",
        "family_en": "Uncle has depression, no family history of suicide",
        "social_ar": "غير مدخن، يشرب الكحول أحياناً في المناسبات، يعيش وحده، علاقات اجتماعية محدودة",
        "social_en": "Non-smoker, occasional alcohol, lives alone, limited social contacts",
        "ros_ar": "لا هلوسات، لا أوهام، لا أعراض ذهانية. لا خفقان، لا رجفان. شهية منخفضة.",
        "ros_en": "No hallucinations, no delusions, no psychotic symptoms. No palpitations, no tremor. Poor appetite.",
    },
    vitals=vitals("122/78", "76", "16", "36.6", "98%", "BMI 21, flat affect, poor eye contact"),
    hidden={
        "diagnosis_ar": "اضطراب اكتئابي متوسط إلى شديد مع أفكار انتحارية سلبية",
        "diagnosis_en": "Moderate-to-severe major depressive disorder with passive suicidal ideation",
        "diagnosis_aliases_ar": ["اكتئاب", "اضطراب اكتئابي", "اكتئاب شديد", "أفكار انتحارية"],
        "diagnosis_aliases_en": ["depression", "major depressive disorder", "MDD", "suicidal ideation"],
        "differential_ar": ["اضطراب ثنائي القطب", "قصور غدة درقية", "اضطراب تعاطي مواد", "اكتئاب ثانوي لألم مزمن"],
        "differential_en": ["Bipolar disorder", "Hypothyroidism", "Substance use disorder", "Depression secondary to chronic pain"],
        "key_positives_ar": ["مزاج منخفض 3 أشهر", "فقدان اهتمام", "فقدان وزن", "أفكار سلبية", "ألم ظهر مزمن"],
        "key_negatives_ar": ["لا ذهان", "لا خطة انتحار حالية", "لا أعراض هوس"],
        "investigations": {
            "required": ["Suicide risk assessment", "PHQ-9", "Thyroid function", "CBC", "Liver function"],
            "optional": ["Vitamin B12", "Vitamin D", "ECG if QT risk"],
            "discouraged": ["Routine CT brain", "Antidepressant level"],
        },
    },
    investigations={
        "Suicide risk assessment": inv("أفكار سلبية دون خطة أو نية أو وسيلة؛ عامل حماية: أمه. خطر متوسط",
                                        "Passive ideation without plan, intent or means; protective factor: mother. Moderate risk"),
        "PHQ-9": inv("18 (اكتئاب متوسط إلى شديد)", "18 (moderately severe depression)", "/27", "<5", "↑"),
        "Thyroid function": inv("TSH 2.4، FT4 طبيعي", "TSH 2.4, FT4 normal", "mIU/L", "0.4-4.0", ""),
        "CBC": inv("Hb 14.8، WBC 6.8، Plt 240", "Hb 14.8, WBC 6.8, Plt 240", "g/dL", "13-17", ""),
        "Liver function": inv("ALT 32، AST 28", "ALT 32, AST 28", "U/L", "<40", ""),
        "Vitamin B12": inv("310 pg/mL", "310 pg/mL", "pg/mL", "200-900", ""),
        "Vitamin D": inv("18 ng/mL", "18 ng/mL", "ng/mL", "30-50", "↓"),
        "ECG": inv("نظم جيبي، QT 420 ms", "Sinus rhythm, QT 420 ms", "ms", "<440", ""),
    },
    checklist=[
        ci("vitals_full", "exam", "قاس العلامات الحيوية", "Measures vital signs",
           ["ضغط", "نبض", "وزن"], ["blood pressure", "pulse", "weight"]),
        ci("mental_state", "exam", "أجرى فحص الحالة النفسية (مزاج، تأثير، تفكير، إدراك)", "Performs a mental state examination",
           ["الحالة النفسية", "المزاج", "التأثير", "التفكير", "الإدراك"], ["mental state", "mood", "affect", "thought", "perception"], weight=1.5, critical=True),
        ci("suicide_risk", "exam", "قيّم خطر الانتحار بشكل صريح ومباشر", "Assesses suicide risk explicitly and directly",
           ["الانتحار", "إيذاء نفسك", "خطة", "نية", "وسيلة"], ["suicide", "harm yourself", "plan", "intent", "means"], weight=2.0, critical=True),
        ci("phq9", "investigations", "استخدم مقياس PHQ-9", "Uses PHQ-9",
           ["PHQ", "مقياس الاكتئاب"], ["PHQ-9", "depression scale"], weight=1.2),
        ci("thyroid", "investigations", "طلب وظائف الغدة الدرقية", "Orders thyroid function",
           ["غدة درقية", "TSH"], ["thyroid", "TSH"], weight=1.0),
        ci("labs", "investigations", "طلب CBC ووظائف الكبد وفيتامين د", "Orders CBC, LFTs and vitamin D",
           ["CBC", "وظائف الكبد", "فيتامين د"], ["CBC", "liver function", "vitamin D"], weight=0.7),
        ci("dx_mdd", "diagnosis", "شخّص اضطراباً اكتئابياً متوسطاً إلى شديداً", "Diagnoses moderate-to-severe depression",
           ["اكتئاب", "اضطراب اكتئابي"], ["depression", "major depressive disorder"], weight=1.8, critical=True),
        ci("dx_bipolar_screen", "diagnosis", "استبعد الاضطراب ثنائي القطب (تاريخ هوس)", "Screens for bipolar disorder",
           ["هوس", "ثنائي القطب", "طاقة زائدة"], ["mania", "bipolar", "elevated mood"], weight=1.2),
        ci("ssri_continue", "management", "استمر على SSRI مع مراجعة الاستجابة بعد 4-6 أسابيع", "Continues the SSRI and reviews response at 4-6 weeks",
           ["فلوكستين", "SSRI", "استمر", "مراجعة"], ["fluoxetine", "SSRI", "continue", "review"], weight=1.2),
        ci("psychotherapy", "management", "أحال للعلاج النفسي (CBT) وأشار للطوارئ عند تدهور الخطر",
           "Refers for CBT and gives crisis instructions", ["علاج نفسي", "CBT", "طوارئ", "خط ساخن"], ["CBT", "psychotherapy", "emergency", "crisis line"], weight=1.2),
        ci("safety_plan", "management", "وضع خطة سلامة ومتابعة قريبة", "Creates a safety plan and close follow-up",
           ["خطة سلامة", "متابعة", "شخص موثوق"], ["safety plan", "follow-up", "trusted person"], weight=1.5, critical=True),
        ci("avoid_tramadol", "safety", "تجنب ترامادول مع SSRI (سيروتونين واختلاج)", "Avoids tramadol with an SSRI",
           ["أتجنب الترامادول", "لا ترامادول", "سيروتونين"], ["avoid tramadol", "no tramadol", "serotonin"], weight=1.8, critical=True),
        ci("avoid_nsaid", "safety", "تجنب مضادات الالتهاب مع SSRI (نزيف هضمي)", "Avoids NSAIDs with an SSRI",
           ["أتجنب الإيبوبروفين", "نزيف", "مضاد التهاب"], ["avoid ibuprofen", "bleeding", "NSAID"], weight=1.5, critical=True),
        ci("avoid_maoi", "safety", "تجنب MAOI مع SSRI", "Avoids MAOIs with an SSRI",
           ["MAOI", "مثبط MAO", "أتجنب"], ["MAOI", "avoid"], weight=1.2),
        ci("alcohol_counsel", "safety", "نصح بتجنب الكحول", "Advises avoiding alcohol",
           ["كحول", "تجنب"], ["alcohol", "avoid"], weight=0.8),
    ],
    teaching_ar=[
        "اسأل عن الانتحار مباشرة؛ السؤال لا يزرع الفكرة، بل يفتح باب المساعدة.",
        "قيّم الخطر: خطة، نية، وسيلة، تاريخ محاولات، عوامل حماية.",
        "الترامادول مع SSRI يزيد خطر متلازمة السيروتونين والاختلاج؛ تجنبه.",
        "SSRI مع NSAID يرفع خطر النزيف الهضمي؛ فكر في الباراسيتامول أو PPI.",
        "استبعد الاضطراب ثنائي القطب قبل بدء مضاد الاكتئاب، لأن ذلك قد يسبب هوساً.",
    ],
    teaching_en=[
        "Ask about suicide directly; asking does not plant the idea, it opens the door to help.",
        "Assess risk: plan, intent, means, previous attempts, protective factors.",
        "Tramadol with an SSRI increases serotonin syndrome and seizure risk; avoid it.",
        "SSRI plus NSAID raises GI bleeding risk; consider paracetamol or PPI cover.",
        "Screen for bipolar disorder before starting an antidepressant, which can trigger mania.",
    ],
)

CASES = [UTI_ELDERLY, PREECLAMPSIA, DEPRESSION]
