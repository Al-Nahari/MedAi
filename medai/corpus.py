"""Curated public medical corpus: source registry, converters and quality gates.

Every converter takes one raw row and returns ``(sample, None)`` or
``(None, reason)``. Rejection reasons are counted and published in the corpus
manifest, so the filtering is auditable. Only stdlib is used here; downloading
and file parsing live in ``scripts/build_corpus.py``.

These gates remove *detectable* problems (duplicates, personal names, dosing
advice, answer keys contradicting their explanation, benchmark contamination).
They do not replace review by a clinician.
"""
from __future__ import annotations

import hashlib
import re
from collections import Counter
from dataclasses import dataclass

from .arabic import is_arabic, normalize_ar
from .formatting import knowledge_sample

Result = tuple[dict | None, str | None]


@dataclass(frozen=True)
class Source:
    key: str
    repo: str
    revision: str          # pinned commit: a rebuild reads the same bytes
    files: tuple[str, ...]
    lang: str
    license: str
    origin: str
    quota: int             # maximum training rows taken from this source


_SHIFAA_FILES = tuple(f"{n}.csv" for n in (
    # alternative_Medicine and Medical_Affairs_and_Miscellaneous_Issues are
    # deliberately absent: not evidence-based / not clinical.
    "Blood_Diseases_and_Oncology", "Bone_Diseases", "Dermatological_Diseases",
    "Endocrine_and_Hormonal_Diseases", "General_Surgery_and_Cosmetic_Surgery",
    "Head_Diseases", "Internal_Medicine_and_Respiratory_Diseases",
    "Muscular_Diseases", "Nervous_System_Diseases", "Obstetrics_and_Gynecology",
    "Pharmaceuticals_and_Preparations", "Physical_Health",
    "Urinary_System_Diseases_and_Others", "pediatrics"))

SOURCES: dict[str, Source] = {s.key: s for s in (
    Source("shifaa_ar", "Ahmed-Selem/Shifaa_Arabic_Medical_Consultations",
           "e4566e0d6ac1d285d78878a7e7e28c8e30b89196", _SHIFAA_FILES, "ar",
           "Apache-2.0 (as declared by uploader)",
           "Physician answers to public consultations", 60000),
    Source("medquad_en", "lavita/MedQuAD",
           "84ea67f83cec9692ad254eaa02c9731b24ecfe4c",
           ("data/train-00000-of-00001-e36383d177026d53.parquet",), "en",
           "CC-BY-4.0 (upstream MedQuAD; mirror declares none)",
           "NIH / CDC patient information pages", 16500),
    Source("medqa_en", "GBaker/MedQA-USMLE-4-options",
           "0fb93dd23a7339b6dcd27e241cb9b5eca62d4d18",
           ("phrases_no_exclude_train.jsonl",), "en", "CC-BY-4.0",
           "USMLE-style examination questions", 10200),
    Source("medmcqa_en", "openlifescienceai/medmcqa",
           "91c6572c454088bf71b679ad90aa8dffcd0d5868",
           ("data/train-00000-of-00001.parquet",), "en", "Apache-2.0",
           "Indian medical entrance examinations with explanations", 35000),
    Source("pubmedqa_en", "qiaojin/PubMedQA",
           "9001f2853fb87cab8d220904e0de81ac6973b318",
           ("pqa_artificial/train-00000-of-00001.parquet",), "en", "MIT",
           "PubMed abstracts; answer = the authors' conclusion", 20000),
    Source("pmc_cases_en", "zhengyun21/PMC-Patients",
           "28d8836518f86d4f1e6358ea8ec09977023e5766",
           ("PMC-Patients-V2.json",), "en", "CC-BY-NC-SA-4.0",
           "Published case reports from PubMed Central", 10000),
)}

# Held-out benchmarks. Never used for training; also used to decontaminate it.
BENCHMARKS = {
    "medqa_test": ("GBaker/MedQA-USMLE-4-options", "phrases_no_exclude_test.jsonl"),
    "medmcqa_validation": ("openlifescienceai/medmcqa",
                           "data/validation-00000-of-00001.parquet"),
    "pubmedqa_labeled": ("qiaojin/PubMedQA", "pqa_labeled/train-00000-of-00001.parquet"),
}

EXCLUDED = {
    "Gheras/Medical_Reasoning_Arabic_Dataset":
        "Machine translation with clinical errors (PFO rendered as right "
        "ventricular insufficiency, neutrophils as sperm); no declared licence.",
    "MKamil/arabic_medical_50k":
        "Terse answers without context or provenance; no declared licence.",
    "Mahmoud22/medical-o1-reasoning-SFT-Arabic":
        "Corrupted dialect machine translation of an LLM-generated set; no licence.",
    "FreedomIntelligence/medical-o1-reasoning-SFT":
        "LLM-generated reasoning, not a primary human source.",
}

# ---------------------------------------------------------------------------
# Text cleaning
# ---------------------------------------------------------------------------
_TAG = re.compile(r"</?[a-zA-Z][^>]{0,200}>")
_URL = re.compile(r"https?://\S+|www\.\S+")
_CONTACT = re.compile(r"[\w.+-]+@[\w-]+\.\w+|(?<!\d)(?:\+|00)?\d{9,15}(?!\d)")
_INVISIBLE = re.compile("[​-‏‪-‮﻿]")


def clean_text(value: object) -> str:
    s = "" if value is None or value != value else str(value)      # NaN != NaN
    s = _INVISIBLE.sub("", s)
    s = _URL.sub(" ", _TAG.sub(" ", s))
    s = s.replace("\r\n", "\n").replace("\r", "\n").replace("\xa0", " ")
    s = re.sub(r"[ \t]+", " ", s)
    s = re.sub(r" *\n *", "\n", s)
    return re.sub(r"\n{3,}", "\n\n", s).strip()


def _finish(source: str, source_id: object, question: str, answer: str,
            group: object | None = None) -> Result:
    sample = knowledge_sample(question, answer, SOURCES[source].lang)
    if not sample:
        return None, "degenerate"
    sample["source"] = source
    sample["source_id"] = str(source_id)
    sample["group_id"] = f"{source}:{group if group is not None else source_id}"
    return sample, None


# ---------------------------------------------------------------------------
# Arabic consultations
# ---------------------------------------------------------------------------
# Salutation lines carry the asker's (or the doctor's) name.
_AR_SALUTE = re.compile(
    r"^\s*(?:بسم الله|السلام عليكم|وعليكم السلام|الأ?خ(?:ت)?\s|ال(?:ابن|ابنة|سائل)"
    r"|(?:إلى\s+)?(?:ال)?(?:دكتور|أستاذ|طبيب)ة?\b|تحية طيبة)[^\n]{0,110}$")
_AR_SITE = re.compile(r"الشبكة الإسلامية|إسلام ويب|استشارات الشبكة")
_AR_CLOSING = re.compile(
    r"^\s*(?:و?الله (?:ال)?موفق|وبالله (?:تعالى )?التوفيق|وفقك|اللهم آمين|جزاك|وجزاك|حفظك|شفاك)[^\n]{0,90}$")
_AR_DOSE = re.compile(
    r"\d+\s*(?:\w+\s*)?(?:مجم|ملجم|ملغم|ملغ|مغ|ملج|ملي?\s?جرام|ملي?\s?غرام|ميكرو|وحدة|"
    r"mg|mcg|ml|حب[ةه]|حبوب|كبسول|قرص|أقراص)"
    r"|جرع[ةه]|جرعات|(?:نصف|ربع)\s+(?:حب[ةه]|قرص)|(?:حب[ةه]|كبسول[ةه]|قرص)\s+(?:واحد|يومي|كل|صباح|مساء|ليل)"
    r"|حبتين|كبسولتين|قرصين", re.IGNORECASE)
_AR_FOLK = re.compile(
    r"رقي[ةه] الشرعي|حجام[ةه]|الحب[ةه] السوداء|حب[ةه] البرك[ةه]|العسل|خلط[ةه]|قناع"
    r"|زيت الزيتون|أعشاب|اعشاب|العين والحسد|السحر")
_AR_DEPENDENT = re.compile(r"استشار(?:تك|ة)\s+(?:ال)?سابق|رقم الاستشارة|أجبتك|رسالتك السابقة")


def _strip_salutations(text: str) -> str:
    lines = []
    for ln in text.split("\n"):
        if _AR_SALUTE.match(ln) or _AR_CLOSING.match(ln):
            continue
        if _AR_SITE.search(ln):          # drop only the sentence naming the site
            ln = ".".join(x for x in ln.split(".") if not _AR_SITE.search(x))
        lines.append(ln)
    return clean_text("\n".join(lines))


def from_shifaa(row: dict) -> Result:
    q = _strip_salutations(clean_text(row.get("Question")))
    a = _strip_salutations(clean_text(row.get("Answer")))
    if len(q) < 30 or len(a) < 150:
        return None, "too_short"
    if len(q) > 2500 or len(a) > 3500:
        return None, "too_long"
    if not is_arabic(q) or not is_arabic(a):
        return None, "wrong_language"
    if _CONTACT.search(q) or _CONTACT.search(a):
        return None, "contact_details"
    if _AR_DEPENDENT.search(a):
        return None, "depends_on_previous_message"
    # Individual dosing given remotely, without examination, must not be learnt.
    if _AR_DOSE.search(a):
        return None, "individual_dosing"
    if _AR_FOLK.search(a):
        return None, "non_evidence_remedy"
    return _finish("shifaa_ar", row.get("Consultation Number"), q, a)


# ---------------------------------------------------------------------------
# NIH question answering
# ---------------------------------------------------------------------------
def from_medquad(row: dict) -> Result:
    q = re.sub(r"\s+\?", "?", clean_text(row.get("question")))
    q = q.replace("What is (are)", "What is").replace("Do you have information about",
                                                      "What should I know about")
    a = clean_text(row.get("answer"))
    if len(a) < 60:
        return None, "missing_answer"          # MedlinePlus answers were withdrawn
    if len(a) > 5000:
        return None, "too_long"
    if "Human Phenotype Ontology" in a:
        return None, "auto_generated_table"
    return _finish("medquad_en", row.get("question_id"), q, a, row.get("document_id"))


# ---------------------------------------------------------------------------
# Examination questions
# ---------------------------------------------------------------------------
_IMAGE = re.compile(
    r"\b(?:shown|seen|depicted|given|marked)\b[^.?]{0,40}\b(?:below|image|figure|photo\w*|picture)\b"
    r"|\b(?:image|figure|photograph|picture)s?\b[^.?]{0,20}\b(?:shown|below|above|given)\b", re.I)
# MedMCQA systematically lost the letters "rt" in part of its rows.
_LOST_RT = re.compile(
    r"\b(?:hype?r?ophy|hypeension|hypeensive|aery|aeries|aerial|aeriole\w*|impoant|poion|"
    r"veebra\w*|shoness|aificial|propoion\w*|coical|coex|suppo|repoed|hea|bih)\b", re.I)
_KEY = re.compile(r"\bans(?:wer)?\b[\s.:\-]*(?:is\b)?[\s.:\-]*[\(\['\"‘]+\s*([a-d])\s*[\)\]'\"’]+", re.I)


# Superscripts were flattened: 72 degrees C -> "720C", 10^4 bacilli -> "104 bacilli".
_LOST_SUPER = re.compile(
    r"\b\d{1,3}0C\b|\b1[01]\d{1,2}\s*(?:bac+il+[iu]|organisms?|cells?|cfu|copies|/)", re.I)
# Options such as "ac" pointing at statements glued into the question text.
_COMBO = re.compile(r"^(?:[a-e]{1,5}|[a-e](?:\s*(?:,|&|and)\s*[a-e])+|[1-5](?:\s*(?:,|&|and)\s*[1-5])+)$", re.I)
_WORD = re.compile(r"[a-z]{3,}")


class LostLetters:
    """Detect words that lost "rt" (Noh/North, Peussis/Pertussis).

    A word is corrupt when trusted text practically never contains it but often
    contains the word obtained by putting "rt" back.
    """

    def __init__(self, trusted_texts):
        self.freq: Counter = Counter()
        for t in trusted_texts:
            self.freq.update(_WORD.findall(t.lower()))
        self.cache: dict[str, bool] = {}

    def _bad(self, w: str) -> bool:
        if w not in self.cache:
            full = max(self.freq.get(w[:i] + "rt" + w[i:], 0) for i in range(len(w) + 1))
            self.cache[w] = full >= 20 and (self.freq[w] <= 2 or self.freq[w] * 300 <= full)
        return self.cache[w]

    def hit(self, text: str) -> bool:
        return any(self._bad(w) for w in _WORD.findall(text.lower()))


def format_mcq(question: str, options: dict[str, str]) -> str:
    return question + "\n\nOptions:\n" + "\n".join(f"{k}) {v}" for k, v in options.items())


def from_medqa(row: dict) -> Result:
    q = clean_text(row.get("question"))
    options = {k: clean_text(v) for k, v in sorted(dict(row.get("options") or {}).items())}
    letter = clean_text(row.get("answer_idx"))
    if len(options) != 4 or letter not in options:
        return None, "invalid_key"
    if options[letter] != clean_text(row.get("answer")):
        return None, "key_mismatch"
    if _IMAGE.search(q):
        return None, "needs_image"
    key = hashlib.sha1(normalize_ar(q).encode()).hexdigest()[:16]
    return _finish("medqa_en", key, format_mcq(q, options),
                   f"The correct answer is {letter}) {options[letter]}.")


def medmcqa_parts(row: dict) -> tuple[str, dict[str, str], str] | None:
    options = {k: clean_text(row.get(f)) for k, f in zip("ABCD", ("opa", "opb", "opc", "opd"))}
    cop = row.get("cop")
    if cop not in (0, 1, 2, 3) or not all(options.values()):
        return None
    return clean_text(row.get("question")), options, "ABCD"[int(cop)]


def from_medmcqa(row: dict) -> Result:
    parts = medmcqa_parts(row)
    if not parts:
        return None, "invalid_key"
    if row.get("choice_type") != "single":
        return None, "multi_choice"
    q, options, letter = parts
    if sum(bool(_COMBO.match(v)) for v in options.values()) >= 2:
        return None, "combination_options"
    exp = clean_text(row.get("exp"))
    words = len(exp.split())
    if len(q) < 25 or words < 15:
        return None, "no_explanation"
    if words > 300:
        return None, "too_long"
    blob = " ".join([q, exp, *options.values()])
    if _IMAGE.search(blob):
        return None, "needs_image"
    if "&;" in blob or _LOST_RT.search(blob) or _LOST_SUPER.search(blob):
        return None, "corrupted_text"
    stated = {m.upper() for m in _KEY.findall(exp)}
    if stated and stated != {letter}:
        return None, "key_mismatch"
    exp = re.sub(r"^\s*ans(?:wer)?\b[\s.:\-]*(?:is\b)?[\s.:\-]*[\(\['\"‘]+\s*[a-d]\s*[\)\]'\"’]+"
                 r"\s*(?:i\.e\.?,?)?\s*", "", exp, flags=re.I)
    return _finish("medmcqa_en", row.get("id"), format_mcq(q, options),
                   f"The correct answer is {letter}) {options[letter]}.\n\nExplanation: {exp}")


# ---------------------------------------------------------------------------
# Literature
# ---------------------------------------------------------------------------
def pubmedqa_prompt(row: dict) -> str:
    contexts = [clean_text(c) for c in (row.get("context") or {}).get("contexts", [])]
    return ("Answer the research question using only the abstract below.\n\nAbstract:\n"
            + "\n".join(contexts) + f"\n\nQuestion: {clean_text(row.get('question'))}")


def from_pubmedqa(row: dict) -> Result:
    question = clean_text(row.get("question"))
    if "[" in question:
        return None, "malformed_question"
    prompt, a = pubmedqa_prompt(row), clean_text(row.get("long_answer"))
    if len(a) < 60 or len(prompt) < 400:
        return None, "too_short"
    if len(prompt) + len(a) > 4500:
        return None, "too_long"
    return _finish("pubmedqa_en", row.get("pubid"), prompt, a)


_CASE_TITLE = re.compile(r"\bcase (?:report|series|study)\b|\ba (?:rare )?case\b", re.I)


def from_pmc_case(row: dict) -> Result:
    """Published case -> the authors' own headline. No clinical fact is added."""
    note, title = clean_text(row.get("patient")), clean_text(row.get("title"))
    if not str(row.get("file_path", "")).startswith("oa_comm"):
        return None, "restricted_licence"
    if not _CASE_TITLE.search(title) or not 30 <= len(title) <= 220:
        return None, "not_case_report"
    if not 600 <= len(note) <= 4500:
        return None, "length"
    return _finish(
        "pmc_cases_en", row.get("patient_uid"),
        "Read this published case and state its clinical headline in one line.\n\n" + note,
        title, row.get("PMID"))


CONVERTERS = {
    "shifaa_ar": from_shifaa, "medquad_en": from_medquad, "medqa_en": from_medqa,
    "medmcqa_en": from_medmcqa, "pubmedqa_en": from_pubmedqa, "pmc_cases_en": from_pmc_case,
}


# ---------------------------------------------------------------------------
# Benchmarks, decontamination, deduplication
# ---------------------------------------------------------------------------
def benchmark_item(name: str, row: dict) -> dict | None:
    if name == "medqa_test":
        options = {k: clean_text(v) for k, v in sorted(dict(row["options"]).items())}
        return {"benchmark": name, "question": clean_text(row["question"]),
                "prompt": format_mcq(clean_text(row["question"]), options),
                "gold": row["answer_idx"]}
    if name == "medmcqa_validation":
        parts = medmcqa_parts(row)
        return parts and {"benchmark": name, "question": parts[0],
                          "prompt": format_mcq(parts[0], parts[1]), "gold": parts[2]}
    if name == "pubmedqa_labeled":
        return {"benchmark": name, "question": clean_text(row["question"]),
                "prompt": pubmedqa_prompt(row), "gold": row["final_decision"],
                "source_id": str(row["pubid"])}
    raise KeyError(name)


class Decontaminator:
    """Reject training rows sharing a question, or any 13-word span, with a benchmark."""

    def __init__(self, questions: list[str], n: int = 13):
        self.n = n
        self.exact = {normalize_ar(q) for q in questions}
        # Spans shared by several benchmark questions are exam boilerplate
        # ("which of the following is the most appropriate next step in ..."),
        # not evidence that one particular question leaked.
        counts = Counter(g for q in self.exact for g in set(self._grams(q)))
        self.spans = {g for g, c in counts.items() if c <= 2}

    def _grams(self, text: str):
        w = normalize_ar(text).split()
        return (hash(tuple(w[i:i + self.n])) for i in range(len(w) - self.n + 1))

    def hit(self, sample: dict) -> bool:
        text = sample["messages"][1]["content"]
        stem = text.split("\n\nOptions:\n")[0].split("\n\nQuestion: ")[-1]
        return normalize_ar(stem) in self.exact or any(g in self.spans for g in self._grams(text))


def content_keys(sample: dict) -> tuple[str, str]:
    """Hashes of the question, and of question+answer."""
    q = normalize_ar(sample["messages"][1]["content"])
    a = normalize_ar(sample["messages"][-1]["content"])
    return (hashlib.sha1(q.encode()).hexdigest(),
            hashlib.sha1(f"{q}|{a}".encode()).hexdigest())
