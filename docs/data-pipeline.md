# خط أنابيب البيانات — آليات البحث والتنزيل والتنظيف

> هذه الوثيقة تشرح **كيف تُصل المنصة إلى بياناتها بالضبط**: من أين تبحث، كيف تتنزّل،
> وما البوابات التي يجب أن تجتازها أي عيّنة قبل أن تصبح جزءاً من التدريب.
> كل رقم و_regex هنا مأخوذ حرفياً من الكود المصدري (`medai/corpus.py`،
> `scripts/build_corpus.py`، `notebooks/specs/nb01.py` → `nb03.py`، `medai/synth.py`).

---

## 0. نظرة عامة على المسار

```text
[HuggingFace: 6 مجموعات] ──┐
[DDInter: 8 ملفات CSV]  ──┤   fetch() بمراجع مثبّتة
[RxNav API]              ──┤
[المعلم (LLM) — اختياري] ──┘
         │
         ▼
   المحوّلات (converters)  ←  تنظيف + بوابات جودة (أسباب رفض معدودة)
         │
         ▼
   إزالة المكرر (hash السؤال)  ←  منع التسريب من معايير التقييم (13-gram)
         │
         ▼
   حصص لكل مصدر (quota)  →  خلط + فصل مجموعات (train/eval بلا تسريب)
         │
         ▼
   JSONL + manifest + تأكيدات نهائية (CORPUS_OK)
```

**الفلسفة:** كل عيّنة تمرّ بـ**بوابات آلية** (gates) ولها **سبب رفض معلن** يُعدّ ويُنشر في
`corpus_manifest.json`. لا يوجد «مراجعة سريرية» آلية تُقدَّم كافية — وهذا مكتوب صراحة في
المانيفست: `"clinical_review": "none - automated gates only"`.

---

## 1. آليات البحث والتنزيل

### 1.1 تثبيت المراجع (Revision Pinning) — قاعدة الاسترجاع

التنزيل لا يتم من «أحدث نسخة» بل من **commit مثبّت** لكل مجموعة:

```python
# medai/corpus.py
@dataclass(frozen=True)
class Source:
    key: str; repo: str; revision: str; files: tuple[str, ...]
    lang: str; license: str; origin: str; quota: int

# scripts/build_corpus.py
def fetch(repo, revision, name, raw) -> Path:
    local = raw / repo.replace("/", "__") / name
    if local.exists():          # إعادة استخدام دون شبكة
        return local
    return hf_hub_download(repo, name, repo_type="dataset",
                           revision=revision, local_dir=...)
```

النتيجة: **إعادة بناء بمفاتيح بايتية متطابقة** (`knowledge_sha256` يُسجَّل في المانيفست).
اختبار `test_corpus.py` يفرض `len(s.revision) == 40` لكل مصدر (SHA-1 كامل).

### 1.2 المصادر الستة (مجموعات المعرفة الطبية العامة)

| المفتاح | المستودع على HuggingFace | المراجعة (أول 12 حرفاً) | اللغة | الرخصة | الحصة |
|---|---|---|---|---|---|
| `shifaa_ar` | `Ahmed-Selem/Shifaa_Arabic_Medical_Consultations` | `e4566e0d6ac1…` | ar | Apache-2.0 | 60,000 |
| `medquad_en` | `lavita/MedQuAD` | `84ea67f83cec…` | en | CC-BY-4.0 | 16,500 |
| `medqa_en` | `GBaker/MedQA-USMLE-4-options` | `fb93dd23a733…` | en | CC-BY-4.0 | 10,200 |
| `medmcqa_en` | `openlifescienceai/medmcqa` | `91c6572c4540…` | en | Apache-2.0 | 35,000 |
| `pubmedqa_en` | `qiaojin/PubMedQA` | `9001f2853fb8…` | en | MIT | 20,000 |
| `pmc_cases_en` | `zhengyun21/PMC-Patients` | `28d8836518f8…` | en | CC-BY-NC-SA-4.0 | 10,000 |

- **شيفا العربية** = 14 ملفاً CSV حسب التخصص (أمراض الدم، العظام، الجلدية، الغدد،
  الجراحة، الرأس، الباطنية/التنفس، العضلات، الأعصاب، النسا، الأدوية، الصحة الجسدية،
  المسالك، الأطفال) — **وأستُبعد ملفان بقرار مقصود**: `alternative_Medicine` و
  `Medical_Affairs_and_Miscellaneous_Issues` لكونهما غير قائمين على الدليل السريري.
- **PMC-Patients**: يُقبل فقط ما يبدأ `file_path` بـ `oa_comm` (رخصة مفتوحة تجارية)؛
  وأي `oa_noncomm` يُرفض بـ `restricted_licence`.

### 1.3 المصادر المستبعدة (`EXCLUDED`) — ولماذا

| المستودع | سبب الاستبعاد |
|---|---|
| `Gheras/Medical_Reasoning_Arabic_Dataset` | ترجمة آلية **مع أخطاء سريرية** (نقل «الانصمام الرئوي» إلى «قصور البطين الأيمن»، و«الكريات» إلى «الحيوانات المنوية») + بلا رخصة |
| `MKamil/arabic_medical_50k` | إجابات مختصرة بلا مصدرية (provenance) ولا رخصة |
| `Mahmoud22/medical-o1-reasoning-SFT-Arabic` | ترجمة هجوية مكسورة لمخرجات نموذج لغوي |
| `FreedomIntelligence/medical-o1-reasoning-SFT` | مولَّد بالكامل بالنموذج — ليس مصدراً بشرياً أولياً |

اختبار يفرض: `set(CONVERTERS) == set(SOURCES)` و `لا تقاطع بين EXCLUDED و SOURCES`.

### 1.4 معايير التقييم المحجوزة (`BENCHMARKS`) — تُستخدم للمنع فقط

| الاسم | المستودع / الملف | الاستخدام |
|---|---|---|
| `medqa_test` | `GBaker/MedQA-USMLE-4-options` / `phrases_no_exclude_test.jsonl` | سؤال/خيارات/ذهبية |
| `medmcqa_validation` | `openlifescienceai/medmcqa` / `data/validation-*.parquet` | 4 خيارات + مفتاح |
| `pubmedqa_labeled` | `qiaojin/PubMedQA` / `pqa_labeled/*.parquet` | prompt + `final_decision` |

هذه الملفات تُكتب أولاً إلى `data/eval/*.jsonl` ثم تُستخدم لبناء **مانع التسريب**
(§2.6) — أي عيّنة تدريب تطابق سؤال معياري تُرفض.

### 1.5 تنزيل قاعدة الأدوية DDInter 2.0

```python
DDINTER_CODES = ["A", "B", "D", "H", "L", "P", "R", "V"]   # أول حرف من رمز ATC
DDINTER_URL = "https://ddinter.scbdd.com/static/media/download/ddinter_downloads_code_{code}.csv"
```

**آليات التنزيل والتحقق (`download_ddinter`):**

1. تخطي ملف موجود سلفاً إذا كان حجمه **> 10,000 بايت** (إعادة تشغيل آمنة).
2. `urlopen(..., timeout=180)` لكل محاولة؛ رفض أي ملف **< 5,000 بايت**
   (`"suspiciously small file"`) — يمنع HTML صفحة خطأ من أن يُعدّ CSV.
3. **3 محاولات** مع نوم `2.0 × رقم المحاولة` ثانية.
4. استخراج ZIP: أي عضو ينتهي `.csv` ويحتوي `ddinter` أو `code_` (حالة غير حساسة).
5. **تطبيع الأسماء**: `ddinter_downloads_code_A.csv` → `ddinter_A.csv`
   عبر `re.search(r"code[_-]([A-Za-z])(?:\.csv)?$", ...)`.
6. إن لم يتوفر ملف، يُطبع رابط التنزيل اليدوي ويكمل المسار **بالجداول المنسّقة فقط**.

**بوابة التحميل من الملف (`load_ddinter`, سطر لكل صف CSV):**

```python
level = row["Level"].lower()
if level not in SEVERITY_ORDER or level in ("info", "unknown"): continue
if SEVERITY_ORDER[level] < SEVERITY_ORDER[min_level]: continue   # min_level = "minor"
key = frozenset((a.lower(), b.lower()))
if key in self.ddi and self.ddi[key]["source"] == "curated": continue  # المنسّق يفوز دائماً
self.ddi[key] = {"severity": level, "source": "ddinter",
                 "mechanism_ar": "", "management_ar": "", ...}
```

أعمدة الملف: `DDInterID_A, Drug_A, DDInterID_B, Drug_B, Level`.
الرخصة **CC BY-NC-SA 4.0** (غير تجاري) — مذكورة في كل مستند.

### 1.6 RxNav / RxNorm — ترقيم الأسماء التجارية

```python
# خطوتان بلا مفتاح API:
GET https://rxnav.nlm.nih.gov/REST/rxcui.json?name={generic}      → rxcui
GET .../rxcui/{id}/related.json?tty=BN                            → brand names
```

- كاش بالـ dict المعطى؛ نوم `0.12s` بين الطلبات («be polite to NLM»)؛ أي خطأ يُرجع `[]`.
- الحد `RXNORM_LIMIT` = 30 (كامل) / 5 (اختبار سريع) من قائمة 40 مادة فعالة.
- يُخزَّن في `kb.rxnorm[generic] = brands[:12]` ويُحفظ ضمن `drug_kb.json`.

### 1.7 سلّم حلّ الأسماء — من «بنادول» إلى `paracetamol`

`DrugKB.normalize(name)` يسلك **5 مستويات متتابعة**، ويعطي مستوى الثقة:

| # | المستوى | الشرط | `method` | الثقة |
|---|---|---|---|---|
| 1 | تطابق مباشر | `normalize_ar(raw) in self.alias` | `brand` إن كان في فهرس العلامات وإلا `alias` | **1.00** |
| 2 | تنظيف صيغة الجرعة | إزالة `tablet/capsule/syrup/...` + `\d+ (mg|mcg|g|ml|iu|%)` + تكرارات `od|bd|tid|...|يومياً` ثم إعادة المطابقة | `alias` | **0.95** |
| 3 | تضمين (substring) | وجود اسم علمي كامل داخل النص (يغطي `amoxicillin clavulanate`) | `substring` | **0.80** |
| 4 | ضبابي | `difflib.get_close_matches(cleaned, aliases, n=3, cutoff=0.86)` | `fuzzy` (+3 مرشحين) | **0.70** |
| 5 | مجهول | لا شيء | `none` | **0.00** |

المجهول لا يُخمَّن أبداً: يبقى `generic=None` ويظهر لاحقاً كـ `Finding(category="name")`
مع قائمة `unknown` في التقرير. الاختبار يثبت 15 مطابقة من بينها:
`بنادول→paracetamol`، `أوجمنتين→amoxicillin/clavulanate`، `Glucophage 500 mg→metformin`،
`Eltroxin→levothyroxine`.

### 1.8 المعلّم (Teacher) — البحث بالمخرجات المولّدة

`medai/synth.py` عميل **stdlib فقط** (`urllib`) لأي نقطة OpenAI متوافقة:

```text
DEFAULT_BASE_URLS = openrouter | deepseek | groq | together | openai | ollama(/v1)
ترتيب المفاتيح: MEDAI_TEACHER_API_KEY → OPENROUTER → DEEPSEEK → GROQ → TOGETHER → OPENAI
النموذج الافتراضي: openrouter→gemini-2.5-flash · deepseek→deepseek-chat ·
                    groq→llama-3.3-70b-versatile · غير ذلك→gpt-4o-mini
```

**ثلاث آليات ضمان:**

1. **كاش محتوى المعرّف (content-addressed):**
   `key = sha256(json({model, messages, params}))[:32]` → ملف `cache/<key[:2]>/<key>.json`
   يُكتب ذرياً (`tmp` + `os.replace`). إعادة تشغيل الدفتر بعد الانهيار = **صفر نداءات API**
   وبيانات متطابقة حرفياً. عدّاد `hits/misses/hit_rate`.
2. **حد المعدّل (token bucket):** `interval = 60 / requests_per_minute` (افتراضي 60/دقيقة)،
   تسلسل بدء النداءات تحت قفل.
3. **إعادة المحاولة:** 3 محاولات؛ **فشل فوري** على `400/401/403/404` (أخطاء ليست عابرة)؛
   وإلا نوم أسيّ `min(30, 2^attempt + random())` مع jitter. `HTTPError` يلتقط أول 500 حرف
   من جسم الخطأ للتقرير.

**وضع JSON مع إصلاح:** `json_chat(..., required_keys=[...])` — المحاولة الأولى كما هي،
والثانية تضيف: «Return ONLY a single valid JSON object…» وتخفض الحرارة إلى **0.2**
وتعطّل الكاش. الاستخراج يجرّب: داخل ```json fence → النص كاملاً → `{...}`.
`map()` يستخدم `ThreadPoolExecutor(4)` ويعيد كائن الاستثناء بدل مقاطعة الدفعة.

---

## 2. التنظيف — بوابات الجودة بالتفصيل

### 2.1 التطبيع العربي `normalize_ar` — 8 خطوات بالترتيب

```python
t = unicodedata.normalize("NFKC", text)      # 1) توحيد Unicode (يشمل أشكال العرض العربية)
t = _DIACRITICS.sub("", t)                   # 2) إزالة التشكيل + التطويل ـ
t = _ALEF.sub("ا", t)                        # 3) إ أ آ ٱ → ا
t = t.replace("ة","ه").replace("ى","ي")      # 4) التاء المربوطة→ه ، الألف المقصورة→ي
      .replace("ؤ","و").replace("ئ","ي")     #    (مقاعد الهمزة → الحامل)
t = t.translate(_ARABIC_DIGITS).lower()      # 5) ٠-٩ و ۰-۹ → 0-9 + لاتيني صغيرة
t = _NON_WORD.sub(" ", t)                    # 6) كل علامة ترقيم/رمز → فراغ
t = _SPACES.sub(" ", t).strip()              # 7) ضغط الفراغات
# 8) النتيجة تُستخدم في: مطابقة الأسماء، حارس التسريب، مطابقة بنود القائمة، مفاتيح الإزالة
```

هذه الدالة هي **أساس كل المطابقة في المنصة**: الأسماء الدوائية، كلمات مفتاحية للقائمة
(checklist)، كشف تسريب التشخيص، مفاتيح الإزالة المزدوجة، ومنع التسريب.

### 2.2 تنظيف النص العام `clean_text` — 7 خطوات

1. حارس NaN: `value != value` → سلسلة فارغة (يمنع `nan` من أن يصبح كلمة).
2. **إزالة غير المرئيّات:** `[\u200B-\u200F \u202A-\u202E \uFEFF]` (اتجاهات RTL/LTR ومسافات صفرية).
3. إزالة وسوم HTML `</?tag...>` وروابط `https?://... | www....` (استبدال بفراغ).
4. توحيد `\r\n|\r` → `\n` و`\xa0` → فراغ.
5. طي الفراغات الأفقية `[ \t]+` → فراغ.
6. قص الفراغات حول أسطر جديدة ` *\n *`.
7. طي 3 فراغات فأكثر → فراغ واحد + `strip()`.

**بوابة التواصل:** `_CONTACT` يكشف بريداً إلكترونياً أو هاتفاً من 9–15 رقماً
(`(?<!\d)(?:\+|00)?\d{9,15}(?!\d)`) → رفض `contact_details`.

### 2.3 إزالة التحيات والتوقيعات `_strip_salutations` (لشيفا العربية)

- `_AR_SALUTE` (سطر تحيّة/اسم): `بسم الله | السلام عليكم | وعليكم السلام | الأخ/الأخت |
  سائل | دكتور/أستاذ/طبيب | تحيّة طيبة` + ما يليه حتى 110 حرفاً → **حذف السطر كاملاً**.
- `_AR_CLOSING` (خاتمة): `والله الموفق | بالتوفيق | وفقك | اللهم آمين | جزاك/جزاك الله |
  حفظك | شفاك` → حذف السطر.
- `_AR_SITE` (هوية الموقع): `الشبكة الإسلامية | إسلام ويب | استشارات الشبكة` → حذف
  **الجملة فقط** (تقسيم على `.`) لا السطر كاملاً.
- ثم إعادة `clean_text`.

### 2.4 المحرمات الأربع في الإجابات العربية

| الـ regex | الهدف | سبب الرفض |
|---|---|---|
| `_AR_DOSE` | جرعات فردية: `مجم/ملجم/حبة/قرص/كبسولة` + أرقام، `جرعة`, `نصف/ربع حبة`, `حبتين…` | «وصفة عن بُعد بلا فحص لا يجوز تدريب النموذج عليها» |
| `_AR_FOLK` | علاجات غير قائمة على الدليل: `رقيّة | حجامة | الحبة السوداء | العسل | خلطة | قناع | أعشاب | العين والحسد | السحر` | معلومة ضارة |
| `_AR_DEPENDENT` | ربط برسالة سابقة: `استشارتك | رقم الاستشارة | أجبتك | رسالتك السابقة` | إجابة غير مستقلة |
| `_CONTACT` | بيانات تواصل | خصوصية |

### 2.5 بوابات الجودة لكل مصدر (أسباب الرفض المعدودة)

**شيفا العربية `from_shifaa`** — بالترتيب:

| # | الشرط | سبب الرفض |
|---|---|---|
| 1 | `len(q) < 30 or len(a) < 150` | `too_short` |
| 2 | `len(q) > 2500 or len(a) > 3500` | `too_long` |
| 3 | `not is_arabic(q) or not is_arabic(a)` | `wrong_language` |
| 4 | `_CONTACT` في أيهما | `contact_details` |
| 5 | `_AR_DEPENDENT` في الإجابة | `depends_on_previous_message` |
| 6 | `_AR_DOSE` في الإجابة | `individual_dosing` |
| 7 | `_AR_FOLK` في الإجابة | `non_evidence_remedy` |
| — | وإلا قبول + `group_id = "shifaa_ar:{Consultation Number}"` | — |

**MedQuAD:** `What is (are)` → `What is`، `Do you have information about` →
`What should I know about`، و`re.sub(r"\s+\?", "?")`؛ رفض: `missing_answer`
(أجوبة `< 60` حرف — أجوبة MedlinePlus المسحوبة)، `too_long (>5000)`،
`auto_generated_table` (يحتوي `Human Phenotype Ontology`).

**MedQA (USMLE):** الخيارات تُرتَّب وتُنظَّف؛ `len(options) != 4` → `invalid_key`؛
مطابقة الخيار بالحرف بالحرف مع الجواب المعلن → وإلا `key_mismatch`؛
`_IMAGE` (أنماط `shown/seen/figure/below…`) → `needs_image`.
`source_id = sha1(normalize_ar(question))[:16]` — معرّف مشتق من المحتوى.

**MedMCQA** — أعقد البوابات:

1. `cop` خارج `{0..3}` → `invalid_key`؛ `choice_type != "single"` → `multi_choice`.
2. **خياران ملتصقان** (`_COMBO`: `"ac"`، `"a, b and c"`, `"1 2 3"`) ≥ 2 → `combination_options`.
3. سؤال `< 25` حرف أو شرح `< 15` كلمة → `no_explanation`؛ شرح `> 300` كلمة → `too_long`.
4. `_IMAGE` → `needs_image`.
5. **تلف النص:** `&;` أو نمط الحرفين المحذوفين → `corrupted_text` (انظر §2.6).
6. **تناقض المفتاح:** استخراج المفتاح المذكور *داخل الشرح* بـ
   `_KEY = r"\bans(?:wer)?\b[\s.:\-]*(?:is\b)?[\s.:\-]*[\(\['"]+\s*([a-d])..."`؛
   إن اختلف عن `cop` → `key_mismatch`.
7. إزالة بادئة `Ans. (d)` من الشرح، والإجابة النهائية:
   `"The correct answer is D) {option}.\n\nExplanation: {exp}"`.

**PubMedQA:** `"["` في السؤال → `malformed_question` (قالب سؤال تالف)؛
جواب `< 60` أو prompt `< 400` → `too_short`؛ مجموع `> 4500` → `too_long`.
الـ prompt = `"Answer the research question using only the abstract below.\n\nAbstract:\n{contexts}"`.

**PMC-Patients:** `not file_path.startswith("oa_comm")` → `restricted_licence`؛
عنوان لا يطابق `\bcase (report|series|study)\b|\ba (rare )?case\b` أو طوله خارج
`[30, 220]` → `not_case_report`؛ نص الحالة خارج `[600, 4500]` → `length`.
السؤال = «Read this published case and state its clinical headline in one line.»
والجواب = **عنوان الحالة** (التشخيص العَلَمي).

### 2.6 كاشف الحروف المفقودة `LostLetters` — مشكلة MedMCQA الحقيقية

مجموعة `medmcqa` فيها **فقد منهجي للحرفين `rt`** (`hypertrophy` → `hyperophy`,
`pertussis` → `peussis`, `north` → `noh`, `portion` → `poion`)، ومسطحة الرموز العليا
(`370C`, `100 bacilli`).

**الخوارزمية (بناء من نصوص موثوقة):**

```python
# النص الموثوق: MedQuAD answers + PubMedQA contexts (حتى 60,000 صف لكل مصدر)
freq = عدّ لكل كلمة (lowercase, ≥3 أحرف)

def _bad(w):
    full = max(freq.get(w[:i] + "rt" + w[i:], 0) for i in range(len(w)+1))
    # كلمة نادرة جداً في النص الموثوق BUT إدراج "rt" يعطي كلمة شائعة ≥20 مرة
    return full >= 20 and (freq[w] <= 2 or freq[w] * 300 <= full)
```

التفسير: إن كانت كلمة «غير موجودة» تقريباً بينما تُعطي إضافة `rt` لها كلمة ترد 20+ مرة،
فإنها **كلمة سليمة مبتورة**. الاختبار يثبت: `Found in Noh Africa` → مرفوض،
لكن `PAS stain of the north portions` → مقبول (كلمة حقيقية لا تُفترض تالفة).
يُطبَّق **على MedMCQA فقط** عبر `lost.hit(" ".join(contents))`.

### 2.7 منع التسريب `Decontaminator` — 13 كلمة

```python
class Decontaminator:
    def __init__(self, questions, n=13):
        self.exact = {normalize_ar(q) for q in questions}          # مطابقة تامة
        self.spans = {gram13: count for ... if count <= 2}          # تُحذف أطوال سؤال تكررت
    def hit(self, sample):
        stem = السؤال بعد قص Options/Question
        return normalize_ar(stem) in self.exact or أي 13-gram في النص ∈ self.spans
```

- **n=13 كلمة** (لا 12 ولا 14): كافية لالتقاط أي جملة اختبار حرفية.
- **فلتر `count <= 2`**: أي 13-gram يتكرر في أكثر من سؤال معياري هو **صيغة أسئلة
  اختبارية عامة** («which of the following is the most appropriate next step…»)
  وليس دليلاً على تسريب — وإلا رُفضت آلاف العينات بريئة.
- الاختبار يثبت: جذع سؤال معياري + كلمات عشوائية → `hit`؛ سؤال عادي يحتوي الـ
  boilerplate فقط → لا `hit`.

### 2.8 الإزالة المزدوجة (dedup) — بمفتاحين مختلفين

| السياق | المفتاح | لماذا |
|---|---|---|
| مصادر المعرفة (`build_corpus`) | `content_keys = (sha1(normalize_ar(q)), sha1(q+"\|"+a))` | منع تكرار السؤال عبر المصادر الستة |
| عينات التدريب النهائية (`dedupe_samples`) | JSON canonical لـ `{task, lang, messages}` | **المحادثة كاملة** — اختبار `test_training_data` يثبت أن سؤالين مختلفين بنفس الإجابة يبقى كلاهما |
| ملفات `write_jsonl` في الدفاتر | `save_jsonl` يزيل التكرار بالمفتاح نفسه | عند إعادة التشغيل |

### 2.9 الحصص والفصل — بلا تسريب بين train و eval

```python
used = kept if len(kept) <= quota else rng.Random(3407).sample(kept, quota)
rng.shuffle(corpus)
train, held = grouped_split(corpus, eval_ratio=0.01, seed=3407)
```

`grouped_split` (من `medai/formatting.py`):

1. المجموعة = `case_id` إن وجد، وإلا `group_id`، وإلا `sha1` للسؤال.
2. ترتيب المجموعات بـ `sha256(f"{seed}:{group}")` — ترتيب حتمي بلا `random` عشوائي.
3. حجز `round(n·eval_ratio)` (صفر إن `< 3` مجموعات)، بميزانية
   `min(max(8, round(other·eval_ratio)), other//5)` للمجموعات غير المرتبطة بحالة.
4. **الحالة الواحدة لا تظهر في قسمي معاً** — اختبار `test_corpus` يفرض
   `train_cases ∩ held_cases == ∅` **ولكن** الحالة المحجوزة واحدة لكل مهمة
   (نفسها عبر المهام) حتى تكون المقارنة منصفة.

**التأكيدات النهائية (يسقط البنيان إن فشلت أي):**

```python
assert not {s["group_id"] for s in train} & {s["group_id"] for s in held}
assert not any(decon.hit(s) for s in train)     # صفر تسريب من المعايير
```

### 2.10 بوابات بيانات الحالات (nb02) — من المعلّم إلى `all_cases.jsonl`

| البوابة | القيمة |
|---|---|
| مخطط `validate_case_dict` | مفاتيح `case_id, patient, history, hidden, checklist` + `name_ar/age/sex_ar` + `chief_complaint_ar/hpi_ar/allergies` + `diagnosis_ar` + عمر في `(0,120)` |
| القائمة | **≥ 6 بنود** للمخطط، وكل بند: `id, phase, text_ar` + **`keywords_ar` غير فارغة** (وإلا «الدرجة ستفشل») |
| حدود الدفتر | `< 10` بنود → رفض؛ `> 16` → **قص** لـ 16 (لا رفض) |
| التشخيص المكرر | رفض إذا `normalize_ar(diagnosis)` مكرر (`↺ تشخيص مكرر`) |
| بلا فحوصات | إقصاء بعد الدمج (`✗ استُبعدت (لا فحوصات)`) |
| إعادة المحاولة | رسالة عربية: «رُفضت الحالة للأسباب التالية: … أعد كتابة JSON كامل وصالح فقط.» (محاولة واحدة) |
| `_sanitize_case` | يحذف مفاتيح checklist الزائدة، يفرض `weight=float`, `critical=bool`, keywords قوائم |
| `_add_dx_aliases` | إن غابت `diagnosis_aliases` تُزرع بـ `[diagnosis]` (تحتاجها آلية التسريب والدرجة) |
| **تدقيق التسريب النهائي** | عدّ أي عيّنة فيها رسالة `assistant` تطابق `leaks_diagnosis` → `leaked_dialogues` في الإحصاءات؛ إن ≠ 0 يُنبَّه |

### 2.11 بوابات قبول نصوص المعلّم — 4 أبواب مختلفة

| الدفتر | البوابة | القبول |
|---|---|---|
| حوارات المريض | لكل إجابة على حدة | `لا فارغة ∧ لا تسريب ∧ لا خروج عن الشخصية ∧ len ≥ 3` وإلا **القالب الحتمي** |
| تقارير المختبر | للنص كاملاً | `text ∧ not leaks_diagnosis ∧ len ≥ 40` |
| مراجعات الصيدلي | `teacher_review_ok` | `len ≥ 120` ∧ (إن لم توجد نتائج: يحتوي أحد `["لم ترصد","لا يوجد","no major",…]` **حتى لا يخترع تداخلاً**) ∧ (إن وُجدت: يذكر **دواءً من النتائج** + **كلمة شدة** مطابقة لشدة المحرك: `ممنوع/contraindicated`، `خطير/major`، `متوسط/moderate`، `بسيط/minor`) |
| تقارير الممتحن | للنص كاملاً | `f"{score.total:g}" in text` ∧ `len > 250` — **السرد لا يُقبل إلا إن ذكر الدرجة الحتمية** |

### 2.12 بوابة العيّنة `_clean` — آخر حارس قبل الكتابة

```python
_clean(messages, min_chars) يرفض إن:
  len(messages) < 3                          # system + سؤال + جواب على الأقل
  أي رسالة len(content.strip()) < 3          # محتوى شبه فارغ
  مجموع الأحرف < min_chars                  # عتبة حسب المهمة (جدول أدناه)
  رسالة assistant == رسالة user المجاورة     # صدى حرفي (echo)
```

| المهمة | `min_chars` |
|---|---|
| `knowledge` | 40 |
| `patient` | 40 |
| `lab` | 20 (التقارير المخبرية قصيرة بطبيعتها) |
| `pharmacist` | 60 |
| `examiner` | **120** (تقرير طويل) |

---

## 3. المخرجات — كل ملف وسبب وجوده

```text
data/
├── eval/                          # معايير محجوزة (تُكتب أولاً)
│   ├── medqa_test.jsonl
│   ├── medmcqa_validation.jsonl
│   └── pubmedqa_labeled.jsonl
├── raw/                           # ملفات خام (~1.6 GB) خارج Drive — قابلة لإعادة التنزيل
│   └── ddinter/  ddinter_{A,B,D,H,L,P,R,V}.csv
├── kb/
│   ├── drug_kb.json               # {"version":1, "ddi": {"a|b": rec}, "rxnorm": {...}}
│   ├── drug_aliases.tsv           # alias \t generic \t is_brand
│   ├── kb_stats.json              # kb + ddinter_files + عدّادات العينات + engine_smoke
│   └── engine_smoke.json          # {rows, severity, categories, no_finding_cases}
├── cases/
│   ├── seed_cases.jsonl           # 11 حالة بذرية (تُكتب أولاً)
│   ├── all_cases.jsonl            # بذرية + مولّدة (مرتبة: البذرية أولاً)
│   ├── generated_cases.jsonl      # المولّدة فقط
│   └── case_stats.json            # cases, by_specialty, leaked_dialogues, ...
├── sft/
│   ├── knowledge.jsonl            # + knowledge/{train,eval}.jsonl
│   ├── corpus_manifest.json       # المانيفست الكامل (أدناه)
│   ├── patient.jsonl  lab.jsonl
│   ├── pharmacist.jsonl  examiner.jsonl  drug_names.jsonl
│   ├── generalist/{train,eval}.jsonl + mix_stats.json   # من الدفتر 04
│   └── safety/{train,eval}.jsonl  + mix_stats.json       # من الدفتر 05
└── synthetic/cache/<2-hex>/<32-hex>.json   # كاش المعلّم (قابل لإعادة التشغيل)
```

**مفاتيح `corpus_manifest.json`:**

```json
{
  "seed": 3407, "quick_test": true,
  "total": 0, "train": 0, "eval": 0,
  "by_lang": {"ar": 0, "en": 0},
  "by_source": {"shifaa_ar": 0, "...": 0},
  "chars": 0,
  "sources": { "<key>": {"repo","revision","license","origin","lang",
                          "read","accepted","used",
                          "rejected": {"too_short": n, "individual_dosing": n, ...}} },
  "excluded_sources": { "...": "السبب" },
  "benchmarks": {"medqa_test": n, "...": n},
  "knowledge_sha256": "…",
  "clinical_review": "none - automated gates only"
}
```

كل سبب رفض يظهر هنا **معدوداً** — وهذا ما يجعل البيانات قابلة للتدقيق: تعرف بالضبط
كم صف قُرئ، كم قُبل، كم استُخدم، وكم رُفض ولماذا.

---

## 4. التحقق بنفسك

```bash
# 1) المحوّلات والبوابات (بلا شبكة — عينات مضمّنة في الاختبار)
python tests/test_corpus.py        # → RESULT: ALL PASSED

# 2) بناء المعرفة (يحتاج datasets/huggingface_hub/pandas/pyarrow)
python scripts/build_corpus.py --out data --raw data/raw/hf --limit 500
#   → يطبع لكل مصدر: قُرئ | قُبل | استُخدم | رُفض  … وينتهي بـ CORPUS_OK

# 3) معاينة داخل الدفتر 01: أول 6 عينات + عدّ الناقصات (جواب < 20 حرف)
#    + رسم by_source / by_lang → data/sft/knowledge_stats.png
```

**أرقام محققة على هذا المستودع (كلها ناجحة):**

| الاختبار | النتيجة |
|---|---|
| `tests/test_schemas.py` | ALL PASSED — 11 حالة، مخطط ثنائي اللغة، round-trip |
| `tests/test_medsafety.py` | ALL PASSED — KB: 179 مادة، 901 مرادف، 508 علامة، 45 زوج DDI |
| `tests/test_scoring.py` | ALL PASSED — طالب قوي **96.1**، ضعيف **10.6** |
| `tests/test_authoring.py` | ALL PASSED — 11 حالة × لغتين × 3 مستويات |
| `tests/test_corpus.py` | ALL PASSED — البوابات + المنع + الفصل |
| `tests/test_profiles.py` | ALL PASSED — اختيار الملف حسب VRAM/BF16 |
| `tests/test_training_data.py` | ALL PASSED — إزالة المزدوج بالمحادثة الكاملة |

---

## 5. حدود صريحة (مكتوبة في الكود لا مُضافة لاحقاً)

- البوابات **آلية** ولا تُغني عن مراجعة سريرية بشريّة قبل أي نشر.
- DDInter رخصته **غير تجارية** (CC BY-NC-SA 4.0)؛ PMC-Patients كذلك.
- قاعدة الأدوية تغطي 179 مادة منسّقة + DDInter؛ الأسماء المحلية غير الموجودة
  تظهر في `unknown` ولا تُخمَّن.
- بيانات المعلّم (إن وُجد مفتاح) تمرّ بالبوابات نفسها لكنها **غير مدقّقة سريرياً** —
  ولهذا تُوزَّع بنسبة محدودة وتُطابَق مع المخرجات الحتمية.
