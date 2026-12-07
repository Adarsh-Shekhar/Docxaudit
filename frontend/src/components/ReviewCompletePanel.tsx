/** "Document fully reviewed" checkpoint (Phase 18.5, PRD §10 risk
 * mitigation): when every clause is decided, show what was confirmed and
 * require a conscious acknowledgment — gaps become a human call, not a
 * silent one.
 *
 * v1 note (documented): the acknowledgment itself is stored per-browser
 * (localStorage) — each individual decision is already in the server audit
 * trail; a server-side sign-off record is a later-phase concern.
 */
import type { ReactNode } from "react";
import type { ClauseResponse } from "@/types/api";
import { STATUS_LABEL, TYPE_LABEL } from "@/lib/clauses";

interface ReviewCompletePanelProps {
  clauses: ClauseResponse[];
  acknowledgedAt: string | null;
  onAcknowledge: () => void;
}

export default function ReviewCompletePanel({
  clauses,
  acknowledgedAt,
  onAcknowledge,
}: ReviewCompletePanelProps): ReactNode {
  const confirmed = clauses.filter(
    (clause) => clause.status === "accepted" || clause.status === "edited",
  );
  const rejected = clauses.filter((clause) => clause.status === "rejected");

  return (
    <section
      data-testid="review-complete-panel"
      className="mb-4 rounded-lg border border-green-300 bg-green-50 p-4"
    >
      <h2 className="mb-1 text-sm font-semibold text-green-900">
        All {clauses.length} clauses reviewed
      </h2>
      <p className="mb-3 text-xs text-green-800">
        {confirmed.length} obligation{confirmed.length === 1 ? "" : "s"} confirmed ·{" "}
        {rejected.length} excluded. Review the confirmed list below against the source text.
      </p>

      {confirmed.length > 0 && (
        <ul className="mb-3 space-y-1" data-testid="confirmed-obligations">
          {confirmed.map((clause) => (
            <li key={clause.id} className="rounded border border-green-200 bg-white p-2 text-xs">
              <span className="mr-2 rounded bg-green-100 px-1.5 py-0.5 font-medium text-green-800">
                {TYPE_LABEL[clause.obligation_type] ?? clause.obligation_type}
              </span>
              <span className="text-slate-700">{clause.plain_language_text}</span>
              <span className="ml-2 text-slate-500">({STATUS_LABEL[clause.status]})</span>
            </li>
          ))}
        </ul>
      )}

      {acknowledgedAt ? (
        <p data-testid="review-acknowledged" className="text-xs font-medium text-green-900">
          ✓ You acknowledged this review on {new Date(acknowledgedAt).toLocaleString()}.
        </p>
      ) : (
        <div>
          <p className="mb-2 text-xs text-green-900">
            Acknowledging records that a human checked each confirmed obligation against the
            source text. This is not legal advice.
          </p>
          <button
            type="button"
            onClick={onAcknowledge}
            data-testid="acknowledge-review"
            className="rounded bg-green-800 px-4 py-2 text-sm font-medium text-white hover:bg-green-700"
          >
            I have reviewed this document
          </button>
        </div>
      )}
    </section>
  );
}
