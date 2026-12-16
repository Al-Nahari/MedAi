"""Training-sample deduplication tests.

Run: python tests/test_training_data.py
"""
from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from medai.formatting import dedupe_samples


def sample(question: str) -> dict:
    return {
        "case_id": "case-1",
        "lang": "ar",
        "task": "patient",
        "messages": [
            {"role": "system", "content": "same case prompt"},
            {"role": "user", "content": question},
            {"role": "assistant", "content": "same final answer"},
        ],
    }


first, second = sample("متى بدأ الألم؟"), sample("هل ينتشر الألم؟")
deduped = dedupe_samples([first, second, first.copy()])

assert len(deduped) == 2, "different questions must remain even when final answer matches"
assert deduped[0]["messages"][1]["content"] == "متى بدأ الألم؟"
assert deduped[1]["messages"][1]["content"] == "هل ينتشر الألم؟"
print("RESULT: ALL PASSED")
