"""Download pinned public sources and build the decontaminated knowledge corpus.

    python scripts/build_corpus.py --out data --raw data/raw/hf [--limit 500]

Writes ``sft/knowledge.jsonl``, ``sft/knowledge/{train,eval}.jsonl``,
``eval/<benchmark>.jsonl`` and ``sft/corpus_manifest.json``.
Needs pandas, pyarrow and huggingface_hub.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import random
import sys
from collections import Counter
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from medai.config import SEED                                         # noqa: E402
from medai.corpus import (BENCHMARKS, CONVERTERS, EXCLUDED, SOURCES,   # noqa: E402
                          Decontaminator, LostLetters, benchmark_item, clean_text,
                          content_keys)
from medai.formatting import grouped_split, write_jsonl               # noqa: E402


def fetch(repo: str, revision: str, name: str, raw: Path) -> Path:
    local = raw / repo.replace("/", "__") / name
    if local.exists():
        return local
    from huggingface_hub import hf_hub_download
    return Path(hf_hub_download(repo, name, repo_type="dataset", revision=revision,
                                local_dir=raw / repo.replace("/", "__")))


def rows(path: Path, limit: int | None):
    import pandas as pd
    if path.suffix == ".parquet":
        df = pd.read_parquet(path)
    elif path.suffix == ".csv":
        df = pd.read_csv(path)
    else:
        df = pd.read_json(path, lines=path.suffix == ".jsonl")
    if limit:
        df = df.head(limit)
    cols = list(df.columns)
    for values in df.itertuples(index=False, name=None):
        yield dict(zip(cols, values))


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", type=Path, required=True)
    ap.add_argument("--raw", type=Path, required=True)
    ap.add_argument("--limit", type=int, help="rows read per file (quick test)")
    ap.add_argument("--eval-ratio", type=float, default=0.01)
    args = ap.parse_args()
    rng = random.Random(SEED)

    revisions = {s.repo: s.revision for s in SOURCES.values()}
    bench_questions: list[str] = []
    bench_counts = {}
    for name, (repo, file) in BENCHMARKS.items():
        items = [b for r in rows(fetch(repo, revisions[repo], file, args.raw), None)
                 if (b := benchmark_item(name, r))]
        write_jsonl(items, args.out / "eval" / f"{name}.jsonl")
        bench_questions += [b["question"] for b in items]
        bench_counts[name] = len(items)
    decon = Decontaminator(bench_questions)
    print("benchmarks:", bench_counts, flush=True)

    def trusted():
        for key, field in (("medquad_en", "answer"), ("pubmedqa_en", "context")):
            src = SOURCES[key]
            for r in rows(fetch(src.repo, src.revision, src.files[0], args.raw), 60000):
                v = r[field]
                yield " ".join(v["contexts"]) if isinstance(v, dict) else clean_text(v)
    lost = LostLetters(trusted())

    corpus: list[dict] = []
    report: dict[str, dict] = {}
    seen_q: set[str] = set()
    for key, src in SOURCES.items():
        reasons: Counter = Counter()
        kept: list[dict] = []
        read = 0
        for file in src.files:
            for row in rows(fetch(src.repo, src.revision, file, args.raw), args.limit):
                read += 1
                sample, reason = CONVERTERS[key](row)
                if sample is None:
                    reasons[reason] += 1
                    continue
                if key == "medmcqa_en" and lost.hit(
                        " ".join(m["content"] for m in sample["messages"][1:])):
                    reasons["corrupted_text"] += 1
                    continue
                q_key, _ = content_keys(sample)
                if q_key in seen_q:
                    reasons["duplicate"] += 1
                    continue
                if decon.hit(sample):
                    reasons["benchmark_overlap"] += 1
                    continue
                seen_q.add(q_key)
                kept.append(sample)
        used = kept if len(kept) <= src.quota else rng.sample(kept, src.quota)
        corpus += used
        report[key] = {"repo": src.repo, "revision": src.revision, "license": src.license,
                       "origin": src.origin, "lang": src.lang, "read": read,
                       "accepted": len(kept), "used": len(used),
                       "rejected": dict(reasons.most_common())}
        print(f"{key}: read={read} accepted={len(kept)} used={len(used)} "
              f"rejected={dict(reasons.most_common())}", flush=True)

    rng.shuffle(corpus)
    train, held = grouped_split(corpus, args.eval_ratio, SEED)
    assert not {s["group_id"] for s in train} & {s["group_id"] for s in held}
    assert not any(decon.hit(s) for s in train)

    sft = args.out / "sft"
    write_jsonl(corpus, sft / "knowledge.jsonl")
    write_jsonl(train, sft / "knowledge" / "train.jsonl")
    write_jsonl(held, sft / "knowledge" / "eval.jsonl")
    manifest = {
        "seed": SEED, "quick_test": bool(args.limit),
        "total": len(corpus), "train": len(train), "eval": len(held),
        "by_lang": dict(Counter(s["lang"] for s in corpus)),
        "by_source": dict(Counter(s["source"] for s in corpus)),
        "chars": sum(len(m["content"]) for s in corpus for m in s["messages"]),
        "sources": report, "excluded_sources": EXCLUDED, "benchmarks": bench_counts,
        "knowledge_sha256": hashlib.sha256((sft / "knowledge.jsonl").read_bytes()).hexdigest(),
        "clinical_review": "none - automated gates only",
    }
    (sft / "corpus_manifest.json").write_text(
        json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps({k: manifest[k] for k in
                      ("total", "train", "eval", "by_lang", "by_source", "chars")}, indent=2))
    print("CORPUS_OK")


if __name__ == "__main__":
    main()
