"""Markdown accuracy report (Phase 31.3/31.5).

The report is generated, never hand-edited. A simulated run is labeled loudly
and does not claim accuracy; it validates the harness math until a live LLM
key is available.
"""
from __future__ import annotations

from datetime import UTC, datetime

from eval.dataset import DATASET_VERSION, dataset_counts
from eval.harness import EvalRun

RECALL_TARGET = 0.85
FPR_TARGET = 0.20


def _pct(value: float) -> str:
    return f"{value * 100:.1f}%"


def _verdict(value: float, target: float, *, lower_is_better: bool = False, simulated: bool) -> str:
    if simulated:
        return "n/a (self-test)"
    ok = value <= target if lower_is_better else value >= target
    return "PASS" if ok else "MISS"


def render_report(run: EvalRun, *, duckdb_path: str | None = None) -> str:
    """Render the run as Markdown."""
    metrics = run.metrics
    counts = dataset_counts()
    generated = datetime.now(UTC).strftime("%Y-%m-%d %H:%M UTC")
    lines: list[str] = []

    title = (
        "# Accuracy evaluation — harness validation (LLM run pending)"
        if run.simulated
        else "# Extraction accuracy evaluation"
    )
    lines += [title, ""]
    lines += [
        f"> Generated {generated} by `backend/eval/run_eval.py` (do not edit by hand).",
        f"> Dataset `{DATASET_VERSION}`: **{counts['documents']} documents**, "
        f"**{counts['clauses']} clauses** ({counts['obligations']} labeled obligations, "
        f"{counts['negatives']} negatives).",
        f"> Provider **{run.provider}** / model **{run.model}** · prompt "
        f"`{run.prompt_version}` · `FILTER_MIN_SIGNALS={run.min_signals}`",
        "",
    ]

    if run.simulated:
        lines += [
            "> ⚠️ **SIMULATED RUN — NOT AN ACCURACY MEASUREMENT.** These numbers come from a",
            "> deterministic fake model with a fixed error profile. They exist only to prove the",
            "> harness, DuckDB storage, and report math work end-to-end. Do not cite them as",
            "> product accuracy. Real numbers require an API key:",
            "> `.\\\\.venv\\\\Scripts\\\\python.exe -m eval.run_eval --provider groq`",
            "> (run from the repo root with `PYTHONPATH=backend`).",
            "",
        ]
    lines += [
        "## Targets vs. measured",
        "",
        "| Metric | Target | Measured | Verdict |",
        "|---|---|---|---|",
        f"| Recall (correct type, all obligations) | ≥ {_pct(RECALL_TARGET)} | "
        f"{_pct(metrics.recall_typed)} | "
        f"{_verdict(metrics.recall_typed, RECALL_TARGET, simulated=run.simulated)} |",
        f"| False-positive rate (specific type on negatives) | ≤ {_pct(FPR_TARGET)} | "
        f"{_pct(metrics.fpr)} | "
        f"{_verdict(metrics.fpr, FPR_TARGET, lower_is_better=True, simulated=run.simulated)} |",
        "",
        "## Overall",
        "",
        "| Metric | Value |",
        "|---|---|",
        f"| Labeled obligations | {metrics.obligations} |",
        f"| Detected (any type) | {metrics.detected} ({_pct(metrics.recall_detected)}) |",
        f"| Correct type | {metrics.correct} ({_pct(metrics.recall_typed)}) |",
        f"| Specific-type extractions | {metrics.specific_extractions} |",
        f"| Precision (type-aware) | {_pct(metrics.precision)} |",
        f"| F1 | {_pct(metrics.f1)} |",
        f"| Type accuracy among detected | {_pct(metrics.type_accuracy)} |",
        f"| False positives / true negatives | {metrics.false_positives} / {metrics.true_negatives} |",
        "",
        "`other` is the prompt's “not clearly an obligation” bucket and is not counted as a",
        "positive; detection is reported separately so a surfaced-but-untyped clause is visible.",
        "",
        "## By obligation type",
        "",
        "| Type | Labels | Correct | Recall |",
        "|---|---|---|---|",
    ]
    for type_, row in metrics.per_type.items():
        lines.append(
            f"| `{type_}` | {int(row['labels'])} | {int(row['correct'])} | {_pct(row['recall'])} |"
        )

    lines += [
        "",
        "## Filter stage (deterministic — measurable without an LLM key)",
        "",
        f"- Obligation recall through the cheap filter: **{_pct(metrics.filter_recall)}** "
        f"({sum(1 for o in run.outcomes if o.is_obligation and o.filter_candidate)}"
        f"/{metrics.obligations})",
        f"- Negative pass-through: **{_pct(metrics.filter_negative_pass)}** (costs LLM calls,",
        "  but not correctness — the human verifies every surfaced clause)",
        f"- Obligations dropped before the LLM: {len(run.filter_dropped)}",
    ]
    if run.filter_dropped:
        lines.append(f"  - `{'`, `'.join(run.filter_dropped)}`")

    lines += [
        "",
        "## Per document",
        "",
        "| Document | Format | Clauses | Obligations | Correct type | Candidates | Extractions |",
        "|---|---|---|---|---|---|---|",
    ]
    for document in run.documents:
        lines.append(
            f"| {document.title} (`{document.document_id}`) | {document.fmt} | "
            f"{document.clauses} | {document.obligations} | {document.correct} | "
            f"{document.candidates} | {document.extractions} |"
        )

    lines += ["", "## Type confusion (label → extracted, obligations only)", ""]
    if metrics.confusion:
        lines += ["| Label → extracted | Count |", "|---|---|"]
        for key, count in metrics.confusion.items():
            lines.append(f"| `{key}` | {count} |")
    else:
        lines.append("_No obligation outcomes recorded._")

    lines += [
        "",
        "## Reproduce",
        "",
        "```powershell",
        "$env:PYTHONPATH=\"backend\"",
        ".\\.venv\\Scripts\\python.exe -m eval.run_eval --provider simulated",
        "# real numbers (needs GROQ_API_KEY or GEMINI_API_KEY in .env / the environment):",
        ".\\.venv\\Scripts\\python.exe -m eval.run_eval --provider groq",
        "```",
        "",
        "The DuckDB artifact is written to "
        f"`{duckdb_path or 'backend/eval/results/accuracy.duckdb'}` "
        "(gitignored; regenerate any time).",
        "",
        "## Limitations",
        "",
        "- The dataset is **synthetic** (C-8/R-3): representative clause shapes, not real",
        "  third-party contracts. Synthetic text can be easier than messy real documents.",
        "- Detection recall is bounded by the cheap filter: every candidate is attempted, and",
        "  the model cannot “skip” a candidate — it types it as `other` instead. The filter",
        "  numbers above are the real, reproducible part of this run.",
        "- DOCX and PDF layouts differ (DOCX has no page numbers; PDF wrapping is normalized",
        "  for matching). Citation verification is exercised, but visual highlights are not.",
        "- LLM sampling is not deterministic; re-running a live provider will move the numbers",
        "  by a few points. Record the model/date with any quoted result.",
        "",
    ]
    return "\n".join(lines)
