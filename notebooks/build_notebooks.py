"""Build the Colab notebooks from ``notebooks/specs``.

The notebooks are generated so the bootstrap code (Drive mount, project
discovery, installs, secrets) exists once and cannot drift between files.

Usage (from the repository root)::

    python notebooks/build_notebooks.py           # write the .ipynb files
    python notebooks/build_notebooks.py --check   # build in memory, validate only

Every code cell is compiled with :func:`compile` so a syntax error fails the
build instead of failing on Colab.
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from notebooks.nbgen import notebook, validate, write        # noqa: E402
from notebooks.specs import (nb00, nb01, nb02, nb03, nb04,   # noqa: E402
                             nb05, nb06, nb07)

# (filename stem, notebook title, spec module, Colab GPU type)
NOTEBOOKS = [
    ("00_orientation", "00 — البداية والتحقق من البيئة", nb00, None),
    ("01_knowledge_data", "01 — بيانات المعرفة الطبية", nb01, None),
    ("02_case_data", "02 — الحالات السريرية والحوارات", nb02, None),
    ("03_drug_knowledge_base", "03 — قاعدة الأدوية ومهام السلامة", nb03, None),
    ("04_finetune_generalist", "04 — تدريب محول المريض والمختبر", nb04, "T4"),
    ("05_finetune_safety", "05 — تدريب محول السلامة والممتحن", nb05, "T4"),
    ("06_evaluate", "06 — التقييم والمقارنة", nb06, "T4"),
    ("07_demo_app", "07 — تطبيق العرض", nb07, "T4"),
]


def check_source(nb: dict, label: str) -> list[str]:
    """Compile every code cell; return human-readable problems."""
    problems: list[str] = []
    for index, cell in enumerate(nb["cells"]):
        if cell.get("cell_type") != "code":
            continue
        source = "".join(cell.get("source", []))
        try:
            compile(source, f"{label}:cell{index}", "exec")
        except SyntaxError as exc:
            line = (exc.text or "").rstrip()
            problems.append(f"{label} cell {index}: {exc.msg} (line {exc.lineno})\n    {line}")
    return problems


def build(write_files: bool = True) -> int:
    problems: list[str] = []
    rows: list[tuple[str, int, int, int]] = []
    out_dir = ROOT / "notebooks"

    for stem, title, spec, gpu in NOTEBOOKS:
        nb = notebook(spec.cells(), title=title, gpu=gpu)
        try:
            validate(nb)
        except Exception as exc:                  # noqa: BLE001 - nbformat errors
            problems.append(f"{stem}: nbformat validation failed: {exc}")
        problems.extend(check_source(nb, stem))
        if write_files:
            write(out_dir / f"{stem}.ipynb", nb)
        code_cells = sum(1 for c in nb["cells"] if c["cell_type"] == "code")
        md_cells = sum(1 for c in nb["cells"] if c["cell_type"] == "markdown")
        rows.append((stem, len(nb["cells"]), code_cells, md_cells))

    print(f"{'notebook':26s} {'cells':>5s} {'code':>5s} {'md':>4s}")
    print("-" * 44)
    for stem, total, code_cells, md_cells in rows:
        print(f"{stem:26s} {total:5d} {code_cells:5d} {md_cells:4d}")

    if problems:
        print(f"\n❌ {len(problems)} مشكلة:")
        for problem in problems:
            print(" -", problem)
        return 1
    action = "كُتبت" if write_files else "تم التحقق من"
    print(f"\n✅ {action} {len(rows)} دفاتر دون أخطاء.")
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", action="store_true",
                        help="validate only, do not write .ipynb files")
    args = parser.parse_args(argv)
    return build(write_files=not args.check)


if __name__ == "__main__":
    raise SystemExit(main())
