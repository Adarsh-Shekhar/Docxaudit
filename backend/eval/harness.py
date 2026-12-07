"""Accuracy-evaluation harness (Phase 31.2).

Runs parse → filter → extract → citation-verify for each synthetic document
and compares the result with the hand labels. It reuses the real pipeline
functions (`parse_*`, `candidate_chunks`, `extract_clause`, `verify_quote`,
`attach_citation`) so the numbers reflect shipped behavior rather than a
parallel reimplementation.

Matching definition (documented because "span overlap" has many meanings):
- Text is normalized (lowercased, whitespace collapsed).
- `span_overlap` is the ordered character overlap ratio
  (`difflib.SequenceMatcher.ratio`) between a label and its source chunk.
- A label is considered detected only when its chunk produced a verified
  extraction; a typed match additionally requires the same
  `obligation_type`.

Metrics:
- `recall_typed` = labels with the correct type / all labeled obligations
  (the PRD §8 recall target).
- `recall_detected` = labels surfaced as any clause type / all obligations.
- `precision` = correct-type matches / all specific-type extractions
  (`other` is the prompt's "not clearly an obligation" bucket, so it is not
  counted as a positive).
- `fpr` = specific-type extractions on labeled negatives / (those + negatives
  that stayed `other` or were not extracted).
- Filter metrics are reported separately; they are fully deterministic and
  measurable without any LLM key.
"""
from __future__ import annotations

import hashlib
import json
import uuid
from collections import Counter
from dataclasses import dataclass, field
from dataclasses import field as dc_field

from app.pipeline.cite import attach_citation, verify_quote
from app.pipeline.extract import ExtractionResult, extract_clause
from app.pipeline.filter import candidate_chunks
from app.pipeline.parse import Chunk, parse_docx, parse_pdf
from eval.dataset import (
    DATASET_VERSION,
    DOCUMENTS,
    OBLIGATION_TYPES,
    ClauseLabel,
    EvalDocument,
)
from eval.fixtures import render

#: Minimum overlap for a label to be considered the same text as a chunk.
MATCH_THRESHOLD = 0.75

SPECIFIC_TYPES: tuple[str, ...] = tuple(t for t in OBLIGATION_TYPES if t != "other")
PROMPT_VERSION = "extract_clause_v1"


def normalize(text: str) -> str:
    """Lowercase + collapse whitespace, so PDF line wrapping is irrelevant."""
    return " ".join(text.split()).lower()


def span_overlap(label_text: str, chunk_text: str) -> float:
    """Ordered character overlap ratio in [0, 1] (see module docstring)."""
    from difflib import SequenceMatcher

    left, right = normalize(label_text), normalize(chunk_text)
    if not left or not right:
        return 0.0
    return SequenceMatcher(None, left, right, autojunk=False).ratio()


@dataclass(slots=True)
class ExtractionView:
    """One verified clause produced by the pipeline for a chunk."""

    chunk_index: int
    chunk_text: str
    obligation_type: str
    confidence: float
    page_number: int | None
    citation_verified: bool


@dataclass(slots=True)
class ClauseOutcome:
    """Per-label ground-truth vs. pipeline result."""

    document_id: str
    label_id: str
    label_type: str | None
    chunk_index: int | None
    span_overlap: float
    filter_candidate: bool
    extracted: bool
    extracted_type: str | None
    correct_type: bool
    specific_extraction: bool

    @property
    def is_obligation(self) -> bool:
        return self.label_type is not None


@dataclass(slots=True)
class DocumentResult:
    document_id: str
    title: str
    fmt: str
    clauses: int
    obligations: int
    correct: int
    candidates: int
    extractions: int


@dataclass(slots=True)
class Metrics:
    obligations: int
    detected: int
    correct: int
    specific_extractions: int
    false_positives: int
    true_negatives: int
    recall_detected: float
    recall_typed: float
    precision: float
    f1: float
    fpr: float
    type_accuracy: float
    filter_recall: float
    filter_negative_pass: float
    per_type: dict[str, dict[str, float]] = dc_field(default_factory=dict)
    confusion: dict[str, int] = dc_field(default_factory=dict)


@dataclass(slots=True)
class EvalRun:
    run_id: str
    provider: str
    model: str
    dataset_version: str
    prompt_version: str
    min_signals: int
    metrics: Metrics
    documents: list[DocumentResult] = field(default_factory=list)
    outcomes: list[ClauseOutcome] = field(default_factory=list)
    filter_dropped: list[str] = field(default_factory=list)
    simulated: bool = False

    @property
    def all_labels(self) -> dict[str, ClauseLabel]:
        return {c.id: c for doc in DOCUMENTS for c in doc.clauses}


def _provider_name(provider: object) -> tuple[str, str]:
    name = getattr(provider, "name", type(provider).__name__)
    model = getattr(provider, "model", "deterministic")
    return str(name), str(model)


def _parse(data: bytes, mime: str) -> list[Chunk]:
    if mime == "application/pdf":
        return parse_pdf(data)
    if "wordprocessingml" in mime:
        return parse_docx(data)
    msg = f"Unsupported eval mime type: {mime}"
    raise ValueError(msg)


def extract_document(
    document: EvalDocument,
    provider: object,
    *,
    min_signals: int | None = None,
) -> tuple[list[Chunk], set[int], list[ExtractionView], dict[str, int]]:
    """Run the pipeline for one document; return chunks, candidate indices, views.

    The fourth return value maps label id → chunk index.
    """
    data, mime = render(document)
    chunks = _parse(data, mime)
    index_by_id = {id(chunk): index for index, chunk in enumerate(chunks)}
    candidates = candidate_chunks(chunks, min_signals=min_signals)
    candidate_indices = {index_by_id[id(fc.chunk)] for fc in candidates}

    # Label → chunk mapping is layout verification, not part of the metrics.
    label_to_chunk: dict[str, int] = {}
    for clause in document.clauses:
        best_index = max(
            range(len(chunks)),
            key=lambda index: span_overlap(clause.text, chunks[index].text),
        )
        best = span_overlap(clause.text, chunks[best_index].text)
        if best < MATCH_THRESHOLD:
            msg = (
                f"Dataset/layout mismatch: label {clause.id} best overlap "
                f"{best:.2f} < {MATCH_THRESHOLD}"
            )
            raise ValueError(msg)
        label_to_chunk[clause.id] = best_index

    views: list[ExtractionView] = []
    for fc in candidates:
        index = index_by_id[id(fc.chunk)]
        signals_text = "; ".join(fc.signals.matched_signals[:8])
        result = extract_clause(fc.chunk.text, signals_text, provider=provider)
        match = verify_quote(fc.chunk, result.source_quote)
        try:
            citation = attach_citation(fc.chunk, match)
        except ValueError:
            # Mirrors score_node: a chunk with no usable offsets is blocked.
            continue
        views.append(
            ExtractionView(
                chunk_index=index,
                chunk_text=fc.chunk.text,
                obligation_type=result.obligation_type,
                confidence=result.llm_confidence,
                page_number=fc.chunk.page_number,
                citation_verified=bool(citation["citation_verified"]),
            )
        )
    return chunks, candidate_indices, views, label_to_chunk


def _rate(numerator: float, denominator: float) -> float:
    return numerator / denominator if denominator else 0.0


def evaluate(
    provider: object,
    *,
    min_signals: int | None = None,
    provider_label: tuple[str, str] | None = None,
    simulated: bool = False,
) -> EvalRun:
    """Run every document and aggregate the metrics."""
    outcomes: list[ClauseOutcome] = []
    documents: list[DocumentResult] = []
    filter_dropped: list[str] = []
    per_type_counts: Counter[str] = Counter()
    per_type_correct: Counter[str] = Counter()
    confusion: Counter[str] = Counter()
    extras_specific = 0

    for document in DOCUMENTS:
        chunks, candidate_indices, views, label_to_chunk = extract_document(
            document, provider, min_signals=min_signals
        )
        view_by_chunk = {view.chunk_index: view for view in views}
        extracted_indices = set(view_by_chunk)

        doc_correct = 0
        doc_obligations = 0
        for clause in document.clauses:
            chunk_index = label_to_chunk[clause.id]
            view = view_by_chunk.get(chunk_index)
            is_obligation = clause.obligation_type is not None
            filter_candidate = chunk_index in candidate_indices
            correct_type = bool(
                is_obligation
                and view is not None
                and view.obligation_type == clause.obligation_type
            )
            specific = bool(view is not None and view.obligation_type != "other")

            outcome = ClauseOutcome(
                document_id=document.id,
                label_id=clause.id,
                label_type=clause.obligation_type,
                chunk_index=chunk_index,
                span_overlap=round(span_overlap(clause.text, chunks[chunk_index].text), 4),
                filter_candidate=filter_candidate,
                extracted=view is not None,
                extracted_type=view.obligation_type if view is not None else None,
                correct_type=correct_type,
                specific_extraction=specific,
            )
            outcomes.append(outcome)

            if is_obligation:
                doc_obligations += 1
                per_type_counts[clause.obligation_type or "other"] += 1
                if correct_type:
                    doc_correct += 1
                    per_type_correct[clause.obligation_type or "other"] += 1
                confusion[f"{clause.obligation_type}->{outcome.extracted_type or 'none'}"] += 1
                if not filter_candidate:
                    filter_dropped.append(clause.id)

        # Any chunk with no label that produced a specific clause still counts
        # as a false positive (should not happen with this dataset; guard for
        # dataset edits).
        labelled_chunks = set(label_to_chunk.values())
        for index in extracted_indices:
            if index not in labelled_chunks and view_by_chunk[index].obligation_type != "other":
                extras_specific += 1

        documents.append(
            DocumentResult(
                document_id=document.id,
                title=document.title,
                fmt=document.fmt,
                clauses=len(document.clauses),
                obligations=doc_obligations,
                correct=doc_correct,
                candidates=len(candidate_indices),
                extractions=len(views),
            )
        )

    obligations = sum(1 for outcome in outcomes if outcome.is_obligation)
    negatives = len(outcomes) - obligations
    detected = sum(1 for outcome in outcomes if outcome.is_obligation and outcome.extracted)
    correct = sum(1 for outcome in outcomes if outcome.correct_type)
    # Precision only counts specific-type positives: `other` is the "not
    # clearly an obligation" bucket, so an `other` label can be a correct type
    # for recall but is not a positive for precision.
    specific_tp = sum(
        1
        for outcome in outcomes
        if outcome.correct_type and outcome.extracted_type not in (None, "other")
    )
    specific_extractions_count = (
        sum(1 for outcome in outcomes if outcome.specific_extraction) + extras_specific
    )
    negative_specific = sum(
        1 for outcome in outcomes if not outcome.is_obligation and outcome.specific_extraction
    )
    false_positives = negative_specific + extras_specific
    true_negatives = negatives - negative_specific

    recall_typed = _rate(correct, obligations)
    precision = _rate(specific_tp, specific_extractions_count)
    f1 = _rate(2 * precision * recall_typed, precision + recall_typed)
    per_type = {
        type_: {
            "labels": float(per_type_counts[type_]),
            "correct": float(per_type_correct[type_]),
            "recall": round(_rate(per_type_correct[type_], per_type_counts[type_]), 4),
        }
        for type_ in OBLIGATION_TYPES
        if per_type_counts[type_]
    }

    metrics = Metrics(
        obligations=obligations,
        detected=detected,
        correct=correct,
        specific_extractions=specific_extractions_count,
        false_positives=false_positives,
        true_negatives=true_negatives,
        recall_detected=round(_rate(detected, obligations), 4),
        recall_typed=round(recall_typed, 4),
        precision=round(precision, 4),
        f1=round(f1, 4),
        fpr=round(_rate(false_positives, false_positives + true_negatives), 4),
        type_accuracy=round(_rate(correct, detected), 4),
        filter_recall=round(
            _rate(
                sum(1 for o in outcomes if o.is_obligation and o.filter_candidate),
                obligations,
            ),
            4,
        ),
        filter_negative_pass=round(
            _rate(
                sum(1 for o in outcomes if not o.is_obligation and o.filter_candidate),
                negatives,
            ),
            4,
        ),
        per_type=per_type,
        confusion=dict(sorted(confusion.items())),
    )

    provider_name, model = provider_label or _provider_name(provider)
    if min_signals is None:
        from app.core.config import get_settings

        effective_min_signals = get_settings().filter_min_signals
    else:
        effective_min_signals = min_signals
    return EvalRun(
        run_id=uuid.uuid4().hex,
        provider=provider_name,
        model=model,
        dataset_version=DATASET_VERSION,
        prompt_version=PROMPT_VERSION,
        min_signals=effective_min_signals,
        metrics=metrics,
        documents=documents,
        outcomes=outcomes,
        filter_dropped=filter_dropped,
        simulated=simulated,
    )


# ── deterministic simulated provider (harness self-test only) ───────────────


def _stable_bucket(value: str) -> int:
    """Deterministic 0–99 bucket from a label id (rust-independent)."""
    digest = hashlib.sha256(value.encode("utf-8")).hexdigest()
    return int(digest[:8], 16) % 100


class SimulatedProvider:
    """A fake model with a fixed, documented error profile.

    This is NOT an accuracy claim — it exists so the harness's precision /
    recall / FPR math and the DuckDB/report path can be exercised without an
    API key. Real numbers require `--provider groq` (or gemini).

    Profile (deterministic per label id):
    - obligations: 90% correct type, 5% wrong specific type, 5% `other`;
    - negatives: 90% `other`, 10% a wrong specific type (a false positive).
    """

    name = "simulated"
    model = "self-test"

    def __init__(self) -> None:
        label_by_norm = {
            normalize(clause.text): clause
            for document in DOCUMENTS
            for clause in document.clauses
        }
        # Longest first, so a clause is not shadowed by a shorter substring.
        self._labels = sorted(label_by_norm.items(), key=lambda item: -len(item[0]))

    def _match(self, prompt: str) -> ClauseLabel | None:
        norm_prompt = normalize(prompt)
        for norm_text, clause in self._labels:
            if norm_text in norm_prompt:
                return clause
        return None

    def complete_json(self, prompt: str, *, timeout: float) -> str:
        del timeout
        clause = self._match(prompt)
        if clause is None:
            return self._json("other", "This clause appears to be descriptive only.", 0.2, "")

        bucket = _stable_bucket(clause.id)
        if clause.obligation_type is None:
            if bucket < 90:
                type_ = "other"
                confidence = 0.2
            else:
                type_ = SPECIFIC_TYPES[bucket % len(SPECIFIC_TYPES)]
                confidence = 0.55
        elif bucket < 90:
            type_ = clause.obligation_type
            confidence = 0.86
        elif bucket < 95:
            if clause.obligation_type in SPECIFIC_TYPES:
                index = (SPECIFIC_TYPES.index(clause.obligation_type) + 1) % len(SPECIFIC_TYPES)
            else:
                index = bucket % len(SPECIFIC_TYPES)
            type_ = SPECIFIC_TYPES[index]
            confidence = 0.55
        else:
            type_ = "other"
            confidence = 0.25

        summary = (
            "This clause appears to require the party to act by the stated date."
            if type_ != "other"
            else "This clause appears to be descriptive or procedural rather than a dated obligation."
        )
        quote = clause.text[:80]
        return self._json(type_, summary, confidence, quote)

    @staticmethod
    def _json(type_: str, summary: str, confidence: float, quote: str) -> str:
        payload: dict[str, object] = {
            "obligation_type": type_,
            "plain_language_summary": summary,
            "key_dates": [],
            "responsible_party": None,
            "llm_confidence": confidence,
            "source_quote": quote or "not a clause",
        }
        return json.dumps(payload)


def validate_extraction_result(payload: str) -> ExtractionResult:
    """Small helper for tests: the simulated output must satisfy the schema."""
    return ExtractionResult.model_validate(json.loads(payload))
