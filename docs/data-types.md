# أنواع البيانات والبنى (Schemas) — المرجع الكامل

> كل بنية بيانات في المنصة موثّقة هنا حرفياً من الكود: `medai/schemas.py`،
> `medai/medsafety.py`، `medai/drug_kb.py`، `medai/scoring.py`، `medai/formatting.py`،
> `medai/config.py`. إن أردت إضافة حقل أو تغيير مخطط، هذه هي القائمة التي يجب مواءمتها
> — واختبارات `test_schemas` / `test_scoring` / `test_corpus` ستفشل إن انحراف المخطط.

---

## 0. خريطة الملفات → البنى

| الملف | البنى التي يعرّفها |
|---|---|
| `medai/schemas.py` | `ChecklistItem` · `Case` · `validate_case_dict` · `default_history_checklist` |
| `medai/medsafety.py` | `Patient` · `Finding` · `SafetyReport` · `MedSafetyEngine` |
| `medai/drug_kb.py` | `DrugMatch` · `DrugKB` (فهارس + تحميل DDInter) |
| `medai/drug_data.py` | `DRUGS` · `CURATED_DDI` · 15+ جدول قواعد |
| `medai/scoring.py` | `ItemResult` · `ScoreReport` · `STUDENT_PROFILES` |
| `medai/formatting.py` | عيّنة ChatML · `to_chatml` · `dedupe_samples` · `grouped_split` · `mix_tasks` |
| `medai/config.py` | `ModelProfile` · `PROFILES` · `TASK_MIX` · `LANGUAGE_MIX` · `SEED` |
| `medai/corpus.py` | `Source` · `SOURCES` · `BENCHMARKS` · `EXCLUDED` · `Decontaminator` · `LostLetters` |

---

## 1. حالة سريرية `Case` — وحدة العمل الأساسية

### 1.1 الحقول العليا

```python
@dataclass
class Case:
    case_id: str                    # "cardio_acs_001" | "gen_cardiology_001"
    specialty: str                  # cardiology | acute | … (12 تخصصاً في التوليد)
    difficulty: str                 # easy | moderate | hard
    language: str                   # ar | en  (البذور: ar دائماً)
    patient: dict[str, Any]
    history: dict[str, Any]
    vitals: dict[str, str]
    hidden: dict[str, Any]
    investigations: dict[str, dict] # اسم الفحص → {result_ar, result_en, unit, ref, flag}
    checklist: list[ChecklistItem]
    teaching_points_ar: list[str]
    teaching_points_en: list[str]
    source: str = "seed"            # seed_expert | teacher
```

### 1.2 قواميس فرعية — المفاتيح الدقيقة

**`patient`** (ثنائي اللغة دائماً):

| المفتاح | النوع | مثال |
|---|---|---|
| `name_ar` / `name_en` | str | «خالد الحربي» / "Khalid Al-Harbi" |
| `age` | number ∈ (0, 120) | 58 |
| `sex_ar` / `sex_en` | str | «ذكر» / "male" |
| `occupation_ar/en`, `living_ar/en` | str | «موظف حكومي» / «يعيش مع زوجته وأبنائه» |

**`history`**:

| المفتاح | النوع |
|---|---|
| `chief_complaint_ar/en` | str |
| `hpi_ar/en` | str — نص الحكاية (يحتوي عادةً شدة `8/10` التي يلتقطها regex للشدة) |
| `pmh_ar/en` · `psh_ar/en` | **list[str]** (يفرض `test_schemas`: يجب أن تكون قائمة) |
| `medications` · `allergies` | list[str] — **مشتركة بين اللغتين** (أسماء أدوية لاتينية) |
| `family_ar/en` · `social_ar/en` · `ros_ar/en` | str |

**`hidden`** (لا يظهر للمريض أبداً — مصدر حارس التسريب):

| المفتاح | النوع | الدور |
|---|---|---|
| `diagnosis_ar` / `diagnosis_en` | str | التشخيص المرجعي |
| `diagnosis_aliases_ar[]` / `_en[]` | list[str] | مرادفات للدرجة والتسريب — **إلزامية** (`test_schemas`: بدونها «الدرجة هشة») |
| `differential_ar/en` | list[str] | التشخيصات التفريقية |
| `key_positives_ar` / `key_negatives_ar` | list[str] | علامات إيجابية/سلبية |
| `investigations.required[] / optional[] / discouraged[]` | list[str] | محرّك درجة الفحوصات و«الفحوصات المُنحاة» |

**`vitals`**: `BP, HR, RR, Temp, SpO2` (+ `Other` اختياري) — يفرض `≥ 5` مفاتيح.

**`investigations[اسم]`**:

```python
inv(ar, en, unit="", ref="", flag="") →
  {"result_ar": "0.85 ng/mL (مرتفع)", "result_en": "0.85 ng/mL (elevated)",
   "unit": "ng/mL", "ref": "<0.04", "flag": "↑"}
```

### 1.3 `ChecklistItem` — بنود التقييم

```python
@dataclass
class ChecklistItem:
    id: str                 # "hpi_opqrst", "ecg", "dx_stemi", "no_nsaid"…
    phase: str              # history | exam | investigations | diagnosis | management | safety
    text_ar: str            # ما يجب أن يفعله الطالب
    text_en: str
    keywords_ar: list[str]  # كلمات ينطقها الطالب فعلياً — إلزامية غير فارغة
    keywords_en: list[str]
    weight: float = 1.0     # أهمية نسبية (تجريبي: 0.5 … 2.0)
    critical: bool = False  # إخفاؤه = علامة خطر (يظهر في missed_critical)
```

**`matches(utterance)`** — مساران:

1. `contains_any(utterance, keywords_ar + keywords_en)` — مطابقة substring بعد `normalize_ar`.
2. تضمين خفيف: `normalize(text_ar) ⊆ normalize(utterance)` أو العكس.

**قائمة التاريخ الافتراضية** (`default_history_checklist`) — 18 بنداً:

| الوزن | البنود |
|---|---|
| 1.2 **حرجة** | `meds` · `allergies` · `red_flags` |
| 1.0 | `open_question, onset, location, character, severity, timing, associated, pmh, social, summarise…` |
| 0.8 | `radiation` |
| 0.7 / 0.6 / 0.5 | `family` / `ros, ideas_concerns` / `intro_consent, summarise` |

مجموع الأوزان ≈ 16.5، ويُضاف إليه بنود `phase="history"` الخاصة بالحالة.

### 1.4 التحقق `validate_case_dict(d) -> list[str]` (قائمة فارغة = صالح)

- مفاتيح عليا: `case_id, patient, history, hidden, checklist`.
- إلزامي: `patient.name_ar/age/sex_ar` · `history.chief_complaint_ar/hpi_ar/allergies` ·
  `hidden.diagnosis_ar`.
- `checklist`: قائمة **≥ 6**، كل بند له `id, phase, text_ar` و **`keywords_ar` غير فارغة**.
- `investigations` قاموس؛ `patient.age` رقم في `(0, 120)`.

**بوابة الدفتر 02 أشد:** `< 10` بنود رفض، `> 16` قص، تشخيص مكرر مرفوض، بلا فحوصات مقصوص.

### 1.5 طرق `Case`

| الطريقة | المخرج |
|---|---|
| `to_dict()` / `from_dict()` | تحويل كامل (round-trip مُختبَر) |
| `save(path)` | **إضافة** سطر JSON واحد (`ensure_ascii=False`) |
| `diagnosis_ar/en` | خاصية من `hidden` |
| `allergies_text()` | دمج بـ `" \| "` |
| `active_meds()` | `history["medications"]` |
| `to_prompt_block(lang)` | **ملف المريض المضغوط** داخل قوالب الأدوار: الاسم/العمر/الجنس، المهنة/العيش، الشكوى، الحكاية، pmh بـ `؛`، psh، الأدوية، الحساسية، العائلة، الاجتماعية، ROS، والعلامات الحيوية «فقط إذا قيست» |

---

## 2. مريض المحرك `Patient`

```python
@dataclass
class Patient:
    age: float
    sex: str = "male"                            # male | female
    weight_kg: float | None = None
    serum_creatinine_mg_dl: float | None = None
    pregnant: bool = False
    gestational_weeks: int | None = None         # مخزَّن (يُستخدم لعرض الحمل فقط)
    lactating: bool = False
    conditions: list[str] = field(default_factory=list)   # نصوص عربية/إنجليزية
    allergies: list[str] = field(default_factory=list)
    current_meds: list[str] = field(default_factory=list)

    def condition_keys(self) -> set[str]:
        # يحوّل النصوص إلى مفاتيح عبر مرادفات CONDITIONS (17 حالة):
        # asthma, copd, heart_failure, epilepsy, peptic_ulcer, g6pd, myasthenia,
        # angle_closure_glaucoma, bph, long_qt, liver_disease, dementia, gout,
        # bradycardia, falls, hyperkalemia, alcohol_use
```

`patient_from_case(case)` يبنيه: الجنس من `sex_en/sex_ar`، `conditions = pmh_ar + pmh_en`،
`pregnant` من التخصص أو كلمات الحمل، الكرياتينين من الفحوصات (نطاق `[0.2, 15]`)،
الوزن من فحص `weight` (نطاق `[2, 250]`) أو استدلال عمر (`<1y→10, <5→16, <10→28,
<16→50`، وإلا 75 ذكر / 62 أنثى).

---

## 3. نتيجة المحرك

### 3.1 `Finding` — وحدة النتيجة

```python
@dataclass
class Finding:
    category: str        # name | ddi | duplication | qt | serotonin | cns | bleeding |
                         # potassium | nephrotoxicity | hepatotoxicity | renal | hepatic |
                         # pregnancy | lactation | pediatric | elderly | allergy |
                         # disease | food | tdm
    severity: str        # contraindicated | major | moderate | minor | info
    drugs: list[str]     # الأسماء العلمية المصطلحة
    message_ar: str;  message_en: str
    management_ar: str = "";  management_en: str = ""
    mechanism_ar: str = "";  mechanism_en: str = ""
    source: str = "rule" # rule | kb | curated | ddinter | allergy | acb | beers_2023

    @property
    def rank(self) -> int:  # SEVERITY_ORDER
        return {"contraindicated": 4, "major": 3, "moderate": 2, "minor": 1, "info": 0}[self.severity]
```

- `line_ar()` → `[ممنوع الجمع] drug1 + drug2: الرسالة — الآلية: … — التوصية: …`
- `as_dict()` يضيف `severity_ar` من `SEVERITY_AR`:
  `ممنوع الجمع/الاستخدام · خطير · متوسط · بسيط · معلومة`.

### 3.2 `SafetyReport`

```python
@dataclass
class SafetyReport:
    normalized: list[dict]   # {query, generic, method, confidence} لكل اسم كُتب
    unknown: list[str]       # أسماء لم تُحل — تُعرض ولا تُخمَّن
    crcl_ml_min: float | None
    findings: list[Finding]  # مرتّبة تنازلياً حسب rank
    patient: Patient
    prescription: list[str]
```

| الخاصية | السلوك |
|---|---|
| `max_severity` | أعلى شدة في كل النتائج، `"none"` إن لم يوجد |
| **`clinical_max_severity`** | يستثني فئات `food, tdm, name` (إرشادات فقط) — **هذا المدخل لحساب الدرجة** |
| `counts()` | `{contraindicated: n, major: n, …}` مهيّأ بكل المفاتيح |
| `by_category()` | فئة → قائمة نتائج |
| `to_engine_block(lang, max_lines=60)` | كتلة Markdown تُحقن في prompt الممرّض/الصيدلي: سطر CrCl، الأسماء غير المعروفة، ثم النتائج المرتّبة (60 سطراً كحد أقصى) |
| `to_dict()` | للتخزين: `{normalized, unknown, crcl_ml_min, max_severity, counts, findings}` |

---

## 4. نتيجة الدرجة `ScoreReport`

```python
@dataclass
class ItemResult:
    id: str;  phase: str
    status: str            # done | partial | missed
    weight: float;  critical: bool
    evidence: str = ""     # أول 160 حرف من المتحدث المطابق

@dataclass
class ScoreReport:
    history_score: float          # ×30
    exam_score: float             # ×15
    investigation_score: float    # ×15
    diagnosis_score: float        # ×20
    management_score: float       # ×20
    safety_penalty: float         # −min(10, 4·contra + 1.5·major)
    total: float                  # clamp(المجموع − الخصم, 0, 100)
    items: list[ItemResult]
    missed_critical: list[str]    # بنود حرجة لم تُغطَّ
    investigations: dict          # {required, ordered, matched, missing, unnecessary, discouraged_ordered}
    notes: list[str]              # "diagnosis: correct|partial|incorrect|not_stated" …
```

- `checklist_block(lang)` → سطور `- [{status}] ({phase}, w={weight}{, CRITICAL}) {id}`
  تُحقن في prompt الممتحن (النموذج يرى الحالة الصحيحة لكنه لا يغيّرها).

**التوزيع المرجعي الثابت** (في كل مكان: prompt الممتحن، جدول التطبيق، الوثائق):

```text
التاريخ 30 · الفحص السريري 15 · الفحوصات 15 · التشخيص 20 · الإدارة 20
خصم السلامة: −min(10, 4×ممنوع + 1.5×خطير)     المجموع النهائي: [0, 100]
```

---

## 5. مطابقة الأدوية `DrugMatch` وقاعدة `DrugKB`

```python
@dataclass
class DrugMatch:
    query: str                 # النص كما كُتب: "Glucophage 500 mg"
    generic: str | None        # الاسم العلمي المرجعي lower-case أو None
    method: str                # alias | brand | substring | fuzzy | none
    confidence: float          # 1.00 | 0.95 | 0.80 | 0.70 | 0.00
    candidates: list[str]      # أول 3 مرشحين في مستوى fuzzy
```

**بنية `DrugKB` في الذاكرة:**

| الفهرس | النوع | البناء |
|---|---|---|
| `alias` | `dict[str→generic]` | كل generic + أسماؤه العربية + علاماته، **كلها بعد `normalize_ar`** |
| `brands` | `dict[str→generic]` | فهرس منفصل للعلامات (لتمييز `method="brand"`) |
| `generics` | `set[str]` | من مفتاحات `DRUGS` |
| `ddi` | `dict[frozenset(a,b) → rec]` | المنسّقة أولاً ثم DDInter (المتساوي يفوز) |
| `rxnorm` | `dict[generic → brands]` | من RxNav |

**سجل الدواء في `DRUGS` (179 مادة):**

```python
DRUGS["metformin"] = {
  "ar": ["ميتفورمين", "جلوكوفاج", ...],       # أسماء علمية/هجائية للبحث
  "brands": ["Glucophage", "Glucophage XR", ...],  # 508 علامة إجمالاً
  "cls": "biguanide",                          # فئة التكرار العلاجي
  "tags": {"metformin", "hypoglycemic", ...},  # وسوم السلامة (تستهلكها قواعد medsafety)
  "acb": 0,                                    # العبء المضاد للكولين 0–3
}
```

**سجل التداخل `CURATED_DDI`** (~57 زوجاً ثنائياً اللغة):

```python
frozenset((a, b)) → {"severity": "major",
                     "mechanism_ar": "...", "mechanism_en": "...",
                     "management_ar": "...", "management_en": "...",
                     "source": "curated"}
```

أمثلة: `simvastatin+clarithromycin` (ممنوع)، `warfarin+fluconazole` (خطير),
`clopidogrel+omeprazole` (متوسط)، `lithium+NSAIDs` (خطير)، `digoxin+amiodarone` (خطير).

**جداول القواعد في `drug_data.py` (71 كيلوبايت):**

| الجدول | الحجم | المحتوى |
|---|---|---|
| `SEVERITY_ORDER` / `SEVERITY_AR` | 5 مفاتيح | السلّم: contraindicated 4 → info 0 |
| `DUPLICATE_CLASSES` | 16 فئة | nsaid, ssri, acei, statin, ppi, opioid… (للتكرار العلاجي) |
| `RENAL_RULES` | 24 دواء | `(عتبة CrCl, شدة, ar, en)` — تُرتَّب تصاعدياً وأول تطابق يفوز؛ + `NSAID_RENAL` |
| `PREGNANCY_RULES` | 12 مباشِراً + 6 fallback | `_raas` (ممنوع), `_nsaid_20w`, `_tetracycline`, `_fluoroquinolone`, `_statin`, `_benzodiazepine` |
| `LACTATION_RULES` | 6 | codeine/tramadol/methotrexate/isotretinoin ممنوع |
| `PEDIATRIC_RULES` | 9 | `(age_below, شدة, …)` — codeine < 12 ممنوع… |
| `BEERS_SPECIFIC` + `BEERS_GENERIC_MSG` | 5 + 1 | AGS Beers 2023 |
| `CONDITIONS` | 17 حالة | مفاتيح + مرادفات عربية/إنجليزية |
| `DISEASE_RULES` | 38 قاعدة | `(حالة, selector, شدة, …)` — selectors: `tag:*`, `drug:*`, `cls:*` |
| `ALLERGY_GROUPS` / `ALLERGY_CROSS` | 8 مجموعات | مباشر + تفاعل متصالب (بنسلين→cephalosporin متوسط…) |
| `FOOD_RULES` | 7 | ستاتين+برغموت، وارفارين+فيتامين K، MAOI+تيرامين… |
| `TDM_TARGETS` | 12 | أهداف المراقبة: INR 2–3، lithium 0.6–1.0… |

---

## 6. عيّنة التدريب `ChatML Sample` — الشكل الموحّد لكل الملفات

```json
{
  "messages": [
    {"role": "system",    "content": "…قالب الدور…"},
    {"role": "user",      "content": "…سؤال الطالب/الطلب…"},
    {"role": "assistant", "content": "…رد المريض/التقرير…"},
    {"role": "user",      "content": "…"}, {"role": "assistant", "content": "…"}
  ],
  "task": "patient | lab | pharmacist | examiner | knowledge",
  "lang": "ar | en"
}
```

**الحقول الجانبية حسب المهمة:**

| المهمة | حقول إضافية | `min_chars` |
|---|---|---|
| `knowledge` | `source`, `source_id`, `group_id` | 40 |
| `patient` | `case_id` | 40 |
| `lab` | `case_id` | 20 |
| `pharmacist` | `case_id`, `source` (deterministic/teacher), `severity`, `scenario` | 60 |
| `examiner` | `case_id`, **`score`** (الدرجة الحتمية), `source`, `profile`, `variant`, `severity` | 120 |
| `drug_names` (ضمن knowledge) | `source="drug_names"` | 40 |

**قواعد التحويل `to_chatml`:**

- الرسالة 0 = `system` دائماً (قالب الدور).
- أدوار `assistant | patient | doctor_ai | lab` → `assistant`؛ **كل ما عداها** → `user`.
- كل محتوى `.strip()`.

**الربط بمحرك Unsloth/TRL:** `dataset_from_samples()` يحوّل `messages` إلى نص واحد
عبر `apply_chat_template(add_generation_prompt=False)`، يحسب `n_tokens`، ويرفض ما
تجاوز `max_seq_length` (مع إحصاء `dropped_long`). الأعمدة النهائية:
`{text, task, lang}` + `info = {kept, dropped_long, failed, tokens_p50, tokens_p90, tokens_max}`.

---

## 7. إعدادات النموذج `ModelProfile` ومزيج المهام

```python
@dataclass(frozen=True)
class ModelProfile:
    key, model_id: str
    load_in_4bit: bool;  load_in_16bit: bool
    max_seq_length: int
    lora_r: int;  lora_alpha: int
    per_device_batch: int;  grad_accum: int
    min_vram_gb: float
    notes: str
```

| الملف | النموذج | VRAM | السياق | LoRA | دفعة×تراكم |
|---|---|---|---|---|---|
| `a100_qwen35_9b` | Qwen3.5-9B bf16 | ≥38 GB | 4096 | r=32, α=32 | 2×8 |
| `l4_qwen35_9b` | Qwen3.5-9B bf16 | ≥22 GB | 2048 | r=16, α=16 | 1×16 |
| `t4_qwen35_4b` | Qwen3.5-4B bf16 | ≥14 GB | 2048 | r=16, α=16 | 1×16 |
| `t4_qwen3_8b_qlora` | Qwen3-8B **4-bit** | ≥14 GB | 2048 | r=32, α=32 | 1×16 |

الاختيار: `pick_training_profile(vram_gb, bf16_supported)` — أعلى ملف يتسع،
وهبوط إجباري إلى `t4_qwen3_8b_qlora` إن كان `load_in_16bit` والمعالج بلا BF16
(T4). الاختبارات تغطي الحالات الأربع.

**مزيج المهام (`config.py`):**

```python
TASK_MIX = {"patient": 0.40, "lab": 0.10, "pharmacist": 0.20,
            "examiner": 0.15, "knowledge": 0.15}
LANGUAGE_MIX = {"ar": 0.70, "en": 0.30}
SEED = 3407
```

أوزان المحولات المتخصصة (تُمرَّر لـ `mix_tasks`):

| المحول | الأوزان | المبرر |
|---|---|---|
| `generalist` | patient 0.72 · lab 0.18 · knowledge 0.10 | حوار طويل + تقارير + إعادة تشغيل المعرفة (منع النسيان الكارثي) |
| `safety` | pharmacist 0.55 · examiner 0.30 · knowledge 0.15 | دقة الشدة والبدائل هي المخرج الأساسي؛ التقرير طويل لكنه أقل تنوعاً |

---

## 8. سجلات JSONL — دليل كل ملف

| الملف | سطر = |
|---|---|
| `seed_cases.jsonl` / `all_cases.jsonl` | `Case.to_dict()` كامل (بما فيه checklist كقواميس) |
| `knowledge.jsonl` | عيّنة ChatML + `source/source_id/group_id` |
| `patient.jsonl` | ChatML حوار كامل + `case_id` |
| `lab.jsonl` | ChatML (system + طلب + تقرير) + `case_id` |
| `pharmacist.jsonl` | ChatML + `case_id/source/severity/scenario` |
| `examiner.jsonl` | ChatML + `case_id/score/source/profile/variant/severity` |
| `drug_names.jsonl` | ChatML معرفة + `source="drug_names"` |
| `generalist/train.jsonl` · `safety/train.jsonl` | ChatML + `task/lang` بعد `mix_tasks` |
| `mix_stats.json` | `{total, train, eval, by_task, by_lang, input_tokens_est, requested_total?, weights?, targets?}` |
| `training_summary.json` | `{adapter, model_id, profile, load_in_4bit, load_in_16bit, max_seq_length, lora_r, lora_alpha, train_samples, eval_samples, steps, epochs, train_loss, elapsed_seconds, quick_test, bf16, trainable_pct, mix}` |
| `metrics.json` | `{timestamp, model_id, adapters, quick_test, metrics, judge}` |

**قاعدة ذهبية واحدة:** كل JSONL يُكتب بـ `ensure_ascii=False` — العربي يُخزَّن خاماً
لا مُهَرَّباً (`\u0644...`)، مما يجعل الملفات مقروءة وقابلة للبحث.

---

## 9. التحقق من المخططات — أين تُفرض

| الاختبار | ما يفرضه |
|---|---|
| `test_schemas` | 11 حالة تجتاز `validate_case_dict` + فريدة المعرّفات + ثنائية اللغة + round-trip + `len(default_history_checklist)==18` + وجود بنود لكل مرحلة |
| `test_scoring` | الطالب القوي ≥ 85 (96.1 فعلياً)، الضعيف < 40 (10.6)، الفحوصات المُنحاة تخفض الدرجة، مطابقة المرادفات = صحيح |
| `test_corpus` | المحوّلات = المصادر، المراجع ثابتة 40 حرفاً، بلا تقاطع مع `EXCLUDED`، فصل بلا تسريب |
| `test_training_data` | إزالة المزدوج بالمحادثة الكاملة لا بالإجابة |
| `test_profiles` | اختيار الملف في الحالات الأربع |
| `test_authoring` | كل حالة × لغتين × 3 مستويات: حوار ≥ 6، بلا تسريب، تقارير متوازنة العلامات، درجة «ممتاز» ≥ 60 |
