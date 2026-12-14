"""Curated drug tables used by the medication-safety engine.

IMPORTANT
---------
These tables encode widely-taught, label/guideline-level facts (FDA labels,
AGS Beers 2023, CredibleMeds categories, KDIGO, BNF-style renal guidance) for
EDUCATIONAL use. They are a seed, not a licensed clinical database. Every
entry must be reviewed by a clinical pharmacist before the platform is used
with students, and they are complemented at runtime by DDInter (pairwise
DDIs) and RxNorm (brand <-> generic names).

Severity scale used everywhere:
    contraindicated > major > moderate > minor > info
"""
from __future__ import annotations

SEVERITY_ORDER = {"contraindicated": 4, "major": 3, "moderate": 2, "minor": 1, "info": 0}
SEVERITY_AR = {
    "contraindicated": "ممنوع الجمع/الاستخدام",
    "major": "خطير",
    "moderate": "متوسط",
    "minor": "بسيط",
    "info": "معلومة",
}

# ---------------------------------------------------------------------------
# Drug master table
# generic (lower-case INN) -> {ar: [...], brands: [...], cls: str, tags: [...], acb: int}
#   ar     : Arabic generic names / common spellings
#   brands : brand names (Latin + Arabic transliteration), incl. common Gulf/Arab brands
#   cls    : therapeutic class used for duplicate-therapy detection
#   tags   : safety tags consumed by medsafety rules
#   acb    : Anticholinergic Cognitive Burden score (0-3)
# ---------------------------------------------------------------------------
DRUGS: dict[str, dict] = {}


def _d(generic, ar, brands, cls, tags=(), acb=0):
    DRUGS[generic] = {"ar": list(ar), "brands": list(brands), "cls": cls, "tags": set(tags), "acb": acb}


# --- Analgesics / NSAIDs / opioids -----------------------------------------
_d("paracetamol", ["باراسيتامول", "اسيتامينوفين", "أسيتامينوفين"],
   ["Panadol", "Adol", "Fevadol", "Tylenol", "Calpol", "بنادول", "أدول", "فيفادول", "تايلينول"],
   "analgesic", ["hepatotoxic", "acetaminophen"], 0)
_d("ibuprofen", ["ايبوبروفين", "إيبوبروفين"], ["Brufen", "Profinal", "Advil", "Nurofen", "بروفين", "بروفينال", "نوروفين"],
   "nsaid", ["nsaid", "nephrotoxic", "hf_worsen", "pregnancy_avoid_20w"])
_d("diclofenac", ["ديكلوفيناك"], ["Voltaren", "Cataflam", "Olfen", "فولتارين", "كتافلام", "اولفين"],
   "nsaid", ["nsaid", "nephrotoxic", "hf_worsen", "hepatotoxic", "pregnancy_avoid_20w"])
_d("naproxen", ["نابروكسين"], ["Naprosyn", "Aleve", "نابروسين"], "nsaid",
   ["nsaid", "nephrotoxic", "hf_worsen", "pregnancy_avoid_20w"])
_d("mefenamic acid", ["حمض الميفيناميك", "ميفيناميك"], ["Ponstan", "بونستان"], "nsaid",
   ["nsaid", "nephrotoxic", "hf_worsen", "pregnancy_avoid_20w"])
_d("ketorolac", ["كيتورولاك"], ["Toradol", "Ketolac", "تورادول"], "nsaid",
   ["nsaid", "nephrotoxic", "hf_worsen", "pregnancy_avoid_20w"])
_d("meloxicam", ["ميلوكسيكام"], ["Mobic", "موبيك"], "nsaid", ["nsaid", "nephrotoxic", "hf_worsen", "pregnancy_avoid_20w"])
_d("celecoxib", ["سيليكوكسيب"], ["Celebrex", "سيليبركس"], "nsaid",
   ["nsaid", "cox2", "nephrotoxic", "hf_worsen", "sulfonamide_nonantibiotic", "pregnancy_avoid_20w"])
_d("tramadol", ["ترامادول"], ["Tramal", "Ultram", "Contramal", "ترامال", "كونترامال"], "opioid",
   ["opioid", "serotonergic", "lowers_seizure_threshold", "cns_depressant", "qt_possible"])
_d("codeine", ["كودايين", "كوديين"], ["Codaphen", "Tylenol with Codeine", "Solpadeine", "سولبادين"], "opioid",
   ["opioid", "cns_depressant"], 1)
_d("morphine", ["مورفين"], ["MST", "Oramorph", "مورفين"], "opioid", ["opioid", "cns_depressant"], 1)
_d("oxycodone", ["أوكسيكودون", "اوكسيكودون"], ["OxyContin", "Oxynorm", "أوكسيكونتين"], "opioid", ["opioid", "cns_depressant"])
_d("fentanyl", ["فنتانيل", "فينتانيل"], ["Durogesic", "دوروجيسيك"], "opioid", ["opioid", "cns_depressant", "serotonergic"], 1)
_d("methadone", ["ميثادون"], ["Methadose", "Dolophine"], "opioid", ["opioid", "cns_depressant", "qt_known", "serotonergic"])
_d("pethidine", ["بيثيدين", "ميبيريدين"], ["Demerol", "Meperidine"], "opioid", ["opioid", "cns_depressant", "serotonergic"])

# --- Antiplatelets / anticoagulants ---------------------------------------
_d("aspirin", ["أسبرين", "اسبرين", "حمض الأسيتيل ساليسيليك"],
   ["Aspocid", "Jusprin", "Aspirin Protect", "Disprin", "أسبوسيد", "جوسبرين", "ديسبرين"],
   "antiplatelet", ["antiplatelet", "nsaid_aspirin", "pediatric_reye"])
_d("clopidogrel", ["كلوبيدوجريل", "كلوبيدوغريل"], ["Plavix", "Clopex", "بلافيكس"], "antiplatelet", ["antiplatelet"])
_d("ticagrelor", ["تيكاجريلور"], ["Brilinta", "بريلينتا"], "antiplatelet", ["antiplatelet"])
_d("prasugrel", ["براسوجريل"], ["Effient", "إيفيينت"], "antiplatelet", ["antiplatelet"])
_d("warfarin", ["وارفارين"], ["Coumadin", "Marevan", "Warfarin", "كومادين", "ماريفان"], "anticoagulant",
   ["anticoagulant", "tdm", "teratogen_x", "vitk_sensitive"], 1)
_d("rivaroxaban", ["ريفاروكسابان"], ["Xarelto", "زاريلتو"], "anticoagulant", ["anticoagulant", "doac"])
_d("apixaban", ["أبيكسابان", "ابيكسابان"], ["Eliquis", "إليكويس", "اليكويس"], "anticoagulant", ["anticoagulant", "doac"])
_d("dabigatran", ["دابيجاتران"], ["Pradaxa", "براداكسا"], "anticoagulant", ["anticoagulant", "doac"])
_d("enoxaparin", ["إينوكسابارين", "اينوكسابارين"], ["Clexane", "Lovenox", "كليكسان"], "anticoagulant", ["anticoagulant", "heparin"])
_d("heparin", ["هيبارين"], ["Heparin", "هيبارين"], "anticoagulant", ["anticoagulant", "heparin"])

# --- Cardiovascular --------------------------------------------------------
_d("atorvastatin", ["أتورفاستاتين", "اتورفاستاتين"], ["Lipitor", "Atoreza", "Ator", "ليبيتور"], "statin", ["statin"])
_d("simvastatin", ["سيمفاستاتين"], ["Zocor", "Simvor", "زوكور"], "statin", ["statin"])
_d("rosuvastatin", ["روزوفاستاتين"], ["Crestor", "Rosuvas", "كريستور"], "statin", ["statin"])
_d("gemfibrozil", ["جيمفيبروزيل"], ["Lopid", "لوبيد"], "fibrate", [])
_d("fenofibrate", ["فينوفايبرات", "فينوفيبرات"], ["Lipanthyl", "Tricor", "ليبانتيل"], "fibrate", [])
_d("bisoprolol", ["بيسوبرولول"], ["Concor", "Bisocor", "كونكور"], "beta_blocker", ["beta_blocker"])
_d("atenolol", ["أتينولول", "اتينولول"], ["Tenormin", "تينورمين"], "beta_blocker", ["beta_blocker"], 1)
_d("metoprolol", ["ميتوبرولول"], ["Betaloc", "Lopressor", "Seloken", "بيتالوك", "سيلوكين"], "beta_blocker", ["beta_blocker"], 1)
_d("propranolol", ["بروبرانولول"], ["Inderal", "إندرال", "اندرال"], "beta_blocker", ["beta_blocker", "nonselective_bb"])
_d("carvedilol", ["كارفيديلول"], ["Dilatrend", "Coreg", "ديلاترند"], "beta_blocker", ["beta_blocker", "nonselective_bb"])
_d("amlodipine", ["أملوديبين", "املوديبين"], ["Norvasc", "Amlor", "نورفاسك"], "ccb_dhp", [])
_d("nifedipine", ["نيفيديبين"], ["Adalat", "أدالات"], "ccb_dhp", [], 1)
_d("verapamil", ["فيراباميل"], ["Isoptin", "إيزوبتين"], "ccb_nondhp", ["ccb_nondhp", "hf_worsen", "pgp_inhibitor"])
_d("diltiazem", ["ديلتيازيم"], ["Altiazem", "Cardizem", "Tildiem", "ألتيازيم"], "ccb_nondhp", ["ccb_nondhp", "hf_worsen"])
_d("captopril", ["كابتوبريل"], ["Capoten", "كابوتين"], "acei", ["acei", "raas", "teratogen_x"], 1)
_d("enalapril", ["إنالابريل", "انالابريل"], ["Renitec", "Vasotec", "رينيتك"], "acei", ["acei", "raas", "teratogen_x"])
_d("lisinopril", ["ليسينوبريل"], ["Zestril", "Prinivil", "زيستريل"], "acei", ["acei", "raas", "teratogen_x"])
_d("ramipril", ["راميبريل"], ["Tritace", "Altace", "تريتاس"], "acei", ["acei", "raas", "teratogen_x"])
_d("perindopril", ["بيريندوبريل"], ["Coversyl", "كوفرسيل"], "acei", ["acei", "raas", "teratogen_x"])
_d("losartan", ["لوسارتان"], ["Cozaar", "كوزار"], "arb", ["arb", "raas", "teratogen_x"])
_d("valsartan", ["فالسارتان"], ["Diovan", "ديوفان"], "arb", ["arb", "raas", "teratogen_x"])
_d("irbesartan", ["إربيسارتان", "اربيسارتان"], ["Aprovel", "أبروفيل"], "arb", ["arb", "raas", "teratogen_x"])
_d("telmisartan", ["تلميسارتان"], ["Micardis", "ميكارديس"], "arb", ["arb", "raas", "teratogen_x"])
_d("furosemide", ["فوروسيميد"], ["Lasix", "لازكس", "لاسكس"], "loop_diuretic",
   ["diuretic", "loop_diuretic", "qt_possible", "sulfonamide_nonantibiotic"], 1)
_d("hydrochlorothiazide", ["هيدروكلوروثيازيد"], ["Esidrex", "HCTZ", "إيزيدريكس"], "thiazide",
   ["diuretic", "thiazide", "qt_possible", "sulfonamide_nonantibiotic", "gout_worsen"])
_d("indapamide", ["إندابامايد", "اندابامايد"], ["Natrilix", "ناتريليكس"], "thiazide", ["diuretic", "thiazide", "qt_possible"])
_d("spironolactone", ["سبيرونولاكتون"], ["Aldactone", "ألداكتون", "الداكتون"], "aldosterone_antagonist",
   ["diuretic", "k_raising", "aldosterone_antagonist"])
_d("eplerenone", ["إبليرينون"], ["Inspra", "إنسبرا"], "aldosterone_antagonist", ["diuretic", "k_raising", "aldosterone_antagonist"])
_d("amiloride", ["أميلورايد", "اميلوريد"], ["Midamor", "Moduretic", "موديوريتك"], "k_sparing", ["diuretic", "k_raising"])
_d("amiodarone", ["أميودارون", "اميودارون"], ["Cordarone", "كوردارون"], "antiarrhythmic",
   ["qt_known", "hepatotoxic", "pregnancy_avoid", "cyp_inhibitor_multi", "pgp_inhibitor"])
_d("sotalol", ["سوتالول"], ["Betapace", "Sotacor"], "beta_blocker", ["beta_blocker", "nonselective_bb", "qt_known"])
_d("digoxin", ["ديجوكسين", "ديجوكسن"], ["Lanoxin", "لانوكسين"], "cardiac_glycoside", ["tdm", "narrow_ti"], 1)
_d("isosorbide mononitrate", ["إيزوسوربيد أحادي النترات", "ايزوسوربيد"], ["Imdur", "Monocord", "Elantan", "إمدور", "مونوكورد"],
   "nitrate", ["nitrate"], 1)
_d("nitroglycerin", ["نيتروجلسرين", "جلسريل ثلاثي النترات"], ["Nitrolingual", "Glyceryl trinitrate", "GTN", "Nitro-Dur"],
   "nitrate", ["nitrate"])
_d("sildenafil", ["سيلدينافيل"], ["Viagra", "Revatio", "فياجرا"], "pde5", ["pde5"])
_d("tadalafil", ["تادالافيل"], ["Cialis", "سياليس"], "pde5", ["pde5"])

# --- Endocrine / diabetes --------------------------------------------------
_d("metformin", ["ميتفورمين"], ["Glucophage", "Cidophage", "Glucare", "جلوكوفاج", "سيدوفاج"], "biguanide", ["metformin"])
_d("glimepiride", ["جليميبرايد", "غليميبيريد"], ["Amaryl", "أماريل", "اماريل"], "sulfonylurea", ["hypoglycemic", "sulfonylurea"])
_d("glibenclamide", ["جليبنكلاميد", "غليبنكلاميد", "جلايبورايد"], ["Daonil", "Glyburide", "داونيل"], "sulfonylurea",
   ["hypoglycemic", "sulfonylurea"])
_d("gliclazide", ["جليكلازايد", "غليكلازيد"], ["Diamicron", "دياميكرون"], "sulfonylurea", ["hypoglycemic", "sulfonylurea"])
_d("sitagliptin", ["سيتاجليبتين"], ["Januvia", "جانوفيا"], "dpp4", [])
_d("pioglitazone", ["بيوجليتازون"], ["Actos", "أكتوس"], "tzd", ["hf_worsen"])
_d("empagliflozin", ["إمباجليفلوزين"], ["Jardiance", "جارديانس"], "sglt2", [])
_d("insulin", ["إنسولين", "انسولين"], ["Lantus", "Novorapid", "Mixtard", "Humulin", "لانتوس", "نوفورابيد", "ميكستارد"],
   "insulin", ["hypoglycemic"])
_d("levothyroxine", ["ليفوثيروكسين"], ["Eltroxin", "Euthyrox", "Synthroid", "التروكسين", "يوثيروكس"], "thyroid",
   ["chelation_sensitive"])
_d("prednisolone", ["بريدنيزولون"], ["Predo", "Prednisolone", "بريدو"], "corticosteroid", [], 1)

# --- GI ---------------------------------------------------------------------
_d("omeprazole", ["أوميبرازول", "اوميبرازول"], ["Losec", "Gasec", "Risek", "لوسيك", "ريسك"], "ppi", ["ppi", "cyp2c19_inhibitor"])
_d("esomeprazole", ["إيزوميبرازول", "ايزوميبرازول"], ["Nexium", "نيكسيوم"], "ppi", ["ppi", "cyp2c19_inhibitor"])
_d("pantoprazole", ["بانتوبرازول"], ["Controloc", "Protonix", "كونترولوك"], "ppi", ["ppi"])
_d("domperidone", ["دومبيريدون"], ["Motilium", "موتيليوم"], "prokinetic", ["qt_known"])
_d("metoclopramide", ["ميتوكلوبراميد"], ["Primperan", "Plasil", "بريمبيران"], "prokinetic",
   ["qt_possible", "serotonergic_weak", "beers_avoid"])
_d("ondansetron", ["أوندانسيترون", "اوندانسيترون"], ["Zofran", "زوفران"], "antiemetic", ["qt_known", "serotonergic_weak"])
_d("hyoscine butylbromide", ["هيوسين بيوتيل بروميد", "بيوتيل سكوبولامين"], ["Buscopan", "بوسكوبان"], "antispasmodic",
   ["anticholinergic"], 3)
_d("loperamide", ["لوبيراميد"], ["Imodium", "إيموديوم"], "antidiarrheal", [], 1)
_d("antacid", ["مضاد حموضة", "هيدروكسيد الألومنيوم", "هيدروكسيد المغنيسيوم"], ["Maalox", "Gaviscon", "مالوكس", "جافيسكون"],
   "antacid", ["polyvalent_cation"])
_d("misoprostol", ["ميزوبروستول"], ["Cytotec", "سايتوتك"], "prostaglandin", ["teratogen_x"])

# --- CNS ------------------------------------------------------------------
_d("fluoxetine", ["فلوكستين", "فلوكسيتين"], ["Prozac", "Flutin", "بروزاك"], "ssri",
   ["ssri", "serotonergic", "bleed_risk", "cyp2d6_strong_inhibitor", "qt_possible"])
_d("sertraline", ["سيرترالين"], ["Lustral", "Zoloft", "لسترال", "زولوفت"], "ssri", ["ssri", "serotonergic", "bleed_risk", "qt_possible"])
_d("escitalopram", ["إسيتالوبرام", "اسيتالوبرام"], ["Cipralex", "Lexapro", "سيبرالكس"], "ssri",
   ["ssri", "serotonergic", "bleed_risk", "qt_known"])
_d("citalopram", ["سيتالوبرام"], ["Cipram", "Celexa", "سيبرام"], "ssri", ["ssri", "serotonergic", "bleed_risk", "qt_known"])
_d("paroxetine", ["باروكستين", "باروكسيتين"], ["Seroxat", "Paxil", "سيروكسات"], "ssri",
   ["ssri", "serotonergic", "bleed_risk", "cyp2d6_strong_inhibitor", "beers_avoid", "anticholinergic", "pregnancy_caution"], 3)
_d("venlafaxine", ["فينلافاكسين"], ["Efexor", "Effexor", "إفيكسور"], "snri", ["snri", "serotonergic", "bleed_risk", "qt_possible"], 1)
_d("duloxetine", ["دولوكستين", "دولوكسيتين"], ["Cymbalta", "سيمبالتا"], "snri", ["snri", "serotonergic", "bleed_risk"])
_d("amitriptyline", ["أميتريبتيلين", "اميتريبتيلين"], ["Tryptizol", "Elavil", "تريبتيزول"], "tca",
   ["serotonergic", "anticholinergic", "beers_avoid", "qt_possible", "cns_depressant"], 3)
_d("clomipramine", ["كلوميبرامين"], ["Anafranil", "أنافرانيل"], "tca", ["serotonergic", "anticholinergic", "qt_possible"], 3)
_d("phenelzine", ["فينيلزين"], ["Nardil"], "maoi", ["maoi", "serotonergic"])
_d("selegiline", ["سيليجيلين"], ["Jumex", "Eldepryl"], "maoi", ["maoi", "serotonergic"])
_d("moclobemide", ["موكلوبيميد"], ["Aurorix", "أوروريكس"], "maoi", ["maoi", "serotonergic"])
_d("linezolid", ["لينيزوليد"], ["Zyvox", "زايفوكس"], "oxazolidinone", ["maoi", "serotonergic"])
_d("sumatriptan", ["سوماتريبتان"], ["Imigran", "Imitrex", "إيميجران"], "triptan", ["serotonergic_weak", "triptan"])
_d("lithium", ["ليثيوم"], ["Priadel", "Camcolit", "بريادل"], "mood_stabilizer",
   ["tdm", "narrow_ti", "serotonergic_weak", "qt_possible", "pregnancy_avoid"])
_d("bupropion", ["بوبروبيون"], ["Wellbutrin", "Zyban", "ويلبوترين"], "antidepressant_other",
   ["lowers_seizure_threshold", "cyp2d6_strong_inhibitor"])
_d("trazodone", ["ترازودون"], ["Desyrel", "Trittico", "تريتيكو"], "antidepressant_other", ["serotonergic_weak", "qt_possible", "cns_depressant"], 1)
_d("mirtazapine", ["ميرتازابين"], ["Remeron", "ريميرون"], "antidepressant_other", ["serotonergic_weak", "cns_depressant", "qt_possible"], 1)
_d("alprazolam", ["ألبرازولام", "البرازولام"], ["Xanax", "زاناكس"], "benzodiazepine",
   ["benzodiazepine", "cns_depressant", "beers_avoid", "cyp3a4_sensitive"], 1)
_d("diazepam", ["ديازيبام"], ["Valium", "Valinil", "فاليوم"], "benzodiazepine", ["benzodiazepine", "cns_depressant", "beers_avoid"], 1)
_d("clonazepam", ["كلونازيبام"], ["Rivotril", "ريفوتريل"], "benzodiazepine", ["benzodiazepine", "cns_depressant", "beers_avoid"], 1)
_d("lorazepam", ["لورازيبام"], ["Ativan", "أتيفان"], "benzodiazepine", ["benzodiazepine", "cns_depressant", "beers_avoid"], 1)
_d("midazolam", ["ميدازولام"], ["Dormicum", "Hypnovel", "دورميكوم"], "benzodiazepine",
   ["benzodiazepine", "cns_depressant", "beers_avoid", "cyp3a4_sensitive"])
_d("zolpidem", ["زولبيديم"], ["Stilnox", "Ambien", "ستيلنوكس"], "z_drug", ["cns_depressant", "beers_avoid"])
_d("haloperidol", ["هالوبيريدول"], ["Haldol", "هالدول"], "antipsychotic", ["qt_known", "antipsychotic", "cns_depressant"], 1)
_d("quetiapine", ["كويتيابين"], ["Seroquel", "سيروكويل"], "antipsychotic", ["qt_possible", "antipsychotic", "cns_depressant"], 3)
_d("olanzapine", ["أولانزابين", "اولانزابين"], ["Zyprexa", "زيبركسا"], "antipsychotic",
   ["qt_possible", "antipsychotic", "cns_depressant", "anticholinergic"], 3)
_d("risperidone", ["ريسبيريدون"], ["Risperdal", "ريسبردال"], "antipsychotic", ["qt_possible", "antipsychotic"], 1)
_d("carbamazepine", ["كاربامازيبين"], ["Tegretol", "تيجريتول"], "antiepileptic",
   ["tdm", "cyp3a4_inducer", "pregnancy_avoid", "hla_b1502"], 2)
_d("phenytoin", ["فينيتوين"], ["Epanutin", "Dilantin", "إبانوتين"], "antiepileptic",
   ["tdm", "narrow_ti", "cyp3a4_inducer", "pregnancy_avoid"])
_d("valproate", ["فالبروات", "حمض الفالبرويك", "فالبرويك"], ["Depakine", "Depakote", "Epilim", "ديباكين"], "antiepileptic",
   ["tdm", "hepatotoxic", "teratogen_x"])
_d("levetiracetam", ["ليفيتيراسيتام"], ["Keppra", "كيبرا"], "antiepileptic", [])
_d("gabapentin", ["جابابنتين", "غابابنتين"], ["Neurontin", "نيورونتين"], "gabapentinoid", ["cns_depressant"])
_d("pregabalin", ["بريجابالين"], ["Lyrica", "ليريكا"], "gabapentinoid", ["cns_depressant"])

# --- Antimicrobials -------------------------------------------------------
_d("amoxicillin", ["أموكسيسيلين", "اموكسيسيلين"], ["Amoxil", "Ospamox", "Julphamox", "أموكسيل", "جلفاموكس"], "penicillin", ["penicillin"])
_d("amoxicillin/clavulanate", ["أموكسيسيلين مع كلافيولانات", "اموكسيسيلين كلافولانيك", "كو أموكسيكلاف"],
   ["Augmentin", "Curam", "Megamox", "Amoclan", "أوجمنتين", "اوجمنتين", "كيورام", "ميجاموكس"], "penicillin", ["penicillin", "hepatotoxic"])
_d("ampicillin", ["أمبيسيلين"], ["Penbritin", "Ampicillin"], "penicillin", ["penicillin"])
_d("piperacillin/tazobactam", ["بيبراسيلين تازوباكتام"], ["Tazocin", "Zosyn", "تازوسين"], "penicillin", ["penicillin"])
_d("cephalexin", ["سيفالكسين", "سيفاليكسين"], ["Keflex", "Ceporex", "كيفلكس"], "cephalosporin", ["cephalosporin"])
_d("cefuroxime", ["سيفوروكسيم"], ["Zinnat", "Zinacef", "زينات"], "cephalosporin", ["cephalosporin"])
_d("ceftriaxone", ["سيفترياكسون"], ["Rocephin", "Triaxone", "روسيفين"], "cephalosporin", ["cephalosporin"])
_d("meropenem", ["ميروبينيم"], ["Meronem", "ميرونيم"], "carbapenem", ["carbapenem"])
_d("azithromycin", ["أزيثرومايسين", "ازيثرومايسين"], ["Zithromax", "Azomycin", "زيثروماكس"], "macrolide", ["macrolide", "qt_known"])
_d("clarithromycin", ["كلاريثرومايسين"], ["Klacid", "Biaxin", "كلاسيد"], "macrolide",
   ["macrolide", "qt_known", "cyp3a4_strong_inhibitor", "pgp_inhibitor"])
_d("erythromycin", ["إريثرومايسين", "اريثرومايسين"], ["Erythrocin", "إريثروسين"], "macrolide",
   ["macrolide", "qt_known", "cyp3a4_moderate_inhibitor"])
_d("ciprofloxacin", ["سيبروفلوكساسين"], ["Ciprobay", "Cipro", "Ciprodar", "سيبروباي", "سيبرو"], "fluoroquinolone",
   ["fluoroquinolone", "qt_known", "chelation_sensitive", "lowers_seizure_threshold", "mg_worsen", "cyp1a2_inhibitor"])
_d("levofloxacin", ["ليفوفلوكساسين"], ["Tavanic", "Levaquin", "تافانيك"], "fluoroquinolone",
   ["fluoroquinolone", "qt_known", "chelation_sensitive", "lowers_seizure_threshold", "mg_worsen"])
_d("moxifloxacin", ["موكسيفلوكساسين"], ["Avelox", "أفيلوكس"], "fluoroquinolone",
   ["fluoroquinolone", "qt_known", "chelation_sensitive", "lowers_seizure_threshold", "mg_worsen"])
_d("doxycycline", ["دوكسيسايكلين", "دوكسيسيكلين"], ["Vibramycin", "Doxydar", "فيبرامايسين"], "tetracycline",
   ["tetracycline", "chelation_sensitive", "pregnancy_avoid"])
_d("tetracycline", ["تتراسيكلين", "تيتراسيكلين"], ["Tetracycline"], "tetracycline", ["tetracycline", "chelation_sensitive", "pregnancy_avoid"])
_d("metronidazole", ["ميترونيدازول"], ["Flagyl", "فلاجيل"], "nitroimidazole", ["disulfiram_like"])
_d("co-trimoxazole", ["كوتريموكسازول", "سلفاميثوكسازول تريميثوبريم"], ["Septrin", "Bactrim", "سبترين", "باكتريم"], "sulfonamide_ab",
   ["sulfonamide_antibiotic", "k_raising", "g6pd_risk", "pregnancy_caution"])
_d("trimethoprim", ["تريميثوبريم"], ["Trimopan"], "antifolate_ab", ["k_raising"])
_d("nitrofurantoin", ["نيتروفورانتوين"], ["Macrobid", "Macrodantin", "Uvamin", "ماكروبيد", "يوفامين"], "nitrofuran",
   ["g6pd_risk", "beers_avoid"])
_d("gentamicin", ["جنتاميسين", "جنتامايسين"], ["Garamycin", "جاراميسين"], "aminoglycoside",
   ["aminoglycoside", "nephrotoxic", "tdm", "mg_worsen", "pregnancy_avoid"])
_d("amikacin", ["أميكاسين"], ["Amikin"], "aminoglycoside", ["aminoglycoside", "nephrotoxic", "tdm", "mg_worsen"])
_d("vancomycin", ["فانكومايسين", "فانكوميسين"], ["Vancocin", "فانكوسين"], "glycopeptide", ["nephrotoxic", "tdm"])
_d("fluconazole", ["فلوكونازول"], ["Diflucan", "ديفلوكان"], "azole", ["qt_known", "cyp2c9_inhibitor", "cyp3a4_moderate_inhibitor"])
_d("ketoconazole", ["كيتوكونازول"], ["Nizoral", "نيزورال"], "azole", ["qt_possible", "cyp3a4_strong_inhibitor", "hepatotoxic", "pgp_inhibitor"])
_d("itraconazole", ["إيتراكونازول", "ايتراكونازول"], ["Sporanox", "سبورانوكس"], "azole",
   ["qt_possible", "cyp3a4_strong_inhibitor", "hf_worsen", "pgp_inhibitor"])
_d("rifampicin", ["ريفامبيسين", "ريفامبين"], ["Rifadin", "Rimactane", "ريفادين"], "rifamycin", ["cyp3a4_inducer", "hepatotoxic"])
_d("isoniazid", ["أيزونيازيد", "ايزونيازيد"], ["INH", "Isoniazid"], "antitb", ["hepatotoxic"])
_d("ritonavir", ["ريتونافير"], ["Norvir", "Paxlovid"], "antiviral", ["cyp3a4_strong_inhibitor"])
_d("hydroxychloroquine", ["هيدروكسي كلوروكين"], ["Plaquenil", "بلاكونيل"], "antimalarial", ["qt_known"])
_d("chloroquine", ["كلوروكين"], ["Nivaquine", "Aralen"], "antimalarial", ["qt_known", "g6pd_risk"])
_d("primaquine", ["بريماكين"], ["Primaquine"], "antimalarial", ["g6pd_risk"])
_d("dapsone", ["دابسون"], ["Dapsone"], "sulfone", ["g6pd_risk"])

# --- Respiratory / allergy -------------------------------------------------
_d("salbutamol", ["سالبيوتامول", "ألبوتيرول"], ["Ventolin", "Butalin", "فنتولين"], "saba", [])
_d("montelukast", ["مونتيلوكاست"], ["Singulair", "سينجولير"], "ltra", [])
_d("theophylline", ["ثيوفيلين"], ["Theodur", "Uniphyllin", "ثيودور"], "methylxanthine", ["tdm", "narrow_ti", "lowers_seizure_threshold"], 1)
_d("loratadine", ["لوراتادين"], ["Clarityne", "Claritine", "كلاريتين"], "antihistamine_2g", [])
_d("fexofenadine", ["فيكسوفينادين"], ["Telfast", "Allegra", "تلفاست"], "antihistamine_2g", [])
_d("cetirizine", ["سيتريزين"], ["Zyrtec", "Zyrtal", "زيرتك"], "antihistamine_2g", [])
_d("diphenhydramine", ["ديفينهيدرامين"], ["Benadryl", "Allergyl", "بينادريل"], "antihistamine_1g",
   ["anticholinergic", "beers_avoid", "cns_depressant"], 3)
_d("chlorpheniramine", ["كلورفينيرامين"], ["Piriton", "Anallerge", "بيريتون"], "antihistamine_1g",
   ["anticholinergic", "beers_avoid", "cns_depressant"], 3)
_d("hydroxyzine", ["هيدروكسيزين"], ["Atarax", "أتاراكس"], "antihistamine_1g",
   ["anticholinergic", "beers_avoid", "cns_depressant", "qt_possible"], 3)
_d("promethazine", ["بروميثازين"], ["Phenergan", "فينرجان"], "antihistamine_1g",
   ["anticholinergic", "beers_avoid", "cns_depressant", "qt_possible"], 3)

# --- Others ---------------------------------------------------------------
_d("allopurinol", ["ألوبيورينول", "الوبيورينول"], ["Zyloric", "Zyloprim", "زيلوريك"], "xanthine_oxidase_inh", ["hla_b5801"])
_d("colchicine", ["كولشيسين", "كولشيسن"], ["Colchicine", "Colcrys", "كولشيسين"], "antigout", ["cyp3a4_sensitive"], 1)
_d("azathioprine", ["أزاثيوبرين", "ازاثيوبرين"], ["Imuran", "إيموران"], "immunosuppressant", ["tpmt"])
_d("methotrexate", ["ميثوتريكسات"], ["Methotrexate", "Trexall", "ميثوتريكسات"], "antimetabolite",
   ["hepatotoxic", "teratogen_x", "nephrotoxic"])
_d("tacrolimus", ["تاكروليموس"], ["Prograf", "Advagraf", "بروجراف"], "calcineurin_inh",
   ["tdm", "narrow_ti", "nephrotoxic", "cyp3a4_sensitive", "qt_possible"])
_d("cyclosporine", ["سيكلوسبورين"], ["Sandimmun", "Neoral", "ساندیمون", "نيورال"], "calcineurin_inh",
   ["tdm", "narrow_ti", "nephrotoxic", "cyp3a4_sensitive"])
_d("isotretinoin", ["أيزوتريتينوين", "ايزوتريتينوين"], ["Roaccutane", "Acnotin", "روأكيوتان", "روكتان"], "retinoid", ["teratogen_x"])
_d("potassium chloride", ["كلوريد البوتاسيوم", "بوتاسيوم"], ["Slow-K", "K-Dur", "سلو كي"], "electrolyte", ["k_raising", "potassium"])
_d("calcium carbonate", ["كربونات الكالسيوم", "كالسيوم", "calcium"], ["Calcium-Sandoz", "Caltrate", "Os-Cal", "كالسيوم ساندوز", "كالتريت"],
   "supplement", ["polyvalent_cation"])
_d("ferrous sulfate", ["كبريتات الحديد", "حديد", "ferrous sulphate", "iron"], ["Ferro-Gradumet", "Feroglobin", "Fefol", "فيروجلوبين", "فيفول"],
   "supplement", ["polyvalent_cation"])
_d("combined oral contraceptive", ["حبوب منع الحمل المركبة", "حبوب منع الحمل", "إيثينيل استراديول"],
   ["Yasmin", "Microgynon", "Diane-35", "ياسمين", "ميكروجينون"], "hormonal_contraceptive", ["inducer_sensitive"])
_d("tizanidine", ["تيزانيدين"], ["Sirdalud", "Zanaflex", "سيردالود"], "muscle_relaxant", ["cns_depressant", "cyp1a2_sensitive"])
_d("st john's wort", ["نبتة سانت جون", "عشبة القديس يوحنا", "هيوفاريقون"], ["Hypericum", "Jarsin"], "herbal",
   ["cyp3a4_inducer", "serotonergic"])
_d("oxybutynin", ["أوكسي بوتينين", "أوكسيبوتينين", "اوكسيبوتينين"], ["Ditropan", "Urotrol", "ديتريوبان"], "antimuscarinic",
   ["anticholinergic", "beers_avoid", "cns_depressant"], 3)
_d("solifenacin", ["سوليفيناسين"], ["Vesicare", "فيسيكير"], "antimuscarinic", ["anticholinergic", "beers_avoid"], 3)
_d("tamsulosin", ["تامسولوسين"], ["Omnic", "Flomax", "أومنيك"], "alpha_blocker", ["alpha_blocker"])
_d("finasteride", ["فيناسترايد"], ["Proscar", "Propecia", "بروسكار"], "5ari", [])
_d("cholecalciferol", ["فيتامين د", "كوليكالسيفيرول", "فيتامين د٣"], ["Vidrop", "Devit-3", "فيدروب", "ديفيت"], "vitamin", [])
_d("folic acid", ["حمض الفوليك", "فوليك أسيد"], ["Folvite", "Folic Acid", "فولفيت"], "vitamin", [])
_d("methylprednisolone", ["ميثيل بريدنيزولون"], ["Solu-Medrol", "Medrol", "سولو ميدرول"], "corticosteroid", [])
_d("ranitidine", ["رانيتيدين"], ["Zantac", "زنتاك"], "h2_blocker", ["beers_avoid"], 1)

# ---------------------------------------------------------------------------
# Therapeutic classes for which duplication is clinically meaningful.
# ---------------------------------------------------------------------------
DUPLICATE_CLASSES = {
    "nsaid": ("مضادات الالتهاب غير الستيرويدية", "NSAIDs"),
    "ssri": ("مثبطات استرداد السيروتونين", "SSRIs"),
    "snri": ("SNRIs", "SNRIs"),
    "acei": ("مثبطات الإنزيم المحول", "ACE inhibitors"),
    "arb": ("حاصرات مستقبلات الأنجيوتنسين", "ARBs"),
    "statin": ("الستاتينات", "statins"),
    "ppi": ("مثبطات مضخة البروتون", "PPIs"),
    "benzodiazepine": ("البنزوديازيبينات", "benzodiazepines"),
    "opioid": ("الأفيونات", "opioids"),
    "sulfonylurea": ("السلفونيل يوريا", "sulfonylureas"),
    "beta_blocker": ("حاصرات بيتا", "beta-blockers"),
    "anticoagulant": ("مضادات التخثر", "anticoagulants"),
    "macrolide": ("الماكروليدات", "macrolides"),
    "fluoroquinolone": ("الفلوروكينولونات", "fluoroquinolones"),
    "antipsychotic": ("مضادات الذهان", "antipsychotics"),
    "ccb_nondhp": ("حاصرات الكالسيوم غير الديهيدروبيريدينية", "non-DHP CCBs"),
}

# ---------------------------------------------------------------------------
# Curated pairwise DDIs with mechanism (bilingual). Complements DDInter, which
# provides severity only. Keys are frozensets of two generics.
# ---------------------------------------------------------------------------
def _pair(a, b, severity, mech_ar, mech_en, mgmt_ar, mgmt_en):
    return frozenset((a, b)), {"severity": severity, "mechanism_ar": mech_ar, "mechanism_en": mech_en,
                               "management_ar": mgmt_ar, "management_en": mgmt_en, "source": "curated"}


CURATED_DDI: dict[frozenset, dict] = dict([
    _pair("simvastatin", "clarithromycin", "contraindicated",
          "الكلاريثرومايسين مثبط قوي لـ CYP3A4 فيرفع تركيز السيمفاستاتين بشدة → اعتلال عضلي وانحلال الربيدات",
          "Clarithromycin strongly inhibits CYP3A4, markedly raising simvastatin levels → myopathy/rhabdomyolysis",
          "أوقف السيمفاستاتين مؤقتاً طوال فترة المضاد الحيوي أو استخدم أزيثرومايسين",
          "Hold simvastatin during the course or use azithromycin"),
    _pair("simvastatin", "itraconazole", "contraindicated", "تثبيط قوي لـ CYP3A4 → انحلال الربيدات",
          "Strong CYP3A4 inhibition → rhabdomyolysis", "ممنوع الجمع", "Do not co-administer"),
    _pair("simvastatin", "ketoconazole", "contraindicated", "تثبيط قوي لـ CYP3A4 → انحلال الربيدات",
          "Strong CYP3A4 inhibition → rhabdomyolysis", "ممنوع الجمع", "Do not co-administer"),
    _pair("simvastatin", "gemfibrozil", "contraindicated",
          "الجيمفيبروزيل يثبط OATP1B1 وجلوكرنة الستاتين → خطر انحلال الربيدات",
          "Gemfibrozil inhibits OATP1B1/statin glucuronidation → rhabdomyolysis",
          "استخدم فينوفايبرات بدلاً منه", "Use fenofibrate instead"),
    _pair("simvastatin", "amiodarone", "major", "الأميودارون يثبط أيض السيمفاستاتين",
          "Amiodarone inhibits simvastatin metabolism", "لا تتجاوز 20 ملغ يومياً من السيمفاستاتين",
          "Do not exceed simvastatin 20 mg/day"),
    _pair("warfarin", "fluconazole", "major", "الفلوكونازول يثبط CYP2C9 → ارتفاع INR ونزيف",
          "Fluconazole inhibits CYP2C9 → raised INR and bleeding", "راقب INR خلال 3-5 أيام وخفض الجرعة",
          "Check INR within 3-5 days and reduce dose"),
    _pair("warfarin", "metronidazole", "major", "يثبط أيض S-warfarin → ارتفاع INR",
          "Inhibits S-warfarin metabolism → raised INR", "راقب INR عن قرب أو اختر بديلاً",
          "Monitor INR closely or choose an alternative"),
    _pair("warfarin", "co-trimoxazole", "major", "تثبيط CYP2C9 وإزاحة من البروتين → نزيف",
          "CYP2C9 inhibition and protein-binding displacement → bleeding", "تجنب أو راقب INR بشدة",
          "Avoid or monitor INR intensively"),
    _pair("warfarin", "amiodarone", "major", "تثبيط CYP2C9/1A2/3A4 → ارتفاع INR تدريجياً لأسابيع",
          "CYP2C9/1A2/3A4 inhibition → INR rises over weeks", "خفض الوارفارين 30-50% وراقب INR",
          "Reduce warfarin 30-50% and monitor INR"),
    _pair("warfarin", "ciprofloxacin", "moderate", "تثبيط CYP1A2 وتغير فلورا الأمعاء → ارتفاع INR",
          "CYP1A2 inhibition and gut-flora effects → raised INR", "راقب INR", "Monitor INR"),
    _pair("warfarin", "rifampicin", "major", "الريفامبيسين محفز قوي → انخفاض شديد في فعالية الوارفارين",
          "Rifampicin is a strong inducer → loss of anticoagulation", "تجنب أو زد الجرعة بمراقبة INR",
          "Avoid or titrate with frequent INR"),
    _pair("clopidogrel", "omeprazole", "moderate", "الأوميبرازول يثبط CYP2C19 فيقلل تفعيل الكلوبيدوجريل",
          "Omeprazole inhibits CYP2C19, reducing clopidogrel activation", "استخدم بانتوبرازول بدلاً منه",
          "Use pantoprazole instead"),
    _pair("clopidogrel", "esomeprazole", "moderate", "تثبيط CYP2C19 يقلل تفعيل الكلوبيدوجريل",
          "CYP2C19 inhibition reduces clopidogrel activation", "استخدم بانتوبرازول", "Use pantoprazole"),
    _pair("sildenafil", "nitroglycerin", "contraindicated", "تآزر في توسيع الأوعية عبر cGMP → هبوط ضغط شديد",
          "Synergistic cGMP-mediated vasodilation → profound hypotension", "ممنوع الجمع (24 ساعة على الأقل بينهما)",
          "Contraindicated (separate by >= 24 h)"),
    _pair("sildenafil", "isosorbide mononitrate", "contraindicated", "هبوط ضغط شديد", "Profound hypotension",
          "ممنوع الجمع", "Contraindicated"),
    _pair("tadalafil", "nitroglycerin", "contraindicated", "هبوط ضغط شديد", "Profound hypotension",
          "ممنوع الجمع (48 ساعة على الأقل)", "Contraindicated (separate by >= 48 h)"),
    _pair("tadalafil", "isosorbide mononitrate", "contraindicated", "هبوط ضغط شديد", "Profound hypotension",
          "ممنوع الجمع", "Contraindicated"),
    _pair("methotrexate", "co-trimoxazole", "major", "تآزر في تثبيط حمض الفوليك ونقص إطراح الميثوتريكسات → تثبيط نخاع",
          "Additive antifolate effect and reduced clearance → marrow suppression", "تجنب الجمع", "Avoid combination"),
    _pair("methotrexate", "trimethoprim", "major", "تآزر مضاد الفولات → تثبيط نخاع", "Additive antifolate → marrow suppression",
          "تجنب الجمع", "Avoid combination"),
    _pair("azathioprine", "allopurinol", "major", "الألوبيورينول يثبط زانثين أوكسيداز الذي يكسر الأزاثيوبرين → سمية نخاع",
          "Allopurinol blocks xanthine oxidase metabolism of azathioprine → marrow toxicity",
          "خفض الأزاثيوبرين إلى 25% من الجرعة أو تجنب", "Reduce azathioprine to 25% or avoid"),
    _pair("lithium", "ibuprofen", "major", "مضادات الالتهاب تقلل إطراح الليثيوم الكلوي → تسمم", "NSAIDs reduce lithium clearance → toxicity",
          "تجنب أو راقب مستوى الليثيوم", "Avoid or monitor lithium level"),
    _pair("lithium", "diclofenac", "major", "تقليل إطراح الليثيوم → تسمم", "Reduced lithium clearance → toxicity",
          "تجنب أو راقب المستوى", "Avoid or monitor level"),
    _pair("lithium", "hydrochlorothiazide", "major", "الثيازيد يزيد إعادة امتصاص الليثيوم → تسمم",
          "Thiazides increase lithium reabsorption → toxicity", "تجنب أو خفض الجرعة وراقب", "Avoid or reduce dose and monitor"),
    _pair("lithium", "enalapril", "major", "مثبطات ACE تقلل إطراح الليثيوم", "ACE inhibitors reduce lithium clearance",
          "راقب مستوى الليثيوم", "Monitor lithium level"),
    _pair("lithium", "lisinopril", "major", "مثبطات ACE تقلل إطراح الليثيوم", "ACE inhibitors reduce lithium clearance",
          "راقب مستوى الليثيوم", "Monitor lithium level"),
    _pair("lithium", "ramipril", "major", "مثبطات ACE تقلل إطراح الليثيوم", "ACE inhibitors reduce lithium clearance",
          "راقب مستوى الليثيوم", "Monitor lithium level"),
    _pair("digoxin", "amiodarone", "major", "تثبيط P-gp يرفع الديجوكسين", "P-gp inhibition raises digoxin",
          "خفض الديجوكسين 50% وراقب المستوى", "Halve digoxin and monitor level"),
    _pair("digoxin", "verapamil", "major", "تثبيط P-gp + تآزر في إبطاء العقدة الأذينية البطينية",
          "P-gp inhibition + additive AV-nodal block", "خفض الجرعة وراقب النبض والمستوى", "Reduce dose; monitor HR and level"),
    _pair("digoxin", "clarithromycin", "major", "تثبيط P-gp يرفع الديجوكسين", "P-gp inhibition raises digoxin",
          "استخدم أزيثرومايسين أو راقب المستوى", "Use azithromycin or monitor level"),
    _pair("verapamil", "metoprolol", "major", "تآزر في إبطاء القلب وإحصار AV وتثبيط الانقباض",
          "Additive bradycardia, AV block and negative inotropy", "تجنب خصوصاً الوريدي", "Avoid, especially IV"),
    _pair("verapamil", "bisoprolol", "major", "تآزر في إبطاء القلب وإحصار AV", "Additive bradycardia and AV block",
          "تجنب أو راقب بدقة", "Avoid or monitor closely"),
    _pair("verapamil", "atenolol", "major", "تآزر في إبطاء القلب وإحصار AV", "Additive bradycardia and AV block",
          "تجنب أو راقب بدقة", "Avoid or monitor closely"),
    _pair("ciprofloxacin", "theophylline", "major", "تثبيط CYP1A2 → تسمم الثيوفيلين (تشنجات، اضطراب نظم)",
          "CYP1A2 inhibition → theophylline toxicity (seizures, arrhythmia)", "تجنب أو خفض الجرعة وراقب المستوى",
          "Avoid or reduce dose and monitor level"),
    _pair("ciprofloxacin", "tizanidine", "contraindicated", "تثبيط CYP1A2 يرفع التيزانيدين 10 أضعاف → هبوط ضغط وتخدير",
          "CYP1A2 inhibition raises tizanidine ~10x → hypotension, sedation", "ممنوع الجمع", "Contraindicated"),
    _pair("carbamazepine", "combined oral contraceptive", "major", "تحفيز إنزيمي يقلل فعالية حبوب منع الحمل → حمل غير مخطط",
          "Enzyme induction reduces contraceptive efficacy", "استخدم وسيلة غير هرمونية أو لولب",
          "Use non-hormonal method or IUD"),
    _pair("rifampicin", "combined oral contraceptive", "major", "تحفيز قوي يفشل منع الحمل", "Strong induction → contraceptive failure",
          "وسيلة إضافية غير هرمونية", "Use additional non-hormonal method"),
    _pair("valproate", "meropenem", "major", "الكاربابينيمات تخفض مستوى الفالبروات بشدة → نوبات صرع",
          "Carbapenems sharply lower valproate levels → seizures", "اختر مضاداً حيوياً آخر", "Choose another antibiotic"),
    _pair("isotretinoin", "doxycycline", "contraindicated", "خطر ارتفاع الضغط داخل القحف الحميد",
          "Risk of pseudotumor cerebri", "ممنوع الجمع", "Contraindicated"),
    _pair("isotretinoin", "tetracycline", "contraindicated", "خطر ارتفاع الضغط داخل القحف الحميد",
          "Risk of pseudotumor cerebri", "ممنوع الجمع", "Contraindicated"),
    _pair("colchicine", "clarithromycin", "major", "تثبيط CYP3A4 وP-gp → تسمم الكولشيسين (قاتل أحياناً)",
          "CYP3A4 + P-gp inhibition → colchicine toxicity (can be fatal)",
          "تجنب، وممنوع في القصور الكلوي/الكبدي", "Avoid; contraindicated in renal/hepatic impairment"),
    _pair("fluoxetine", "tamoxifen", "major", "تثبيط CYP2D6 يمنع تحويل التاموكسيفين إلى إندوكسيفين الفعال",
          "CYP2D6 inhibition prevents conversion to active endoxifen", "اختر مضاد اكتئاب آخر مثل سيتالوبرام",
          "Choose another antidepressant (e.g. citalopram)"),
    _pair("levothyroxine", "calcium carbonate", "moderate", "الكالسيوم يقلل امتصاص الليفوثيروكسين",
          "Calcium reduces levothyroxine absorption", "افصل بينهما 4 ساعات", "Separate by 4 hours"),
    _pair("levothyroxine", "ferrous sulfate", "moderate", "الحديد يقلل امتصاص الليفوثيروكسين", "Iron reduces absorption",
          "افصل بينهما 4 ساعات", "Separate by 4 hours"),
    _pair("metformin", "co-trimoxazole", "minor", "التريميثوبريم يقلل الإطراح الأنبوبي للميتفورمين",
          "Trimethoprim reduces tubular secretion of metformin", "راقب سكر الدم", "Monitor glucose"),
    _pair("ketoconazole", "midazolam", "contraindicated", "تثبيط CYP3A4 يرفع الميدازولام الفموي ~15 ضعفاً → تخدير مطوّل",
          "CYP3A4 inhibition raises oral midazolam ~15x → prolonged sedation", "ممنوع الجمع", "Contraindicated"),
])

# ---------------------------------------------------------------------------
# CYP3A4 sensitive substrates: (severity with strong inhibitor, severity with inducer)
# ---------------------------------------------------------------------------
CYP3A4_SUBSTRATES = {
    "simvastatin": ("contraindicated", "moderate"),
    "atorvastatin": ("moderate", "moderate"),
    "midazolam": ("contraindicated", "moderate"),
    "alprazolam": ("major", "moderate"),
    "colchicine": ("major", "minor"),
    "tacrolimus": ("major", "major"),
    "cyclosporine": ("major", "major"),
    "rivaroxaban": ("major", "major"),
    "apixaban": ("major", "major"),
    "ticagrelor": ("contraindicated", "major"),
    "quetiapine": ("major", "moderate"),
    "sildenafil": ("moderate", "moderate"),
    "tadalafil": ("moderate", "moderate"),
    "amlodipine": ("moderate", "minor"),
    "combined oral contraceptive": ("minor", "major"),
    "methadone": ("major", "major"),
    "fentanyl": ("major", "moderate"),
    "oxycodone": ("major", "moderate"),
    "carbamazepine": ("major", "info"),
}

# ---------------------------------------------------------------------------
# Renal rules (CrCl, mL/min, Cockcroft-Gault). List of (crcl_below, severity, ar, en)
# Evaluated from the lowest threshold up; first match wins.
# ---------------------------------------------------------------------------
RENAL_RULES = {
    "metformin": [(30, "contraindicated", "ممنوع عند تصفية < 30 (خطر حماض لبني)", "Contraindicated if CrCl/eGFR < 30 (lactic acidosis)"),
                  (45, "moderate", "لا تبدأ به عند 30-45، وخفض الجرعة القصوى إلى 1000 ملغ/يوم",
                   "Do not initiate at 30-45; cap at 1000 mg/day")],
    "nitrofurantoin": [(30, "major", "تجنب عند تصفية < 30 (عدم فعالية وسمية)", "Avoid if CrCl < 30 (ineffective, toxic)")],
    "dabigatran": [(15, "contraindicated", "ممنوع عند تصفية < 15", "Contraindicated if CrCl < 15"),
                   (30, "major", "تجنب عند < 30 (أو 75 ملغ مرتين في الرجفان الأذيني حسب النشرة الأمريكية)",
                    "Avoid < 30 (US AF label: 75 mg BID only)"),
                   (50, "moderate", "قيّم خفض الجرعة وخطر النزيف", "Consider dose reduction / bleeding risk")],
    "rivaroxaban": [(15, "contraindicated", "تجنب عند تصفية < 15", "Avoid if CrCl < 15"),
                    (50, "moderate", "في الرجفان الأذيني: 15 ملغ يومياً عند تصفية 15-50", "AF: 15 mg daily for CrCl 15-50")],
    "enoxaparin": [(30, "moderate", "خفض الجرعة العلاجية إلى 1 ملغ/كغ مرة يومياً", "Reduce to 1 mg/kg once daily")],
    "gentamicin": [(60, "moderate", "عدّل الفاصل الزمني وراقب المستوى ووظائف الكلى", "Extend interval, monitor levels and renal function")],
    "amikacin": [(60, "moderate", "عدّل الفاصل الزمني وراقب المستوى", "Extend interval, monitor levels")],
    "vancomycin": [(60, "moderate", "اضبط الجرعة حسب AUC/المستوى", "Dose by AUC/levels")],
    "spironolactone": [(30, "major", "تجنب عند تصفية < 30 (فرط بوتاسيوم)", "Avoid if CrCl < 30 (hyperkalaemia)")],
    "eplerenone": [(30, "contraindicated", "ممنوع عند تصفية < 30", "Contraindicated if CrCl < 30")],
    "potassium chloride": [(30, "major", "خطر فرط بوتاسيوم شديد", "High hyperkalaemia risk")],
    "allopurinol": [(60, "moderate", "ابدأ بجرعة منخفضة (≤ 100 ملغ) وزد تدريجياً", "Start low (<= 100 mg) and titrate")],
    "gabapentin": [(60, "moderate", "خفض الجرعة حسب التصفية", "Reduce dose per CrCl")],
    "pregabalin": [(60, "moderate", "خفض الجرعة حسب التصفية", "Reduce dose per CrCl")],
    "lithium": [(30, "major", "تجنب عند < 30 أو راقب بدقة", "Avoid if < 30 or monitor closely")],
    "digoxin": [(50, "moderate", "خفض الجرعة وراقب المستوى", "Reduce dose and monitor level")],
    "ciprofloxacin": [(50, "moderate", "عدّل الجرعة/الفاصل", "Adjust dose/interval")],
    "levofloxacin": [(50, "moderate", "عدّل الجرعة/الفاصل", "Adjust dose/interval")],
    "co-trimoxazole": [(15, "major", "تجنب عند < 15", "Avoid if < 15"), (30, "moderate", "خفض الجرعة 50%", "Halve the dose")],
    "tramadol": [(30, "moderate", "كل 12 ساعة بحد أقصى 200 ملغ/يوم", "q12h, max 200 mg/day")],
    "morphine": [(30, "major", "تراكم المستقلبات النشطة → تثبيط تنفس", "Active metabolites accumulate → respiratory depression")],
    "codeine": [(30, "major", "تجنب (تراكم المستقلبات)", "Avoid (metabolite accumulation)")],
    "glibenclamide": [(60, "major", "تجنب في القصور الكلوي (هبوط سكر مطوّل)", "Avoid in CKD (prolonged hypoglycaemia)")],
    "sitagliptin": [(30, "moderate", "25 ملغ يومياً", "25 mg daily"), (45, "moderate", "50 ملغ يومياً", "50 mg daily")],
    "colchicine": [(30, "moderate", "خفض الجرعة وتجنب التكرار", "Reduce dose; avoid repeat courses")],
    "methotrexate": [(30, "contraindicated", "ممنوع عند تصفية < 30", "Contraindicated if CrCl < 30"),
                     (60, "moderate", "خفض الجرعة 50% وراقب", "Reduce dose ~50% and monitor")],
}
NSAID_RENAL = (30, "major", "تجنب مضادات الالتهاب عند تصفية < 30 (فشل كلوي حاد)", "Avoid NSAIDs if CrCl < 30 (AKI)")

# ---------------------------------------------------------------------------
# Pregnancy / lactation
# ---------------------------------------------------------------------------
PREGNANCY_RULES = {
    "isotretinoin": ("contraindicated", "مسخ شديد للجنين", "Potent teratogen"),
    "warfarin": ("contraindicated", "اعتلال الجنين بالوارفارين (الثلث الأول) ونزيف؛ استبدله بالهيبارين منخفض الوزن",
                 "Warfarin embryopathy and bleeding; switch to LMWH (except selected mechanical valves)"),
    "valproate": ("contraindicated", "عيوب الأنبوب العصبي وتأثيرات عصبية نمائية", "Neural-tube defects and neurodevelopmental harm"),
    "methotrexate": ("contraindicated", "مُجهض ومسخ", "Abortifacient and teratogen"),
    "misoprostol": ("contraindicated", "يسبب الإجهاض", "Causes abortion"),
    "_raas": ("contraindicated", "مثبطات ACE/ARB: سمية جنينية كلوية وقلة السائل الأمنيوسي (الثلث الثاني والثالث)",
              "ACEi/ARB: fetal renal toxicity, oligohydramnios (2nd/3rd trimester)"),
    "_tetracycline": ("major", "تلون الأسنان وتثبيط نمو العظام بعد الأسبوع 15", "Tooth discolouration / bone growth after week 15"),
    "_nsaid_20w": ("major", "بعد الأسبوع 20: قلة السائل الأمنيوسي وانغلاق القناة الشريانية مبكراً",
                   ">= 20 weeks: oligohydramnios and premature ductus closure"),
    "lithium": ("major", "تشوه إبشتاين القلبي؛ يحتاج مراقبة متخصصة", "Ebstein anomaly risk; specialist monitoring"),
    "carbamazepine": ("major", "عيوب الأنبوب العصبي؛ حمض فوليك بجرعة عالية ومتابعة", "Neural-tube defects; high-dose folate"),
    "phenytoin": ("major", "متلازمة الهيدانتوين الجنينية", "Fetal hydantoin syndrome"),
    "amiodarone": ("major", "خلل الغدة الدرقية الجنيني", "Fetal thyroid dysfunction"),
    "gentamicin": ("moderate", "سمية سمعية/كلوية جنينية محتملة", "Possible fetal oto/nephrotoxicity"),
    "_fluoroquinolone": ("moderate", "تجنب إن وُجد بديل (مخاوف غضروفية)", "Avoid if alternative exists (cartilage concerns)"),
    "co-trimoxazole": ("moderate", "مضاد فولات في الثلث الأول؛ خطر اليرقان النووي قرب الولادة",
                       "Antifolate in 1st trimester; kernicterus risk near term"),
    "paroxetine": ("moderate", "ارتباط بتشوهات قلبية في الثلث الأول", "Associated with cardiac malformations (1st trimester)"),
    "_statin": ("moderate", "يُوقف عادةً أثناء الحمل", "Usually discontinued in pregnancy"),
    "_benzodiazepine": ("moderate", "متلازمة الرضيع الرخو والانسحاب الوليدي", "Floppy-infant syndrome / neonatal withdrawal"),
}
LACTATION_RULES = {
    "codeine": ("contraindicated", "خطر تثبيط تنفس الرضيع (استقلاب سريع CYP2D6)", "Infant respiratory depression (CYP2D6 ultra-rapid)"),
    "tramadol": ("contraindicated", "خطر تثبيط تنفس الرضيع", "Infant respiratory depression"),
    "methotrexate": ("contraindicated", "سمية للرضيع", "Infant toxicity"),
    "lithium": ("major", "يفرز بكميات كبيرة في الحليب", "Significant milk transfer"),
    "amiodarone": ("major", "يفرز في الحليب ويؤثر على الغدة الدرقية للرضيع", "Milk transfer; infant thyroid effects"),
    "isotretinoin": ("contraindicated", "غير آمن أثناء الرضاعة", "Not safe in breastfeeding"),
}

# ---------------------------------------------------------------------------
# Paediatrics: generic -> (age_below_years, severity, ar, en)
# ---------------------------------------------------------------------------
PEDIATRIC_RULES = {
    "aspirin": (16, "major", "متلازمة راي عند الأطفال (إلا بوصف تخصصي كمرض كاواساكي)", "Reye syndrome (except specialist use, e.g. Kawasaki)"),
    "codeine": (12, "contraindicated", "ممنوع تحت 12 سنة (تثبيط تنفسي قاتل)", "Contraindicated < 12 years (fatal respiratory depression)"),
    "tramadol": (12, "contraindicated", "ممنوع تحت 12 سنة", "Contraindicated < 12 years"),
    "tetracycline": (8, "major", "تلون الأسنان الدائم", "Permanent tooth discolouration"),
    "doxycycline": (8, "moderate", "مقبول للدورات القصيرة (≤ 21 يوماً) فقط عند الحاجة", "Acceptable only for short courses (<= 21 days) when indicated"),
    "ciprofloxacin": (18, "moderate", "تجنب إن وُجد بديل (اعتلال المفاصل)", "Avoid if alternative exists (arthropathy)"),
    "levofloxacin": (18, "moderate", "تجنب إن وُجد بديل", "Avoid if alternative exists"),
    "moxifloxacin": (18, "moderate", "تجنب إن وُجد بديل", "Avoid if alternative exists"),
    "promethazine": (2, "contraindicated", "ممنوع تحت سنتين (تثبيط تنفسي قاتل)", "Contraindicated < 2 years (fatal respiratory depression)"),
    "metoclopramide": (1, "contraindicated", "ممنوع تحت سنة (أعراض خارج هرمية)", "Contraindicated < 1 year (EPS)"),
    "loperamide": (2, "contraindicated", "ممنوع تحت سنتين", "Contraindicated < 2 years"),
}

# ---------------------------------------------------------------------------
# Elderly (>= 65) — AGS Beers 2023 subset (tag "beers_avoid" + specifics)
# ---------------------------------------------------------------------------
BEERS_SPECIFIC = {
    "glibenclamide": ("major", "سلفونيل يوريا طويلة المفعول: هبوط سكر مطوّل", "Long-acting SU: prolonged hypoglycaemia"),
    "glimepiride": ("moderate", "خطر هبوط سكر؛ يفضل بدائل", "Hypoglycaemia risk; prefer alternatives"),
    "_nsaid": ("moderate", "تجنب الاستخدام المزمن (نزيف هضمي، قصور كلوي) إلا بحماية المعدة",
               "Avoid chronic use (GI bleed, AKI) unless gastroprotected"),
    "warfarin": ("minor", "يُفضل DOAC عند البدء الجديد إلا لموانع", "Prefer a DOAC for new starts unless contraindicated"),
    "rivaroxaban": ("minor", "خطر نزيف أعلى من أبيكسابان للاستخدام الطويل", "Higher bleeding than apixaban long-term"),
}
BEERS_GENERIC_MSG = ("moderate", "دواء غير مناسب لكبار السن حسب معايير Beers 2023 (تخدير، سقوط، هذيان)",
                     "Potentially inappropriate in older adults (AGS Beers 2023: sedation, falls, delirium)")

# ---------------------------------------------------------------------------
# Drug-disease contraindications
# condition -> synonyms; rules: (condition, selector, severity, ar, en)
# selector: "tag:<tag>" or "drug:<generic>" or "cls:<class>"
# ---------------------------------------------------------------------------
CONDITIONS = {
    "asthma": ["ربو", "أزمة صدرية", "حساسية صدر", "asthma"],
    "copd": ["انسداد رئوي مزمن", "copd", "emphysema", "انتفاخ الرئة"],
    "heart_failure": ["فشل القلب", "قصور القلب", "ضعف عضلة القلب", "heart failure", "chf", "hfref"],
    "epilepsy": ["صرع", "تشنجات", "نوبات صرع", "epilepsy", "seizure"],
    "peptic_ulcer": ["قرحة", "نزيف هضمي", "نزيف معدي", "peptic ulcer", "gi bleed", "gastrointestinal bleed"],
    "g6pd": ["g6pd", "انيميا الفول", "أنيميا الفول", "فوال", "نقص انزيم g6pd"],
    "myasthenia": ["وهن عضلي", "الوهن العضلي الوبيل", "myasthenia"],
    "angle_closure_glaucoma": ["جلوكوما", "زرق", "المياه الزرقاء", "glaucoma"],
    "bph": ["تضخم البروستاتا", "تضخم البروستات", "bph", "prostatic hyperplasia"],
    "long_qt": ["متلازمة qt الطويلة", "اطالة qt", "long qt"],
    "liver_disease": ["تليف الكبد", "تشمع الكبد", "مرض الكبد", "فشل كبدي", "cirrhosis", "liver disease", "hepatic impairment"],
    "dementia": ["خرف", "زهايمر", "dementia", "alzheimer"],
    "gout": ["نقرس", "gout"],
    "bradycardia": ["بطء القلب", "بطء النبض", "إحصار قلبي", "bradycardia", "heart block"],
    "falls": ["سقوط متكرر", "سقطات", "falls"],
    "hyperkalemia": ["ارتفاع البوتاسيوم", "hyperkalemia", "hyperkalaemia"],
    "alcohol_use": ["كحول", "شرب الكحول", "alcohol", "alcohol use"],
}

DISEASE_RULES = [
    ("asthma", "tag:nonselective_bb", "contraindicated", "حاصرات بيتا غير الانتقائية تسبب تشنج القصبات في الربو",
     "Non-selective beta-blockers cause bronchospasm in asthma"),
    ("copd", "tag:nonselective_bb", "moderate", "يفضل حاصر بيتا انتقائي للقلب (بيسوبرولول)", "Prefer a cardioselective beta-blocker"),
    ("heart_failure", "tag:hf_worsen", "major", "يفاقم فشل القلب (احتباس سوائل أو تثبيط الانقباض)",
     "Worsens heart failure (fluid retention / negative inotropy)"),
    ("epilepsy", "tag:lowers_seizure_threshold", "major", "يخفض عتبة التشنج", "Lowers seizure threshold"),
    ("peptic_ulcer", "tag:nsaid", "major", "مضادات الالتهاب تزيد خطر النزيف الهضمي", "NSAIDs increase GI bleeding risk"),
    ("peptic_ulcer", "tag:anticoagulant", "major", "تاريخ نزيف هضمي مع مضاد تخثر: قيّم الخطر وأضف حماية",
     "Prior GI bleed on anticoagulation: assess risk, add PPI"),
    ("g6pd", "tag:g6pd_risk", "major", "خطر انحلال الدم في نقص G6PD", "Haemolysis risk in G6PD deficiency"),
    ("myasthenia", "tag:mg_worsen", "major", "قد يفاقم الوهن العضلي (أزمة وهن)", "May precipitate myasthenic crisis"),
    ("myasthenia", "tag:macrolide", "moderate", "قد يفاقم الوهن العضلي", "May worsen myasthenia"),
    ("angle_closure_glaucoma", "tag:anticholinergic", "major", "مضادات الكولين قد تحرض الجلوكوما مغلقة الزاوية",
     "Anticholinergics may precipitate angle-closure glaucoma"),
    ("bph", "tag:anticholinergic", "moderate", "خطر احتباس البول", "Risk of urinary retention"),
    ("long_qt", "tag:qt_known", "contraindicated", "ممنوع في متلازمة QT الطويلة", "Contraindicated in long-QT syndrome"),
    ("long_qt", "tag:qt_possible", "major", "تجنب في متلازمة QT الطويلة", "Avoid in long-QT syndrome"),
    ("liver_disease", "drug:methotrexate", "contraindicated", "ممنوع في مرض الكبد", "Contraindicated in liver disease"),
    ("liver_disease", "drug:valproate", "contraindicated", "ممنوع في مرض الكبد الكبير (فشل كبدي)", "Contraindicated in significant hepatic disease"),
    ("liver_disease", "drug:ketoconazole", "contraindicated", "ممنوع (سمية كبدية)", "Contraindicated (hepatotoxicity)"),
    ("liver_disease", "tag:nsaid", "major", "في التليف: فشل كلوي ونزيف واحتباس سوائل", "In cirrhosis: AKI, bleeding, fluid retention"),
    ("liver_disease", "drug:paracetamol", "moderate", "مسموح بجرعة مخفضة (≤ 2 غ/يوم)", "Allowed at reduced dose (<= 2 g/day)"),
    ("liver_disease", "tag:benzodiazepine", "moderate", "قد يحرض الاعتلال الدماغي الكبدي", "May precipitate hepatic encephalopathy"),
    ("liver_disease", "tag:opioid", "moderate", "خفض الجرعة؛ خطر الاعتلال الدماغي", "Reduce dose; encephalopathy risk"),
    ("liver_disease", "drug:metformin", "moderate", "تجنب في القصور الكبدي (حماض لبني)", "Avoid in hepatic impairment (lactic acidosis)"),
    ("liver_disease", "tag:hepatotoxic", "moderate", "دواء سام للكبد: راقب وظائف الكبد", "Hepatotoxic drug: monitor LFTs"),
    ("dementia", "tag:anticholinergic", "major", "مضادات الكولين تفاقم الإدراك وتسبب الهذيان", "Anticholinergics worsen cognition / delirium"),
    ("dementia", "tag:antipsychotic", "major", "زيادة الوفيات والسكتات عند مرضى الخرف", "Increased mortality and stroke in dementia"),
    ("dementia", "tag:benzodiazepine", "major", "تدهور إدراكي وسقوط", "Cognitive decline and falls"),
    ("gout", "tag:gout_worsen", "moderate", "الثيازيد يرفع حمض اليوريك", "Thiazides raise uric acid"),
    ("bradycardia", "tag:beta_blocker", "major", "يفاقم بطء القلب/الإحصار", "Worsens bradycardia / heart block"),
    ("bradycardia", "tag:ccb_nondhp", "major", "يفاقم بطء القلب/الإحصار", "Worsens bradycardia / heart block"),
    ("bradycardia", "drug:digoxin", "major", "يفاقم بطء القلب", "Worsens bradycardia"),
    ("falls", "tag:benzodiazepine", "major", "يزيد السقوط والكسور", "Increases falls and fractures"),
    ("falls", "tag:antipsychotic", "moderate", "يزيد السقوط", "Increases falls"),
    ("falls", "cls:z_drug", "major", "يزيد السقوط والكسور", "Increases falls and fractures"),
    ("hyperkalemia", "tag:k_raising", "major", "يرفع البوتاسيوم أكثر", "Further raises potassium"),
    ("hyperkalemia", "tag:raas", "major", "يرفع البوتاسيوم", "Raises potassium"),
]

# ---------------------------------------------------------------------------
# Allergy groups and cross-reactivity
# group -> synonyms (allergy text) ; CROSS: allergy group -> [(selector, severity, ar, en)]
# ---------------------------------------------------------------------------
ALLERGY_GROUPS = {
    "penicillin": ["بنسلين", "البنسلين", "penicillin", "amoxicillin", "أموكسيسيلين", "اموكسيسيلين", "augmentin", "أوجمنتين", "اوجمنتين",
                   "ampicillin", "أمبيسيلين"],
    "cephalosporin": ["سيفالوسبورين", "cephalosporin", "ceftriaxone", "سيفترياكسون", "cephalexin", "سيفالكسين", "cefuroxime"],
    "sulfa": ["سلفا", "سلفوناميد", "sulfa", "sulfonamide", "septrin", "bactrim", "سبترين", "باكتريم", "co-trimoxazole"],
    "nsaid": ["مضادات الالتهاب", "nsaid", "ibuprofen", "brufen", "بروفين", "ايبوبروفين", "diclofenac", "voltaren", "فولتارين",
              "aspirin", "أسبرين", "اسبرين"],
    "acei_angioedema": ["وذمة وعائية", "angioedema", "تورم الشفاه من دواء الضغط"],
    "macrolide": ["ماكروليد", "macrolide", "azithromycin", "زيثروماكس", "clarithromycin", "كلاسيد", "erythromycin"],
    "fluoroquinolone": ["كينولون", "quinolone", "ciprofloxacin", "سيبرو", "levofloxacin", "تافانيك"],
    "opioid": ["مورفين", "morphine", "codeine", "كودايين"],
}
ALLERGY_CROSS = {
    "penicillin": [("tag:penicillin", "contraindicated", "حساسية بنسلين: ممنوع أي بنسلين", "Penicillin allergy: avoid all penicillins"),
                   ("tag:cephalosporin", "moderate",
                    "تفاعل متصالب منخفض (~1-2%، أقل مع الأجيال الحديثة)؛ تجنب إن كان التفاعل تأقاً أو سلسلة جانبية مشابهة",
                    "Low cross-reactivity (~1-2%, lower with later generations); avoid after anaphylaxis or similar side chain"),
                   ("tag:carbapenem", "minor", "تفاعل متصالب < 1%؛ يُعطى بحذر", "Cross-reactivity < 1%; give with caution")],
    "cephalosporin": [("tag:cephalosporin", "contraindicated", "حساسية سيفالوسبورين", "Cephalosporin allergy"),
                      ("tag:penicillin", "moderate", "احتمال تفاعل متصالب", "Possible cross-reactivity")],
    "sulfa": [("tag:sulfonamide_antibiotic", "contraindicated", "حساسية سلفا: ممنوع السلفوناميدات المضادة للجراثيم",
               "Sulfa allergy: avoid sulfonamide antibiotics"),
              ("tag:sulfonamide_nonantibiotic", "minor",
               "التفاعل المتصالب مع السلفوناميدات غير المضادة للجراثيم نادر؛ راقب",
               "Cross-reactivity with non-antibiotic sulfonamides is rare; monitor")],
    "nsaid": [("tag:nsaid", "major", "تفاعل متصالب بين مثبطات COX-1 (خصوصاً في الربو المحرض بالأسبرين)",
               "Cross-reactivity among COX-1 inhibitors (esp. aspirin-exacerbated respiratory disease)"),
              ("tag:nsaid_aspirin", "major", "تفاعل متصالب مع الأسبرين", "Cross-reactivity with aspirin"),
              ("tag:cox2", "moderate", "مثبطات COX-2 عادة متحملة لكن بحذر", "COX-2 inhibitors usually tolerated; use caution")],
    "acei_angioedema": [("tag:acei", "contraindicated", "تاريخ وذمة وعائية: ممنوع كل مثبطات ACE",
                         "History of angioedema: all ACE inhibitors contraindicated"),
                        ("tag:arb", "moderate", "ARB ممكن بحذر شديد (خطر تكرار منخفض)", "ARB possible with caution (low recurrence risk)")],
    "macrolide": [("tag:macrolide", "contraindicated", "حساسية ماكروليد", "Macrolide allergy")],
    "fluoroquinolone": [("tag:fluoroquinolone", "contraindicated", "حساسية كينولون", "Fluoroquinolone allergy")],
    "opioid": [("tag:opioid", "moderate", "تحقق من نوع التفاعل (حساسية حقيقية أم آثار جانبية)؛ اختر فئة كيميائية مختلفة",
                "Verify reaction type (true allergy vs side effect); choose a different chemical class")],
}

# ---------------------------------------------------------------------------
# Drug-food interactions (counselling)
# ---------------------------------------------------------------------------
FOOD_RULES = [
    ({"simvastatin", "atorvastatin"}, "grapefruit", "moderate", "الجريب فروت", "grapefruit",
     "يثبط CYP3A4 المعوي فيرفع مستوى الستاتين؛ تجنبه", "Inhibits intestinal CYP3A4 → raises statin levels; avoid"),
    ({"warfarin"}, "vitamin_k", "moderate", "الأطعمة الغنية بفيتامين K (الخضار الورقية)", "vitamin-K-rich foods (leafy greens)",
     "حافظ على كمية ثابتة ولا تغيرها فجأة", "Keep intake consistent; avoid sudden changes"),
    ({"phenelzine", "selegiline", "moclobemide", "linezolid"}, "tyramine", "major", "الأطعمة الغنية بالتيرامين (الأجبان المعتقة، اللحوم المصنعة)",
     "tyramine-rich foods (aged cheese, cured meats)", "خطر أزمة ارتفاع ضغط", "Risk of hypertensive crisis"),
    ({"ciprofloxacin", "levofloxacin", "moxifloxacin", "doxycycline", "tetracycline", "levothyroxine"}, "dairy", "moderate",
     "الحليب ومنتجات الألبان والكالسيوم والحديد", "dairy, calcium, iron",
     "تقلل الامتصاص؛ افصل بساعتين إلى أربع", "Reduce absorption; separate by 2-4 hours"),
    ({"metronidazole"}, "alcohol", "moderate", "الكحول", "alcohol",
     "تجنب الكحول أثناء العلاج و72 ساعة بعده", "Avoid alcohol during and 72 h after"),
    ({"paracetamol"}, "alcohol", "moderate", "الكحول المزمن", "chronic alcohol", "يزيد السمية الكبدية", "Increases hepatotoxicity"),
    ({"theophylline"}, "caffeine", "minor", "الكافيين", "caffeine", "يزيد آثار الثيوفيلين الجانبية", "Adds to theophylline adverse effects"),
]

# ---------------------------------------------------------------------------
# Therapeutic drug monitoring targets (education reference)
# ---------------------------------------------------------------------------
TDM_TARGETS = {
    "warfarin": ("INR 2-3 (2.5-3.5 لبعض الصمامات)", "INR 2-3 (2.5-3.5 for some mechanical valves)"),
    "digoxin": ("0.5-0.9 نانوغرام/مل في فشل القلب", "0.5-0.9 ng/mL in heart failure"),
    "lithium": ("0.6-1.0 ملمول/لتر (صيانة)", "0.6-1.0 mmol/L (maintenance)"),
    "phenytoin": ("10-20 ميكروغرام/مل (صحح للألبومين)", "10-20 mcg/mL (correct for albumin)"),
    "carbamazepine": ("4-12 ميكروغرام/مل", "4-12 mcg/mL"),
    "valproate": ("50-100 ميكروغرام/مل", "50-100 mcg/mL"),
    "theophylline": ("10-20 ميكروغرام/مل", "10-20 mcg/mL"),
    "gentamicin": ("قمة وقاع حسب طريقة الجرعة؛ قاع < 1 ملغ/لتر للجرعة اليومية الواحدة", "Peak/trough per regimen; trough < 1 mg/L for once-daily"),
    "amikacin": ("قاع < 5 ملغ/لتر", "Trough < 5 mg/L"),
    "vancomycin": ("AUC24/MIC 400-600", "AUC24/MIC 400-600"),
    "tacrolimus": ("قاع حسب العضو المزروع والوقت منذ الزرع", "Trough per organ and time since transplant"),
    "cyclosporine": ("قاع حسب البروتوكول", "Trough per protocol"),
}
