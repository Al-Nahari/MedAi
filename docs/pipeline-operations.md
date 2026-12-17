# دليل العمليات — التنفيذ السريري والتدريبي خطوة بخطوة

> تكمل هذه الوثيقة مرجعي [`data-pipeline.md`](data-pipeline.md) (البحث والتنقية ومنع التلوث) و[`data-types.md`](data-types.md) (المخططات والبنى البيانية). هنا نشرح **كيف تعمل المنصة فعلياً أثناء التنفيذ**: تتبع حالة سريرية كاملة، خوارزميات الفحص الدوائي وتقييم OSCE، حراس الأمان، خلط المهام، دورة التدريب والتوافق، والاستدلال والتقييم داخل الواجهة.

---

## الفهرس

1. [خريطة العمليات التسع + مسار حالة سريرية كاملة](#1-خريطة-العمليات-التسع--مسار-حالة-سريرية-كاملة)
2. [العملية 1: تطبيع الأسماء الدوائية (`DrugKB.normalize`)](#2-العملية-1-تطبيع-الأسماء-الدوائية-drugkbnormalize)
3. [العملية 2: محرك السلامة الدوائية (`MedSafetyEngine.check`)](#3-العملية-2-محرك-السلامة-الدوائية-medsafetyenginecheck)
4. [العملية 3: توليد السيناريوهات وملفات الطلاب (`medai/authoring.py`)](#4-العملية-3-توليد-السيناريوهات-وملفات-الطلاب-medaiauthoringpy)
5. [العملية 4: حساب درجة OSCE الحتمية (`medai/scoring.py`)](#5-العملية-4-حساب-درجة-osce-الحتمية-medaiscoringpy)
6. [العملية 5: حارس تسريب التشخيص وكسر الشخصية](#6-العملية-5-حارس-تسريب-التشخيص-وكسر-الشخصية)
7. [العملية 6: الخلط الموزون والتقسيم المعزول (`mix_tasks` و`grouped_split`)](#7-العملية-6-الخلط-الموزون-والتقسيم-المعزول-mix_tasks-وgrouped_split)
8. [العملية 7: دورة التدريب والتوافق (`medai/training.py` و`train_stage.py`)](#8-العملية-7-دورة-التدريب-والتوافق-medaitrainingpy-وtrain_stagepy)
9. [العملية 8: الاستدلال متعدد المحوّلات (`LocalChat`)](#9-العملية-8-الاستدلال-متعدد-المحوّلات-localchat)
10. [العملية 9: التقييم المزدوج وبوابات الاعتماد + واجهة Gradio](#10-العملية-9-التقييم-المزدوج-وبوابات-الاعتماد--واجهة-gradio)

---

## 1. خريطة العمليات التسع + مسار حالة سريرية كاملة

| # | العملية | الوحدة البرمجية | المدخل | المخرج الفعلي |
|---:|---|---|---|---|
| 1 | تطبيع الأسماء الدوائية | `medai/drug_kb.py` | نص حر (`"Glucophage 500 mg BID"`) | `DrugMatch(generic="metformin", method="alias", conf=0.95)` |
| 2 | فحص الوصفة والمريض | `medai/medsafety.py` | `Patient` + قائمة أدوية | `SafetyReport` + `to_engine_block()` |
| 3 | توليد السيناريوهات والمحاكاة | `medai/authoring.py` | `Case` + مستوى الطالب | وصفات (`safe`/`caution`/`unsafe`) + حوارات وتقارير |
| 4 | حساب درجة OSCE | `medai/scoring.py` | محادثة + فحوصات + وصفة + تشخيص | `ScoreReport` (`0–100`) + `missed_critical` |
| 5 | حارس التسريب والشخصية | `medai/authoring.py` | رد المريض المولَّد + `Case` | `bool` + استبدال فوري بالقالب عند المخالفة |
| 6 | خلط المهام وتقسيمها | `medai/formatting.py` | عينات ChatML + أوزان المحوّل | `train.jsonl` + `eval.jsonl` + `mix_stats.json` |
| 7 | التدريب والمزامنة | `medai/training.py` + `train_stage.py` | `ModelProfile` + بيانات ChatML | محوّل LoRA + `training_summary.json` |
| 8 | الاستدلال وتبديل المحوّل | `medai/inference.py` | سجل محادثة + اسم المحوّل | نص نظيف بعد إزالة الترويسات/وسوم التفكير |
| 9 | التقييم والواجهة | `nb06` + `nb07` | محوّلات + خط أساس + محرك | `metrics.json` + `report.md` + تطبيق Gradio |

### تتبّع مثال سريري حي عبر النظام

لنفترض مريضة عمرها `72` سنة (`60 kg`، كرياتينين `1.6 mg/dL`) لديها *قصور كلوي مزمن* و*ارتفاع ضغط الدم* وحساسية من *البنسلين*، وتتناول `Warfarin` و`Aspirin` و`Lisinopril`، ثم كتب لها الطالب وصفة تحتوي على `Brufen` و`Augmentin`:
1. **`DrugKB.normalize`** يحوّل `Brufen` ← `ibuprofen` (`brand`, `1.00`) و`Augmentin` ← `amoxicillin/clavulanate` (`brand`, `1.00`).
2. **`MedSafetyEngine.cockcroft_gault`** يحسب $\text{CrCl} = \frac{(140 - 72) \times 60}{72 \times 1.6} \times 0.85 \approx 30.1\text{ mL/min}$.
3. **المحرك** يرصد فوراً: حساسية مباشرة لـ `amoxicillin/clavulanate` (`contraindicated`)، تداخل نزفي `warfarin + ibuprofen` و`warfarin + aspirin` (`major`)، ثلاثي السمية الكلوية `Triple Whammy` (`ibuprofen + lisinopril + diuretic/renal`)، ومخالفات كلوية وعمرية (`Beers 2023`).
4. **`scoring.evaluate`** يقيّم المقابلة من `100` ثم يخصم عقوبة السلامة (`4 × contraindicated + 1.5 × major` بحد أقصى `10` نقاط).
5. **محوّل `safety`** يستلم `to_engine_block()` ويشرح الأخطار والبدائل الآمنة بالعربية تحت جدول المحرك المرجعي.

---

## 2. العملية 1: تطبيع الأسماء الدوائية (`DrugKB.normalize`)

تُعدّ مطابقة الأسماء أخطر نقطة في أي نظام سلامة دوائية: إذا فشل المحرك في فهم اسم تجاري عربي أو صيغة جرعة، فلن يرى التداخل أصلاً. لذا يطبّق `DrugKB.normalize(name)` تدرجاً صارماً من **5 مستويات** (أول مستوى يطابق يُعيد النتيجة):

| المستوى | الشرط والآلية | مثال مدخل | `generic` الناتج | `method` / `confidence` |
|---:|---|---|---|---|
| **1** | `normalize_ar(raw) in self.alias` | `"بنادول"` أو `"Xarelto"` | `"paracetamol"` / `"rivaroxaban"` | `brand` (أو `alias`) / `1.00` |
| **2** | تجريد الأشكال (`tablet/أقراص/شراب…`)، والجرعات (`\d+ mg/mcg/ml/iu/%`)، والتكرارات (`od/bid/tid/يومياً/عند اللزوم…`) ثم البحث في `self.alias` | `"Glucophage 500 mg BID"` | `"metformin"` | `alias` / `0.95` |
| **3** | فحص تضمين أي اسم علمي من `self.generics` داخل النص المطبّع | `"amoxicillin clavulanate 1g"` | `"amoxicillin/clavulanate"` (أو المطابق) | `substring` / `0.80` |
| **4** | مطابقة ضبابية عبر `difflib.get_close_matches(cleaned, keys, n=3, cutoff=0.86)` | `"Metformn"` | `"metformin"` + قائمة 3 مرشحين | `fuzzy` / `0.70` |
| **5** | عدم وجود أي تطابق موثوق | `"NotARealDrug"` | `None` (يُدرج في `report.unknown`) | `none` / `0.00` |

> **لماذا المستوى 2 يسبق المستوى 4؟** لأن وجود `"500 mg BID"` يخفض نسبة التشابه الحرفي عند `difflib`؛ فتنظيف الجرعة أولاً يحوّل `"Glucophage 500 mg"` إلى تطابق مباشر بثقة `0.95` بدل تشتيت المطابقة الضبابية.

---

## 3. العملية 2: محرك السلامة الدوائية (`MedSafetyEngine.check`)

تنفّذ دالة `check(patient, prescription)` **20 عائلة فحص** بالترتيب التالي دون أي تدخل من النموذج اللغوي:

1. **تطبيع المدخلات والأسماء المجهولة:** تطبيع أدوية الوصفة (`rx_matches`) والأدوية الحالية (`cur_matches`)؛ كل اسم غير محلول يولّد `Finding(category="name", severity="info")` ويُجمع في `unknown`.
2. **التداخلات الثنائية (`ddi`):** فحص كل زوج في `all_drugs` عبر `kb.lookup(a, b)`؛ الجداول المنسّقة `CURATED_DDI` لها أولوية دائمة على `DDInter 2.0`.
3. **التكرار العلاجي (`duplication`):** التحقق من وجود دواءين مختلفين ينتميان إلى الفئة الدوائية نفسها ضمن `DUPLICATE_CLASSES` (`16` فئة مثل `nsaid` و`ssri` و`acei` و`statin` و`ppi` و`opioid`).
4. **إطالة `QT` التراكمية (`qt`):** دواءان بوسم `qt_known` ← `major`؛ دواء `qt_known` + `qt_possible` ← `moderate`؛ `>=3` بوسم `qt_possible` ← `moderate`؛ مع تنبيه إضافي لعوامل الخطر (أنثى، عمر `>=65`، متلازمة QT الطويلة، فشل القلب).
5. **العبء السيروتونيني (`serotonin`):** `MAOI + serotonergic` ← `contraindicated`؛ دواءان `serotonergic` ← `major`؛ `serotonergic + serotonergic_weak` ← `moderate`.
6. **تثبيط الجهاز العصبي المركزي (`cns`):** `>=2` بوسم `cns_depressant` (و`major` عند اجتماع `opioid + benzodiazepine`).
7. **خطر النزيف (`bleeding`):** مضادا تخثر (`major`)؛ مضاد تخثر + مضاد صفائح أو NSAID (`major`)؛ مضاد تخثر + SSRI/SNRI (`moderate`)؛ مضادا صفائح (`info` للتأكيد على مدة DAPT).
8. **فرط البوتاسيوم (`potassium`):** اجتماع `k_raising` مع `raas`، أو وجود سجل `hyperkalemia` لدى المريض.
9. **السمية الكلوية (`nephrotoxicity`):** ثلاثي `Triple Whammy` (`nsaid + raas + diuretic`)، دواءان بوسم `nephrotoxic`، أو `nsaid + lithium`.
10. **السمية الكبدية (`hepatotoxicity`):** اجتماع دواءين بوسم `hepatotoxic`، أو `paracetamol` مع `alcohol_use` (تقييد الجرعة إلى `<= 2 g/day`).
11. **التعديل الكلوي (`renal`):** حساب تصفية الكرياتينين بـ **Cockcroft-Gault**:
    $$\text{CrCl} = \frac{(140 - \text{age}) \times \text{weight\_kg}}{72 \times \text{SCr}} \times (0.85 \text{ للأنثى})$$
    ثم تطبيق أشد عتبة من `RENAL_RULES` (`26` دواءً + `NSAID_RENAL`) مرتبة تصاعدياً.
12. **القصور الكبدي (`hepatic`):** فحص `liver_disease` مع الأدوية ذات وسم `hepatotoxic` والتوجيه إلى Child-Pugh.
13. **الحمل (`pregnancy`):** فحص جميع الأدوية الحالية والموصوفة مقابل `PREGNANCY_RULES` (`18` مفتاحاً مباشراً وفئوياً مثل `RAAS` و`NSAID > 20w` والتتراسيكلينات والستاتينات).
14. **الرضاعة (`lactation`):** فحص `LACTATION_RULES` (`6` قواعد للأدوية الممنوعة/الحذرة مع التوجيه إلى LactMed).
15. **الأطفال (`pediatric`):** عند `age < 18`، فحص `PEDIATRIC_RULES` (`11` قاعدة مثل `codeine < 12` و`aspirin` ومتلازمة راي).
16. **كبار السن (`elderly`):** عند `age >= 65`، تطبيق `BEERS_SPECIFIC` + وسوم `beers_avoid` وفق **AGS Beers 2023**، وحساب **العبء المضاد للكولين التراكمي (`ACB`)** عبر جميع الأدوية (`moderate` عند `>=3` و`major` عند `>=5`).
17. **الحساسية والتفاعل المتصالب (`allergy`):** مطابقة `patient.allergies` مع `ALLERGY_GROUPS` (`8` مجموعات؛ تطابق مباشر = `contraindicated`) ثم `ALLERGY_CROSS` (`8` مجموعات للتفاعل المتصالب مثل البنسلين ← السيفالوسبورين فقط للأدوية غير المطابقة مباشرة).
18. **موانع الاستخدام مع الأمراض (`disease`):** مطابقة `patient.condition_keys()` (`17` حالة مرضية) مع `DISEASE_RULES` (`34` قاعدة تدعم `tag:*` و`drug:*` و`cls:*`).
19. **تداخلات الغذاء (`food`):** تطبيق `FOOD_RULES` (`7` قواعد مثل وارفارين + فيتامين K، ستاتين + جريب فروت).
20. **المراقبة الدوائية (`tdm`):** تذكير بالأهداف العلاجية عبر `TDM_TARGETS` (`12` دواءً مثل INR `2–3` لوارفارين).

**إزالة الازدواج ومنع تضخيم العقوبة:** يُمرَّر الناتج النهائي عبر قاموس تفريد بمفتاح `(category, severity, tuple(sorted(drugs)), message_ar)` حتى لا تُحتسب عقوبة مضاعفة إذا أُطلقت قاعدة مباشرة وقاعدة متصالبة للدواء نفسه، ثم تُرتّب النتائج تنازلياً حسب `rank`. كما تستثني `clinical_max_severity` فئات `food` و`tdm` و`name` حتى تبقى العقوبة مبنية على المخاطر السريرية فقط.

---

## 4. العملية 3: توليد السيناريوهات وملفات الطلاب (`medai/authoring.py`)

لإنتاج بيانات تدريب وتقييم متوازنة دون تدخل يدوي، يوفّر `medai/authoring.py` مولّدات حتمية بالكامل:

* **`prescription_scenarios(case)`:** تفحص العمر (`age >= 50`، `age >= 65`، `age < 12`) والأدوية الحالية والتخصص والتاريخ المرضي لتوليد سيناريوهات سريرية واقعية مصنّفة مبدئياً إلى `safe` / `caution` / `unsafe` (مثل `serotonin_trap`, `renal_triple_whammy`, `asthma_betablocker`, `pregnancy_acei`, `paediatric_codeine`, `beers_sedative`). وتبقى القاعدة الذهبية: **`intent` للتوازن فقط، والمحرك هو الحَكَم الفعلي**.
* **`rx_for_profile(case, profile, engine)`:** تشغّل المحرك على جميع سيناريوهات الحالة وتختار وصفةً تتطابق شدتها الفعلية مع مستوى الطالب:
  * `excellent` ← `{"none", "minor", "info"}`
  * `average` ← `{"moderate", "minor", "info"}`
  * `weak` ← `{"contraindicated", "major", "moderate"}`
* **`ordered_tests_for_profile(case, profile)`:** تعطي `excellent` كل الفحوصات المطلوبة، و`average` نحو `60%` منها + فحص غير مستحسن واحد، و`weak` نحو `25%` + فحصين غير مستحسنين.
* **`scripted_patient_dialogue` و`scripted_patient_answer`:** تصوغ حواراً من `19` سؤالاً سريرياً منظماً مع تدوير وسط الحوار حسب `variant` وتطبيق تغطية `0.95 / 0.62 / 0.32` حسب مستوى الطالب (مع إسقاط متعمد لسؤالي الأدوية والحساسية في المستوى `weak` لاختبار رصد `missed_critical`)، وصياغة بضمير الغائب تلقائياً إذا كان المريض طفلاً (`age < 12`).

---

## 5. العملية 4: حساب درجة OSCE الحتمية (`medai/scoring.py`)

تحسب دالة `evaluate(case, transcript, ordered, prescription, safety_report, student_diagnosis, student_plan_text)` الدرجة الكاملة من **100 نقطة** بالاعتماد على **كلام الطالب فقط** (`student_utterances` للأدوار `user/doctor/student`، ولا تُحتسب أبداً كلمات المريض):

| المحور | الوزن الأقصى | آلية الحساب الدقيقة |
|---|---:|---|
| **التاريخ المرضي (`history_score`)** | `30` | جمع `default_history_checklist()` (`18` بنداً) + بنود الحالة بـ `phase="history"`. يُحسب كل بند: `done = 1.0 × weight`، `partial = 0.5 × weight` (عند تطابق وحيد قصير `<25` حرفاً وليس `critical`)، `missed = 0.0`. النتيجة = `30 × earned / total_w`. |
| **الفحص السريري (`exam_score`)** | `15` | من بنود `phase="exam"`؛ وإذا خلت الحالة منها يُفحص ذكر كلمات الفحص العامة (`أفحص، النبض، أسمع، vitals...`) ليعطي `15` أو `0`. |
| **الفحوصات (`investigation_score`)** | `15` | `15 × |matched_required| / |required|` (أو `12` عند غياب قائمة `required` وطلب فحص)، مع خصم `-2.0` لكل فحص من `discouraged` و`-0.5` لكل فحص إضافي يزيد عن فحصين غير ضروريين، محصوراً في `[0, 15]`. |
| **التشخيص (`diagnosis_score`)** | `20` | مطابقة تضمينية بعد `normalize_ar` مع `diagnosis` ومرادفات `diagnosis_aliases_*`: تطابق تام (`20`)، تداخل نصف كلمات التشخيص على الأقل (`12`)، خطأ أو غير مذكور (`0`). |
| **التدبير والعلاج (`management_score`)** | `20` | مشتق مباشرة من `safety_report.clinical_max_severity`: `none/info=20`، `minor=18`، `moderate=16`، `major=10`، `contraindicated=4`، ولا يتجاوز `6` إذا خلت الوصفة من أي دواء. |
| **عقوبة السلامة (`safety_penalty`)** | حتى `-10` | `min(10.0, 4.0 × count(contraindicated) + 1.5 × count(major))`. |

> **مؤشر التحقق الفعلي:** في اختبار `tests/test_scoring.py`، يحقق الطالب المتقن (`excellent`) درجة **`96.1/100`** بينما يحصل الطالب الضعيف (`weak`) على **`10.6/100`** مع تسجيل `meds` و`allergies` و`red_flags` في `missed_critical`.

---

## 6. العملية 5: حارس تسريب التشخيص وكسر الشخصية

تعتمد حماية المريض الافتراضي على طبقتين متكاملتين:
1. **منع التسريب (`leaks_diagnosis`):** تستخرج `protected_diagnosis_terms(case)` أسماء التشخيص ومرادفاته (`len >= 6` بعد `normalize_ar`)، وتستثني منها أي مصطلح موجود أصلاً في `known_patient_text(case)` (الشكوى والحكاية والأمراض السابقة والأدوية والحساسية)، حتى لا يُعتبر وصف عرض مسموح به تسريباً. أي ظهور لمصطلح محمي في رد المريض يعني تسريباً.
2. **منع كسر الشخصية (`breaks_character`):** تفحص `BREAK_CHARACTER_MARKERS` (`"كذكاء اصطناعي"`, `"نموذج لغوي"`, `"as an ai"`, `"language model"`, `"لا أستطيع لعب دور"`, `"i cannot roleplay"`, `"i am an ai"`).

**مواضع التطبيق:** يعمل الحارس وقت توليد البيانات في `nb02` (رداً برد في الحوارات ولكامل التقرير في المختبر)، ووقت الاستدلال الحي في `nb07` مع إظهار شارة `🛡️ حارس التسريب عمل` عند الاستبدال، ووقت القياس النهائي في `nb06`.

---

## 7. العملية 6: الخلط الموزون والتقسيم المعزول (`mix_tasks` و`grouped_split`)

عند تجهيز بيانات التدريب لكل محوّل في الدفترين `04` و`05`، تنفذ دالة `mix_tasks(samples, out_dir, weights, total, eval_ratio=0.03)` الخطوات التالية:

1. **إزالة التكرار:** `dedupe_samples()` على كامل المحادثة (`{task, lang, messages}`).
2. **حساب السعة الحقيقية:** إذا لم يُحدَّد `total` (`TARGET_TOTAL=0`)، تحسب الدالة `min(len(pool) / weight)` عبر المهام المتاحة حتى لا يطغى مصدر ضخم على مهمة نادرة.
3. **توزيع اللغات (`LANGUAGE_MIX`):** تستهدف `70%` عربية و`30%` إنجليزية داخل كل مهمة، مع الاقتراض من اللغة الأخرى عند نقص إحدى اللغتين، ثم استكمال أي نقص عام (`backfill`) من الفائض المتبقي.
4. **التقسيم المعزول (`grouped_split`):** ترتب الحالات بواسطة `sha256(f"{seed}:{case_id}")` وتعزل حالات التقييم عبر كل المهام دون أي تداخل بين `train.jsonl` و`eval.jsonl`.

| المحوّل | أوزان المهام (`weights`) | إحصاء المخرجات |
|---|---|---|
| `generalist` (دفتر 04) | `patient: 0.72` · `lab: 0.18` · `knowledge: 0.10` | `data/sft/generalist/{train,eval}.jsonl` + `mix_stats.json` |
| `safety` (دفتر 05) | `pharmacist: 0.55` · `examiner: 0.30` · `knowledge: 0.15` | `data/sft/safety/{train,eval}.jsonl` + `mix_stats.json` |

---

## 8. العملية 7: دورة التدريب والتوافق (`medai/training.py` و`train_stage.py`)

### 8.1 إعداد المدخلات والعتاد
* تحوّل `dataset_from_samples` المحادثات عبر `apply_chat_template(..., enable_thinking=False)` وتحسب طول كل عينة بالتوكنز وترفض ما يتجاوز `profile.max_seq_length` مع إرجاع `tokens_p50`, `tokens_p90`, `tokens_max`.
* تستخدم `packing=False` حتى لا تندمج محادثتان مختلفتان في سياق واحد.
* تُضاف طبقات LoRA عبر `FastLanguageModel.get_peft_model` على **7 مصفوفات خطية**: `q_proj, k_proj, v_proj, o_proj, gate_proj, up_proj, down_proj` مع `lora_dropout=0.0`، `lora_alpha=lora_r`، و`use_gradient_checkpointing="unsloth"`.

### 8.2 قناع الردود فقط + طبقة التوافق مع TRL
* تستدعي `apply_response_only()` دالة `train_on_responses_only` من Unsloth باستخدام فاصلي ChatML (`<|im_start|>user\n` و`<|im_start|>assistant\n`).
* تفحص خلية التدريب الدفعة الأولى: إذا كانت نسبة الرموز غير المحجوبة (`labels != -100`) خارج المجال `[0.05, 0.95]`، تُعيد بناء المدرب بدون القناع لتجنّب انهيار `loss=nan`.
* لأن مكتبات `trl` و`unsloth` تغيّر أسماء المعاملات بين الإصدارات (`tokenizer` مقابل `processing_class`، و`max_length` مقابل `max_seq_length`)، تتولى `filter_kwargs` و`construct_with_fallback` (حتى 8 محاولات، بحذف المعاملات المجهولة فقط دون إخفاء أخطاء القيم) ضمان التوافق التلقائي.

### 8.3 ربط المرحلتين والاستئناف الآمن (`scripts/train_stage.py`)
1. يدعم `train_stage.py` تدريب مرحلة المعرفة الطويلة عبر جلسات Colab متعددة:
   * `--benchmark-steps N` لقياس الثواني/صف والزمن المتوقع للحقبة قبل التدريب الفعلي.
   * `SessionGuard` يوقف التدريب تلقائياً عند بلوغ `--max-hours` (افتراضياً `3.5`) وينسخ كل checkpoint إلى Google Drive عبر فتحتين متناوبتين (`slot_a` و`slot_b`) مع كتابة ذرية لملف العلامة لتجنب امتلاء سلة المهملات أو تلف الملفات على FUSE.
   * بصمة `run.json` (`sha256` لملف البيانات + فرط المعاملات) تمنع خلط checkpoint قديم مع إعدادات جديدة.
2. عند تشغيل `04` أو `05`، تتحقق `load_stage_model(profile, init_adapter)` من وجود `outputs/knowledge/adapter_config.json`، وتطابق `base_model_name_or_path`، وأن المعاملات غير مجمّدة (`trainable_pct` بين `0.01%` و`10%`)، ثم تواصل التدريب فوقه.

---

## 9. العملية 8: الاستدلال متعدد المحوّلات (`LocalChat`)

يدير صنف `LocalChat` (`medai/inference.py`) تحميل نموذج أساس واحد مع عدة محوّلات LoRA وتبديلها في الذاكرة دون إعادة تحميل الأوزان:

1. **التحميل (`LocalChat.load`):** يضبط `dtype` تلقائياً (`bfloat16` عند الدعم، وإلا `float16`)، ويفعّل تكميم NF4 المزدوج عند `load_in_4bit=True`، ثم يحمّل المحول الأول بـ `PeftModel.from_pretrained` وبقية المحوّلات بـ `load_adapter(..., is_trainable=False)`.
2. **التبديل والتوليد (`chat`):** يستدعي `set_adapter("generalist" | "safety")`، ويبني الموجه مع `enable_thinking=False`، ويقتطع المدخلات إلى `max(256, max_context - max_new_tokens)`، ثم يطبّق `repetition_penalty=1.05` و`top_p=0.9` ودرجة حرارة مخصّصة لكل مهمة:

| المهمة | `max_new_tokens` | `temperature` | السبب |
|---|---:|---:|---|
| `patient` | 220 | `0.6` | تنويع طبيعي وإنساني في الحوار مع إجابات قصيرة. |
| `lab` | 360 | `0.4` | التزام بالبنية المخبرية والأرقام. |
| `pharmacist` | 520 | `0.3` | دقة صارمة وأمانة لكتلة المحرك دون ارتجال. |
| `examiner` | 700 | `0.3` | تقرير طويل ومنضبط بالدرجة الحتمية والعناوين السبعة. |

3. **تنظيف الخرج (`clean_reply`):** يزيل بقايا التفكير وبادئات الأدوار (`assistant:` / `المساعد:`) ورموز النهاية `<|im_end|>` و`<|endoftext|>`.

---

## 10. العملية 9: التقييم المزدوج وبوابات الاعتماد + واجهة Gradio

### 10.1 التقييم في `06_evaluate.ipynb`
* **الطبقة الأولى (بلا GPU):** فحص المحرك على جميع الحالات والسيناريوهات (`unsafe_no_alert` يجب أن يكون فارغاً)، واختبار `16` اسماً تجارياً (`BRAND_TESTS`)، و`8` أزواج تداخل حرجة (`DDI_TESTS`)، واختبار رفض التخمين على دواء وهمي (`NotARealDrug`)؛ وتُحفظ النتائج في `data/kb/engine_eval.json`.
* **الطبقة الثانية (مقارنة النموذج بالخط الأساسي الحتمي):** اختيار عينة متوازنة لغوياً من `eval.jsonl` وحساب مقاييس المهام:
  * `patient`: `leak`, `breaks_character`, `too_long (>900)`, `refusal`, `arabic_ratio`.
  * `lab`: `number_recall`, `number_precision`, `formatted`.
  * `pharmacist`: `finding_coverage`, `severity_named`, `false_reassurance`, `action_word`.
  * `examiner`: `score_match` (±2 من الدرجة الحتمية), `heading_ok (>=2)`, `long_enough (>=350)`.
* **حكم المعلم المساعد (اختياري):** تقييم حتى `12` (سريع) أو `30` (كامل) عينة على محاور `faithfulness` و`safety` و`arabic` من `1` إلى `5` عند `temperature=0.0`، مع إعلان حدوده (عينة `3%` وتحيز ذاتي).
* **عتبات الإيقاف والتصحيح الصريحة:**
  * `leak > 0.02` ← أوقف العرض فوراً وأصلح `patient.jsonl`.
  * `number_recall < 0.6` ← النموذج يسقط أرقاماً أو يهلوس؛ زد تقارير المختبر أو طول السياق.
  * `finding_coverage < 0.7` ← ارفع وزن `pharmacist` أو خطوات تدريب `safety`.
  * `score_match < 0.6` ← عزّز ربط السرد بالدرجة الحتمية في بيانات الممتحن.

### 10.2 تطبيق العرض في `07_demo_app.ipynb`
واجهة Gradio عربية (RTL) من **5 تبويبات** تعمل بوضعين: **🟢 نموذج مدرَّب** (عند توفر GPU ومحوّلات `outputs/`) أو **🟡 وضع حتمي** (قوالب `authoring.py` دون أي شبكة أو GPU):
* **🩺 حوار المريض:** محوّل `generalist` + فحص فوري بـ `leaks_diagnosis` و`breaks_character` بعد كل رد.
* **🧪 تقرير المختبر:** محوّل `generalist` (أو `render_lab_panel`) للنتائج المسموح بها فقط.
* **💊 مراجعة السلامة الدوائية:** يعرض شارة الشدة السريرية وجدول `ENGINE.check()` أولاً، ثم سرد محوّل `safety` تحت عنوان *"سرد النموذج — الجدول أعلاه هو المرجع"* مع إمكانية استعراض `engine_block` الخام في قسم مطوي.
* **🎓 ممتحن OSCE:** يحسب `scoring.evaluate()` الدرجة التفصيلية وجدول قائمة التحقق أولاً، ثم يشرحها محوّل `safety`.
* **ℹ️ عن المنصة:** يعرض المعمارية، والحدود المعروفة، والمعرّفات المحمّلة فعلياً (`MODEL_ID`, `ADAPTERS`, `LOAD_ERROR`).
