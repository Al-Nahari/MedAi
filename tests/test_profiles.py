"""Hardware-aware training profile selection tests.

Run: python tests/test_profiles.py
"""
from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from medai.config import pick_training_profile

assert pick_training_profile(15.3, bf16_supported=False).key == "t4_qwen3_8b_qlora"
assert pick_training_profile(15.3, bf16_supported=True).key == "t4_qwen35_4b"
assert pick_training_profile(24.0, bf16_supported=True).key == "l4_qwen35_9b"
assert pick_training_profile(40.0, bf16_supported=True).key == "a100_qwen35_9b"

print("RESULT: ALL PASSED")
