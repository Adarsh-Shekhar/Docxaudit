/** Clause list with review progress (Phase 18.1/18.4).
 *
 * Ordering (Phase 18.1): undecided first, low-confidence before
 * high-confidence inside that group, then document order. Decided clauses
 * remain listed below with their status — nothing is ever hidden (R-4).
 */
import { useMemo, type ReactNode } from "react";
import type { ClauseResponse, ClauseUpdateRequest, ReviewProgress } from "@/types/api";
import { sortClausesForReview } from "@/lib/clauses";
import ClauseCard from "@/components/ClauseCard";

interface ClauseListProps {
  clauses: ClauseResponse[];
  progress: ReviewProgress;
  selectedClauseId: string | null;
  canDecide: boolean;
  decidingClauseId: string | null;
  onSelect: (clauseId: string) => void;
  onDecide: (clauseId: string, decision: ClauseUpdateRequest) => void;
}

/** "6 of 9 clauses reviewed" bar (FR-2.5 / Phase 18.4). */
export function ReviewProgressBar({ progress }: { progress: ReviewProgress }): ReactNode {
  const percent = progress.total > 0 ? Math.round((progress.reviewed / progress.total) * 100) : 0;
  return (
    <div data-testid="review-progress" className="mb-1">
      <div className="mb-1 flex items-center justify-between text-xs text-slate-600">
        <span>
          <strong className="font-mono font-semibold text-slate-800">{progress.reviewed}</strong> of{" "}
          {progress.total} clauses reviewed
        </span>
        <span className="font-mono">{percent}%</span>
      </div>
      <div
        role="progressbar"
        aria-label="Clause review progress"
        aria-valuenow={progress.reviewed}
        aria-valuemin={0}
        aria-valuemax={progress.total}
        className="h-2 w-full overflow-hidden rounded bg-slate-200"
      >
        <div
          data-testid="review-progress-bar"
          className="h-full bg-brass-500 transition-all"
          style={{ width: `${percent}%` }}
        />
      </div>
    </div>
  );
}

export default function ClauseList({
  clauses,
  progress,
  selectedClauseId,
  canDecide,
  decidingClauseId,
  onSelect,
  onDecide,
}: ClauseListProps): ReactNode {
  const ordered = useMemo(() => sortClausesForReview(clauses), [clauses]);

  return (
    <div className="flex flex-col gap-2">
      <ReviewProgressBar progress={progress} />
      {ordered.map((clause) => (
        <ClauseCard
          key={clause.id}
          clause={clause}
          selected={clause.id === selectedClauseId}
          canDecide={canDecide}
          deciding={decidingClauseId === clause.id}
          onSelect={() => onSelect(clause.id)}
          onDecide={(decision) => onDecide(clause.id, decision)}
        />
      ))}
    </div>
  );
}
