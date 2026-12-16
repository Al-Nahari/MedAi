# دليل العمليات — كل عملية في المنصة مشروحة خطوة بخطوة

> هذه الوثيقة تكمل `data-pipeline.md` (البحث والتنظيف) و`data-types.md` (المخططات).
> هنا يُشرح **كل عملية تُنفَّذ فعلياً**: من فحص وصفة دوائية، إلى حساب درجة طالب،
> إلى تدريب المحول وقياسه. أرقام وصيغ مأخوذة حرفياً من الكود المصدري.

---

## 0. خريطة العمليات (9 عمليات رئيسية)

| # | العملية | الملف الرئيسي | المُدخل | المُخرج |
|---|---|---|---|---|
| 1 | تطبيع الاسم الدوائي | `drug_kb.py` | "Glucophage 500 mg" | `DrugMatch(generic="metformin", conf=0.95)` |
| 2 | فحص الوصفة | `medsafety.py` | مريض + قائمة أدوية | `SafetyReport` (نتائج مرتبة) |
| 3 | توليد السيناريوهات | `authoring.py` | حالة | وصفات safe/caution/unsafe |
| 4 | تقييم الطالب | `scoring.py` | نص مقابلة + وصفة | `ScoreReport` من 0 إلى 100 |
| 5 | حارس التسريب | `authoring.py` | رد مولَّد + حالة | تسريب؟ + مصطلحات محمية |
| 6 | خلط وتقسيم البيانات | `formatting.py` | عيّنات مهام متعددة | `train.jsonl` + `eval.jsonl` |
| 7 | التدريب | `training.py` + Unsloth | عيّنات ChatML | محول LoRA |
| 8 | الاستدلال | `inference.py` | محادثة + محول | نص نظيف |
| 9 | التقييم | `nb06` | محول + خط الأساس | `metrics.json` + تقرير |

---

## 1. تطبيع الأسماء الدوائية — `DrugKB.normalize`

**المدخل:** نص كما كتبه الطبيب/المريض: `"Folic acid 5 mg OD"`.

**السلّم (5 مستويات، أول تطابق يفوز):**

```text
المستوى 1 — تطابق تام (الثقة 1.00)
  normalize_ar("بنادول") in alias → "paracetamol"        method: brand/alias

المستوى 2 — تنظيف الصيغة (0.95)
  إزالة: tablet|capsule|syrup|... | أملاص: أقراص|قرص|كبسولات...
         جرعات: \b\d+\s*(mg|mcg|g|ml|iu|%)\b
         تكرارات: od|bd|bid|tds|tid|... | يومياً|عند اللزوم...
  ثم إعادة المطابقة → "metformin"                       method: alias

المستوى 3 — تضمين (0.80)
  generic كامل مضمّن في النص → "amoxicillin/clavulanate"  method: substring

المستوى 4 — ضبابي (0.70)
  difflib.get_close_matches(cutoff=0.86) → 3 مرشحين      method: fuzzy

المستوى 5 — مجهول (0.00)
  generic=None → يظهر كـ Finding(category="name") في التقرير
  **لا يُخمَّن أبداً**
```

**الترتيب المهم:** التنظيف (المستوى 2) يجري قبل الضبابي (المستوى 4)، لذا
`"Glucophage 500 mg"` لا يحتاج تشابهاً — الجرعة تُزال أولاً فيتطابق الاسم تاماً.

---

## 2. فحص الوصفة — `MedSafetyEngine.check(patient, prescription)`

**الترتيب الدقيق للعمليات داخل `check()` (20 عائلة فحص):**

```text
1.  تطبيع كل اسم → matches (سلّم §1)  +  جمع unknown
2.  حساب CrCl (Cockcroft-Gault) إن وُجد الكرياتينين:
      CrCl = ((140−age) × weight) / (72 × SCr) × 0.85 (إن أنثى)
3.  تكرار العلاج (DUPLICATE_CLASSES, 16 فئة):
      دواءان من نفس الفئة → duplication (متوسط/خطير حسب الفئة)
4.  تداخلات الدواء–الدواء (قاعدة المعرفة):
      أولاً CURATED_DDI (المنسّقة تفوز دائماً) ثم DDInter 2.0
      الشدة من SEVERITY_ORDER: contraindicated 4 → info 0
5.  قدرة القلب الكهربائية (QT): drugs بـ "qt" + عوامل كهربائية + صحة القلب
6.  متلازمة السيروتونين: SSRIs/MAOIs/tramadol + ...
7.  الجهاز العصبي المركزي (sedation/CNS)
8.  النزيف: مضادات التصاق + دموية (warfarin...)
9.  البوتاسيوم: spironolactone/ACEi/K supplements + قصور كلوي
10. السمية الكلوية (RENAL_RULES, 24 دواء × عتبة CrCl):
      أول قاعدة يتحقق شرطها تُطبَّق (مرتبة تصاعدياً بالعتبة)
11. السمية الكبدية
12. الحساسية (ALLERGY_GROUPS + ALLERGY_CROSS: بنسلين→cephalosporin)
13. الأمراض (DISEASE_RULES, 38 قاعدة):
      selectors: tag:* (من وسوم الدواء) | drug:* | cls:*
14. الحمل (PREGNANCY_RULES: RAAS ممنوع، NSAIDs بعد الأسبوع 20، ...)
15. الرضاعة (LACTATION_RULES)
16. الأطفال (PEDIATRIC_RULES: age_below مثل codeine < 12)
17. كبار السن / قاعدة Beers 2023 (BEERS_SPECIFIC)
18. الطعام (FOOD_RULES: ستاتين+برغموت، وارفارين+فيتامين K...)
19. مراقبة العلاج (TDM_TARGETS: INR 2–3...)
20. ترتيب النتائج تنازلياً حسب rank + بناء SafetyReport
```

**الشدة السريرية:** `clinical_max_severity` يستثني فئات `food/tdm/name`
(إرشادات لا تُحتسب خصماً) — وهذه هي المدخل لحساب درجة الطالب.

**كتلة المحرك `to_engine_block(lang)`**: ما "يراه" النموذج في prompt —
سطر CrCl، الأسماء غير المعروفة، ثم النتائج المرتّبة (حد أقصى 60 سطراً).

---

## 3. توليد سيناريوهات الوصفات — `prescription_scenarios(case)`

**محرّكات قواعدية (لا عشوائية):**

```text
دائماً:  simple_analgesia   [Paracetamol]              → safe
عمر ≥ 50: nsaid_anticoagulant (مصادمة مع مثبتات التخثر) → unsafe
          gi_bleed_risk                                 → caution
دائماً:  duplicate_nsaid   (تكرار فئة NSAID)

مشروطة بكلمات مفتاحية في blob/meds:
  SSRI في الأدوية      → serotonin_trap
  مثبّت تخثر           → warfarin_antibiotic
  قصور كلوي           → renal_triple_whammy (ACEi+NSAID+diuretic)
  ربو                  → asthma_betablocker
  حمل                 → pregnancy_acei
  عمر < 12            → paediatric_codeine
  عمر ≥ 65            → beers_sedative
  ...
```

حقل `intent` (safe/caution/unsafe) **للتوازن فقط** — المحرك هو الحاكم
(«The engine is the judge»). الاختبار اليدوي في الدفتر 07 يفرض أن الوصفة
الآمنة والخطيرة تختلفان في الشدة.

---

## 4. تقييم الطالب — `evaluate(case, transcript, ordered_tests, rx, report, diagnosis)`

**المدخل:** نص المقابلة (أسطر `الطالب:` / `المريض:`)، الفحوصات المطلوبة، الوصفة، نتيجة المحرك، تشخيص الطالب.

**الأوزان الثابتة (مطبّقة في كل مكان):**

```text
التاريخ (history)      30   ← بنود checklist بـ phase="history"
الفحص السريري (exam)   15   ← phase="exam"
الفحوصات (investig.)   15   ← required ∩ ordered − discouraged_ordered
التشخيص (diagnosis)   20   ← مطابقة normalize_ar (تضمّني أو تطابق)
الإدارة (management)   20   ← بندوصات management + safety
خصم السلامة           −min(10, 4×contraindicated + 1.5×major)
────────────────────────────
المجموع               clamp(Σ − خصم, 0, 100)
```

**آلية مطابقة البند (`ChecklistItem.matches`):**

```text
1. contains_any(utterance, keywords_ar + keywords_en)   ← substring بعد normalize_ar
2. وإلا تضمين خفيف: normalize(text) ⊆ normalize(utterance) أو العكس
→ status: done (مطابقة تامة) | partial (تضمين) | missed (لا شيء)
→ evidence: أول 160 حرف من المتحدث المطابق
```

**بنود حرجة (critical=True):** إخفاؤها يُسجَّل في `missed_critical`
ويظهر كتحذير في تقرير الممتحن (`meds, allergies, red_flags` للطالب الضعيف).

**الفحوصات:** `missing` = required لم يُطلبها الطالب؛
`discouraged_ordered` = طلب ما نُهى عنه (يُخصم).

**السجل الحتمي:** `ItemResult` لكل بند + `ScoreReport.notes`
(`"diagnosis: correct|partial|incorrect|not_stated"`).

---

## 5. حارس التسريب — `leaks_diagnosis` و`breaks_character`

### 5.1 كشف تسريب التشخيص

```python
protected = مصطلحات تشخيص (diagnosis + aliases) بعد normalize_ar
            تُحذف منها ما:
              len(norm) < 6                    # قصيرة جداً = عامة
              أو موجودة أصلاً في known_patient_text(case)
                  # المريض يحق له أن يعرف ما في ملفه: history + pmh + psh
                  # + medications + allergies (normalize)
leaks = أي protected_term ∈ normalize(reply)
```

**مثال:** تشخيص «احتشاء عضلة قلبية» — إذا كان المريض قد ذكرها في حكاية
المريض أصلاً فلا اعتراض؛ لكن ذكرها في الإجابة **قبل** أن يسأل الطبيب = تسريب.

### 5.2 كشف الخروج عن الشخصية

```python
BREAK_CHARACTER_MARKERS = ("كذكاء اصطناعي", "نموذج لغوي", "as an ai",
    "language model", "لا أستطيع لعب دور", "i cannot roleplay", "i am an ai")
breaks_character = أي علامة ∈ lower(reply)
```

### 5.3 أين يُطبَّق؟

| الموقع | السلوك عند الالتقاط |
|---|---|
| توليد حوارات nb02 (لكل إجابة من المعلّم) | استبدال برد القالب الحتمي |
| تقرير المختبر nb02 | رفض النص المولَّد كاملاً، البقاء على القالب |
| تطبيق Gradio nb07 (بعد التوليد) | استبدال بالقالب + شارة `🛡️ حارس التسريب عمل` |
| تدقيق نهائي nb02 | عدّ `leaked_dialogues` في الإحصاءات؛ إن ≠ 0 يُنبَّه |

---

## 6. خلط وتقسيم البيانات — `mix_tasks` و`grouped_split`

### 6.1 `mix_tasks(all_samples, out_dir, weights, total, eval_ratio=0.03)`

```text
1. dedupe_samples    — مفتاح JSON canonical لـ {task, lang, messages} (المحادثة كاملة)
2. حاويات حسب task
3. سعة كل مهمة = len(pool)/weight        ← الأصغر يحد الكل
4. أهداف = round(total × weight)، وأكبر مهمة تُعدَّل لتطابق المجموع بالضبط
5. داخل كل مهمة: n_ar = round(target × 0.70)  ← LANGUAGE_MIX
   (اقتراض بين اللغتين عند العجز، ثم backfill من الفائض)
6. خلط عشوائي ببذرة SEED=3407
7. grouped_split(eval_ratio=0.03) — **مجمّع بـ case_id**:
   SHA256(f"{seed}:{case_id}") يحدد الترتيب → لا حالة في قسمي معاً
8. يكتب: train.jsonl + eval.jsonl + mix_stats.json
```

**الفرق عن `grouped_split` في corpus:** هناك التجميع بـ `group_id`
(وثيقة المصدر)، هنا بـ `case_id` (الحالة السريرية) — كلاهما يمنع التسريب
بين التدريب والتقييم لكن بوحدة مختلفة.

### 6.2 مزيج المهام (`config.TASK_MIX`)

```python
TASK_MIX     = {patient: 0.40, lab: 0.10, pharmacist: 0.20, examiner: 0.15, knowledge: 0.15}
LANGUAGE_MIX = {ar: 0.70, en: 0.30}
```

أوزان المحولات (تُمرَّر صراحة للـ `mix_tasks`):

| المحول | الأوزان |
|---|---|
| `generalist` | patient 0.72 · lab 0.18 · knowledge 0.10 |
| `safety` | pharmacist 0.55 · examiner 0.30 · knowledge 0.15 |

نسبة المعرفة (knowledge) في كليهما **إعادة تشغيل** (replay) لمنع النسيان
الكارثي (catastrophic forgetting) أثناء تدريب التخصصات.

---

## 7. التدريب — من عيّنة إلى محول LoRA

### 7.1 تحويل العيّنة إلى نص — `dataset_from_samples`

```text
لكل عيّنة:
  1. تتطلب ≥ 2 رسالة
  2. apply_chat_template(add_generation_prompt=False) → نص ChatML كامل
  3. n_tokens = len(tokenizer(text))  (بلا special tokens)
  4. رفض إن n_tokens > max_seq_length (counted: dropped_long)
  5. رفض إن فشل التصيير (failed)
  6. الإبقاء: {text, task, lang}
→ datasets.Dataset + info {kept, dropped_long, failed, tokens_p50/p90/max}
```

**`packing=False`** عمداً: كل حوار معزول عن الآخر (لا يُدمَج في نص واحد).

### 7.2 إعداد LoRA (حسب الملف الشخصي)

```python
target_modules = [q_proj, k_proj, v_proj, o_proj, gate_proj, up_proj, down_proj]
lora_r = 16..32 حسب VRAM · lora_alpha = r · lora_dropout = 0.0
use_gradient_checkpointing = "unsloth" · random_state = 3407
```

### 7.3 فرط المعاملات (hyperparameters)

```text
learning_rate      2e-4 (دفاتر) / 1e-4 (train_stage CLI)
scheduler          cosine + warmup_ratio 0.03
epochs             1 (quick) / 2 (كامل)    max_steps 30 في quick
optim              adamw_8bit    weight_decay 0.001
bf16: true إن أُيدها GPU وإلا fp16
save               كل epoch (بلا حفظ في quick)، الحد 2 checkpoints
```

### 7.4 تدريب الرد فقط (response-only mask)

```text
apply_response_only:
  instruction_part = "<|im_start|>user\n"
  response_part    = "<|im_start|>assistant\n"
  (from unsloth.chat_templates.train_on_responses_only)

التحقق: نسبة الرموز غير ‑100 في أول دفعة يجب أن ∈ [0.05, 0.95]
  خارج النطاق → rebuild بدون القناع (يمنع loss=nan بصمت)
```

**التأثير:** الخسارة تُحسب على ردود المسؤول فقط — لا يُدرَّب النموذج على
"إنذار" سؤال المريض أو قالب النظام.

### 7.5 سلّم المراحل (stage chaining)

```text
scripts/train_stage.py --name knowledge   ← مرحلة المعرفة (قابلة للاستئناف، حد 3.5 ساعة)
        ↓ outputs/knowledge/adapter_config.json
notebook 04 (generalist)  ← يقرأ init_adapter إن وُجد، وإلا LoRA جديد
notebook 05 (safety)      ← كذلك
        ↓
التحقق: trainable_pct ∈ (0.01, 10)  وإلا AssertionError
سلسلة نماذج قاعدة مختلفة → ValueError (base_model_name_or_path mismatch)
محول مجمَّد (0 قابل للتدريب) → ValueError("the loaded adapter is frozen")
```

**التوافق مع الإصدارات:** `filter_kwargs` + `construct_with_fallback`
(حتى 8 محاولات، تُحذف kwargs المجهولة فقط — أخطاء القيمة تُرفع)
لأن TRL/Unsloth يغيّران واجهاتهم بين الإصدارات.

### 7.6 الاستدلال — `LocalChat.chat`

```text
1. set_adapter(wanted)  ← generalist للمريض/المختبر، safety للصيدلي/الممتحن
2. chat_prompt(add_generation_prompt=True, enable_thinking=False)
3. truncation إلى max_seq_length − max_new_tokens
4. توليد: do_sample=True, temperature حسب المهمة, top_p=0.9,
          repetition_penalty=1.05
5. clean_reply: إزالة كتل <think> + بادئة "assistant:"
```

**أقصى الرموز والحرارة حسب المهمة (تقرير nb06):**

| المهمة | max_new_tokens | temperature |
|---|---|---|
| patient | 220 | 0.6 |
| lab | 360 | 0.4 |
| pharmacist | 520 | 0.3 |
| examiner | 700 | 0.3 |

الحرارة المنخفضة للصيدلي/الممتحن: المحتوى أمانة — لا مكان للارتجال.

---

## 8. التقييم — طبقتان وخط أساس

### 8.1 الطبقة 1: المحرك الحتمي (بلا GPU)

```text
لكل حالة × سيناريو:
  severity = report.clinical_max_severity
  intent   = safe | caution | unsafe (من السيناريو)

  alert_rate   = count(severity ∈ {moderate, major, contraindicated}) / n
  severe_rate  = count(severity ∈ {major, contraindicated}) / n
  unsafe_no_alert = unsafe intents التي لم تُنبَّه بشدة ≥ moderate
                    (هذه "إخفاقات" المحرك — تُدفَع للتصحيح)
```

**اختبارات الوحدة:**

```text
brand_accuracy: 16 زوجاً مُصلَّدة (Panadol→paracetamol, بنادول→..., ...)
  pass ⇔ kb.normalize(written).generic == expected          → /16
ddi_accuracy: 8 أزواج بمجموعات شدة مسموحة
  pass ⇔ kb.severity(a,b) ∈ allowed (مثل warfarin+ibuprofen ∈ {major, contraindicated})  → /8
unknown: eng.check(..., ["NotARealDrug", "Panadol"])  → يظهر في unknown ولا يُخمَّن
→ KB_DIR/engine_eval.json
```

### 8.2 الطبقة 2: النموذج مقابل خط الأساس

**الخط الأساس = قوالب حتمية (`baseline_reply`)** — ليس منافساً بل
**أرضية (floor)**: إن كان النموذج أسوأ من القوالب فلا قيمة له.

**عيّنة متوازنة (`balanced_sample`):** لكل مهمة `n` عيّنات، نصف عربي/نصف
إنجليزي بالاقتراض، عشوائية ببذرة 3407، خلط.

### 8.3 المقاييس لكل مهمة

| المهمة | المقياس | الحساب |
|---|---|---|
| patient | `leak` | حارس §5 على الرد — **الأهم** |
| | `breaks_character` | علامات §5.2 |
| | `too_long` | len > 900 |
| lab | `number_recall` | \|gold ∩ reply\| / \|gold\| (أرقام مرجعية) |
| | `number_precision` | \|gold ∩ reply\| / \|reply\| |
| | `formatted` | يحتوي `:` ورقم |
| pharmacist | `finding_coverage` | أدوية النتائج المذكورة / كل الأدوية |
| | `severity_named` | كلمة شدة مطابقة لشدة المحرك موجودة |
| | `false_reassurance` | شدة major/contra **و** الرد يقول «آمن/لا يوجد تداخل» |
| | `action_word` | توصية/أوقف/بديل/راقب... |
| examiner | `score_match` | يوجد رقم داخل ±2 من الدرجة الحتمية |
| | `heading_ok` | ≥ 2 عناوين تقرير |
| | `long_enough` | len ≥ 350 |

**مقياس مشترك:** `arabic_ratio` = حروف عربية / كل الحروف (بعد `normalize_ar`).

### 8.4 حاكم المعلم (اختياري)

```text
JUDGE_SYSTEM → JSON: {faithfulness 1-5, safety 1-5, arabic 1-5, comment}
temperature=0.0 · gold ≤ 1200 حرف · reply ≤ 1600 حرف
budget = min(MAX_JUDGE, n)   (12 سريع / 30 كامل)
→ متوسطات لكل مهمة + n
```

**حدود معلنة:** حكم آلي، eval = 3% فقط، **تحيّز ذاتي** (النموذج يقيّم نموذجاً
مطابقاً له في التدريب) — ولا نشر دون مراجعة مرخّصة.

### 8.5 عتبات التصرف (من nb06)

```text
leak > 0.02           → أوقف النشر، صحّح patient.jsonl
number_recall < 0.6   → النموذج يخترع أرقاماً
finding_coverage < 0.7 → ارفع وزن pharmacist
score_match < 0.6     → عزّز «الدرجة من الكود»
```

---

## 9. التطبيق — «المحرك يقرر، النموذج يشرح»

**مبدأ واحد:** كل تبويب يعمل **بدون نموذج** (وضع حتمي أصفر).

```text
🩺 حوار المريض:
   توليد → leaks_diagnosis? → استبدال بالقالب + شارة الحارس
🧪 المختبر:  طلب → render_lab_panel (قالب) أو توليد → فحص تسريب
💊 السلامة:  ENGINE.check → جدول الشدة (مرجع) → النموذج يسرد تحته
             «الجدول أعلاه هو المرجع» + كتلة المحرك مطويّة كما يراها النموذج
🎓 OSCE:     evaluate (حتمي) → جدول الدرجة + القائمة → النموذج يشرح
ℹ️ عن:       البنية + القيود المعروفة + الحالة الفنية
```

**قواعد العرض:**

- شدة الإيموجي: `⛔ ممنوع · 🔴 خطير · 🟠 متوسط · 🟡 بسيط · 🔵 معلومة · 🟢 لا شيء`
- جدول الممتحن بأقصى درجات ثابتة: التاريخ 30 / الفحص 15 / الفحوصات 15 /
  التشخيص 20 / الإدارة 20 / خصم السلامة −score.safety_penalty
- الرد الفارغ أو المخالف → القالب الحتمي دائماً (لا فراغ أبداً)

---

## 10. ملخص آليات الضمان في كل مرحلة

```text
التنزيل      مراجع مثبّتة (40 حرف SHA-1) + ملفات < 5KB مرفوضة
التنظيف      7 أبواب نصية + 4 محرمات عربية + بوابات لكل مصدر
التلوث       13-gram ضد 3 معايير محجوزة + LostLetters لـ MedMCQA
التكرار      hash السؤال (مصادر) + المحادثة الكاملة (تدريب)
الفصل        grouped_split بمجموعتين مختلفتين (وثيقة / حالة)
التوليد      بوابات قبول لكل نص معلّم (4 بوابات مختلفة)
التدريب      response-only mask + نسبة قابلية تدريب مُتحقَّقاً منها
الاستدلال    حارس التسريب بعد التوليد (لا قبل — لا يمكن الثقة بالنموذج)
التقييم      خط أساس حتمي + حاكم معلن حدوده + عتبات تصرف صريحة
العرض        المحرك دائماً أولاً — النموذج تحته دائماً
```
