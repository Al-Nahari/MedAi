"""Central configuration: paths, model profiles and data-mix ratios."""
from __future__ import annotations

import os
from dataclasses import dataclass, asdict
from pathlib import Path

# ---------------------------------------------------------------------------
# Paths. On Colab the project lives on Google Drive so every notebook shares
# the same artefacts and a disconnected runtime does not lose work.
# ---------------------------------------------------------------------------
PROJECT_DIR = Path(os.environ.get("MEDAI_DIR", "/content/drive/MyDrive/MedAi"))
DATA_DIR = PROJECT_DIR / "data"
RAW_DIR = DATA_DIR / "raw"            # downloaded public datasets
KB_DIR = DATA_DIR / "kb"              # drug knowledge base artefacts
CASES_DIR = DATA_DIR / "cases"        # structured clinical cases (JSONL)
SYNTH_DIR = DATA_DIR / "synthetic"    # teacher-generated dialogues / reports
SFT_DIR = DATA_DIR / "sft"            # final ChatML train / eval splits
OUTPUT_DIR = PROJECT_DIR / "outputs"  # checkpoints, adapters, GGUF, reports


def ensure_dirs() -> None:
    for p in (RAW_DIR, KB_DIR, CASES_DIR, SYNTH_DIR, SFT_DIR, OUTPUT_DIR):
        p.mkdir(parents=True, exist_ok=True)


# ---------------------------------------------------------------------------
# Model profiles. Qwen3.5 is the default family: strong Arabic (201 languages),
# Apache-2.0. Unsloth recommends bf16 LoRA (not 4-bit QLoRA) for Qwen3.5.
# T4 does not support bf16, so it uses the Qwen3 8B 4-bit fallback; Qwen3.5-4B
# is reserved for >=14 GB GPUs that do support bf16.
# ---------------------------------------------------------------------------
@dataclass(frozen=True)
class ModelProfile:
    key: str
    model_id: str
    load_in_4bit: bool
    load_in_16bit: bool
    max_seq_length: int
    lora_r: int
    lora_alpha: int
    per_device_batch: int
    grad_accum: int
    min_vram_gb: float
    notes: str

    def as_dict(self) -> dict:
        return asdict(self)


PROFILES: dict[str, ModelProfile] = {
    "a100_qwen35_9b": ModelProfile(
        key="a100_qwen35_9b",
        model_id="unsloth/Qwen3.5-9B",
        load_in_4bit=False,
        load_in_16bit=True,
        max_seq_length=4096,
        lora_r=32,
        lora_alpha=32,
        per_device_batch=2,
        grad_accum=8,
        min_vram_gb=38,
        notes="Best quality. Colab A100 40/80GB. bf16 LoRA, 4k context.",
    ),
    "l4_qwen35_9b": ModelProfile(
        key="l4_qwen35_9b",
        model_id="unsloth/Qwen3.5-9B",
        load_in_4bit=False,
        load_in_16bit=True,
        max_seq_length=2048,
        lora_r=16,
        lora_alpha=16,
        per_device_batch=1,
        grad_accum=16,
        min_vram_gb=22,
        notes="Colab L4 (24GB). bf16 LoRA, 2k context. Tight on memory.",
    ),
    "t4_qwen35_4b": ModelProfile(
        key="t4_qwen35_4b",
        model_id="unsloth/Qwen3.5-4B",
        load_in_4bit=False,
        load_in_16bit=True,
        max_seq_length=2048,
        lora_r=16,
        lora_alpha=16,
        per_device_batch=1,
        grad_accum=16,
        min_vram_gb=14,
        notes="BF16-capable GPU with >=14GB. Qwen3.5-4B bf16 LoRA (~10GB).",
    ),
    "t4_qwen3_8b_qlora": ModelProfile(
        key="t4_qwen3_8b_qlora",
        model_id="unsloth/Qwen3-8B-unsloth-bnb-4bit",
        load_in_4bit=True,
        load_in_16bit=False,
        max_seq_length=2048,
        lora_r=32,
        lora_alpha=32,
        per_device_batch=1,
        grad_accum=16,
        min_vram_gb=14,
        notes="Fallback for T4: classic QLoRA 4-bit on Qwen3-8B (standard architecture).",
    ),
}


def pick_profile(vram_gb: float) -> ModelProfile:
    """Choose the strongest profile that fits the detected GPU memory."""
    if vram_gb >= 38:
        return PROFILES["a100_qwen35_9b"]
    if vram_gb >= 22:
        return PROFILES["l4_qwen35_9b"]
    return PROFILES["t4_qwen35_4b"]


def pick_training_profile(vram_gb: float, bf16_supported: bool) -> ModelProfile:
    """Choose a profile that fits both available VRAM and GPU precision support.

    Qwen3.5 bf16 LoRA is not suitable for T4 GPUs: Unsloth cannot use fp16 for
    this architecture there and falls back to fp32. Use the Qwen3 4-bit profile.
    """
    profile = pick_profile(vram_gb)
    if profile.load_in_16bit and not bf16_supported:
        return PROFILES["t4_qwen3_8b_qlora"]
    return profile


# ---------------------------------------------------------------------------
# Multi-task data mix (fractions of the final SFT set). Arabic first.
# ---------------------------------------------------------------------------
TASK_MIX = {
    "patient": 0.40,      # virtual-patient dialogue turns
    "lab": 0.10,          # lab / imaging report generation
    "pharmacist": 0.20,   # medication-safety review + brand/generic knowledge
    "examiner": 0.15,     # OSCE feedback reports
    "knowledge": 0.15,    # general medical QA replay (prevents forgetting)
}
LANGUAGE_MIX = {"ar": 0.70, "en": 0.30}

SEED = 3407
