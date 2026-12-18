"""Build the generalist / safety task mixes (headless equivalent of the
data cell in notebooks 04 and 05) and report token-length truncation.

    python scripts/mix_data.py --stage generalist --project /content/MedAi
    python scripts/mix_data.py --stage safety --project /content/MedAi
"""
from __future__ import annotations

import argparse
import json
import os
import sys
from collections import Counter
from pathlib import Path

parser = argparse.ArgumentParser()
parser.add_argument("--project", default=os.environ.get("MEDAI_DIR", "/content/MedAi"))
parser.add_argument("--stage", required=True, choices=["generalist", "safety"])
parser.add_argument("--quick-test", action="store_true")
parser.add_argument("--target-total", type=int, default=0)
parser.add_argument("--max-total", type=int, default=0)
parser.add_argument("--eval-ratio", type=float, default=0.03)
parser.add_argument("--tokenizer-dir", default="")
parser.add_argument("--max-seq-length", type=int, default=0)
args = parser.parse_args()
os.environ["MEDAI_DIR"] = str(Path(args.project).resolve())
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from medai.config import OUTPUT_DIR, SFT_DIR, ensure_dirs  # noqa: E402
from medai.formatting import load_jsonl, mix_tasks  # noqa: E402

ensure_dirs()

STAGES = {
    "generalist": {
        "weights": {"patient": 0.72, "lab": 0.18, "knowledge": 0.10},
        "files": {"patient": ["patient.jsonl"],
                  "lab": ["lab.jsonl"],
                  "knowledge": ["knowledge/train.jsonl", "drug_names.jsonl"]},
    },
    "safety": {
        "weights": {"pharmacist": 0.55, "examiner": 0.30, "knowledge": 0.15},
        "files": {"pharmacist": ["pharmacist.jsonl"],
                  "examiner": ["examiner.jsonl"],
                  "knowledge": ["knowledge/train.jsonl", "drug_names.jsonl"]},
    },
}

QUICK_TEST = args.quick_test
MAX_TOTAL = args.max_total or (350 if QUICK_TEST else 6000)
WEIGHTS = STAGES[args.stage]["weights"]
FILES = STAGES[args.stage]["files"]

all_samples: list[dict] = []
file_counts: dict[str, int] = {}
for task, names in FILES.items():
    for name in names:
        path = SFT_DIR / name
        if not path.exists():
            raise SystemExit(f"missing input file: {path}")
        rows = load_jsonl(path)
        for row in rows:
            row.setdefault("task", task)
        all_samples.extend(rows)
        file_counts[name] = len(rows)

print("files:", json.dumps(file_counts, ensure_ascii=False))
print("by task:", dict(Counter(s["task"] for s in all_samples)))
print("by lang:", dict(Counter(s.get("lang", "?") for s in all_samples)))

out_dir = SFT_DIR / args.stage
mix_stats = mix_tasks(all_samples, out_dir, WEIGHTS,
                      total=(args.target_total or None), eval_ratio=args.eval_ratio)
if mix_stats["total"] > MAX_TOTAL:
    print(f"capping to {MAX_TOTAL} rows (was {mix_stats['total']})")
    mix_stats = mix_tasks(all_samples, out_dir, WEIGHTS, total=MAX_TOTAL,
                          eval_ratio=args.eval_ratio)

print(json.dumps(mix_stats, ensure_ascii=False, indent=2))
actual = {k: round(v / max(1, mix_stats["total"]), 3) for k, v in mix_stats["by_task"].items()}
print("actual ratios:", actual)

train_rows = load_jsonl(out_dir / "train.jsonl")
eval_rows = load_jsonl(out_dir / "eval.jsonl")
print("train task/lang:", dict(Counter((r.get("task"), r.get("lang")) for r in train_rows)))
print("eval task/lang:", dict(Counter((r.get("task"), r.get("lang")) for r in eval_rows)))

# ---------------------------------------------------------------------------
# Optional token analysis with the real tokenizer
# ---------------------------------------------------------------------------
tok_dir = args.tokenizer_dir or str(OUTPUT_DIR / "knowledge")
max_len = args.max_seq_length or 2048
if Path(tok_dir).exists():
    from transformers import AutoTokenizer
    from medai.training import chat_text

    tok = AutoTokenizer.from_pretrained(tok_dir)
    analysis: dict = {"tokenizer": tok_dir, "max_seq_length": max_len}
    for split, rows in (("train", train_rows), ("eval", eval_rows)):
        per_task: dict[str, list[int]] = {}
        for r in rows:
            try:
                n = len(tok(chat_text(tok, r["messages"]), add_special_tokens=False)["input_ids"])
            except Exception as exc:  # noqa: BLE001
                print("tokenize failed:", r.get("task"), type(exc).__name__, exc)
                n = -1
            per_task.setdefault(r.get("task", "?"), []).append(n)
        summary: dict = {}
        for task, lens in per_task.items():
            good = sorted(x for x in lens if x >= 0)
            if not good:
                continue
            summary[task] = {
                "n": len(good),
                "p50": good[len(good) // 2],
                "p90": good[int(len(good) * 0.9) - 1 if len(good) > 1 else 0],
                "max": good[-1],
                "over_limit": sum(1 for x in good if x > max_len),
                "over_4096": sum(1 for x in good if x > 4096),
            }
        analysis[split] = summary
    with open(out_dir / "mix_tokens.json", "w", encoding="utf-8") as f:
        json.dump(analysis, f, ensure_ascii=False, indent=2)
    print("token analysis:", json.dumps(analysis, ensure_ascii=False, indent=2))

preview = train_rows[:1]
if preview:
    row = preview[0]
    print(f"\n--- sample ({row.get('task')}/{row.get('lang')}) ---")
    print("USER:", row["messages"][1]["content"][:300])
    print("ASSISTANT:", row["messages"][-1]["content"][:600])
print("MIX_DONE", args.stage)
