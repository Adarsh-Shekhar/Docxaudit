"""DuckDB persistence for evaluation runs (Phase 31.3).

One run writes three tables (`runs`, `documents`, `clauses`) so results can be
queried directly, e.g.:

    SELECT label_type, avg(correct_type::INT) FROM clauses
    WHERE run_id = '...' GROUP BY label_type;

The report is generated from the in-memory run, but the same numbers can be
re-derived in SQL; `verification_counts` proves the rows landed.
"""
from __future__ import annotations

from datetime import UTC, datetime
from pathlib import Path

import duckdb

from eval.harness import EvalRun

_SCHEMA = """
CREATE TABLE IF NOT EXISTS runs (
    run_id VARCHAR PRIMARY KEY,
    created_at TIMESTAMP NOT NULL,
    provider VARCHAR NOT NULL,
    model VARCHAR NOT NULL,
    dataset_version VARCHAR NOT NULL,
    prompt_version VARCHAR NOT NULL,
    min_signals INTEGER NOT NULL,
    simulated BOOLEAN NOT NULL,
    obligations INTEGER NOT NULL,
    detected INTEGER NOT NULL,
    correct INTEGER NOT NULL,
    false_positives INTEGER NOT NULL,
    true_negatives INTEGER NOT NULL,
    recall_detected DOUBLE NOT NULL,
    recall_typed DOUBLE NOT NULL,
    precision DOUBLE NOT NULL,
    f1 DOUBLE NOT NULL,
    fpr DOUBLE NOT NULL,
    filter_recall DOUBLE NOT NULL,
    filter_negative_pass DOUBLE NOT NULL
);

CREATE TABLE IF NOT EXISTS documents (
    run_id VARCHAR NOT NULL,
    document_id VARCHAR NOT NULL,
    title VARCHAR NOT NULL,
    fmt VARCHAR NOT NULL,
    clauses INTEGER NOT NULL,
    obligations INTEGER NOT NULL,
    correct INTEGER NOT NULL,
    candidates INTEGER NOT NULL,
    extractions INTEGER NOT NULL
);

CREATE TABLE IF NOT EXISTS clauses (
    run_id VARCHAR NOT NULL,
    document_id VARCHAR NOT NULL,
    label_id VARCHAR NOT NULL,
    label_type VARCHAR,
    is_obligation BOOLEAN NOT NULL,
    span_overlap DOUBLE NOT NULL,
    filter_candidate BOOLEAN NOT NULL,
    extracted BOOLEAN NOT NULL,
    extracted_type VARCHAR,
    correct_type BOOLEAN NOT NULL,
    specific_extraction BOOLEAN NOT NULL
);
"""


def write_results(run: EvalRun, path: Path) -> dict[str, int]:
    """Insert one run; return row counts read back through SQL."""
    path.parent.mkdir(parents=True, exist_ok=True)
    connection = duckdb.connect(str(path))
    try:
        connection.execute(_SCHEMA)
        metrics = run.metrics
        connection.execute(
            """
            INSERT INTO runs VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            [
                run.run_id,
                datetime.now(UTC).replace(tzinfo=None),
                run.provider,
                run.model,
                run.dataset_version,
                run.prompt_version,
                run.min_signals,
                run.simulated,
                metrics.obligations,
                metrics.detected,
                metrics.correct,
                metrics.false_positives,
                metrics.true_negatives,
                metrics.recall_detected,
                metrics.recall_typed,
                metrics.precision,
                metrics.f1,
                metrics.fpr,
                metrics.filter_recall,
                metrics.filter_negative_pass,
            ],
        )
        connection.executemany(
            "INSERT INTO documents VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
            [
                [
                    run.run_id,
                    document.document_id,
                    document.title,
                    document.fmt,
                    document.clauses,
                    document.obligations,
                    document.correct,
                    document.candidates,
                    document.extractions,
                ]
                for document in run.documents
            ],
        )
        connection.executemany(
            "INSERT INTO clauses VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
            [
                [
                    run.run_id,
                    outcome.document_id,
                    outcome.label_id,
                    outcome.label_type,
                    outcome.is_obligation,
                    outcome.span_overlap,
                    outcome.filter_candidate,
                    outcome.extracted,
                    outcome.extracted_type,
                    outcome.correct_type,
                    outcome.specific_extraction,
                ]
                for outcome in run.outcomes
            ],
        )
        counts: dict[str, int] = {}
        for table in ("runs", "documents", "clauses"):
            row = connection.execute(
                f"SELECT count(*) FROM {table} WHERE run_id = ?", [run.run_id]
            ).fetchone()
            counts[table] = int(row[0]) if row else 0
        return counts
    finally:
        connection.close()


def read_run_metrics(path: Path, run_id: str) -> dict[str, float]:
    """Re-read the headline metrics from DuckDB (report/tests cross-check)."""
    connection = duckdb.connect(str(path), read_only=True)
    try:
        row = connection.execute(
            """
            SELECT recall_detected, recall_typed, precision, f1, fpr,
                   filter_recall, filter_negative_pass
            FROM runs WHERE run_id = ?
            """,
            [run_id],
        ).fetchone()
    finally:
        connection.close()
    if row is None:
        msg = f"run {run_id} not found in {path}"
        raise KeyError(msg)
    keys = (
        "recall_detected",
        "recall_typed",
        "precision",
        "f1",
        "fpr",
        "filter_recall",
        "filter_negative_pass",
    )
    return {key: float(value) for key, value in zip(keys, row, strict=True)}
