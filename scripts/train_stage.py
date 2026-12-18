"""Resumable LoRA training stage for time-limited GPU sessions.

    python scripts/train_stage.py --name knowledge \
        --train data/sft/knowledge/train.jsonl --eval data/sft/knowledge/eval.jsonl \
        --mirror /content/drive/MyDrive/MedAi/checkpoints --max-hours 3.5

Run the same command again in a new session: it resumes from the newest
checkpoint found locally or in ``--mirror``. ``--benchmark-steps N`` measures
real throughput and prints the projected duration instead of training.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import shutil
import sys
import time
from dataclasses import replace
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import unsloth  # noqa: E402,F401  - must precede transformers / trl / peft
import torch  # noqa: E402
from transformers import TrainerCallback  # noqa: E402

from medai.config import PROFILES, SEED, pick_training_profile  # noqa: E402
from medai.formatting import load_jsonl  # noqa: E402
from medai.training import (apply_response_only, build_sft_config,  # noqa: E402
                            dataset_from_samples, load_stage_model, make_sft_trainer,
                            trainable_summary)


def newest_checkpoint(local: Path, mirror: Path | None) -> Path | None:
    """Newest complete checkpoint; mirror slots are complete once marked."""
    found = [(int(p.name.split("-")[1]), p) for p in local.glob("checkpoint-*")
             if (p / "trainer_state.json").exists()]
    if mirror:
        for marker in mirror.glob("slot_*.json"):
            slot = mirror / marker.stem
            if not (slot / "trainer_state.json").exists():
                continue
            try:
                step = int(json.loads(marker.read_text())["step"])
            except (OSError, ValueError, KeyError, TypeError):
                print(f"ignoring unreadable checkpoint marker {marker.name}", flush=True)
                continue
            found.append((step, slot))
    return max(found, key=lambda x: x[0])[1] if found else None


def write_marker(marker: Path, payload: str, attempts: int = 5) -> None:
    """Create/refresh a marker on Drive; FUSE can transiently refuse new files."""
    staging = marker.with_name(f".{marker.name}.tmp")
    for attempt in range(1, attempts + 1):
        try:
            try:
                staging.write_text(payload)
                os.replace(staging, marker)
            except OSError:
                marker.write_text(payload)
            return
        except OSError as exc:
            if attempt == attempts:
                raise
            print(f"marker write retry {attempt}: {exc}", flush=True)
            time.sleep(2 * attempt)


class SessionGuard(TrainerCallback):
    """Mirror each checkpoint and stop cleanly before the session expires."""

    def __init__(self, mirror: Path | None, max_hours: float):
        self.mirror, self.deadline = mirror, time.time() + max_hours * 3600
        self.timed_out = False

    def on_step_end(self, args, state, control, **kw):
        if time.time() >= self.deadline and not self.timed_out:
            self.timed_out = True
            control.should_save = control.should_training_stop = True
            print("TIME_LIMIT reached: saving and stopping", flush=True)
        return control

    def on_save(self, args, state, control, **kw):
        if not self.mirror:
            return
        src = Path(args.output_dir) / f"checkpoint-{state.global_step}"
        try:
            self._mirror(src, state.global_step)
        except Exception as exc:  # a Drive hiccup must never kill training
            print(f"mirror step {state.global_step} FAILED: {type(exc).__name__}: {exc}",
                  flush=True)

    def _mirror(self, src: Path, step: int) -> None:
        self.mirror.mkdir(parents=True, exist_ok=True)
        # Two alternating slots, overwritten in place: one is always intact, and
        # Drive's trash does not fill up with deleted checkpoints.
        steps = {}
        for n in "ab":
            p = self.mirror / f"slot_{n}.json"
            try:
                steps[n] = int(json.loads(p.read_text())["step"]) if p.exists() else -1
            except (OSError, ValueError, KeyError, TypeError):
                steps[n] = -1
        n = min(steps, key=steps.get)
        marker = self.mirror / f"slot_{n}.json"
        marker.unlink(missing_ok=True)
        shutil.copytree(src, self.mirror / f"slot_{n}", dirs_exist_ok=True)
        write_marker(marker, json.dumps({"step": step}))
        print(f"mirrored step {step} -> slot_{n}", flush=True)


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--name", required=True)
    ap.add_argument("--train", type=Path, required=True)
    ap.add_argument("--eval", type=Path, required=True)
    ap.add_argument("--out", type=Path, default=Path("outputs"))
    ap.add_argument("--init-adapter", type=Path, help="continue from an earlier stage")
    ap.add_argument("--mirror", type=Path, help="persistent directory, e.g. on Drive")
    ap.add_argument("--profile", choices=sorted(PROFILES))
    ap.add_argument("--max-seq-length", type=int, default=0,
                    help="override the profile context length (0 = profile default)")
    ap.add_argument("--max-hours", type=float, default=3.5)
    ap.add_argument("--epochs", type=float, default=1.0)
    ap.add_argument("--lr", type=float, default=1e-4)
    ap.add_argument("--batch", type=int, default=2)
    ap.add_argument("--accum", type=int, default=8)
    ap.add_argument("--save-steps", type=int, default=100)
    ap.add_argument("--eval-steps", type=int, default=0,
                    help="0 = 5 x save-steps")
    ap.add_argument("--eval-rows", type=int, default=300)
    ap.add_argument("--benchmark-steps", type=int, default=0)
    ap.add_argument("--fp16", action="store_true",
                    help="force fp16 instead of bf16 (to resume fp16 checkpoints on bf16 GPUs)")
    args = ap.parse_args()

    if not torch.cuda.is_available():
        raise SystemExit("A GPU is required.")
    bf16 = torch.cuda.is_bf16_supported(including_emulation=False) and not args.fp16
    vram = torch.cuda.get_device_properties(0).total_memory / 1e9
    profile = PROFILES[args.profile] if args.profile else pick_training_profile(vram, bf16)
    if args.max_seq_length:
        profile = replace(profile, max_seq_length=args.max_seq_length)
    print(f"GPU {torch.cuda.get_device_name(0)} {vram:.1f}GB bf16={bf16} profile={profile.key} "
          f"ctx={profile.max_seq_length}", flush=True)

    model, tokenizer = load_stage_model(profile, args.init_adapter)
    train_rows = load_jsonl(args.train)
    if args.benchmark_steps:
        # an even stride keeps the real length and source distribution
        want = args.benchmark_steps * args.batch * args.accum * 4
        total_rows = len(train_rows)
        train_rows = train_rows[:: max(1, total_rows // want)]
    train_ds, info = dataset_from_samples(train_rows, tokenizer, profile.max_seq_length)
    eval_ds, _ = dataset_from_samples(load_jsonl(args.eval)[: args.eval_rows], tokenizer,
                                      profile.max_seq_length)
    print("data:", json.dumps(info), flush=True)

    stage = args.out / args.name
    ckpt = stage / ("benchmark" if args.benchmark_steps else "checkpoints")
    mirror = args.mirror / args.name if args.mirror and not args.benchmark_steps else None
    config = build_sft_config(
        profile, ckpt, bf16=bf16, learning_rate=args.lr, num_train_epochs=args.epochs,
        max_steps=args.benchmark_steps or -1, per_device_train_batch_size=args.batch,
        per_device_eval_batch_size=1, gradient_accumulation_steps=args.accum,
        logging_steps=10, save_strategy="no" if args.benchmark_steps else "steps",
        save_steps=args.save_steps, eval_strategy="no" if args.benchmark_steps else "steps",
        eval_steps=args.eval_steps or args.save_steps * 5)
    trainer = make_sft_trainer(model, tokenizer, train_ds, eval_ds, config, profile)
    trainer, status = apply_response_only(trainer)
    if status != "applied":
        raise SystemExit(f"response mask {status}: refusing to train on prompts")
    guard = SessionGuard(mirror, args.max_hours)
    trainer.add_callback(guard)

    if args.benchmark_steps:
        result = trainer.train()
        sec = result.metrics["train_runtime"]
        per_row = sec / (args.benchmark_steps * args.batch * args.accum)
        kept = info["kept"] / len(train_rows)
        print("BENCHMARK", json.dumps({
            "seconds_per_row": round(per_row, 3), "train_loss": result.training_loss,
            "peak_vram_gb": round(torch.cuda.max_memory_allocated() / 1e9, 2),
            "rows_per_epoch": int(total_rows * kept),
            "projected_hours_per_epoch": round(per_row * total_rows * kept / 3600, 1)}), flush=True)
        return

    fingerprint = {"data_sha256": hashlib.sha256(args.train.read_bytes()).hexdigest(),
                   "batch": args.batch, "accum": args.accum, "epochs": args.epochs,
                   "lr": args.lr, "profile": profile.key,
                   "max_seq_length": profile.max_seq_length,
                   "seed": SEED}
    for directory in filter(None, (stage, mirror)):
        f = directory / "run.json"
        if f.exists() and json.loads(f.read_text()) != fingerprint:
            raise SystemExit(f"{f} belongs to a different run; use another --name.")
        directory.mkdir(parents=True, exist_ok=True)
        f.write_text(json.dumps(fingerprint, indent=2))

    resume = newest_checkpoint(ckpt, mirror)
    print("resume from:", resume, flush=True)
    start = time.time()
    result = trainer.train(resume_from_checkpoint=str(resume) if resume else None)
    finished = not guard.timed_out

    model.save_pretrained(str(stage))
    tokenizer.save_pretrained(str(stage))
    summary = {
        "stage": args.name, "finished": finished, "step": trainer.state.global_step,
        "max_steps": trainer.state.max_steps, "train_loss": result.training_loss,
        "eval": [h for h in trainer.state.log_history if "eval_loss" in h],
        "session_seconds": round(time.time() - start), "model_id": profile.model_id,
        "max_seq_length": profile.max_seq_length,
        "init_adapter": str(args.init_adapter) if args.init_adapter else None,
        "trainable": trainable_summary(model), "data": info, **fingerprint}
    (stage / "training_summary.json").write_text(json.dumps(summary, indent=2))
    if mirror:
        final = mirror / "adapter"
        final.mkdir(exist_ok=True)
        for f in stage.iterdir():
            if f.is_file():
                shutil.copy2(f, final / f.name)
    print("STAGE_FINISHED" if finished else "STAGE_PAUSED", json.dumps(
        {k: summary[k] for k in ("step", "max_steps", "train_loss")}), flush=True)


if __name__ == "__main__":
    os.environ.setdefault("TOKENIZERS_PARALLELISM", "false")
    main()
