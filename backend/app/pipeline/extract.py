"""LLM extraction (Phase 10) — provider-agnostic interface, API-only.

`extract_clause(chunk_text, signals) -> ExtractionResult` behind a single
interface; provider selected via `LLM_PROVIDER` (groq | gemini). No local
LLM exists in this project (plan decision 2026-11-03).

Every call site gets: timeout (30s), typed failure (`ExtractionFailedError`),
retry with backoff on 429/5xx/timeout, and rate-limit awareness (C-5).
Prompts are versioned template files (rules Part B).
"""
from __future__ import annotations

import json
import re
import time
from pathlib import Path
from typing import Any, Protocol

from pydantic import BaseModel, ConfigDict, Field, ValidationError

from app.core.config import get_settings

_PROMPTS_DIR = Path(__file__).resolve().parent / "prompts"
_TIMEOUT_SECONDS = 30.0
_MAX_RETRIES = 3
_BACKOFF_BASE_SECONDS = 1.0
_RETRYABLE_STATUS = {429, 500, 502, 503, 504}


class ExtractionFailedError(Exception):
    """Raised when the LLM call ultimately fails (after retries) or returns
    unparseable output. The document is marked failed, never crashed (TRD §6)."""


class ExtractionResult(BaseModel):
    """Structured extraction output (Phase 10.1)."""

    model_config = ConfigDict(extra="forbid")

    obligation_type: str  # validated against ObligationType values upstream
    plain_language_summary: str
    key_dates: list[dict[str, str | None]] = Field(default_factory=list)
    responsible_party: str | None = None
    llm_confidence: float = Field(ge=0.0, le=1.0)
    source_quote: str
    raw_llm_output: str = ""  # debugging only; NEVER logged in full (R-3)


class LLMProvider(Protocol):
    """Minimal provider contract used by `extract_clause`."""

    def complete_json(self, prompt: str, *, timeout: float) -> str:
        """Return the model's raw JSON string; raise RuntimeError on failure."""
        ...


# ── provider implementations ─────────────────────────────────────────────────

class GroqProvider:
    """Groq (Llama 3.3 70B) primary (Phase 10.3)."""

    def __init__(self) -> None:
        settings = get_settings()
        if not settings.groq_api_key:
            msg = "GROQ_API_KEY not configured"
            raise ExtractionFailedError(msg)
        from groq import Groq

        self._client = Groq(api_key=settings.groq_api_key)
        self._model = settings.groq_model

    def complete_json(self, prompt: str, *, timeout: float) -> str:
        try:
            response = self._client.chat.completions.create(
                model=self._model,
                messages=[{"role": "user", "content": prompt}],
                temperature=0.1,
                max_tokens=1024,
                response_format={"type": "json_object"},
                timeout=timeout,
            )
        except Exception as exc:  # SDK raises heterogeneous errors
            status_code = getattr(exc, "status_code", None)
            if status_code in _RETRYABLE_STATUS or status_code is None:
                raise _RetryableError(str(exc)) from exc
            raise ExtractionFailedError(str(exc)) from exc
        return response.choices[0].message.content or ""


class _RetryableError(Exception):
    """Internal marker for transient provider errors."""


class GeminiProvider:
    """Gemini Flash free tier fallback (Phase 10.4)."""

    def __init__(self) -> None:
        settings = get_settings()
        if not settings.gemini_api_key:
            msg = "GEMINI_API_KEY not configured"
            raise ExtractionFailedError(msg)
        from google import genai

        # These models are only published on the v1beta API surface; the SDK
        # defaults to v1, which 404s on them (verified against the live API).
        self._client = genai.Client(
            api_key=settings.gemini_api_key,
            http_options={"api_version": "v1beta"},
        )
        self._model = settings.gemini_model

    def complete_json(self, prompt: str, *, timeout: float) -> str:
        try:
            response = self._client.models.generate_content(
                model=self._model,
                contents=prompt,
                config={"response_mime_type": "application/json"},
            )
        except Exception as exc:
            raise _RetryableError(str(exc)) from exc
        return response.text or ""


class MockProvider:
    """Deterministic provider for unit tests (Phase 10.9) — never for prod."""

    def __init__(self, response: str) -> None:
        self._response = response
        self.calls = 0

    def complete_json(self, prompt: str, *, timeout: float) -> str:
        self.calls += 1
        return self._response


_PROMPT_CHUNK_RE = re.compile(r'Contract clause:\s*"""(?P<chunk>.*?)"""', re.DOTALL)


def _prompt_chunk_text(prompt: str) -> str:
    """Recover the clause body from the rendered prompt (mock providers)."""
    match = _PROMPT_CHUNK_RE.search(prompt)
    return match.group("chunk") if match else prompt


class DeterministicKeywordProvider:
    """Key-free provider for local E2E runs (`LLM_PROVIDER=mock`).

    It applies fixed keyword rules to the clause in the prompt and always
    returns schema-valid JSON with a quote copied verbatim from the clause, so
    citation verification succeeds deterministically. It never touches the
    network and is NOT a model or an accuracy benchmark — the Phase 31
    `simulated` provider is the separate harness self-test. Use only for
    local development and Playwright runs where an API key is unavailable.
    """

    name = "mock"
    model = "deterministic-keywords-v1"

    # Rule order matters: "insurance ... renewed annually" is evidence, not a
    # renewal duty, so evidence/payment/termination are checked first.
    _RULES: tuple[tuple[tuple[str, ...], str], ...] = (
        (
            (
                "insurance",
                "certificate",
                "attestation",
                "soc 2",
                "audit report",
                "compliance report",
            ),
            "evidence_compliance",
        ),
        (
            ("invoice", "payment", "shall pay", "fee", "retainer", "reimburse"),
            "payment_trigger",
        ),
        (("terminate", "termination", "cancel"), "termination_notice"),
        (("renew", "renewal", "extension"), "renewal"),
        (
            ("notice", "report", "deliver", "provide", "maintain", "submit", "comply"),
            "evidence_compliance",
        ),
    )

    def _classify(self, text: str) -> str:
        lowered = " ".join(text.split()).lower()
        for keywords, obligation_type in self._RULES:
            if any(keyword in lowered for keyword in keywords):
                return obligation_type
        return "other"

    def complete_json(self, prompt: str, *, timeout: float) -> str:
        del timeout
        chunk = _prompt_chunk_text(prompt)
        obligation_type = self._classify(chunk)
        if obligation_type == "other":
            summary = (
                "This clause appears to be descriptive or procedural rather than an "
                "obligation with a deadline."
            )
            confidence = 0.2
        else:
            readable = obligation_type.replace("_", " ")
            summary = f"This clause appears to require action related to {readable} by the stated date."
            confidence = 0.8
        payload: dict[str, object] = {
            "obligation_type": obligation_type,
            "plain_language_summary": summary,
            "key_dates": [],
            "responsible_party": "the party named in the clause",
            "llm_confidence": confidence,
            "source_quote": chunk.strip()[:120],
        }
        return json.dumps(payload)


# ── interface ────────────────────────────────────────────────────────────────

_PROVIDERS: dict[str, type] = {
    "groq": GroqProvider,
    "gemini": GeminiProvider,
    # Key-free deterministic provider for local E2E runs only.
    "mock": DeterministicKeywordProvider,
}


def _get_provider(name: str | None = None, *, mock_response: str | None = None) -> Any:
    """Instantiate the configured provider; `mock_response` forces MockProvider."""
    if mock_response is not None:
        return MockProvider(mock_response)
    provider_name = (name or get_settings().llm_provider).lower()
    cls = _PROVIDERS.get(provider_name)
    if cls is None:
        msg = f"Unknown LLM_PROVIDER {provider_name!r} (supported: groq, gemini, mock)"
        raise ExtractionFailedError(msg)
    return cls()


def _load_prompt_template() -> str:
    template = _PROMPTS_DIR / "extract_clause_v1.txt"
    return template.read_text(encoding="utf-8")


def _render_prompt(chunk_text: str, signals_text: str) -> str:
    return (
        _load_prompt_template()
        .replace("{{chunk_text}}", chunk_text)
        .replace("{{signals}}", signals_text or "(none)")
    )


def _strip_fences(raw: str) -> str:
    """Tolerate stray markdown fences some models add."""
    match = re.search(r"\{.*\}", raw, re.DOTALL)
    return match.group(0) if match else raw


def _call_with_retries(provider: Any, prompt: str) -> str:
    """Retry 429/5xx/timeout with exponential backoff (Phase 10.7).

    Rate-limit awareness (Phase 10.8): backoff starts at 1s and doubles;
    Groq free tier is ~30 req/min — callers also serialize per document.
    """
    last_error: Exception | None = None
    for attempt in range(_MAX_RETRIES):
        try:
            return provider.complete_json(prompt, timeout=_TIMEOUT_SECONDS)
        except _RetryableError as exc:
            last_error = exc
            if attempt < _MAX_RETRIES - 1:
                time.sleep(_BACKOFF_BASE_SECONDS * (2**attempt))
        except ExtractionFailedError:
            raise
        except Exception as exc:  # unexpected → retryable in tests? no: fail fast
            msg = f"Unexpected provider error: {exc}"
            raise ExtractionFailedError(msg) from exc
    msg = f"LLM call failed after {_MAX_RETRIES} attempts: {last_error}"
    raise ExtractionFailedError(msg)


def extract_clause(
    chunk_text: str,
    signals_text: str = "",
    *,
    provider: Any = None,
) -> ExtractionResult:
    """Provider-agnostic interface (Phase 10.2). Raises ExtractionFailedError
    on persistent failure — callers mark the document failed, never crash."""
    prompt = _render_prompt(chunk_text, signals_text)
    chosen = provider if provider is not None else _get_provider()
    raw = _call_with_retries(chosen, prompt)

    try:
        data = json.loads(_strip_fences(raw))
    except json.JSONDecodeError as exc:
        msg = f"LLM returned unparseable JSON (len={len(raw)})"
        raise ExtractionFailedError(msg) from exc

    try:
        result = ExtractionResult.model_validate(data)
    except ValidationError as exc:
        msg = "LLM output missing required fields"
        raise ExtractionFailedError(msg) from exc
    result.raw_llm_output = raw
    return result

