# Accuracy evaluation — harness validation (LLM run pending)

> Generated 2026-12-07 12:31 UTC by `backend/eval/run_eval.py` (do not edit by hand).
> Dataset `2026-12-07.1`: **8 documents**, **112 clauses** (72 labeled obligations, 40 negatives).
> Provider **simulated** / model **self-test** · prompt `extract_clause_v1` · `FILTER_MIN_SIGNALS=1`

> ⚠️ **SIMULATED RUN — NOT AN ACCURACY MEASUREMENT.** These numbers come from a
> deterministic fake model with a fixed error profile. They exist only to prove the
> harness, DuckDB storage, and report math work end-to-end. Do not cite them as
> product accuracy. Real numbers require an API key:
> `.\\.venv\\Scripts\\python.exe -m eval.run_eval --provider groq`
> (run from the repo root with `PYTHONPATH=backend`).

## Targets vs. measured

| Metric | Target | Measured | Verdict |
|---|---|---|---|
| Recall (correct type, all obligations) | ≥ 85.0% | 88.9% | n/a (self-test) |
| False-positive rate (specific type on negatives) | ≤ 20.0% | 7.5% | n/a (self-test) |

## Overall

| Metric | Value |
|---|---|
| Labeled obligations | 72 |
| Detected (any type) | 72 (100.0%) |
| Correct type | 64 (88.9%) |
| Specific-type extractions | 55 |
| Precision (type-aware) | 85.5% |
| F1 | 87.1% |
| Type accuracy among detected | 88.9% |
| False positives / true negatives | 3 / 37 |

`other` is the prompt's “not clearly an obligation” bucket and is not counted as a
positive; detection is reported separately so a surfaced-but-untyped clause is visible.

## By obligation type

| Type | Labels | Correct | Recall |
|---|---|---|---|
| `renewal` | 10 | 10 | 100.0% |
| `termination_notice` | 11 | 11 | 100.0% |
| `payment_trigger` | 15 | 13 | 86.7% |
| `evidence_compliance` | 16 | 13 | 81.2% |
| `other` | 20 | 17 | 85.0% |

## Filter stage (deterministic — measurable without an LLM key)

- Obligation recall through the cheap filter: **100.0%** (72/72)
- Negative pass-through: **22.5%** (costs LLM calls,
  but not correctness — the human verifies every surfaced clause)
- Obligations dropped before the LLM: 0

## Per document

| Document | Format | Clauses | Obligations | Correct type | Candidates | Extractions |
|---|---|---|---|---|---|---|
| Acme Cloud Services Agreement (`acme-cloud`) | docx | 14 | 9 | 8 | 11 | 11 |
| Northwind Logistics Master Services Agreement (`northwind-logistics`) | pdf | 14 | 9 | 9 | 12 | 12 |
| Harbor Analytics Software License (`harbor-analytics`) | docx | 14 | 9 | 9 | 10 | 10 |
| Pinecrest Facilities Management Agreement (`pinecrest-facilities`) | pdf | 14 | 9 | 8 | 10 | 10 |
| Cedar Health Vendor Agreement (`cedar-health`) | docx | 14 | 9 | 6 | 10 | 10 |
| Summit Construction Subcontract (`summit-construction`) | pdf | 14 | 9 | 9 | 9 | 9 |
| Bluebird Marketing Retainer (`bluebird-marketing`) | docx | 14 | 9 | 8 | 9 | 9 |
| Vertex Data Processing Addendum (`vertex-dpa`) | pdf | 14 | 9 | 7 | 10 | 10 |

## Type confusion (label → extracted, obligations only)

| Label → extracted | Count |
|---|---|
| `evidence_compliance->evidence_compliance` | 13 |
| `evidence_compliance->other` | 2 |
| `evidence_compliance->renewal` | 1 |
| `other->evidence_compliance` | 2 |
| `other->other` | 17 |
| `other->termination_notice` | 1 |
| `payment_trigger->evidence_compliance` | 1 |
| `payment_trigger->other` | 1 |
| `payment_trigger->payment_trigger` | 13 |
| `renewal->renewal` | 10 |
| `termination_notice->termination_notice` | 11 |

## Reproduce

```powershell
$env:PYTHONPATH="backend"
.\.venv\Scripts\python.exe -m eval.run_eval --provider simulated
# real numbers (needs GROQ_API_KEY or GEMINI_API_KEY in .env / the environment):
.\.venv\Scripts\python.exe -m eval.run_eval --provider groq
```

The DuckDB artifact is written to `backend\eval\results\accuracy.duckdb` (gitignored; regenerate any time).

## Limitations

- The dataset is **synthetic** (C-8/R-3): representative clause shapes, not real
  third-party contracts. Synthetic text can be easier than messy real documents.
- Detection recall is bounded by the cheap filter: every candidate is attempted, and
  the model cannot “skip” a candidate — it types it as `other` instead. The filter
  numbers above are the real, reproducible part of this run.
- DOCX and PDF layouts differ (DOCX has no page numbers; PDF wrapping is normalized
  for matching). Citation verification is exercised, but visual highlights are not.
- LLM sampling is not deterministic; re-running a live provider will move the numbers
  by a few points. Record the model/date with any quoted result.
