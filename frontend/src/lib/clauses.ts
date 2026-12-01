/** Clause display helpers shared by the verification UI (Phase 18). */
import type { ClauseResponse, ClauseStatus, ObligationType } from "@/types/api";

/**
 * Composite-confidence cutoff for the low-confidence flag (Phase 18.1).
 *
 * Documented reasoning: a clause whose citation verified typically scores
 * ≥0.7 (0.25 citation + 0.25 signals + ~0.3–0.5 LLM); an unverified-citation
 * clause tops out near 0.5–0.6. Everything below this threshold is surfaced
 * for extra scrutiny — flagged and sorted to the top, never hidden (R-4).
 * Phase 31 may retune alongside the scoring weights.
 */
export const LOW_CONFIDENCE_THRESHOLD = 0.6;

export const TYPE_LABEL: Record<ObligationType, string> = {
  renewal: "Renewal",
  termination_notice: "Termination notice",
  payment_trigger: "Payment",
  evidence_compliance: "Evidence/compliance",
  other: "Other",
};

export const STATUS_LABEL: Record<ClauseStatus, string> = {
  pending: "Pending review",
  accepted: "Accepted",
  edited: "Edited & accepted",
  rejected: "Rejected",
};

export const STATUS_BADGE_CLASS: Record<ClauseStatus, string> = {
  pending: "bg-amber-100 text-amber-900",
  accepted: "bg-green-100 text-green-800",
  edited: "bg-blue-100 text-blue-800",
  rejected: "bg-red-100 text-red-800",
};

export function isDecided(clause: ClauseResponse): boolean {
  return clause.status !== "pending";
}

export function isLowConfidence(clause: ClauseResponse): boolean {
  return clause.confidence_score < LOW_CONFIDENCE_THRESHOLD;
}

/**
 * Review order (Phase 18.1): undecided clauses first, low-confidence ones
 * before high-confidence ones inside that group, then document order.
 * Decided clauses stay visible below (never hidden — R-4).
 */
export function sortClausesForReview(clauses: ClauseResponse[]): ClauseResponse[] {
  const documentOrder = (a: ClauseResponse, b: ClauseResponse): number =>
    (a.page_number ?? 0) - (b.page_number ?? 0) || a.char_start - b.char_start;

  return [...clauses].sort((a, b) => {
    const aDecided = isDecided(a) ? 1 : 0;
    const bDecided = isDecided(b) ? 1 : 0;
    if (aDecided !== bDecided) return aDecided - bDecided;

    if (aDecided === 0) {
      const aLow = isLowConfidence(a) ? 0 : 1;
      const bLow = isLowConfidence(b) ? 0 : 1;
      if (aLow !== bLow) return aLow - bLow;
    }
    return documentOrder(a, b);
  });
}
