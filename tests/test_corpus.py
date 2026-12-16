"""Corpus quality gates and leakage-free splitting.

Run: python tests/test_corpus.py
"""
from __future__ import annotations

import json
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from medai.corpus import (CONVERTERS, EXCLUDED, SOURCES, Decontaminator, LostLetters, from_medmcqa,
                          from_medqa, from_medquad, from_pmc_case, from_pubmedqa, from_shifaa)
from medai.formatting import grouped_split, mix_tasks

LONG_AR = ("تباطؤ القلب يعني أن النبض أقل من ستين في الدقيقة، ويحتاج كبار السن إلى تخطيط للقلب "
           "لمعرفة نمط التباطؤ وسببه، وقد يكون السبب قصور الغدة الدرقية أو اضطراب التوصيل. ") * 2


def shifaa(answer: str, question: str = "السلام عليكم\nضغط والدي مرتفع ونبضه بطيء، فهل يؤثر ذلك على صحته؟"):
    return from_shifaa({"Question": question, "Answer": answer, "Consultation Number": 7})


# --- Arabic consultations -------------------------------------------------
sample, why = shifaa("بسم الله الرحمن الرحيم\nالأخ الفاضل/ صلاح حفظه الله.\n"
                     "السلام عليكم ورحمة الله وبركاته، وبعد:\n\n" + LONG_AR)
assert sample, why
text = json.dumps(sample, ensure_ascii=False)
assert "صلاح" not in text and "السلام عليكم" not in text, "names and salutations must go"
assert sample["source_id"] == "7" and sample["group_id"] == "shifaa_ar:7"
kept = shifaa(LONG_AR + "\nشكرا لتواصلك مع الشبكة الإسلامية. راجع طبيب القلب.\nوالله الموفق.")[0]
kept = kept["messages"][-1]["content"]
assert "الشبكة" not in kept and "الموفق" not in kept and "راجع طبيب القلب" in kept
for bad in ("ابدأ بعشرين 20 ملجراما يوميا.", "تناول حبة واحدة مساء.", "الجرعة ترفع تدريجيا.",
            "خذي كبسولة يومياً بعد الأكل."):
    assert shifaa(LONG_AR + bad)[1] == "individual_dosing", bad
assert shifaa(LONG_AR + "ضعي قناع من العسل.")[1] == "non_evidence_remedy"
assert shifaa(LONG_AR + "راسلني على a@b.com")[1] == "contact_details"
assert shifaa("نعم")[1] == "too_short"
assert not any("alternative" in f for f in SOURCES["shifaa_ar"].files)

# --- examinations ---------------------------------------------------------
mcq = dict(id="x", question="Equatorial diameter of the adult lens is which of these?",
           opa="7 mm", opb="8 mm", opc="9 mm", opd="10 mm", cop=3, choice_type="single",
           exp="Ans. (d) 10 mm. The equatorial diameter of the adult human lens is about ten "
               "millimetres and the polar diameter is smaller.")
sample, why = from_medmcqa(mcq)
assert sample, why
assert sample["messages"][-1]["content"].startswith("The correct answer is D) 10 mm.")
assert "Ans. (d)" not in sample["messages"][-1]["content"]
assert from_medmcqa({**mcq, "cop": 1})[1] == "key_mismatch", "explanation contradicts key"
assert from_medmcqa({**mcq, "exp": None})[1] == "no_explanation"
assert from_medmcqa({**mcq, "exp": float("nan")})[1] == "no_explanation"
assert from_medmcqa({**mcq, "cop": -1})[1] == "invalid_key"
assert from_medmcqa({**mcq, "opa": "Hyperophy"})[1] == "corrupted_text"
assert from_medmcqa({**mcq, "question": mcq["question"] + " as shown in the figure"})[1] == "needs_image"

assert from_medmcqa({**mcq, "opa": "a", "opb": "bc", "opc": "ac"})[1] == "combination_options"
assert from_medmcqa({**mcq, "opa": "720C for 15 sec"})[1] == "corrupted_text"
assert from_medmcqa({**mcq, "opa": "104 bacilli / gram"})[1] == "corrupted_text"
assert LostLetters(["short"] * 3000 + ["sho"] * 5).hit("Sho acting beta agonist")
lost = LostLetters(["north pertussis portions pas parts"] * 30)
assert lost.hit("Found in Noh Africa") and lost.hit("B) Peussis") and lost.hit("duct poions")
assert not lost.hit("PAS stain of the north portions"), "a real word must survive"

usmle = dict(question="A patient presents with burning on urination. Best treatment?",
             options={"A": "a1", "B": "b1", "C": "c1", "D": "d1"}, answer="d1", answer_idx="D")
assert from_medqa(usmle)[0]
assert from_medqa({**usmle, "answer": "a1"})[1] == "key_mismatch"

# --- NIH / literature -----------------------------------------------------
nih = dict(question="What is (are) anemia ?", answer="Anemia is a condition in which " + "x " * 40,
           question_id="1-1", document_id="1")
sample, _ = from_medquad(nih)
assert sample["messages"][1]["content"] == "What is anemia?" and sample["group_id"] == "medquad_en:1"
assert from_medquad({**nih, "answer": None})[1] == "missing_answer"

pm = dict(pubid=5, question="Does X help Y?", long_answer="X improved Y in this cohort. " * 3,
          context={"contexts": ["Background text. " * 30]})
assert from_pubmedqa(pm)[0]
assert from_pubmedqa({**pm, "question": "Does [ X help Y ]?"})[1] == "malformed_question"

case = dict(patient="A 38-year-old man presented with pain. " * 25, PMID=9, patient_uid="9-1",
            title="Granulomatous orchitis: a case report", file_path="oa_comm/x.xml")
assert from_pmc_case(case)[0]["messages"][-1]["content"] == case["title"]
assert from_pmc_case({**case, "file_path": "oa_noncomm/x.xml"})[1] == "restricted_licence"

# --- decontamination ------------------------------------------------------
stem = "A 23 year old pregnant woman at 22 weeks gestation presents with burning upon urination today"
d = Decontaminator([stem])
assert d.hit(from_medqa({**usmle, "question": "Intro words. " + stem + " and more"})[0])
assert d.hit(from_medqa({**usmle, "question": stem})[0])
assert not d.hit(from_medqa(usmle)[0])
boiler = "which of the following is the most appropriate next step in the management of this patient"
d = Decontaminator([f"Case {w} story. {boiler}" for w in ("one", "two", "three", "four")])
assert not d.hit(from_medqa({**usmle, "question": "Unrelated vignette. " + boiler})[0])

# --- leakage-free split ---------------------------------------------------
rows = []
for task in ("patient", "lab"):
    for c in range(11):
        for v in range(6):
            rows.append({"case_id": f"case-{c}", "task": task, "lang": "ar" if v % 2 else "en",
                         "messages": [{"role": "system", "content": f"{task} {c}"},
                                      {"role": "user", "content": f"q {c}/{v}"},
                                      {"role": "assistant", "content": "same final answer"}]})
train, held = grouped_split(rows, 0.03)
assert held and not {r["case_id"] for r in train} & {r["case_id"] for r in held}
only_lab = grouped_split([r for r in rows if r["task"] == "lab"], 0.03)[1]
assert {r["case_id"] for r in only_lab} == {r["case_id"] for r in held}, "same held-out case per task"
with tempfile.TemporaryDirectory() as td:
    stats = mix_tasks(rows, Path(td), {"patient": .5, "lab": .5})
    assert stats["total"] == len(rows), "variants sharing an answer must not be collapsed"
    load = lambda n: {json.loads(x)["case_id"] for x in  # noqa: E731
                      (Path(td) / f"{n}.jsonl").read_text(encoding="utf-8").splitlines()}
    assert not load("train") & load("eval")

assert set(CONVERTERS) == set(SOURCES)
assert not {s.repo for s in SOURCES.values()} & set(EXCLUDED)
assert all(len(s.revision) == 40 for s in SOURCES.values()), "sources must be pinned"
print("RESULT: ALL PASSED")
