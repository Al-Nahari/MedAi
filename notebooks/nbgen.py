"""Minimal, dependency-free Jupyter notebook builder.

The notebooks in this folder are **generated** so that shared bootstrap code
(Drive mount, project discovery, installs, secrets) stays identical and
reviewable. Edit the specs in ``notebooks/specs`` and rebuild:

    python notebooks/build_notebooks.py
"""
from __future__ import annotations

import json
from pathlib import Path
from typing import Iterable


def _source(text: str) -> list[str]:
    text = text.strip("\n")
    lines = text.splitlines(keepends=True)
    if lines and not lines[-1].endswith("\n"):
        lines[-1] += "\n"
    return lines


def md(text: str) -> dict:
    return {"cell_type": "markdown", "metadata": {}, "source": _source(text)}


def code(text: str) -> dict:
    return {
        "cell_type": "code",
        "execution_count": None,
        "metadata": {},
        "outputs": [],
        "source": _source(text),
    }


# Appended to every notebook that does not already carry a usage-limits note,
# so the legal/clinical disclaimer is identical across the whole course.
USAGE_FOOTER = """
---

> ⚠️ **حدود الاستخدام:** هذه المنصة أداة تعليمية وليست جهازاً طبياً، ولا تُستخدم
> لقرار علاجي حقيقي. لا تُدخل بيانات مرضى حقيقيين في أي خلية أو تطبيق. النتائج
> الآلية (بما فيها درجات OSCE) تحتاج مراجعة بشرية، وقاعدة DDInter مرخّصة
> للاستخدام غير التجاري (CC BY-NC-SA 4.0).
"""
_DEVICE_MARKERS = ("not a medical device", "جهازاً طبياً", "جهاز طبي")


def notebook(cells: Iterable[dict], title: str, gpu: str | None = None,
             colab: bool = True) -> dict:
    cells = list(cells)
    text = "\n".join("".join(c.get("source", [])) for c in cells
                     if c.get("cell_type") == "markdown")
    if not any(marker in text for marker in _DEVICE_MARKERS):
        cells.append(md(USAGE_FOOTER))
    for i, cell in enumerate(cells):
        cell.setdefault("id", f"c{i:03d}")
    meta: dict = {
        "kernelspec": {"display_name": "Python 3", "language": "python", "name": "python3"},
        "language_info": {"name": "python", "version": "3.11.0"},
    }
    if colab:
        meta["colab"] = {"provenance": [], "toc_visible": True, "name": title}
        if gpu:
            meta["accelerator"] = "GPU"
            meta["gpuType"] = gpu
    return {
        "cells": cells,
        "metadata": meta,
        "nbformat": 4,
        "nbformat_minor": 5,
    }


def write(path: Path, nb: dict) -> Path:
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "w", encoding="utf-8", newline="\n") as f:
        json.dump(nb, f, ensure_ascii=False, indent=1)
        f.write("\n")
    return path


def validate(nb: dict) -> None:
    """Validate when nbformat is installed; silently skip otherwise."""
    try:
        import nbformat
    except ImportError:
        return
    nbformat.validate(nbformat.from_dict(nb))
