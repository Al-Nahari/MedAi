"""Fine-tuning helpers shared by the Colab notebooks.

The training stack (Unsloth / TRL / Transformers) changes its keyword arguments
between releases. Instead of duplicating fragile version checks inside every
notebook, the notebooks call the small helpers here and print what was used.

Only stdlib is imported at module level so this file stays importable on a CPU
machine without torch/transformers installed.
"""
from __future__ import annotations

import inspect
import json
from dataclasses import replace
from pathlib import Path
from typing import Any, Iterable, Sequence

from .config import ModelProfile, SEED


# ---------------------------------------------------------------------------
# Version-tolerant kwargs / constructors
# ---------------------------------------------------------------------------
def filter_kwargs(target: Any, desired: dict) -> dict:
    """Keep only the keyword arguments ``target`` explicitly accepts.

    If the callable declares ``**kwargs`` we cannot know what it accepts, so the
    caller keeps the full dictionary (and may need a retry on TypeError).
    """
    try:
        params = inspect.signature(target).parameters
    except (TypeError, ValueError):
        return dict(desired)
    if any(p.kind is p.VAR_KEYWORD for p in params.values()):
        return dict(desired)
    return {k: v for k, v in desired.items() if k in params}


def construct_with_fallback(cls: Any, desired: dict) -> Any:
    """Instantiate ``cls`` and drop unknown keywords reported by TypeError.

    Only "unexpected keyword argument" errors trigger a retry, so a genuinely
    invalid *value* is never silently discarded.
    """
    kwargs = dict(desired)
    for _ in range(8):
        try:
            return cls(**kwargs)
        except TypeError as exc:
            message = str(exc)
            if "unexpected keyword argument" not in message:
                raise
            removed = [k for k in list(kwargs) if f"'{k}'" in message]
            if not removed:
                raise
            for key in removed:
                kwargs.pop(key, None)
    return cls(**kwargs)


# ---------------------------------------------------------------------------
# Chat template rendering
# ---------------------------------------------------------------------------
def _apply_template(tokenizer: Any, messages: Sequence[dict], add_generation_prompt: bool,
                    enable_thinking: bool | None) -> str:
    base = {"tokenize": False, "add_generation_prompt": add_generation_prompt}
    attempts: list[dict] = []
    if enable_thinking is not None:
        attempts.append({**base, "enable_thinking": enable_thinking})
    attempts.append(base)
    last_error: Exception | None = None
    for kwargs in attempts:
        try:
            text = tokenizer.apply_chat_template(list(messages), **kwargs)
        except TypeError as exc:               # template does not accept enable_thinking
            last_error = exc
            continue
        except Exception as exc:               # noqa: BLE001 - bad template/Jinja
            raise ValueError(f"apply_chat_template failed: {type(exc).__name__}: {exc}") from exc
        if text:
            return text
    if last_error is not None:
        raise ValueError(f"apply_chat_template rejected all argument sets: {last_error}") from last_error
    raise ValueError("tokenizer returned an empty chat template")


def chat_text(tokenizer: Any, messages: Sequence[dict], enable_thinking: bool = False) -> str:
    """Render a full training conversation (prompt + assistant answer)."""
    return _apply_template(tokenizer, messages, add_generation_prompt=False,
                           enable_thinking=enable_thinking)


def chat_prompt(tokenizer: Any, messages: Sequence[dict], enable_thinking: bool = False) -> str:
    """Render an inference prompt; the model continues the assistant turn."""
    return _apply_template(tokenizer, messages, add_generation_prompt=True,
                           enable_thinking=enable_thinking)


# ---------------------------------------------------------------------------
# Dataset construction + length statistics
# ---------------------------------------------------------------------------
def dataset_from_samples(samples: Iterable[dict], tokenizer: Any, max_seq_length: int,
                         text_field: str = "text", enable_thinking: bool = False) -> tuple[Any, dict]:
    """Render ChatML samples to plain ``text`` rows and drop over-long ones.

    Returns ``(datasets.Dataset, info)``. ``info`` contains kept/dropped counts
    and token-length percentiles, useful to decide the context window.
    """
    from datasets import Dataset

    rows: list[dict] = []
    lengths: list[int] = []
    dropped_long = 0
    failed = 0
    for sample in samples:
        messages = sample.get("messages") or []
        if len(messages) < 2:
            failed += 1
            continue
        try:
            text = chat_text(tokenizer, messages, enable_thinking=enable_thinking)
            n_tokens = len(tokenizer(text, add_special_tokens=False)["input_ids"])
        except Exception:                          # noqa: BLE001 - one bad row must not stop the set
            failed += 1
            continue
        if n_tokens > max_seq_length:
            dropped_long += 1
            continue
        rows.append({text_field: text, "task": sample.get("task", ""), "lang": sample.get("lang", "")})
        lengths.append(n_tokens)

    if not rows:
        raise ValueError("No usable samples after rendering/truncation. Check the tokenizer and max_seq_length.")

    lengths.sort()
    info = {
        "kept": len(rows),
        "dropped_long": dropped_long,
        "failed": failed,
        "tokens_p50": lengths[len(lengths) // 2],
        "tokens_p90": lengths[int(len(lengths) * 0.9) - 1 if len(lengths) > 1 else 0],
        "tokens_max": lengths[-1],
        "max_seq_length": max_seq_length,
    }
    return Dataset.from_list(rows), info


def length_summary(lengths: Sequence[int]) -> dict:
    if not lengths:
        return {"count": 0}
    values = sorted(lengths)
    return {
        "count": len(values),
        "min": values[0],
        "p50": values[len(values) // 2],
        "p90": values[int(len(values) * 0.9) - 1],
        "max": values[-1],
        "mean": round(sum(values) / len(values), 1),
    }


# ---------------------------------------------------------------------------
# Unsloth model / LoRA
# ---------------------------------------------------------------------------
def load_unsloth_model(profile: ModelProfile):
    """Load the base model through Unsloth, tolerating signature changes."""
    from unsloth import FastLanguageModel

    desired = {
        "model_name": profile.model_id,
        "max_seq_length": profile.max_seq_length,
        "dtype": None,
        "load_in_4bit": profile.load_in_4bit,
    }
    if profile.load_in_16bit:
        desired["load_in_16bit"] = True
    try:
        return FastLanguageModel.from_pretrained(**desired)
    except TypeError as exc:
        if "load_in_16bit" not in str(exc):
            raise
        desired.pop("load_in_16bit", None)
        return FastLanguageModel.from_pretrained(**desired)


def make_lora(model: Any, profile: ModelProfile):
    """Attach a LoRA adapter with the profile's rank."""
    from unsloth import FastLanguageModel

    desired = {
        "r": profile.lora_r,
        "target_modules": ["q_proj", "k_proj", "v_proj", "o_proj",
                          "gate_proj", "up_proj", "down_proj"],
        "lora_alpha": profile.lora_alpha,
        "lora_dropout": 0.0,
        "bias": "none",
        "use_gradient_checkpointing": "unsloth",
        "random_state": SEED,
        "use_rslora": False,
        "loftq_config": None,
    }
    return FastLanguageModel.get_peft_model(model, **filter_kwargs(FastLanguageModel.get_peft_model, desired))


def load_stage_model(profile: ModelProfile, init_adapter: Path | str | None = None):
    """Base model with a trainable LoRA: new, or continued from an earlier stage."""
    if not init_adapter:
        model, tokenizer = load_unsloth_model(profile)
        return make_lora(model, profile), tokenizer
    saved = json.loads((Path(init_adapter) / "adapter_config.json").read_text(encoding="utf-8"))
    if saved["base_model_name_or_path"].lower() != profile.model_id.lower():
        raise ValueError(f"adapter was trained on {saved['base_model_name_or_path']}, "
                         f"not {profile.model_id}")
    model, tokenizer = load_unsloth_model(replace(profile, model_id=str(init_adapter)))
    if not trainable_summary(model)["trainable"]:
        raise ValueError("the loaded adapter is frozen")
    return model, tokenizer


def trainable_summary(model: Any) -> dict:
    trainable = total = 0
    for _, param in model.named_parameters():
        total += param.numel()
        if param.requires_grad:
            trainable += param.numel()
    return {
        "trainable": trainable,
        "total": total,
        "trainable_pct": round(100.0 * trainable / total, 3) if total else 0.0,
    }


def free_memory() -> None:
    import gc
    try:
        import torch
        if torch.cuda.is_available():
            torch.cuda.empty_cache()
    except Exception:                              # noqa: BLE001 - torch may be absent
        pass
    gc.collect()


# ---------------------------------------------------------------------------
# Trainer construction
# ---------------------------------------------------------------------------
def build_sft_config(profile: ModelProfile, output_dir: Path | str, quick_test: bool = False,
                     bf16: bool = True, **overrides) -> Any:
    """Build ``SFTConfig`` (or ``TrainingArguments`` on old TRL) safely."""
    try:
        from trl import SFTConfig as ConfigClass
    except ImportError:                            # TRL < 0.12
        from transformers import TrainingArguments as ConfigClass  # type: ignore

    desired = {
        "output_dir": str(output_dir),
        "per_device_train_batch_size": profile.per_device_batch,
        "gradient_accumulation_steps": profile.grad_accum,
        "warmup_ratio": 0.03,
        "num_train_epochs": 1 if quick_test else 2,
        "max_steps": 30 if quick_test else -1,
        "learning_rate": 2e-4,
        "logging_steps": 1,
        "save_strategy": "no" if quick_test else "epoch",
        "save_total_limit": 2,
        "optim": "adamw_8bit",
        "weight_decay": 0.001,
        "lr_scheduler_type": "cosine",
        "seed": SEED,
        "report_to": "none",
        "bf16": bf16,
        "fp16": not bf16,
        "max_length": profile.max_seq_length,
        "max_seq_length": profile.max_seq_length,
        "dataset_text_field": "text",
        "packing": False,
        "gradient_checkpointing": True,
    }
    desired.update({k: v for k, v in overrides.items() if v is not None})
    return construct_with_fallback(ConfigClass, desired)


def make_sft_trainer(model: Any, tokenizer: Any, train_dataset: Any, eval_dataset: Any,
                     config: Any, profile: ModelProfile) -> Any:
    """Create ``SFTTrainer`` with the tokenizer argument the installed TRL wants."""
    from trl import SFTTrainer

    params = inspect.signature(SFTTrainer.__init__).parameters
    base = {"model": model, "args": config, "train_dataset": train_dataset}
    if eval_dataset is not None:
        base["eval_dataset"] = eval_dataset
    if "processing_class" in params:
        base["processing_class"] = tokenizer
    else:
        base["tokenizer"] = tokenizer
    if "dataset_text_field" in params:
        base["dataset_text_field"] = "text"
    if "max_seq_length" in params:
        base["max_seq_length"] = getattr(config, "max_length", profile.max_seq_length)
    try:
        return SFTTrainer(**base)
    except TypeError as exc:
        if "processing_class" in base and "unexpected keyword" in str(exc):
            base["tokenizer"] = base.pop("processing_class")
            return SFTTrainer(**base)
        raise


def apply_response_only(trainer: Any) -> tuple[Any, str]:
    """Mask the user/system tokens, train on assistant answers only (Unsloth)."""
    try:
        from unsloth.chat_templates import train_on_responses_only
    except Exception as exc:                       # noqa: BLE001
        return trainer, f"skipped: {type(exc).__name__}: {exc}"
    try:
        trainer = train_on_responses_only(
            trainer,
            instruction_part="<|im_start|>user\n",
            response_part="<|im_start|>assistant\n",
        )
        return trainer, "applied"
    except Exception as exc:                       # noqa: BLE001
        return trainer, f"failed: {type(exc).__name__}: {exc}"


__all__ = [
    "filter_kwargs", "construct_with_fallback", "chat_text", "chat_prompt",
    "dataset_from_samples", "length_summary", "load_unsloth_model", "make_lora", "load_stage_model",
    "trainable_summary", "free_memory", "build_sft_config", "make_sft_trainer",
    "apply_response_only",
]
