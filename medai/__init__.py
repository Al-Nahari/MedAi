"""MedAI — Arabic-first virtual patient, medication-safety and OSCE examiner toolkit.

Modules
-------
config      : paths, model profiles (Colab T4 / L4 / A100), data-mix ratios
arabic      : Arabic text normalisation helpers
schemas     : clinical case schema + validation
prompts     : role system prompts (PATIENT / LAB / PHARMACIST / EXAMINER), AR + EN
drug_data   : curated drug tables (names, brands, classes, safety tags)
drug_kb     : drug knowledge base (DDInter + RxNorm + curated tables) and name normaliser
medsafety   : deterministic medication-safety engine (18 check families)
scoring     : deterministic OSCE checklist scoring
formatting  : conversion of cases / dialogues to ChatML training samples
synth       : teacher-LLM synthetic data generation (OpenAI-compatible API)
seed_cases  : expert-written Arabic seed cases
"""

__version__ = "1.0.0"
