"""Shared code-cell snippets used by every generated notebook."""
from __future__ import annotations


def bootstrap() -> str:
    return r'''
# @title 1. تجهيز المشروع والبيئة { display-mode: "form" }
import os, sys, json, math, random, time, re, textwrap
from pathlib import Path

IN_COLAB = "google.colab" in sys.modules
DRIVE = Path("/content/drive/MyDrive")

if IN_COLAB and os.environ.get("MEDAI_SKIP_DRIVE") != "1":
    try:
        from google.colab import drive
        if not DRIVE.exists():
            drive.mount("/content/drive")
    except Exception as exc:                      # noqa: BLE001
        print("تعذر تركيب Google Drive:", exc)

def find_project() -> Path | None:
    """Locate the folder that contains medai/__init__.py."""
    candidates: list[Path] = []
    if os.environ.get("MEDAI_DIR"):
        candidates.append(Path(os.environ["MEDAI_DIR"]))
    candidates += [DRIVE / "MedAi", Path("/content/MedAi"), Path.cwd(), Path.cwd().parent]
    for c in candidates:
        try:
            if (c / "medai" / "__init__.py").exists():
                return c.resolve()
        except OSError:
            pass
    return None

PROJECT_DIR = find_project()
if PROJECT_DIR is None:
    raise SystemExit(
        "لم أجد مجلد medai. ارفع مجلد MedAi كاملاً إلى Drive/MedAi أو استنسخه إلى "
        "/content/MedAi ثم أعد تشغيل الخلية. يمكنك أيضاً ضبط MEDAI_DIR."
    )

sys.path.insert(0, str(PROJECT_DIR))
os.environ["MEDAI_DIR"] = str(PROJECT_DIR)
os.chdir(PROJECT_DIR)

from medai.config import (ensure_dirs, DATA_DIR, RAW_DIR, KB_DIR, CASES_DIR,
                          SYNTH_DIR, SFT_DIR, OUTPUT_DIR, SEED)
ensure_dirs()

print("PROJECT_DIR :", PROJECT_DIR)
print("DATA_DIR    :", DATA_DIR)
print("OUTPUT_DIR  :", OUTPUT_DIR)
if IN_COLAB and not str(PROJECT_DIR).startswith(str(DRIVE)):
    print("⚠️ المشروع ليس على Drive؛ ستُفقد المخرجات عند انتهاء الجلسة. انسخه إلى Drive/MedAi.")

try:
    import torch
    if torch.cuda.is_available():
        props = torch.cuda.get_device_properties(0)
        print(f"GPU         : {torch.cuda.get_device_name(0)} | VRAM {props.total_memory/1e9:.1f} GB")
    else:
        print("GPU         : لا يوجد GPU (وضع CPU)")
except Exception as exc:                          # noqa: BLE001
    print("GPU         : torch غير متاح بعد:", exc)

SEED = SEED
random.seed(SEED)
print("SEED        :", SEED)
'''


def install_core() -> str:
    return r'''
# @title 2. تثبيت متطلبات البيانات (اختياري إذا كانت مثبتة) { display-mode: "form" }
import sys, subprocess

PACKAGES = ["datasets>=3.0", "huggingface_hub>=0.25", "pandas", "matplotlib", "tqdm"]
subprocess.run([sys.executable, "-m", "pip", "install", "-q", "-U", *PACKAGES], check=False)
print("تم. أعد تشغيل الجلسة إذا ظهر تعارض في الحزم.")
'''


def install_train() -> str:
    return r'''
# @title 2. تثبيت Unsloth وTRL (شغّلها مرة واحدة ثم أعد تشغيل الجلسة) { display-mode: "form" }
import sys, subprocess, os

# Qwen3.5 يحتاج transformers v5؛ Unsloth الحديث يثبّته تلقائياً على Colab.
subprocess.run([sys.executable, "-m", "pip", "install", "-q", "-U",
                "unsloth", "unsloth_zoo", "trl", "peft", "accelerate",
                "datasets", "sentencepiece", "protobuf", "matplotlib"], check=False)
os.environ.setdefault("UNSLOTH_RETURN_LOGITS", "0")
print("تم التثبيت. إن ظهرت رسالة لإعادة التشغيل، اختر Runtime → Restart session ثم أعد التنفيذ من الخلية 1.")
'''


def install_app() -> str:
    return r'''
# @title 2. تثبيت متطلبات التطبيق { display-mode: "form" }
import sys, subprocess
subprocess.run([sys.executable, "-m", "pip", "install", "-q", "-U",
                "gradio>=5.0", "transformers", "peft", "accelerate",
                "bitsandbytes", "pandas", "matplotlib"], check=False)
print("تم.")
'''


def install_eval() -> str:
    return r'''
# @title 2. تثبيت متطلبات التقييم { display-mode: "form" }
import sys, subprocess
subprocess.run([sys.executable, "-m", "pip", "install", "-q", "-U",
                "transformers", "peft", "accelerate", "bitsandbytes",
                "datasets", "matplotlib"], check=False)
print("تم. Qwen3.5 يحتاج transformers v5 — إذا كان مثبتاً قديماً أعد تشغيل الجلسة.")
'''


def secrets_cell() -> str:
    return r'''
# @title 3. مفاتيح API (اختياري) — لا تُطبع ولا تُحفظ في الملفات { display-mode: "form" }
import os
from getpass import getpass

def load_secret(name: str) -> str:
    value = os.environ.get(name, "").strip()
    if value:
        return value
    if os.environ.get("MEDAI_HEADLESS") == "1":
        return ""
    try:                                          # Colab Secrets
        from google.colab import userdata
        value = (userdata.get(name) or "").strip()
    except Exception:                             # noqa: BLE001
        value = ""
    if not value:
        value = getpass(f"{name} (اتركه فارغاً للتخطي): ").strip()
    if value:
        os.environ[name] = value
    return value

OPENROUTER_API_KEY = load_secret("OPENROUTER_API_KEY")
HF_TOKEN = load_secret("HF_TOKEN")

if OPENROUTER_API_KEY:
    print(f"OPENROUTER_API_KEY: محمّل ({len(OPENROUTER_API_KEY)} حرفاً) — لا يُطبع أي جزء منه.")
    os.environ.setdefault("MEDAI_TEACHER_MODEL", "google/gemini-2.5-flash")
else:
    print("OPENROUTER_API_KEY: غير موجود — سيُستخدم الوضع الحتمي (بدون معلم) حيث ينطبق.")

if HF_TOKEN:
    try:
        from huggingface_hub import login
        login(token=HF_TOKEN, add_to_git_credential=False)
        print("HF_TOKEN: تم تسجيل الدخول.")
    except Exception as exc:                      # noqa: BLE001
        print("تعذر تسجيل الدخول إلى Hugging Face:", exc)
else:
    print("HF_TOKEN: غير موجود (لن تحتاجه إلا للرفع أو تحميل نماذج مقيّدة).")
'''


def data_helpers() -> str:
    return r'''
# @title أدوات صغيرة مشتركة
import json, random
from pathlib import Path

def load_jsonl(path: Path | str) -> list[dict]:
    path = Path(path)
    if not path.exists():
        return []
    with open(path, encoding="utf-8") as f:
        return [json.loads(line) for line in f if line.strip()]

def save_jsonl(rows: list[dict], path: Path | str) -> int:
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    seen, out = set(), []
    for r in rows:
        key = json.dumps(r, ensure_ascii=False, sort_keys=True)
        if key in seen:
            continue
        seen.add(key)
        out.append(r)
    with open(path, "w", encoding="utf-8") as f:
        for r in out:
            f.write(json.dumps(r, ensure_ascii=False) + "\n")
    print(f"كتبت {len(out)} سجلاً إلى {path}")
    return len(out)

def take(rows: list, n: int, seed: int = 3407) -> list:
    rng = random.Random(seed)
    return rows if len(rows) <= n else rng.sample(rows, n)

def word_count(text: str) -> int:
    return len((text or "").split())
'''


def teacher_cell() -> str:
    return r'''
# @title 4. عميل المعلم (OpenAI-compatible) + الكاش
from medai.synth import Teacher, TeacherConfig, resolve_config, extract_json, parse_jsonl_text

TEACHER = None
if OPENROUTER_API_KEY:
    cfg = resolve_config()
    print("المعلم:", cfg.model, "@", cfg.base_url)
    TEACHER = Teacher(config=cfg, cache_dir=SYNTH_DIR / "cache")
    print("متاح:", TEACHER.available())
else:
    print("لا يوجد معلم. ستعمل الخلايا بالوضع الاحتياطي الحتمي.")

def teacher_ready() -> bool:
    return TEACHER is not None and TEACHER.available()
'''


def eval_helpers() -> str:
    return r'''
# @title أدوات التقييم
import re, statistics

AR_RE = re.compile(r"[\u0600-\u06FF]")
NUM_RE = re.compile(r"\d+(?:\.\d+)?")

def arabic_ratio(text: str) -> float:
    letters = [c for c in (text or "") if c.isalpha()]
    if not letters:
        return 0.0
    return sum(1 for c in letters if AR_RE.match(c)) / len(letters)

def numbers_in(text: str) -> list[float]:
    out = []
    for m in NUM_RE.findall(text or ""):
        try:
            out.append(float(m))
        except ValueError:
            pass
    return out

def contains_any(text: str, needles: list[str]) -> bool:
    t = (text or "").lower()
    return any(n.lower() in t for n in needles if n)

def safe_div(a: float, b: float) -> float:
    return a / b if b else 0.0
'''


__all__ = ["bootstrap", "install_core", "install_train", "install_app", "install_eval",
           "secrets_cell", "data_helpers", "teacher_cell", "eval_helpers"]
