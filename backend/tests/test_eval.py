"""Accuracy-evaluation tests (Phase 31.6): dataset shape, metric math, report.

The end-to-end test uses the deterministic simulated provider — no LLM key and
no network. It is also the reproducible check that the harness runs over every
document without errors.
"""
from __future__ import annotations

import json
from pathlib import Path

import pytest
from eval.dataset import (
    DOCUMENTS,
    OBLIGATION_TYPES,
    ClauseLabel,
    EvalDocument,
    dataset_counts,
    label_index,
)
from eval.harness import SimulatedProvider, evaluate, normalize
from eval.report import render_report
from eval.store import read_run_metrics, write_results

from app.models.extracted_clause import ObligationType


def test_dataset_shape_is_adequate_and_consistent() -> None:
    counts = dataset_counts()
    assert 5 <= counts["documents"] <= 10
    assert 50 <= counts["obligations"] <= 100
    assert counts["negatives"] >= 20
    assert counts["clauses"] == counts["obligations"] + counts["negatives"]

    for type_ in OBLIGATION_TYPES:
        assert counts[type_] > 0, f"no labels for {type_}"
        assert type_ in {member.value for member in ObligationType}

    ids = [document.id for document in DOCUMENTS]
    assert len(ids) == len(set(ids))
    labels = label_index()
    assert len(labels) == counts["clauses"]
    assert all(label.text.strip() for label in labels.values())
    assert {document.fmt for document in DOCUMENTS} == {"docx", "pdf"}


class _ScriptedProvider:
    """Returns a known type for each distinctive clause substring."""

    name = "scripted"
    model = "unit-test"

    def __init__(self, mapping: dict[str, str]) -> None:
        self._mapping = mapping

    def complete_json(self, prompt: str, *, timeout: float) -> str:
        del timeout
        normalized = normalize(prompt)
        for needle, obligation_type in self._mapping.items():
            if normalize(needle) in normalized:
                return json.dumps(
                    {
                        "obligation_type": obligation_type,
                        "plain_language_summary": "This clause appears to describe a duty.",
                        "key_dates": [],
                        "responsible_party": None,
                        "llm_confidence": 0.8,
                        "source_quote": needle,
                    }
                )
        return json.dumps(
            {
                "obligation_type": "other",
                "plain_language_summary": "This clause appears descriptive.",
                "key_dates": [],
                "responsible_party": None,
                "llm_confidence": 0.2,
                "source_quote": "",
            }
        )


def test_metrics_math_on_known_outcomes(monkeypatch: pytest.MonkeyPatch) -> None:
    tiny = (
        EvalDocument(
            id="tiny",
            title="Tiny Agreement",
            fmt="docx",
            clauses=(
                ClauseLabel("tiny-01", "This Agreement renews automatically on January 1, 2027 unless notice is given.", "renewal"),
                ClauseLabel("tiny-02", "Client shall pay the invoice within thirty (30) days.", "payment_trigger"),
                ClauseLabel("tiny-03", "Vendor shall provide a certificate of insurance annually.", "evidence_compliance"),
                ClauseLabel("tiny-04", "This Agreement shall be governed by the laws of Delaware.", None),
                ClauseLabel("tiny-05", "The parties shall cooperate in good faith.", None),
            ),
        ),
    )
    monkeypatch.setattr("eval.harness.DOCUMENTS", tiny)
    provider = _ScriptedProvider(
        {
            "renews automatically": "renewal",  # true positive
            "shall pay the invoice": "other",  # detected, not typed
            "certificate of insurance": "renewal",  # wrong type
            "governed by the laws": "renewal",  # false positive on a negative
            "cooperate in good faith": "other",  # true negative
        }
    )

    run = evaluate(provider)
    metrics = run.metrics
    assert metrics.obligations == 3
    assert metrics.detected == 3
    assert metrics.correct == 1
    assert metrics.specific_extractions == 3
    assert metrics.false_positives == 1
    assert metrics.true_negatives == 1
    assert metrics.recall_detected == 1.0
    assert metrics.recall_typed == pytest.approx(1 / 3, abs=1e-4)
    assert metrics.precision == pytest.approx(1 / 3, abs=1e-4)
    assert metrics.fpr == pytest.approx(0.5)
    assert metrics.f1 == pytest.approx(1 / 3, abs=1e-4)
    assert metrics.type_accuracy == pytest.approx(1 / 3, abs=1e-4)
    assert metrics.filter_recall == 1.0
    assert run.filter_dropped == []


def test_harness_runs_end_to_end_and_writes_duckdb(tmp_path: Path) -> None:
    run = evaluate(SimulatedProvider(), simulated=True)
    metrics = run.metrics

    assert metrics.obligations == dataset_counts()["obligations"]
    assert metrics.detected == metrics.obligations  # filter recall is 100% on this set
    assert 0.5 < metrics.recall_typed <= 1.0
    assert 0.0 < metrics.precision <= 1.0
    assert 0.0 <= metrics.fpr <= 1.0
    assert metrics.filter_recall == 1.0
    assert run.filter_dropped == []

    db_path = tmp_path / "accuracy.duckdb"
    counts = write_results(run, db_path)
    assert counts == {
        "runs": 1,
        "documents": len(DOCUMENTS),
        "clauses": dataset_counts()["clauses"],
    }
    stored = read_run_metrics(db_path, run.run_id)
    assert stored["recall_typed"] == metrics.recall_typed
    assert stored["fpr"] == metrics.fpr

    report = render_report(run, duckdb_path=str(db_path))
    assert "SIMULATED RUN" in report
    assert "Do not cite them as" in report
    assert "## Targets vs. measured" in report
    assert "## Filter stage" in report
    assert "Recall (correct type" in report

    # The simulated provider must satisfy the real extraction schema.
    sample = SimulatedProvider().complete_json(
        "Contract clause:\n1. This Agreement renews automatically unless notice is given.",
        timeout=1.0,
    )
    assert json.loads(sample)["obligation_type"] in {member.value for member in ObligationType}
