"""Build ChatML training samples for the four roles + knowledge replay.

Every sample is ``{"messages": [{"role": ..., "content": ...}, ...], "task": ..., "lang": ...}``
which Unsloth / TRL consume directly. The ``task`` and ``lang`` keys are kept
for mixing, curriculum and evaluation; the trainer only reads ``messages``.
"""
from __future__ import annotations

import hashlib
import json
import random
from pathlib import Path

from .config import TASK_MIX, LANGUAGE_MIX, SEED
from .arabic import is_arabic
from .prompts import patient_prompt, lab_prompt, pharmacist_prompt, examiner_prompt
from .schemas import Case
from .scoring import evaluate


# ---------------------------------------------------------------------------
def to_chatml(system: str, turns: list[dict]) -> dict:
    msgs = [{"role": "system", "content": system}]
    for t in turns:
        role = "assistant" if t.get("role") in ("assistant", "patient", "doctor_ai", "lab") else "user"
        msgs.append({"role": role, "content": t.get("content", "").strip()})
    return {"messages": msgs}


def _clean(messages: list[dict], min_chars: int = 40) -> dict | None:
    """Reject degenerate samples (empty, too short, identical turns)."""
    if len(messages) < 3:
        return None
    for m in messages:
        if not m.get("content") or len(m["content"].strip()) < 3:
            return None
    total = sum(len(m["content"]) for m in messages)
    if total < min_chars:
        return None
    # avoid assistant repeating the user verbatim
    for a, b in zip(messages[1:], messages[2:]):
        if a["role"] != b["role"] and a["content"].strip() == b["content"].strip():
            return None
    return {"messages": messages}


# ---------------------------------------------------------------------------
# 1. Patient dialogue
# ---------------------------------------------------------------------------
def patient_sample(case: Case, dialogue: list[dict], language: str = "ar") -> dict | None:
    system = patient_prompt(case, language)
    sample = to_chatml(system, dialogue)
    clean = _clean(sample["messages"])
    if not clean:
        return None
    clean.update({"task": "patient", "lang": language, "case_id": case.case_id})
    return clean


# ---------------------------------------------------------------------------
# 2. Lab report
# ---------------------------------------------------------------------------
def lab_sample(case: Case, request: str, report_text: str, language: str = "ar") -> dict | None:
    system = lab_prompt(case, language)
    sample = to_chatml(system, [{"role": "user", "content": request},
                                {"role": "assistant", "content": report_text}])
    clean = _clean(sample["messages"], min_chars=20)
    if not clean:
        return None
    clean.update({"task": "lab", "lang": language, "case_id": case.case_id})
    return clean


# ---------------------------------------------------------------------------
# 3. Pharmacist review
# ---------------------------------------------------------------------------
def pharmacist_sample(case: Case, prescription: list[str], engine_block: str,
                      review_text: str, language: str = "ar") -> dict | None:
    system = pharmacist_prompt(case, prescription, engine_block, language)
    ask = ("راجع هذه الوصفة للمريض واذكر التداخلات والمخاطر والتوصيات."
           if language == "ar" else
           "Review this prescription for the patient: interactions, risks and recommendations.")
    sample = to_chatml(system, [{"role": "user", "content": ask},
                                {"role": "assistant", "content": review_text}])
    clean = _clean(sample["messages"], min_chars=60)
    if not clean:
        return None
    clean.update({"task": "pharmacist", "lang": language, "case_id": case.case_id})
    return clean


# ---------------------------------------------------------------------------
# 4. Examiner feedback
# ---------------------------------------------------------------------------
def examiner_sample(case: Case, transcript: list[dict], ordered: list[str], prescription: list[str],
                    engine_block: str, score_report, feedback_text: str, language: str = "ar") -> dict | None:
    system = examiner_prompt(case, score_report.checklist_block(language), ordered, prescription,
                             engine_block, language)
    convo = "\n".join(f"{t['role']}: {t['content']}" for t in transcript)
    ask = (f"هذا نص المقابلة:\n{convo}\n\nقيّم أداء الطالب وأعطني تقريرك الكامل."
           if language == "ar" else
           f"Here is the encounter transcript:\n{convo}\n\nAssess the student and give your full report.")
    sample = to_chatml(system, [{"role": "user", "content": ask},
                                {"role": "assistant", "content": feedback_text}])
    clean = _clean(sample["messages"], min_chars=120)
    if not clean:
        return None
    clean.update({"task": "examiner", "lang": language, "case_id": case.case_id,
                  "score": score_report.total})
    return clean


# ---------------------------------------------------------------------------
# 5. Knowledge replay (prevents catastrophic forgetting)
# ---------------------------------------------------------------------------
def knowledge_sample(question: str, answer: str, language: str | None = None) -> dict | None:
    lang = language or ("ar" if is_arabic(question) else "en")
    system = ("أنت طبيب سريري خبير. أجب بدقة واختصار، واذكر المرجع أو الدليل إن أمكن."
              if lang == "ar" else
              "You are an expert clinician. Answer precisely and concisely; cite the guideline when relevant.")
    sample = to_chatml(system, [{"role": "user", "content": question},
                                {"role": "assistant", "content": answer}])
    clean = _clean(sample["messages"], min_chars=40)
    if not clean:
        return None
    clean.update({"task": "knowledge", "lang": lang})
    return clean


# ---------------------------------------------------------------------------
# Mixing / splitting
# ---------------------------------------------------------------------------
def _group_of(sample: dict) -> str:
    if sample.get("group_id"):
        return str(sample["group_id"])
    return "q:" + sample["messages"][1]["content"]


def grouped_split(samples: list[dict], eval_ratio: float,
                  seed: int = SEED) -> tuple[list[dict], list[dict]]:
    """Split into ``(train, eval)`` without sharing a case or source document.

    Variants of one clinical case are near-copies, so a row-level split would
    leak the evaluation set into training. Cases are ranked by a seeded hash,
    which holds out the *same* cases for every task and every adapter.
    """
    if eval_ratio <= 0 or not samples:
        return list(samples), []
    rank = lambda g: hashlib.sha256(f"{seed}:{g}".encode()).hexdigest()  # noqa: E731

    cases = sorted({s["case_id"] for s in samples if s.get("case_id")}, key=rank)
    n_cases = max(1, round(len(cases) * eval_ratio)) if len(cases) >= 3 else 0
    held_cases = set(cases[:n_cases])

    sizes: dict[str, int] = {}
    for s in samples:
        if not s.get("case_id"):
            g = _group_of(s)
            sizes[g] = sizes.get(g, 0) + 1
    other = sum(sizes.values())
    budget = min(max(8, round(other * eval_ratio)), other // 5)
    held_groups: set[str] = set()
    for g in sorted(sizes, key=rank):
        if sizes[g] <= budget:
            held_groups.add(g)
            budget -= sizes[g]
        if budget <= 0:
            break

    train, held = [], []
    for s in samples:
        out = (s["case_id"] in held_cases) if s.get("case_id") else (_group_of(s) in held_groups)
        (held if out else train).append(s)
    return train, held


def mix_and_split(samples: list[dict], out_dir: Path, eval_ratio: float = 0.03,
                  seed: int = SEED, cap_per_task: dict[str, int] | None = None) -> dict:
    """Balance by task and language, shuffle, split, and write JSONL files."""
    rng = random.Random(seed)
    cap_per_task = cap_per_task or {}

    uniq = dedupe_samples(samples)

    buckets: dict[str, list[dict]] = {}
    for s in uniq:
        buckets.setdefault(s["task"], []).append(s)

    # apply per-task caps, respecting the language mix
    chosen: list[dict] = []
    for task, target_frac in TASK_MIX.items():
        pool = buckets.get(task, [])
        if not pool:
            continue
        ar = [s for s in pool if s["lang"] == "ar"]
        en = [s for s in pool if s["lang"] != "ar"]
        n_total = cap_per_task.get(task, len(pool))
        n_ar = min(len(ar), int(round(n_total * LANGUAGE_MIX["ar"] / (LANGUAGE_MIX["ar"] + LANGUAGE_MIX["en"]))))
        n_en = min(len(en), n_total - n_ar)
        chosen += rng.sample(ar, n_ar) if n_ar else []
        chosen += rng.sample(en, n_en) if n_en else []

    rng.shuffle(chosen)
    train_set, eval_set = grouped_split(chosen, eval_ratio, seed)

    out_dir.mkdir(parents=True, exist_ok=True)
    for name, rows in (("train", train_set), ("eval", eval_set)):
        with open(out_dir / f"{name}.jsonl", "w", encoding="utf-8") as f:
            for r in rows:
                f.write(json.dumps(r, ensure_ascii=False) + "\n")

    stats = {
        "total": len(chosen),
        "train": len(train_set),
        "eval": len(eval_set),
        "by_task": {k: sum(1 for s in chosen if s["task"] == k) for k in TASK_MIX},
        "by_lang": {k: sum(1 for s in chosen if s["lang"] == k) for k in ("ar", "en")},
        "input_tokens_est": sum(len(s["messages"][0]["content"]) + len(s["messages"][-1]["content"]) for s in chosen) // 3,
    }
    with open(out_dir / "mix_stats.json", "w", encoding="utf-8") as f:
        json.dump(stats, f, ensure_ascii=False, indent=2)
    return stats


def mix_tasks(samples: list[dict], out_dir: Path, weights: dict[str, float],
              total: int | None = None, eval_ratio: float = 0.03,
              lang_mix: dict[str, float] | None = None, seed: int = SEED) -> dict:
    """Build a task-weighted mix for one specialist adapter.

    Unlike :func:`mix_and_split` (which follows the global ``TASK_MIX``), this
    accepts explicit weights, e.g. ``{"patient": .72, "lab": .18,
    "knowledge": .10}`` for the generalist adapter. If ``total`` is omitted the
    largest set that does not exceed any task's available pool is used.
    """
    if not samples:
        raise ValueError("mix_tasks received no samples")
    weights = {k: float(v) for k, v in weights.items() if v > 0}
    if not weights:
        raise ValueError("mix_tasks received no positive weights")
    lang_mix = lang_mix or LANGUAGE_MIX
    ar_share = lang_mix.get("ar", 0.7) / max(1e-9, sum(lang_mix.values()))
    rng = random.Random(seed)

    uniq = dedupe_samples(samples)

    buckets: dict[str, list[dict]] = {}
    for s in uniq:
        buckets.setdefault(s.get("task", ""), []).append(s)

    pools = {t: buckets.get(t, []) for t in weights}
    capacity = [len(pool) / w for t, w in weights.items() for pool in [pools[t]] if pool]
    if not capacity:
        raise ValueError("none of the requested tasks exist in the sample set")
    if total is None:
        total = int(min(capacity))
    total = max(1, int(total))

    targets: dict[str, int] = {t: int(round(total * w)) for t, w in weights.items()}
    # make targets sum exactly to total by adjusting the largest task
    diff = total - sum(targets.values())
    if diff:
        biggest = max(targets, key=targets.get)
        targets[biggest] = max(0, targets[biggest] + diff)

    chosen: list[dict] = []
    chosen_ids: set[int] = set()
    for task, target in targets.items():
        pool = pools[task]
        if target <= 0 or not pool:
            continue
        ar = [s for s in pool if s.get("lang") == "ar"]
        en = [s for s in pool if s.get("lang") != "ar"]
        n_ar = min(len(ar), int(round(target * ar_share)))
        n_en = min(len(en), target - n_ar)
        # borrow from the other language before accepting a shortfall
        if n_ar + n_en < target:
            n_ar = min(len(ar), target - n_en)
        picked = rng.sample(ar, n_ar) + rng.sample(en, n_en)
        chosen.extend(picked)
        chosen_ids.update(id(s) for s in picked)

    # backfill a shortfall from any unused sample
    if len(chosen) < total:
        leftovers = [s for s in uniq if id(s) not in chosen_ids]
        rng.shuffle(leftovers)
        chosen.extend(leftovers[: total - len(chosen)])

    rng.shuffle(chosen)
    train_set, eval_set = grouped_split(chosen, eval_ratio, seed)

    out_dir.mkdir(parents=True, exist_ok=True)
    for name, rows in (("train", train_set), ("eval", eval_set)):
        with open(out_dir / f"{name}.jsonl", "w", encoding="utf-8") as f:
            for r in rows:
                f.write(json.dumps(r, ensure_ascii=False) + "\n")

    stats = {
        "requested_total": total,
        "total": len(chosen),
        "train": len(train_set),
        "eval": len(eval_set),
        "weights": weights,
        "targets": targets,
        "by_task": {k: sum(1 for s in chosen if s.get("task") == k) for k in weights},
        "by_lang": {k: sum(1 for s in chosen if s.get("lang") == k) for k in ("ar", "en")},
        "input_tokens_est": sum(len(s["messages"][0]["content"]) + len(s["messages"][-1]["content"])
                                for s in chosen) // 3,
    }
    with open(out_dir / "mix_stats.json", "w", encoding="utf-8") as f:
        json.dump(stats, f, ensure_ascii=False, indent=2)
    return stats


def load_jsonl(path: Path) -> list[dict]:
    with open(path, encoding="utf-8") as f:
        return [json.loads(line) for line in f if line.strip()]


def write_jsonl(rows: list[dict], path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "w", encoding="utf-8") as f:
        for r in rows:
            f.write(json.dumps(r, ensure_ascii=False) + "\n")


def dedupe_samples(samples: list[dict]) -> list[dict]:
    """Remove exact training duplicates without collapsing distinct prompts.

    The same case may have multiple useful encounters with the same final
    patient answer. Deduplicating only by that final answer silently discards
    those different questions, so compare the full rendered conversation.
    """
    seen: set[str] = set()
    unique: list[dict] = []
    for sample in samples:
        key = json.dumps(
            {
                "task": sample.get("task", ""),
                "lang": sample.get("lang", ""),
                "messages": sample.get("messages", []),
            },
            ensure_ascii=False,
            sort_keys=True,
            separators=(",", ":"),
        )
        if key in seen:
            continue
        seen.add(key)
        unique.append(sample)
    return unique
