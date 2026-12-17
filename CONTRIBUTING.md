# المساهمة في MedAI — دليل المطور والمساهم
# Contributing to MedAI — Contributor Guidelines

شكرًا لاهتمامك بالمساهمة في مشروع **MedAI**! هذا المشروع عبارة عن منصة بحثية وعملية هجينة (Neuro-Symbolic) متقدمة تجمع بين الأنظمة اللغوية والمحركات الطبية الحتمية. كود المساهمة يخضع لمعايير علمية وتطويرية بالغة الصرامة لضمان أمان التدريب السريري وسلامة المرضى الافتراضيين.

Thank you for your interest in contributing to **MedAI**! This is a high-rigor, neuro-symbolic clinical AI framework. Every contribution is held to rigorous academic, software engineering, and clinical safety standards.

---

## الفهرس / Table of Contents
1. [مبادئ الكود والتصميم السريري / Design Principles](#1-مبادئ-الكود-والتصميم-السريري--design-principles)
2. [بيئة التطوير والاختبار / Development & Test Environment](#2-بيئة-التطوير-والاختبار--development--test-environment)
3. [خط أنابيب الفحص قبل الرفع / Pre-Commit Checklists](#3-خط-أنابيب-الفحص-قبل-الرفع--pre-commit-checklists)
4. [قواعد إرسال الـ Pull Request / PR Conventions](#4-قواعد-إرسال-ال-pull-request--pr-conventions)

---

## 1. مبادئ الكود والتصميم السريري / Design Principles

للحفاظ على جودة وأمان المنصة، نلتزم بالقواعد الأساسية التالية:
* **الأمان أولاً (Safety First):** يُمنع منعًا باتًا تعديل أو إضعاف دقة محرك الأدوية الحتمي في `medai/medsafety.py`. أي تداخلات أو حساسية يجب فحصها وتوثيقها بدقة.
* **ثنائية اللغة المنسجمة (Bilingual Alignment):** يجب أن تدعم جميع الهياكل والبيانات الجديدة في الحالات المرضية اللغتين العربية والإنجليزية بالتزامن.
* **فصل السلطات (Separation of Concerns):** تقع مسؤولية الحساب والتقدير والتشخيص ودرجة التقييم بالكامل على عاتق الكود الحتمي المتين، في حين تنحصر مهمة نماذج LoRA اللغوية في السرد والحوار والتعليم.
* **منع التلوث والتسريب (Anti-Contamination):** يُمنع إدراج أي أسئلة أو حالات امتحانية معيارية (مثل MedQA أو PubMedQA) في حقول التوليد السردي، ويجب فحصها عبر `Decontaminator` (13-gram).

---

## 2. بيئة التطوير والاختبار / Development & Test Environment

لتهيئة بيئة برمجية نظيفة على جهازك المحلي:

### Setup Python Environment
```bash
# إنشاء بيئة افتراضية وعزلها
python -m venv .venv

# تفعيل البيئة على نظام Windows
.venv\Scripts\activate

# تفعيل البيئة على نظام Linux / macOS
source .venv/bin/activate

# تثبيت الحزم المطلوبة والاعتمادات
python -m pip install -r requirements.txt
```

### تشغيل الفحوصات والاختبارات السبعة / Running the Unittests
يتكون المشروع من اختبارات آلية شاملة تغطي كافة البنى والعمليات:
```bash
# تشغيل جميع الاختبارات محليًا
python -m unittest discover -s tests -v
```

---

## 3. خط أنابيب الفحص قبل الرفع / Pre-Commit Checklists

تأكد من إنجاز الخطوات التالية بنجاح قبل دفع التغييرات إلى المستودع الفرعي أو إرسال طلب سحب:
1. **التحقق من صحة صياغة الكود (Syntax Compilability):**
   ```bash
   python -m compileall -q medai scripts tests
   ```
2. **التحقق من صحة بنية الحالات (JSON Schemas):**
   تنفيذ `test_schemas.py` لضمان مطابقة جميع ملفات الحالات (Seeds والملفات المولدة) لـ `validate_case_dict` المكتوب بـ Pydantic/Dataclasses.
3. **خلو المخرجات من الرموز العشوائية:**
   التأكد من أن جميع ملفات المخرجات التي يتم حفظها كـ JSON أو JSONL مجهزة بالمعامل `ensure_ascii=False` لسهولة مراجعتها.

---

## 4. قواعد إرسال الـ Pull Request / PR Conventions

عند إعداد مساهمتك للنشر على GitHub:
- **المطالبة بالاسم الصريح:** احرص على استخدام رسائل commit وصفية تتبع معايير [Conventional Commits](https://www.conventionalcommits.org/) (مثال: `feat(safety): add cumulative QT prolongation checks`).
- **تجنب تضخم الملفات:** تأكد من وجود ملفات المحوّلات والأوزان (`*.pt` أو `*.safetensors`) وكذلك ملفات المخرجات الضخمة في ملف `.gitignore` حتى لا تتسرب إلى Git.
- **تغطية الاختبارات:** إذا أضفت ميزة جديدة للمحرك، احرص على تزويدها بملفات اختبار مرافقة في مجلد `tests/`.

---
نشكرك مجددًا لتعاونك في جعل التعليم الطبي الرقمي العربي أكثر دقةً وأمانًا!  
*MedAI Development Core Team*
