"""Drug knowledge base: name normalisation (brand <-> generic, Arabic <-> Latin)
and pairwise interaction lookup (curated table + DDInter).

Sources
-------
* Curated tables in ``drug_data.py`` — bilingual names/brands, classes, safety tags.
* DDInter 2.0 (scbdd.com) — ~160k pairwise DDIs with Major/Moderate/Minor/Unknown.
  Licence CC BY-NC-SA 4.0: research/education only.
* RxNorm (NLM) — optional brand <-> ingredient expansion via RxNav REST API.

The KB is built once in notebook 03 and persisted to ``data/kb/drug_kb.json`` so
later notebooks and the demo app load instantly.
"""
from __future__ import annotations

import json
import re
import time
from dataclasses import dataclass, field
from pathlib import Path

from .arabic import normalize_ar
from .drug_data import DRUGS, CURATED_DDI, SEVERITY_ORDER

# Every ATC code the scbdd.com download endpoint serves (HTTP 200 probe).
# The original 8-code list (A,B,D,H,L,P,R,V) missed CV/nervous-system files.
DDINTER_CODES = ["A", "B", "C", "D", "G", "H", "J", "L", "M", "N", "P", "R", "S", "U", "V"]
DDINTER_URL = "https://ddinter.scbdd.com/static/media/download/ddinter_downloads_code_{code}.csv"
DDINTER_LICENSE = "CC BY-NC-SA 4.0 — educational/research use only"

RXNORM_BASE = "https://rxnav.nlm.nih.gov/REST"


# ---------------------------------------------------------------------------
@dataclass
class DrugMatch:
    query: str
    generic: str | None          # canonical generic name (lower-case)
    method: str                  # exact | alias | brand | arabic | fuzzy | none
    confidence: float
    candidates: list[str] = field(default_factory=list)


class DrugKB:
    """Bilingual drug name resolver + pairwise DDI lookup."""

    def __init__(self) -> None:
        self.alias: dict[str, str] = {}         # normalised alias -> generic
        self.brands: dict[str, str] = {}        # normalised brand -> generic
        self.generics: set[str] = set(DRUGS)
        self.ddi: dict[frozenset, dict] = {}    # pairwise DDIs (DDInter + curated)
        self.rxnorm: dict[str, list[str]] = {}  # generic -> brand names (from RxNorm)
        self._build_alias_index()

    # -- construction -------------------------------------------------------
    def _build_alias_index(self) -> None:
        for generic, rec in DRUGS.items():
            self.alias[normalize_ar(generic)] = generic
            for a in rec["ar"]:
                self.alias[normalize_ar(a)] = generic
            for b in rec["brands"]:
                nb = normalize_ar(b)
                self.alias[nb] = generic
                self.brands[nb] = generic
        # curated DDIs into the same structure
        for pair, info in CURATED_DDI.items():
            self.ddi[pair] = dict(info)

    # -- name resolution ----------------------------------------------------
    def normalize(self, name: str) -> DrugMatch:
        """Map any written form (Arabic, brand, salt form, typo) to a generic."""
        if not name or not str(name).strip():
            return DrugMatch(str(name), None, "none", 0.0)
        raw = str(name).strip()
        n = normalize_ar(raw)
        if not n:
            return DrugMatch(raw, None, "none", 0.0)

        if n in self.alias:
            method = "brand" if n in self.brands else "alias"
            return DrugMatch(raw, self.alias[n], method, 1.0)

        # strip common salt / formulation words
        cleaned = re.sub(
            r"\b(tablet|capsule|syrup|injection|infusion|suspension|cream|oint|"
            r"أقراص|قرص|كبسولات|كبسولة|شراب|حقن|امبول|تحاميل|مرهم)\b", " ", n)
        cleaned = re.sub(r"\b\d+\s*(mg|mcg|g|ml|iu|%)\b", " ", cleaned)
        # drop dosing-frequency tokens so "Calcium 500 mg BID" resolves to "calcium"
        cleaned = re.sub(
            r"\b(od|bd|bid|tds|tid|qds|qid|hs|prn|stat|daily|nightly|nocte|mane|"
            r"once|twice|thrice|q\d+h|every\s+\d+\s*h(?:ours)?)\b", " ", cleaned)
        cleaned = re.sub(r"(يومياً|يوميا|عند اللزوم|مرة يومياً|مرتين يومياً|مرة واحدة)", " ", cleaned)
        cleaned = re.sub(r"\s+", " ", cleaned).strip()
        if cleaned and cleaned in self.alias:
            return DrugMatch(raw, self.alias[cleaned], "alias", 0.95)

        # "amoxicillin clavulanate" style combinations
        for g in self.generics:
            if g in n:
                return DrugMatch(raw, g, "substring", 0.8)

        # fuzzy: difflib over aliases (cheap, good enough for typos)
        import difflib
        hit = difflib.get_close_matches(cleaned or n, list(self.alias.keys()), n=3, cutoff=0.86)
        if hit:
            cands = [self.alias[h] for h in hit]
            return DrugMatch(raw, cands[0], "fuzzy", 0.7, cands)
        return DrugMatch(raw, None, "none", 0.0)

    def normalize_all(self, names: list[str]) -> list[DrugMatch]:
        return [self.normalize(n) for n in names]

    def tags(self, generic: str) -> set[str]:
        return set(DRUGS.get(generic, {}).get("tags", set()))

    def drug_class(self, generic: str) -> str:
        return DRUGS.get(generic, {}).get("cls", "")

    def arabic_name(self, generic: str) -> str:
        rec = DRUGS.get(generic)
        return rec["ar"][0] if rec and rec["ar"] else generic

    def acb(self, generic: str) -> int:
        return int(DRUGS.get(generic, {}).get("acb", 0))

    # -- interactions -------------------------------------------------------
    def lookup(self, a: str, b: str) -> dict | None:
        """Severity + mechanism for a pair, curated first, then DDInter."""
        if not a or not b or a == b:
            return None
        key = frozenset((a, b))
        if key in self.ddi:
            return self.ddi[key]
        return None

    def severity(self, a: str, b: str) -> str:
        rec = self.lookup(a, b)
        return rec["severity"] if rec else "none"

    # -- DDInter ------------------------------------------------------------
    def load_ddinter(self, path: Path, min_level: str = "minor") -> int:
        """Load a DDInter CSV (columns: DDInterID_A, Drug_A, DDInterID_B, Drug_B, Level)."""
        import csv
        added = 0
        with open(path, encoding="utf-8", newline="") as f:
            for row in csv.DictReader(f):
                level = (row.get("Level") or "").strip().lower()
                if level not in SEVERITY_ORDER or level == "info":
                    continue
                if level == "unknown":
                    continue
                if SEVERITY_ORDER[level] < SEVERITY_ORDER.get(min_level, 1):
                    continue
                a = (row.get("Drug_A") or "").strip().lower()
                b = (row.get("Drug_B") or "").strip().lower()
                if not a or not b:
                    continue
                key = frozenset((a, b))
                if key in self.ddi and self.ddi[key].get("source") == "curated":
                    continue  # curated wins
                self.ddi[key] = {"severity": level, "source": "ddinter",
                                 "mechanism_ar": "", "mechanism_en": "",
                                 "management_ar": "", "management_en": ""}
                added += 1
        return added

    def stats(self) -> dict:
        return {
            "generics": len(self.generics),
            "aliases": len(self.alias),
            "brands": len(self.brands),
            "ddi_pairs": len(self.ddi),
            "curated_pairs": sum(1 for v in self.ddi.values() if v.get("source") == "curated"),
            "rxnorm_brands": sum(len(v) for v in self.rxnorm.values()),
        }

    # -- persistence --------------------------------------------------------
    def save(self, path: Path) -> None:
        path.parent.mkdir(parents=True, exist_ok=True)
        payload = {
            "version": 1,
            "ddi": {"|".join(sorted(k)): v for k, v in self.ddi.items()},
            "rxnorm": self.rxnorm,
        }
        with open(path, "w", encoding="utf-8") as f:
            json.dump(payload, f, ensure_ascii=False)
        # side-car alias table for inspection
        with open(path.with_name("drug_aliases.tsv"), "w", encoding="utf-8") as f:
            f.write("alias\tgeneric\tis_brand\n")
            for a, g in sorted(self.alias.items()):
                f.write(f"{a}\t{g}\t{int(a in self.brands)}\n")

    def load(self, path: Path) -> None:
        if not path.exists():
            return
        with open(path, encoding="utf-8") as f:
            payload = json.load(f)
        for k, v in payload.get("ddi", {}).items():
            a, b = k.split("|")
            self.ddi[frozenset((a, b))] = v
        self.rxnorm = payload.get("rxnorm", {})


# ---------------------------------------------------------------------------
# Download helpers (used by notebook 03)
# ---------------------------------------------------------------------------
def download_ddinter(dest_dir: Path, codes: list[str] | None = None, retries: int = 3,
                     sleep_s: float = 2.0) -> list[Path]:
    """Download DDInter CSVs. Returns the files that succeeded."""
    import urllib.request
    dest_dir.mkdir(parents=True, exist_ok=True)
    codes = codes or DDINTER_CODES
    out: list[Path] = []
    for code in codes:
        target = dest_dir / f"ddinter_{code}.csv"
        if target.exists() and target.stat().st_size > 10_000:
            out.append(target)
            continue
        for attempt in range(1, retries + 1):
            try:
                with urllib.request.urlopen(DDINTER_URL.format(code=code), timeout=180) as r:
                    data = r.read()
                if len(data) < 5_000:
                    raise ValueError("suspiciously small file")
                target.write_bytes(data)
                out.append(target)
                break
            except Exception as exc:  # noqa: BLE001 - network is unreliable
                if attempt == retries:
                    print(f"[ddinter] {code}: failed after {retries} attempts ({exc})")
                else:
                    time.sleep(sleep_s * attempt)
    return out


def rxnorm_brands(generic: str, cache: dict | None = None) -> list[str]:
    """Brand names for one generic via RxNav (free, no key). Cached by caller."""
    import urllib.parse
    import urllib.request
    cache = cache if cache is not None else {}
    if generic in cache:
        return cache[generic]
    try:
        q = urllib.parse.quote(generic)
        with urllib.request.urlopen(f"{RXNORM_BASE}/rxcui.json?name={q}", timeout=20) as r:
            ids = json.load(r).get("idGroup", {}).get("rxnormId", [])
        brands: list[str] = []
        if ids:
            with urllib.request.urlopen(f"{RXNORM_BASE}/rxcui/{ids[0]}/related.json?tty=BN", timeout=20) as r:
                groups = json.load(r).get("relatedGroup", {}).get("conceptGroup", []) or []
            for g in groups:
                for cp in g.get("conceptProperties", []) or []:
                    brands.append(cp["name"])
    except Exception:  # noqa: BLE001
        brands = []
    cache[generic] = brands
    time.sleep(0.12)  # be polite to NLM
    return brands


def build_default_kb(ddinter_dir: Path | None = None) -> DrugKB:
    """KB with curated tables only (fast, offline). Add DDInter for breadth."""
    kb = DrugKB()
    if ddinter_dir and Path(ddinter_dir).exists():
        for f in sorted(Path(ddinter_dir).glob("ddinter_*.csv")):
            kb.load_ddinter(f)
    return kb
