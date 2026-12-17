# أنواع البيانات والبنى (Schemas) — المرجع التقني الكامل

> توثق هذه الوثيقة **العقود البيانية (Data Contracts)** الكاملة داخل منصة MedAI حرفياً من الكود المصدري: `medai/schemas.py`، `medai/medsafety.py`، `medai/drug_kb.py`، `medai/drug_data.py`، `medai/scoring.py`، `medai/formatting.py`، `medai/config.py`، `medai/corpus.py`، و`medai/synth.py`.
> أي تعديل على هذه الحقول أو المخططات يجب أن يتوافق مع اختبارات التحقق في مجلد `tests/` (مثل `test_schemas.py`، `test_medsafety.py`، `test_scoring.py`، و`test_corpus.py`)؛ وإلا سيتوقف خط الأنابيب أو التقييم.

---

## الفهرس

1. [خريطة الملفات والبنى البيانية](#1-خريطة-الملفات-والبنى-البيانية)
2. [الحالة السريرية `Case` وبنود التقييم `ChecklistItem`](#2-الحالة-السريرية-case-وبنود-التقييم-checklistitem)
3. [سجل المريض لمحرك السلامة `Patient`](#3-سجل-المريض-لمحرك-السلامة-patient)
4. [مخرجات محرك السلامة `Finding` و`SafetyReport`](#4-مخرجات-محرك-السلامة-finding-وsafetyreport)
5. [مخرجات تقييم OSCE `ItemResult` و`ScoreReport`](#5-مخرجات-تقييم-osce-itemresult-وscorereport)
6. [قاعدة الأدوية `DrugMatch` و`DrugKB` وجداول `drug_data.py`](#6-قاعدة-الأدوية-drugmatch-وdrugkb-وجداول-drug_datapy)
7. [عيّنات التدريب الموحّدة `ChatML Sample` وملفات Curation](#7-عيّنات-التدريب-الموحّدة-chatml-sample-وملفات-curation)
8. [ملفات العتاد `ModelProfile` وأوزان المزيج](#8-ملفات-العتاد-modelprofile-وأوزان-المزيج)
9. [كتالوج ملفات JSON / JSONL / TSV الناتجة](#9-كتالوج-ملفات-json--jsonl--tsv-الناتجة)
10. [مصفوفة فرض العقود في الاختبارات](#10-مصفوفة-فرض-العقود-في-الاختبارات)

---

## 1. خريطة الملفات والبنى البيانية

| الملف المصدري | البنى والثوابت المعرّفة داخله | الدور في المنصة |
|---|---|---|
| `medai/schemas.py` | `ChecklistItem` · `Case` · `validate_case_dict` · `default_history_checklist` | وحدة الحقيقة السريرية للمريض الافتراضي، المختبر، والممتحن |
| `medai/medsafety.py` | `Patient` · `Finding` · `SafetyReport` · `MedSafetyEngine` | محرك السلامة الدوائية الحتمي ذو الـ20 عائلة فحص |
| `medai/drug_kb.py` | `DrugMatch` · `DrugKB` · `download_ddinter` · `rxnorm_brands` | تطبيع الأسماء بـ5 مستويات وفهارس DDInter / RxNorm |
| `medai/drug_data.py` | `DRUGS` (`179`) · `CURATED_DDI` (`45`) · `13` جدول قواعد آخر | الجداول المنسّقة المرجعية للسلامة الدوائية |
| `medai/scoring.py` | `ItemResult` · `ScoreReport` · `evaluate` · `STUDENT_PROFILES` | حاسبة درجات OSCE الحتمية (`0–100`) ومحاكاة الطلاب |
| `medai/formatting.py` | `to_chatml` · `dedupe_samples` · `grouped_split` · `mix_tasks` | بناء عينات ChatML، إزالة التكرار، والخلط والتقسيم المعزول |
| `medai/config.py` | `ModelProfile` · `PROFILES` · `TASK_MIX` · `LANGUAGE_MIX` · `SEED` | المسارات، اختيار العتاد، ونسب اللغات والمهام |
| `medai/corpus.py` | `Source` · `SOURCES` · `BENCHMARKS` · `EXCLUDED` · `LostLetters` · `Decontaminator` | سجل المصادر المعرفية المثبّتة وبوابات منع التلوث |
| `medai/synth.py` | `TeacherConfig` · `ResponseCache` · `RateLimiter` · `Teacher` | عميل المعلم الاختياري مع كاش ذري بـ `sha256` |

---

## 2. الحالة السريرية `Case` وبنود التقييم `ChecklistItem`

تُعدّ `Case` وحدة العمل المركزية في المنصة. تضم المنصة **11 حالة بذرية مكتوبة بخبرة سريرية** في `medai/seeds/` (`cardio`, `acute`, `special`, `pediatric`, `chronic`)، وتُوسَّع بالمعلم وفق المخطط ذاته إلى `data/cases/all_cases.jsonl`.

### 2.1 البنية العليا لـ `Case`

```python
@dataclass
class Case:
    case_id: str                     # مثال: "cardio_acs_001" | "gen_cardiology_001"
    specialty: str                   # التخصص الطبي (12 تخصصاً معتمداً في nb02)
    difficulty: str                  # "easy" | "moderate" | "hard"
    language: str                    # "ar" | "en" (البذور: "ar" دائماً)
    patient: dict[str, Any]          # الهوية الديموغرافية والشخصية
    history: dict[str, Any]          # القصة المرضية، السوابق، الأدوية، الحساسية
    vitals: dict[str, str]           # العلامات الحيوية (≥ 5 مفاتيح)
    hidden: dict[str, Any]           # التشخيص، التفريقي، والفحوصات المطلوبة/المنهية
    investigations: dict[str, dict]  # اسم الفحص -> {result_ar, result_en, unit, ref, flag}
    checklist: list[ChecklistItem]   # قائمة مهارات المحطة الخاصة بالحالة
    teaching_points_ar: list[str]
    teaching_points_en: list[str]
    source: str = "seed"             # "seed_expert" في البذور | "teacher" في المولّد
```

### 2.2 تفاصيل القواميس الفرعية

| القسم | المفاتيح الإلزامية والمعتمدة | النوع والقواعد الحرجة |
|---|---|---|
| **`patient`** | `name_ar`, `name_en`, `age`, `sex_ar`, `sex_en`, `occupation_ar/en`, `living_ar/en` | `age` عدد ضمن `(0, 120)`؛ ثنائية اللغة إلزامية في الحالات البذرية. |
| **`history`** | `chief_complaint_ar/en`, `hpi_ar/en`, `pmh_ar/en`, `psh_ar/en`, `medications`, `allergies`, `family_ar/en`, `social_ar/en`, `ros_ar/en` | `pmh_*` و`psh_*` و`medications` و`allergies` **يجب أن تكون `list[str]`**؛ وتُترك `medications` و`allergies` مشتركة بأسماء واضحة ليقرأها محرك السلامة. عادةً يضم `hpi_ar` شدة بصيغة `8/10` يلتقطها regex المريض الآلي. |
| **`vitals`** | `BP`, `HR`, `RR`, `Temp`, `SpO2` (+ `Other` اختياري) | يفرض `test_schemas.py` وجود `>= 5` مفاتيح. لا تُكشف للمريض الافتراضي إلا إذا ذكر الطالب أنه قاسها. |
| **`hidden`** | `diagnosis_ar`, `diagnosis_en`, `diagnosis_aliases_ar[]`, `diagnosis_aliases_en[]`, `differential_ar/en`, `key_positives_ar`, `key_negatives_ar`, `investigations` | **`diagnosis_aliases_*` إلزامية:** يعتمد عليها كل من `leaks_diagnosis` و`score_diagnosis`. يحوي `hidden.investigations` قوائم `required[]` و`optional[]` و`discouraged[]`. |
| **`investigations[test]`** | `result_ar`, `result_en`, `unit`, `ref`, `flag` (`"↑"` / `"↓"` / `""`) | تُغذّي `lab_prompt`؛ أي فحص غير موجود هنا يُرجع نتيجة طبيعية محايدة. |

### 2.3 `ChecklistItem` وقائمة التاريخ الافتراضية

```python
@dataclass
class ChecklistItem:
    id: str                      # معرّف مستقر مثل "hpi_opqrst" أو "no_nsaid"
    phase: str                   # history | exam | investigations | diagnosis | management | safety
    text_ar: str
    text_en: str
    keywords_ar: list[str]       # كلمات ينطقها الطالب فعلياً (غير فارغة)
    keywords_en: list[str]
    weight: float = 1.0
    critical: bool = False       # إغفالها يُسجَّل في missed_critical
```

* **`matches(utterance)`:** تبحث أولاً في `contains_any(utterance, keywords_ar + keywords_en)` بعد `normalize_ar`، ثم تجري مطابقة تضمين خفيفة مع نص البند نفسه (`text_ar` / `text_en`).
* **`default_history_checklist()`:** تضيف تلقائياً **18 بنداً معيارياً** للتاريخ المرضي فوق بنود الحالة الخاصة:
  * **بنود حرجة بوزن `1.2` (`critical=True`):** `meds` (الأدوية الحالية)، `allergies` (الحساسية الدوائية)، `red_flags` (علامات الخطر).
  * **بوزن `1.0`:** `open_question`, `onset`, `location`, `character`, `severity`, `timing`, `associated`, `pmh`, `social`.
  * **بوزن `0.8 / 0.7 / 0.6 / 0.5`:** `radiation (0.8)`, `family (0.7)`, `ros (0.6)`, `ideas_concerns (0.6)`, `intro_consent (0.5)`, `summarise (0.5)`.

### 2.4 التحقق من الصلاحية (`validate_case_dict` مقابل بوابة الدفتر 02)

| مستوى التحقق | الشروط المفروضة |
|---|---|
| **`validate_case_dict(d)`** (`medai/schemas.py`) | وجود المفاتيح الخمسة العليا؛ `patient.{name_ar, age, sex_ar}`؛ `age ∈ (0, 120)`؛ `history.{chief_complaint_ar, hpi_ar, allergies}`؛ `hidden.diagnosis_ar`؛ `investigations` كـ `dict`؛ و`checklist` بطول **`>= 6`** مع `id, phase, text_ar` و**`keywords_ar` غير فارغة** لكل بند. |
| **بوابة `nb02` الأشد صرامة** | رفض إذا `len(checklist) < 10`؛ قص ما زاد عن `16`؛ رفض التشخيص المكرر عبر `normalize_ar(diagnosis_ar)`؛ واستبعاد أي حالة تخلو من `investigations` بعد الدمج. |

---

## 3. سجل المريض لمحرك السلامة `Patient`

```python
@dataclass
class Patient:
    age: float
    sex: str = "male"                            # "male" | "female"
    weight_kg: float | None = None
    serum_creatinine_mg_dl: float | None = None
    pregnant: bool = False
    gestational_weeks: int | None = None
    lactating: bool = False
    conditions: list[str] = field(default_factory=list)
    allergies: list[str] = field(default_factory=list)
    current_meds: list[str] = field(default_factory=list)
```

* **`condition_keys() -> set[str]`:** تطابق النصوص العربية والإنجليزية في `conditions` مع قاموس المرادفات `CONDITIONS` المكوّن من **17 مفتاحاً مرضياً**: `asthma`, `copd`, `heart_failure`, `epilepsy`, `peptic_ulcer`, `g6pd`, `myasthenia`, `angle_closure_glaucoma`, `bph`, `long_qt`, `liver_disease`, `dementia`, `gout`, `bradycardia`, `falls`, `hyperkalemia`, `alcohol_use`.
* **الاستخراج التلقائي عبر `patient_from_case(case)` (`medai/authoring.py`):**
  * `serum_creatinine_mg_dl`: يُستخلص أول رقم ضمن النطاق `[0.2, 15.0]` من أي فحص اسمه يحوي `creatinine` أو `كرياتينين`.
  * `weight_kg`: يُستخلص من فحص `weight`/`الوزن` ضمن `[2.0, 250.0]`؛ وإلا يُقدَّر افتراضياً من العمر والجنس (`<1y → 10`, `<5y → 16`, `<10y → 28`, `<16y → 50`, وإلا `75` للذكر و`62` للأنثى).
  * `pregnant`: `True` إذا كان التخصص `obstetrics`/`pregnancy` أو وردت `حامل`/`pregnan` في السوابق المرضية.

---

## 4. مخرجات محرك السلامة `Finding` و`SafetyReport`

### 4.1 `Finding` — وحدة التنبيه الدوائي

```python
@dataclass
class Finding:
    category: str        # إحدى الفئات الـ20 أدناه
    severity: str        # contraindicated | major | moderate | minor | info
    drugs: list[str]     # الأسماء العلمية المطبّعة (أو النص الأصلي إن كان مجهولاً)
    message_ar: str
    message_en: str
    management_ar: str = ""
    management_en: str = ""
    mechanism_ar: str = ""
    mechanism_en: str = ""
    source: str = "rule" # rule | kb | curated | ddinter | allergy | acb | beers_2023
```

* **قيم `category` المعتمدة (20 فئة):** `name`, `ddi`, `duplication`, `qt`, `serotonin`, `cns`, `bleeding`, `potassium`, `nephrotoxicity`, `hepatotoxicity`, `renal`, `hepatic`, `pregnancy`, `lactation`, `pediatric`, `elderly`, `allergy`, `disease`, `food`, `tdm`.
* **ترتيب الشدة (`SEVERITY_ORDER`):** `contraindicated (4) > major (3) > moderate (2) > minor (1) > info (0)`.

### 4.2 `SafetyReport` — التقرير الشامل للوصفة

```python
@dataclass
class SafetyReport:
    normalized: list[dict]   # [{query, generic, method, confidence}] لكل دواء
    unknown: list[str]       # الأدوية التي فشلت في التطبيع (تُعرض صراحةً ولا تُخمَّن)
    crcl_ml_min: float | None
    findings: list[Finding]  # مفردة ومرتّبة تنازلياً حسب rank
    patient: Patient
    prescription: list[str]
```

| الخاصية / الطريقة | السلوك الدقيق |
|---|---|
| `max_severity()` | أعلى شدة في جميع النتائج، أو `"none"` إذا خلت القائمة. |
| `clinical_max_severity` | أعلى شدة **بعد استثناء فئات الإرشاد والتسمية (`food`, `tdm`, `name`)** — وهي المدخل المعتمد في `scoring.evaluate`. |
| `counts()` | قاموس بعدد النتائج لكل مستوى من المستويات الخمسة (`contraindicated` → `info`). |
| `to_engine_block(language, max_lines=60)` | يبني كتلة Markdown المرجعية المحقونة في `PHARMACIST` و`EXAMINER` (سطر CrCl + الأسماء المجهولة + حتى `60` سطراً من النتائج المرتّبة). |
| `to_dict()` | يُنتج `{normalized, unknown, crcl_ml_min, max_severity, counts, findings}` للتسجيل والتصدير. |

---

## 5. مخرجات تقييم OSCE `ItemResult` و`ScoreReport`

```python
@dataclass
class ItemResult:
    id: str
    phase: str
    status: str          # "done" | "partial" | "missed"
    weight: float
    critical: bool
    evidence: str = ""   # أول 160 حرفاً من عبارة الطالب المطابقة

@dataclass
class ScoreReport:
    history_score: float          # من 30
    exam_score: float             # من 15
    investigation_score: float    # من 15
    diagnosis_score: float        # من 20
    management_score: float       # من 20
    safety_penalty: float         # −min(10, 4×contraindicated + 1.5×major)
    total: float                  # محصور في [0.0, 100.0]
    items: list[ItemResult]
    missed_critical: list[str]    # معرّفات البنود الحرجة التي حالتها "missed"
    investigations: dict          # {required, ordered, matched, missing, unnecessary, discouraged_ordered}
    notes: list[str]              # ملاحظات التدبير + "diagnosis: correct|partial|incorrect|not_stated"
```

* **`checklist_block(language)`:** تصدر أسطراً مضغوطة بصيغة `- [{status}] ({phase}, w={weight}{, CRITICAL}) {id}` لحقنها في موجّه الممتحن.
* **`STUDENT_PROFILES`:** ثلاث شخصيات معيارية تُستخدم لتوليد بيانات تدريب الممتحن (`excellent`: تغطية `0.95`، تشخيص صحيح `0.9`، وصفة آمنة `0.95`؛ `average`: `0.65` / `0.55` / `0.7`؛ `weak`: `0.35` / `0.2` / `0.4` مع إغفال الحساسية والأدوية).

---

## 6. قاعدة الأدوية `DrugMatch` و`DrugKB` وجداول `drug_data.py`

```python
@dataclass
class DrugMatch:
    query: str                 # النص الأصلي مثل "Glucophage 500 mg"
    generic: str | None        # الاسم العلمي القياسي بحروف صغيرة أو None
    method: str                # "brand" | "alias" | "substring" | "fuzzy" | "none"
    confidence: float          # 1.00 | 0.95 | 0.80 | 0.70 | 0.00
    candidates: list[str]      # حتى 3 مرشحين عند المطابقة الضبابية (fuzzy)
```

### 6.1 فهارس `DrugKB` في الذاكرة
* `alias`: `dict[str, str]` — كل اسم علمي + مرادفاته العربية + علاماته التجارية، مطبّعة جميعاً عبر `normalize_ar`.
* `brands`: `dict[str, str]` — فهرس العلامات التجارية فقط (`508` علامة) لتمييز `method="brand"`.
* `generics`: `set[str]` — الأسماء العلمية القياسية (`179` دواءً).
* `ddi`: `dict[frozenset[str], dict]` — يبدأ بـ `45` زوجاً منسّقاً ثنائي اللغة (`source="curated"`) وتُضاف إليه أزواج DDInter (`source="ddinter"`) دون الكتابة فوق المنسّق.
* `rxnorm`: `dict[str, list[str]]` — أسماء تجارية موسّعة من RxNav.

### 6.2 الإحصاء الدقيق لجداول `medai/drug_data.py` (تم التحقق منه من الكود)

| الجدول | العدد الفعلي | البنية والوظيفة |
|---|---:|---|
| `DRUGS` | **179** مادة | `{ar: [...], brands: [...], cls: str, tags: set[str], acb: int (0–3)}` |
| `CURATED_DDI` | **45** زوجاً | `frozenset((a, b)) → {severity, mechanism_ar/en, management_ar/en, source="curated"}` |
| `DUPLICATE_CLASSES` | **16** فئة | `nsaid`, `ssri`, `snri`, `acei`, `arb`, `statin`, `ppi`, `opioid`… |
| `CYP3A4_SUBSTRATES` | **19** مادة | ركائز CYP3A4 للمرجعية والتداخلات الأيضية |
| `RENAL_RULES` | **26** قاعدة | قوائم `(crcl_below, severity, msg_ar, msg_en)` + `NSAID_RENAL` |
| `PREGNANCY_RULES` | **18** مفتاحاً | `12` دواءً مباشراً + `6` مفاتيح فئوية (`_raas`, `_nsaid_20w`, `_tetracycline`, `_fluoroquinolone`, `_statin`, `_benzodiazepine`) |
| `LACTATION_RULES` | **6** قواعد | قيود الرضاعة (`codeine`, `tramadol`, `methotrexate`, `isotretinoin`…) |
| `PEDIATRIC_RULES` | **11** قاعدة | قيود عمرية `(age_below, severity, msg_ar, msg_en)` |
| `BEERS_SPECIFIC` | **5** أدوية | قواعد صريحة لكبار السن (`>= 65`) + `BEERS_GENERIC_MSG` لوسم `beers_avoid` |
| `CONDITIONS` | **17** حالة | مرادفات عربية/إنجليزية لاستخلاص `Patient.condition_keys()` |
| `DISEASE_RULES` | **34** قاعدة | `(condition, selector, severity, msg_ar, msg_en)` بمحددات `tag:*` / `drug:*` / `cls:*` |
| `ALLERGY_GROUPS` / `ALLERGY_CROSS` | **8** / **8** | مجموعات الحساسية المباشرة وخرائط التفاعل المتصالب |
| `FOOD_RULES` | **7** قواعد | تداخلات دواء–غذاء (`warfarin + vitamin K`, `statin + grapefruit`…) |
| `TDM_TARGETS` | **12** دواءً | أهداف المراقبة الدوائية (`INR 2–3`, `lithium`, `digoxin`…) |

---

## 7. عيّنات التدريب الموحّدة `ChatML Sample` وملفات Curation

```json
{
  "messages": [
    {"role": "system", "content": "قالب الدور..."},
    {"role": "user", "content": "رسالة الطالب أو الطلب..."},
    {"role": "assistant", "content": "رد المريض أو التقرير..."}
  ],
  "task": "patient | lab | pharmacist | examiner | knowledge",
  "lang": "ar | en"
}
```

### الحقول الإضافية وعتبات القبول (`_clean`) حسب المهمة

| المهمة (`task`) | الحقول الإضافية المخزّنة | عتبة `min_chars` |
|---|---|---:|
| `knowledge` | `source`, `source_id`, `group_id` (وفي `drug_names.jsonl`: `source="drug_names"`) | `40` |
| `patient` | `case_id` | `40` |
| `lab` | `case_id` | `20` |
| `pharmacist` | `case_id`, `source` (`deterministic`/`teacher`), `severity`, `scenario` | `60` |
| `examiner` | `case_id`, `score` (الدرجة الحتمية), `source`, `profile`, `variant`, `severity` | `120` |

* **توحيد الأدوار في `to_chatml`:** الرسالة الأولى `system` دائماً؛ وأدوار `assistant`, `patient`, `doctor_ai`, `lab` تُحوَّل إلى `assistant`، بينما أي دور آخر يُحوَّل إلى `user`، مع `.strip()` لكل نص ورفض تكرار المساعد لنص المستخدم حرفياً.
* **أعمدة `Dataset` عند التدريب (`dataset_from_samples`):** تحوّل `messages` عبر `apply_chat_template` إلى `{text, task, lang}` فقط وتُسقط ما يتجاوز `max_seq_length` مع إرجاع إحصاءات `info = {kept, dropped_long, failed, tokens_p50, tokens_p90, tokens_max, max_seq_length}`.

---

## 8. ملفات العتاد `ModelProfile` وأوزان المزيج

```python
@dataclass(frozen=True)
class ModelProfile:
    key: str; model_id: str
    load_in_4bit: bool; load_in_16bit: bool
    max_seq_length: int
    lora_r: int; lora_alpha: int
    per_device_batch: int; grad_accum: int
    min_vram_gb: float; notes: str
```

| `key` | `model_id` | الدقة | السياق | `LoRA (r / α)` | `batch × accum` | شرط الاختيار في `pick_training_profile` |
|---|---|---|---:|---|---|---|
| `a100_qwen35_9b` | `unsloth/Qwen3.5-9B` | `16-bit bf16` | `4096` | `32 / 32` | `2 × 8` | `VRAM >= 38 GB` و`bf16=True` |
| `l4_qwen35_9b` | `unsloth/Qwen3.5-9B` | `16-bit bf16` | `2048` | `16 / 16` | `1 × 16` | `VRAM >= 22 GB` و`bf16=True` |
| `t4_qwen35_4b` | `unsloth/Qwen3.5-4B` | `16-bit bf16` | `2048` | `16 / 16` | `1 × 16` | `VRAM >= 14 GB` و`bf16=True` |
| `t4_qwen3_8b_qlora` | `unsloth/Qwen3-8B-unsloth-bnb-4bit` | `4-bit QLoRA` | `2048` | `32 / 32` | `1 × 16` | هبوط إجباري عند `bf16=False` (مثل بطاقة T4) |

**نسب الخلط المرجعية في `medai/config.py`:**
* `TASK_MIX = {"patient": 0.40, "lab": 0.10, "pharmacist": 0.20, "examiner": 0.15, "knowledge": 0.15}` (للمزيج العام، بينما تمرّر دفاتر `04` و`05` أوزان كل محوّل مباشرة إلى `mix_tasks`).
* `LANGUAGE_MIX = {"ar": 0.70, "en": 0.30}` و`SEED = 3407`.

---

## 9. كتالوج ملفات JSON / JSONL / TSV الناتجة

> **قاعدة الترميز الموحدة:** تُكتب جميع ملفات JSON وJSONL عبر `ensure_ascii=False` حتى يبقى النص العربي مقروءاً وقابلاً للفحص والبحث مباشرةً دون ترميز `\u06xx`.

| الملف | البنية والمفاتيح الدقيقة |
|---|---|
| `data/kb/drug_kb.json` | `{"version": 1, "ddi": {"drugA|drugB": {severity, source, mechanism_*, management_*}}, "rxnorm": {generic: [brands]}}` |
| `data/kb/drug_aliases.tsv` | أعمدة مفصولة بـ Tab: `alias \t generic \t is_brand` (`0` أو `1`) |
| `data/kb/engine_smoke.json` | `{"rows": [...], "severity": {...}, "categories": {...}, "no_finding_cases": [...]}` |
| `data/kb/engine_eval.json` | `{"cases", "scenarios", "intent_table", "severity_counts", "category_counts", "unsafe_no_alert", "brand_accuracy", "brand_failures", "ddi_accuracy", "ddi_failures", "unknown_detected"}` |
| `data/sft/corpus_manifest.json` | `{"seed", "quick_test", "total", "train", "eval", "by_lang", "by_source", "chars", "sources": {key: {repo, revision, license, origin, lang, read, accepted, used, rejected}}, "excluded_sources", "benchmarks", "knowledge_sha256", "clinical_review"}` |
| `data/sft/<adapter>/mix_stats.json` | `{"requested_total", "total", "train", "eval", "weights", "targets", "by_task", "by_lang", "input_tokens_est"}` |
| `outputs/<stage>/run.json` | بصمة التشغيل في `train_stage.py`: `{"data_sha256", "batch", "accum", "epochs", "lr", "profile", "seed"}` |
| `outputs/<adapter>/training_summary.json` | `{"adapter", "model_id", "profile", "load_in_4bit", "load_in_16bit", "max_seq_length", "lora_r", "lora_alpha", "train_samples", "eval_samples", "steps", "epochs", "train_loss", "elapsed_seconds", "quick_test", "bf16", "trainable_pct", "mix"}` (ويضم خرج `train_stage.py` كذلك `eval`, `step`, `max_steps`, `finished`, `init_adapter`, `trainable`, `data`) |
| `outputs/eval/metrics.json` | `{"timestamp", "model_id", "adapters", "quick_test", "metrics": {"engine", "baseline", "model"}, "judge"}` |

---

## 10. مصفوفة فرض العقود في الاختبارات

| السكربت | ما يتحقق منه آلياً لضمان سلامة البنى |
|---|---|
| `tests/test_schemas.py` | اجتياز الـ11 حالة بذرية لـ `validate_case_dict`، تفرد `case_id`، ثنائية اللغة، مطابقة `to_dict()/from_dict()`، طول `default_history_checklist == 18`، وتمثيل جميع المراحل. |
| `tests/test_medsafety.py` | إحصاءات `DrugKB` (`179` مادة، `901` مرادف، `508` علامة، `45` زوجاً منسّقاً)، مطابقة 15 اسماً، و6 سيناريوهات سريرية مع فحص الحساسية والتصالب والدواء المجهول. |
| `tests/test_scoring.py` | فارق الدرجة بين الطالب المتقن (`>=85`؛ `96.1` فعلياً) والضعيف (`<40`؛ `10.6` فعلياً)، خصم الفحوصات المنهي عنها، مطابقة مرادفات التشخيص، وحفاظ `mix_and_split` على فصل الحالات. |
| `tests/test_authoring.py` | جميع الحالات × اللغتين × المستويات الثلاثة: حوار `>=6` جمل، صفر تسريبات، توازن تقارير السلامة، وحصول `excellent` على `>=60`. |
| `tests/test_corpus.py` | تطابق مفاتيح `SOURCES` و`CONVERTERS`، طول SHA-1 يساوي `40`، عدم التقاطع مع `EXCLUDED`، عمل `LostLetters` و`Decontaminator`، وخلو `grouped_split` من التسريب. |
| `tests/test_profiles.py` | التحقق من مخرجات `pick_training_profile` عبر التركيبات الأربع لـ VRAM وBF16. |
| `tests/test_training_data.py` | إزالة التكرار عبر مقارنة المحادثة الكاملة دون حذف أسئلة مختلفة متشابهة الإجابة. |
