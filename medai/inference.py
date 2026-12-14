"""Local inference for the evaluation notebook and the Gradio demo.

Loads one base model plus any number of PEFT adapters (the generalist and the
safety specialist) and switches between them per request. Everything heavy is
imported lazily, so the module is importable on a CPU-only machine.
"""
from __future__ import annotations

import re
from pathlib import Path
from typing import Any, Sequence

from .training import chat_prompt


# ---------------------------------------------------------------------------
_THINK = re.compile(r"<think\b[^>]*>.*?<｜end▁of▁thinking｜>", re.DOTALL | re.IGNORECASE)
_LEADING_ROLE = re.compile(r"^\s*(assistant|المساعد)\s*[:\n]+", re.IGNORECASE)


def strip_thinking(text: str) -> str:
    """Remove Qwen-style reasoning blocks from a reply."""
    return _THINK.sub("", text or "").strip()


def clean_reply(text: str) -> str:
    text = strip_thinking(text)
    text = _LEADING_ROLE.sub("", text)
    text = text.replace("<|im_end|>", "").replace("<|endoftext|>", "")
    return text.strip()


def find_adapters(root: Path | str) -> dict[str, str]:
    """Discover saved LoRA adapters: ``{"generalist": "<path>", ...}``."""
    root = Path(root)
    found: dict[str, str] = {}
    if not root.exists():
        return found
    for config in sorted(root.glob("*/adapter_config.json")):
        found[config.parent.name] = str(config.parent)
    return found


def _transformers_major() -> int:
    try:
        import transformers
        return int(str(transformers.__version__).split(".")[0])
    except Exception:                              # noqa: BLE001
        return 4


def _pick_dtype(torch: Any) -> Any:
    if not torch.cuda.is_available():
        return torch.float32
    if torch.cuda.is_bf16_supported():
        return torch.bfloat16
    return torch.float16


# ---------------------------------------------------------------------------
class LocalChat:
    """A chat model with optional named adapters (generalist / safety)."""

    def __init__(self, model: Any, tokenizer: Any, adapters: Sequence[str] = (),
                 max_context: int = 4096):
        self.model = model
        self.tokenizer = tokenizer
        self.adapters = list(adapters)
        self.max_context = max_context
        self.active_adapter: str | None = None
        if tokenizer.pad_token_id is None and tokenizer.eos_token_id is not None:
            tokenizer.pad_token = tokenizer.eos_token

    # -- loading ------------------------------------------------------------
    @classmethod
    def load(cls, model_id: str, adapters: dict[str, str] | None = None,
             load_in_4bit: bool = False, max_context: int = 4096,
             trust_remote_code: bool = True) -> "LocalChat":
        import torch
        from transformers import AutoModelForCausalLM, AutoTokenizer

        adapters = adapters or {}
        tokenizer = AutoTokenizer.from_pretrained(model_id, trust_remote_code=trust_remote_code)
        kwargs: dict[str, Any] = {"trust_remote_code": trust_remote_code}
        dtype = _pick_dtype(torch)
        if _transformers_major() >= 5:
            kwargs["dtype"] = dtype
        else:
            kwargs["torch_dtype"] = dtype
        if torch.cuda.is_available():
            kwargs["device_map"] = "auto"
            if load_in_4bit:
                from transformers import BitsAndBytesConfig
                kwargs["quantization_config"] = BitsAndBytesConfig(
                    load_in_4bit=True,
                    bnb_4bit_quant_type="nf4",
                    bnb_4bit_compute_dtype=dtype,
                    bnb_4bit_use_double_quant=True,
                )

        try:
            model = AutoModelForCausalLM.from_pretrained(model_id, **kwargs)
        except TypeError:
            # transformers 4 vs 5 dtype keyword
            kwargs.pop("dtype", None)
            kwargs.pop("torch_dtype", None)
            kwargs["torch_dtype" if _transformers_major() < 5 else "dtype"] = dtype
            model = AutoModelForCausalLM.from_pretrained(model_id, **kwargs)

        if adapters:
            from peft import PeftModel

            names = list(adapters)
            first = names[0]
            model = PeftModel.from_pretrained(model, adapters[first], adapter_name=first,
                                              is_trainable=False)
            for name in names[1:]:
                model.load_adapter(adapters[name], adapter_name=name, is_trainable=False)
            model.set_adapter(first)
        return cls(model, tokenizer, adapters=list(adapters), max_context=max_context)

    # -- adapters -----------------------------------------------------------
    def has_adapter(self, name: str | None) -> bool:
        return bool(name) and name in self.adapters

    def set_adapter(self, name: str | None) -> None:
        if not self.has_adapter(name):
            raise KeyError(f"adapter {name!r} is not loaded; available: {self.adapters}")
        self.model.set_adapter(name)
        self.active_adapter = name

    # -- generation ---------------------------------------------------------
    def chat(self, messages: Sequence[dict], adapter: str | None = None,
             max_new_tokens: int = 512, temperature: float = 0.6,
             top_p: float = 0.9, repetition_penalty: float = 1.05,
             enable_thinking: bool = False) -> str:
        import torch

        if adapter is not None and self.adapters:
            self.set_adapter(adapter)

        prompt = chat_prompt(self.tokenizer, messages, enable_thinking=enable_thinking)
        budget = max(256, self.max_context - max_new_tokens)
        inputs = self.tokenizer(prompt, return_tensors="pt", truncation=True,
                                max_length=budget)
        device = getattr(self.model, "device", None)
        if device is None:
            device = next(self.model.parameters()).device
        inputs = {k: v.to(device) for k, v in inputs.items()}

        gen_kwargs: dict[str, Any] = {
            "max_new_tokens": max_new_tokens,
            "repetition_penalty": repetition_penalty,
            "pad_token_id": self.tokenizer.pad_token_id,
            "eos_token_id": self.tokenizer.eos_token_id,
        }
        if temperature and temperature > 0:
            gen_kwargs.update({"do_sample": True, "temperature": temperature, "top_p": top_p})
        else:
            gen_kwargs["do_sample"] = False

        with torch.inference_mode():
            output = self.model.generate(**inputs, **gen_kwargs)

        new_tokens = output[0][inputs["input_ids"].shape[1]:]
        text = self.tokenizer.decode(new_tokens, skip_special_tokens=True)
        return clean_reply(text)

    # -- cleanup ------------------------------------------------------------
    def unload(self) -> None:
        self.model = None
        self.tokenizer = None
        try:
            import torch
            if torch.cuda.is_available():
                torch.cuda.empty_cache()
        except Exception:                          # noqa: BLE001
            pass


__all__ = ["LocalChat", "clean_reply", "strip_thinking", "find_adapters"]
