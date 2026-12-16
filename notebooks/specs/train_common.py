"""Shared notebook cells for the two fine-tuning notebooks (04 and 05).

The training stack is version-sensitive, so the heavy lifting lives in
``medai.training``. These cells only wire the data, print diagnostics and call
those helpers. Both adapters use the same, reviewed pipeline.
"""
from __future__ import annotations

from ..nbgen import code, md
from . import common


def setup_cells() -> list[dict]:
    return [
        code(common.bootstrap()),
        code(common.install_train()),
        code(common.secrets_cell()),
        code(common.data_helpers()),
    ]


def runtime_cell() -> dict:
    return code(r'''
# @title 4. اكتشاف العتاد واختيار الملف الشخصي { display-mode: "form" }
import torch
from medai.config import PROFILES, pick_training_profile

GPU = torch.cuda.is_available()
GPU_NAME = torch.cuda.get_device_name(0) if GPU else "CPU"
VRAM_GB = round(torch.cuda.get_device_properties(0).total_memory / 1e9, 1) if GPU else 0.0
BF16 = bool(GPU and torch.cuda.is_bf16_supported())

PROFILE_OVERRIDE = ""  # @param ["", "a100_qwen35_9b", "l4_qwen35_9b", "t4_qwen35_4b", "t4_qwen3_8b_qlora"]

if not GPU:
    raise SystemExit(
        "لا يوجد GPU. في Colab: Runtime → Change runtime type → T4 GPU، ثم أعد التشغيل.\n"
        "هذا الدفتر للتدريب فقط؛ بناء البيانات يعمل بدون GPU في الدفاتر 01–03."
    )

profile = (PROFILES[PROFILE_OVERRIDE] if PROFILE_OVERRIDE else
           pick_training_profile(VRAM_GB, BF16))
if not BF16 and profile.load_in_16bit:
    print("⚠️ الملف المختار يحتاج bf16، وهذا الجهاز لا يدعمه. التحويل إلى "
          "Qwen3-8B QLoRA المتوافق مع T4.")
    profile = PROFILES["t4_qwen3_8b_qlora"]
print(f"GPU : {GPU_NAME} | VRAM {VRAM_GB} GB | bf16={BF16}")
print(f"الملف المختار: {profile.key} → {profile.model_id}")
print(f"4bit={profile.load_in_4bit} | 16bit={profile.load_in_16bit} | "
      f"ctx={profile.max_seq_length} | r={profile.lora_r} | "
      f"batch={profile.per_device_batch}×{profile.grad_accum}")
print("\nالملفات المتاحة:")
for key, p in PROFILES.items():
    mark = "→" if key == profile.key else " "
    print(f" {mark} {key:22s} {p.model_id:34s} VRAM≥{p.min_vram_gb:>4.0f}GB  {p.notes}")

if VRAM_GB < profile.min_vram_gb:
    print(f"\n⚠️ VRAM {VRAM_GB}GB أقل من {profile.min_vram_gb}GB الموصى بها. "
          "قد يفشل التحميل؛ سيتم التحويل تلقائياً إلى ملف أخف في الخلية التالية.")
''')


def data_cell(weights: dict, files: dict[str, list[str]], adapter_data: str) -> dict:
    weights_literal = repr(weights)
    files_literal = repr(files)
    return code(r'''
# @title 5. تحميل بيانات المحول وخلطها { display-mode: "form" }
import json
from collections import Counter
from medai.formatting import load_jsonl, mix_tasks

QUICK_TEST = True         # @param {type:"boolean"}
TARGET_TOTAL = 0          # @param {type:"integer"}
MAX_TOTAL = 350 if QUICK_TEST else 6000

WEIGHTS = __WEIGHTS__
FILES = __FILES__

all_samples: list[dict] = []
file_counts: dict[str, int] = {}
for task, names in FILES.items():
    for name in names:
        path = SFT_DIR / name
        if not path.exists():
            print(f"⚠️ مفقود: {path}")
            continue
        rows = load_jsonl(path)
        for row in rows:
            row.setdefault("task", task)
        all_samples.extend(rows)
        file_counts[name] = len(rows)

if not all_samples:
    raise SystemExit("لا توجد بيانات. شغّل الدفاتر 01–03 أولاً ثم أعد تشغيل هذا الدفتر.")

print("الملفات:", file_counts)
print("حسب المهمة:", dict(Counter(s["task"] for s in all_samples)))
print("حسب اللغة:", dict(Counter(s.get("lang", "?") for s in all_samples)))

out_dir = SFT_DIR / "__ADAPTER_DATA__"
mix_stats = mix_tasks(all_samples, out_dir, WEIGHTS,
                      total=(TARGET_TOTAL or None), eval_ratio=0.03)
if mix_stats["total"] > MAX_TOTAL:
    print(f"تقليص إلى {MAX_TOTAL} سجلاً (كان {mix_stats['total']}).")
    mix_stats = mix_tasks(all_samples, out_dir, WEIGHTS, total=MAX_TOTAL, eval_ratio=0.03)

print(json.dumps(mix_stats, ensure_ascii=False, indent=2))
actual = {k: round(v / max(1, mix_stats["total"]), 3) for k, v in mix_stats["by_task"].items()}
print("النسب الفعلية:", actual)

preview = load_jsonl(out_dir / "train.jsonl")[:1]
if preview:
    row = preview[0]
    print(f"\n--- عينة ({row.get('task')}/{row.get('lang')}) ---")
    print("USER:", row["messages"][1]["content"][:300])
    print("ASSISTANT:", row["messages"][-1]["content"][:600])
'''.replace("__WEIGHTS__", weights_literal).replace("__FILES__", files_literal)
       .replace("__ADAPTER_DATA__", adapter_data))


def model_and_lora_cells() -> list[dict]:
    return [
        md(r'''
## تحميل النموذج وإضافة LoRA

Qwen3.5 يُدرَّب بـ **bf16 LoRA** حسب توصية Unsloth، وليس 4-bit QLoRA. لأن T4
لا يدعم bf16، يختار فحص العتاد `t4_qwen3_8b_qlora` قبل التحميل. إذا فشل تحميل
أي ملف بسبب الذاكرة أو توافق الإصدار، يجرب الدفتر المسار الاحتياطي.
'''),
        code(r'''
# @title 6. تحميل النموذج الأساسي { display-mode: "form" }
import torch
from medai.config import PROFILES
from medai.training import free_memory, load_stage_model, trainable_summary

FALLBACK_KEY = "t4_qwen3_8b_qlora"
print("النموذج:", profile.model_id, "| 4bit:", profile.load_in_4bit, "| 16bit:", profile.load_in_16bit)

# مرحلة المعرفة (scripts/train_stage.py) إن وُجدت؛ وإلا يبدأ LoRA جديد.
KNOWLEDGE = OUTPUT_DIR / "knowledge"
init_adapter = KNOWLEDGE if (KNOWLEDGE / "adapter_config.json").exists() else None
print("يبدأ من:", init_adapter or "LoRA جديد")

try:
    model, tokenizer = load_stage_model(profile, init_adapter)
except Exception as exc:                          # noqa: BLE001 - OOM / version drift
    print(f"⚠️ فشل تحميل {profile.model_id}: {type(exc).__name__}: {exc}")
    if profile.key == FALLBACK_KEY:
        raise
    free_memory()
    profile = PROFILES[FALLBACK_KEY]
    print("↩️ التحويل إلى:", profile.model_id)
    model, tokenizer = load_stage_model(profile)

if tokenizer.pad_token is None:
    tokenizer.pad_token = tokenizer.eos_token
print("model_type:", getattr(model.config, "model_type", "?"))
print("GPU مستخدمة:", round(torch.cuda.memory_allocated() / 1e9, 2), "GB")
'''),
        code(r'''
# @title 7. فحص محول LoRA { display-mode: "form" }
lora = trainable_summary(model)
print(f"معاملات قابلة للتدريب: {lora['trainable']:,} / {lora['total']:,} ({lora['trainable_pct']}%)")
assert 0.01 < lora["trainable_pct"] < 10, "نسبة المعاملات غير طبيعية — راجع target_modules"
'''),
    ]


def dataset_cell(adapter_data: str) -> dict:
    return code(r'''
# @title 8. تحويل الحوارات إلى نص ChatML { display-mode: "form" }
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from medai.training import dataset_from_samples

train_rows = load_jsonl(SFT_DIR / "__ADAPTER_DATA__" / "train.jsonl")
eval_rows = load_jsonl(SFT_DIR / "__ADAPTER_DATA__" / "eval.jsonl")
if not train_rows:
    raise SystemExit("ملف التدريب فارغ — تحقق من دفتر البيانات 01–03.")

train_ds, train_info = dataset_from_samples(train_rows, tokenizer, profile.max_seq_length)
eval_ds, eval_info = (dataset_from_samples(eval_rows, tokenizer, profile.max_seq_length)
                      if eval_rows else (None, {}))

print("train:", json.dumps(train_info, ensure_ascii=False))
if eval_info:
    print("eval :", json.dumps(eval_info, ensure_ascii=False))
print(f"خطوات/حقبة ≈ {math.ceil(len(train_ds) / (profile.per_device_batch * profile.grad_accum))}")

lengths = list(train_ds["n_tokens"])
fig, ax = plt.subplots(figsize=(7, 3))
ax.hist(lengths, bins=30, color="#2b6cb0")
ax.set_title("Rendered conversation length (tokens)")
ax.set_xlabel("tokens")
ax.set_ylabel("samples")
plt.tight_layout()
plt.show()
print("\n--- أول سجل بعد تطبيق القالب ---")
print(train_ds[0]["text"][:1400])
'''.replace("__ADAPTER_DATA__", adapter_data))


def trainer_cell(adapter_name: str) -> dict:
    return code(r'''
# @title 9. إعداد المدرب (متوافق مع إصدارات TRL) { display-mode: "form" }
from medai.training import apply_response_only, build_sft_config, make_sft_trainer

LEARNING_RATE = 2e-4       # @param {type:"number"}
USE_RESPONSE_ONLY = True   # @param {type:"boolean"}

adapter_dir = OUTPUT_DIR / "__ADAPTER__"
config = build_sft_config(profile, adapter_dir / "checkpoints", quick_test=QUICK_TEST,
                          bf16=BF16, learning_rate=LEARNING_RATE)
trainer = make_sft_trainer(model, tokenizer, train_ds, eval_ds, config, profile)

def build_trainer():
    return make_sft_trainer(model, tokenizer, train_ds, eval_ds, config, profile)

if USE_RESPONSE_ONLY:
    trainer, status = apply_response_only(trainer)
    print("قناع الردود:", status)
    try:
        batch = next(iter(trainer.get_train_dataloader()))
        labels = batch["labels"]
        ratio = float((labels != -100).float().mean())
        print("نسبة الرموز التي يتدرّب عليها النموذج:", round(ratio, 3))
        if not 0.05 <= ratio <= 0.95:
            print("⚠️ القناع غير سليم (يجب أن يكون بين 5% و95%) — إعادة البناء بدونه.")
            trainer = build_trainer()
    except Exception as exc:                      # noqa: BLE001
        print("تعذر فحص القناع:", type(exc).__name__, exc)

print("عدد الأمثلة:", len(train_ds), "| eval:", 0 if eval_ds is None else len(eval_ds))
print("حقب:", config.num_train_epochs, "| خطوات قصوى:", config.max_steps,
      "| lr:", config.learning_rate, "| optim:", config.optim)
'''.replace("__ADAPTER__", adapter_name))


def train_cell(adapter_name: str) -> dict:
    return code(r'''
# @title 10. التدريب والحفظ { display-mode: "form" }
import time, json
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

t0 = time.time()
train_result = trainer.train()
elapsed = time.time() - t0

adapter_dir = OUTPUT_DIR / "__ADAPTER__"
adapter_dir.mkdir(parents=True, exist_ok=True)
model.save_pretrained(str(adapter_dir))
tokenizer.save_pretrained(str(adapter_dir))

losses = [(h.get("step", i), h["loss"]) for i, h in enumerate(trainer.state.log_history) if "loss" in h]
if losses:
    fig, ax = plt.subplots(figsize=(7, 3))
    ax.plot([x for x, _ in losses], [y for _, y in losses], color="#c53030")
    ax.set_title("Training loss")
    ax.set_xlabel("step")
    ax.set_ylabel("loss")
    plt.tight_layout()
    plt.savefig(adapter_dir / "loss.png", dpi=140)
    plt.show()

summary = {
    "adapter": "__ADAPTER__",
    "model_id": profile.model_id,
    "profile": profile.key,
    "load_in_4bit": profile.load_in_4bit,
    "load_in_16bit": profile.load_in_16bit,
    "max_seq_length": profile.max_seq_length,
    "lora_r": profile.lora_r,
    "lora_alpha": profile.lora_alpha,
    "train_samples": len(train_ds),
    "eval_samples": 0 if eval_ds is None else len(eval_ds),
    "steps": int(train_result.global_step),
    "epochs": float(train_result.metrics.get("epoch", 0) or 0),
    "train_loss": train_result.metrics.get("train_loss"),
    "elapsed_seconds": round(elapsed, 1),
    "quick_test": QUICK_TEST,
    "bf16": BF16,
    "trainable_pct": lora["trainable_pct"],
    "mix": mix_stats,
}
with open(adapter_dir / "training_summary.json", "w", encoding="utf-8") as f:
    json.dump(summary, f, ensure_ascii=False, indent=2)
print(json.dumps(summary, ensure_ascii=False, indent=2))
print("✅ المحول محفوظ في:", adapter_dir)
'''.replace("__ADAPTER__", adapter_name))


def smoke_cell() -> dict:
    return code(r'''
# @title 11. اختبار استدلال سريع بعد التدريب { display-mode: "form" }
from medai.inference import clean_reply
from medai.training import chat_prompt
from unsloth import FastLanguageModel

FastLanguageModel.for_inference(model)
MAX_NEW = 320  # @param {type:"integer"}

for label, system, user in SMOKE_CASES:
    messages = [{"role": "system", "content": system},
                {"role": "user", "content": user}]
    prompt = chat_prompt(tokenizer, messages)
    inputs = tokenizer([prompt], return_tensors="pt", truncation=True,
                       max_length=profile.max_seq_length - MAX_NEW).to(model.device)
    out = model.generate(**inputs, max_new_tokens=MAX_NEW, do_sample=True,
                         temperature=0.6, top_p=0.9, repetition_penalty=1.05,
                         pad_token_id=tokenizer.pad_token_id,
                         eos_token_id=tokenizer.eos_token_id)
    reply = clean_reply(tokenizer.decode(out[0][inputs["input_ids"].shape[1]:],
                                         skip_special_tokens=True))
    print(f"\n===== {label} =====")
    print("USER:", user[:200])
    print("REPLY:\n", reply[:1200] or "(فارغ — ارفع max_new_tokens أو راجع القالب)")
''')


def export_cell() -> dict:
    return code(r'''
# @title 12. تصدير اختياري: merged 16-bit / GGUF q4_k_m / رفع { display-mode: "form" }
import shutil

EXPORT_MERGED = False  # @param {type:"boolean"}
EXPORT_GGUF = False    # @param {type:"boolean"}
PUSH_TO_HUB = ""       # @param {type:"string"}

if EXPORT_MERGED or EXPORT_GGUF:
    free_gb = shutil.disk_usage(OUTPUT_DIR).free / 1e9
    print(f"مساحة حرة: {free_gb:.1f} GB")
    if free_gb < 12:
        print("⚠️ المساحة قد لا تكفي لدمج 16-bit. فضّل GGUF q4_k_m وحده.")

if EXPORT_MERGED:
    target = OUTPUT_DIR / "merged_16bit"
    model.save_pretrained_merged(str(target), tokenizer, save_method="merged_16bit")
    print("✅ merged:", target)

if EXPORT_GGUF:
    target = OUTPUT_DIR / "gguf"
    model.save_pretrained_gguf(str(target), tokenizer, quantization_method="q4_k_m")
    print("✅ GGUF q4_k_m:", target)

if PUSH_TO_HUB:
    if not HF_TOKEN:
        print("⚠️ HF_TOKEN غير موجود — لن يتم الرفع.")
    else:
        model.push_to_hub(PUSH_TO_HUB, token=HF_TOKEN)
        tokenizer.push_to_hub(PUSH_TO_HUB, token=HF_TOKEN)
        print("✅ رُفع إلى:", PUSH_TO_HUB)
''')


def train_tips() -> dict:
    return md(r'''
## استكشاف الأخطاء

| العَرَض | السبب المرجّح | الحل |
|---|---|---|
| `CUDA out of memory` | سياق/دفعة كبيرة | `PROFILE_OVERRIDE` أخف، أو قصّر `max_seq_length` |
| `ImportError: Qwen3_5` | transformers قديم | أعد تشغيل خلية التثبيت ثم Restart session |
| `loss = nan` | قناع ردود خاطئ أو lr مرتفع | `USE_RESPONSE_ONLY=False` أو `LEARNING_RATE=1e-4` |
| التدريب بطيء جداً | بيانات كثيرة/سياق طويل | `QUICK_TEST=True` أو ارفع `drop_long` |
| النموذج يكرر نفسه | حرارة منخفضة/تدريب قصير | `temperature=0.7` وزد الخطوات |
| الردود إنجليزية رغم العربية | خلطة لغوية غير متوازنة | راجع `mix_stats["by_lang"]` |

> **قبل الانتقال:** اقرأ `training_summary.json` وتأكد أن `train_samples` ليست صفراً،
> وأن `train_loss` انخفض، وأن عيّنة الاستدلال بالعربية ومتسقة مع الدور.
''')
