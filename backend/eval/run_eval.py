"""Run the accuracy evaluation (Phase 31 CLI).

Examples (from the repo root):

    $env:PYTHONPATH="backend"
    .\\.venv\\Scripts\\python.exe -m eval.run_eval --provider simulated
    .\\.venv\\Scripts\\python.exe -m eval.run_eval --provider groq

`simulated` is a harness self-test, not an accuracy claim. `groq` / `gemini`
need their API key set and write real measured numbers.
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from eval import _env  # noqa: F401  (sets eval defaults before app imports)
from eval.harness import SimulatedProvider, evaluate
from eval.report import render_report
from eval.store import read_run_metrics, write_results

DEFAULT_DUCKDB = Path("backend/eval/results/accuracy.duckdb")
DEFAULT_REPORT = Path("docs/accuracy-report.md")


def _build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Run the extraction accuracy evaluation.")
    parser.add_argument(
        "--provider",
        choices=("simulated", "groq", "gemini"),
        default="simulated",
        help="simulated = deterministic harness self-test; groq/gemini = live LLM",
    )
    parser.add_argument("--duckdb", type=Path, default=DEFAULT_DUCKDB)
    parser.add_argument("--report", type=Path, default=DEFAULT_REPORT)
    parser.add_argument(
        "--min-signals",
        type=int,
        default=None,
        help="override FILTER_MIN_SIGNALS for a tuning iteration",
    )
    parser.add_argument("--no-report", action="store_true", help="skip the Markdown report")
    return parser


def main(argv: list[str] | None = None) -> int:
    args = _build_parser().parse_args(argv)

    if args.provider == "simulated":
        provider: object = SimulatedProvider()
        provider_label = ("simulated", "self-test")
        simulated = True
    else:
        from app.core.config import get_settings
        from app.pipeline.extract import ExtractionFailedError, _get_provider

        settings = get_settings()
        try:
            provider = _get_provider(args.provider)
        except ExtractionFailedError as exc:
            print(f"Cannot run the live provider: {exc}", file=sys.stderr)
            print(
                "Set GROQ_API_KEY (or GEMINI_API_KEY) in the environment/.env first.",
                file=sys.stderr,
            )
            return 2
        model = settings.groq_model if args.provider == "groq" else settings.gemini_model
        provider_label = (args.provider, model)
        simulated = False

    run = evaluate(
        provider,
        min_signals=args.min_signals,
        provider_label=provider_label,
        simulated=simulated,
    )
    counts = write_results(run, args.duckdb)
    stored = read_run_metrics(args.duckdb, run.run_id)

    if not args.no_report:
        args.report.parent.mkdir(parents=True, exist_ok=True)
        args.report.write_text(
            render_report(run, duckdb_path=str(args.duckdb)), encoding="utf-8"
        )

    summary = {
        "run_id": run.run_id,
        "provider": run.provider,
        "model": run.model,
        "simulated": run.simulated,
        "dataset_version": run.dataset_version,
        "min_signals": run.min_signals,
        "metrics": {
            "obligations": run.metrics.obligations,
            "recall_detected": run.metrics.recall_detected,
            "recall_typed": run.metrics.recall_typed,
            "precision": run.metrics.precision,
            "f1": run.metrics.f1,
            "fpr": run.metrics.fpr,
            "filter_recall": run.metrics.filter_recall,
            "filter_negative_pass": run.metrics.filter_negative_pass,
        },
        "duckdb_rows": counts,
        "duckdb_metrics_match": stored["recall_typed"] == run.metrics.recall_typed,
        "report": None if args.no_report else str(args.report),
    }
    print(json.dumps(summary, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
