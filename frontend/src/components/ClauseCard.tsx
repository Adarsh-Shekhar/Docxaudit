/** Clause card (Phase 18.1/18.2): type badge, plain-language summary,
 * confidence indicator, status, and the Accept/Edit/Reject actions.
 *
 * R-4: low confidence changes DISPLAY (flag here, sort-to-top in
 * `ClauseList`), never visibility — every extracted clause stays on screen.
 */
import { useState, type ReactNode } from "react";
import type {
  ClauseResponse,
  ClauseUpdateRequest,
  ObligationType,
} from "@/types/api";
import {
  STATUS_BADGE_CLASS,
  STATUS_LABEL,
  TYPE_LABEL,
  isDecided,
  isLowConfidence,
} from "@/lib/clauses";

interface ClauseCardProps {
  clause: ClauseResponse;
  selected: boolean;
  /** False for members — v1 has no verifier role, so only admins decide. */
  canDecide: boolean;
  /** True while this card's decision is in flight. */
  deciding: boolean;
  onSelect: () => void;
  onDecide: (decision: ClauseUpdateRequest) => void;
}

const OBLIGATION_TYPES: ObligationType[] = [
  "renewal",
  "termination_notice",
  "payment_trigger",
  "evidence_compliance",
  "other",
];

export default function ClauseCard({
  clause,
  selected,
  canDecide,
  deciding,
  onSelect,
  onDecide,
}: ClauseCardProps): ReactNode {
  const decided = isDecided(clause);
  const lowConfidence = isLowConfidence(clause);

  const [editing, setEditing] = useState(false);
  const [confirmingReject, setConfirmingReject] = useState(false);
  const [draftText, setDraftText] = useState(clause.plain_language_text);
  const [draftType, setDraftType] = useState<ObligationType>(clause.obligation_type);

  const startEditing = () => {
    setDraftText(clause.plain_language_text);
    setDraftType(clause.obligation_type);
    setEditing(true);
    setConfirmingReject(false);
  };

  const trimmed = draftText.trim();
  const changed =
    trimmed.length > 0 &&
    (trimmed !== clause.plain_language_text || draftType !== clause.obligation_type);

  const submitEdit = () => {
    if (!changed) return;
    const decision: ClauseUpdateRequest = { action: "edit" };
    if (trimmed !== clause.plain_language_text) decision.plain_language_text = trimmed;
    if (draftType !== clause.obligation_type) decision.obligation_type = draftType;
    setEditing(false);
    onDecide(decision);
  };

  return (
    <div
      data-testid={`clause-card-${clause.id}`}
      data-selected={selected}
      data-status={clause.status}
      onClick={onSelect}
      className={`w-full rounded border p-3 text-left transition-colors ${
        selected ? "border-slate-500 bg-slate-50" : "border-slate-200 hover:bg-slate-50"
      } ${lowConfidence && !decided ? "border-l-4 border-l-amber-500" : ""}`}
    >
      <div className="mb-1 flex flex-wrap items-center gap-2">
        <span className="rounded bg-slate-100 px-2 py-0.5 text-xs font-medium text-slate-700">
          {TYPE_LABEL[clause.obligation_type] ?? clause.obligation_type}
        </span>
        {lowConfidence && (
          <span
            data-testid={`low-confidence-${clause.id}`}
            className="rounded bg-amber-100 px-2 py-0.5 text-xs font-semibold text-amber-900"
            title="The automated confidence score is low — read the source text closely."
          >
            ⚠ Low confidence · {Math.round(clause.confidence_score * 100)}%
          </span>
        )}
        {decided && (
          <span
            data-testid={`clause-status-${clause.id}`}
            className={`rounded px-2 py-0.5 text-xs font-medium ${STATUS_BADGE_CLASS[clause.status]}`}
          >
            {STATUS_LABEL[clause.status]}
          </span>
        )}
        <span className="ml-auto flex items-center gap-2">
          <button
            type="button"
            onClick={(event) => {
              event.stopPropagation();
              onSelect();
            }}
            aria-pressed={selected}
            data-testid={`select-${clause.id}`}
            className="text-xs font-medium text-slate-600 underline hover:text-slate-900"
          >
            Show source
          </button>
          <span className="font-mono text-xs text-slate-500">
            {clause.page_number !== null ? `p. ${clause.page_number}` : "§ text"}
          </span>
        </span>
      </div>

      {editing && !decided ? (
        <div className="space-y-2" data-testid={`edit-form-${clause.id}`}>
          <div>
            <label
              htmlFor={`edit-text-${clause.id}`}
              className="mb-1 block text-xs font-medium text-slate-600"
            >
              Plain-language summary
            </label>
            <textarea
              id={`edit-text-${clause.id}`}
              value={draftText}
              onChange={(e) => setDraftText(e.target.value)}
              rows={3}
              className="w-full rounded border border-slate-300 px-2 py-1 text-sm focus:border-slate-500 focus:outline-none"
            />
          </div>
          <div>
            <label
              htmlFor={`edit-type-${clause.id}`}
              className="mb-1 block text-xs font-medium text-slate-600"
            >
              Obligation type
            </label>
            <select
              id={`edit-type-${clause.id}`}
              value={draftType}
              onChange={(e) => setDraftType(e.target.value as ObligationType)}
              className="w-full rounded border border-slate-300 px-2 py-1 text-sm focus:border-slate-500 focus:outline-none"
            >
              {OBLIGATION_TYPES.map((type) => (
                <option key={type} value={type}>
                  {TYPE_LABEL[type]}
                </option>
              ))}
            </select>
          </div>
          <div className="flex gap-2">
            <button
              type="button"
              onClick={submitEdit}
              disabled={!changed || deciding}
              data-testid={`save-edit-${clause.id}`}
              className="rounded bg-brass-500 px-3 py-1 text-xs font-medium text-slate-900 hover:bg-brass-400 disabled:opacity-50"
            >
              {deciding ? "Saving…" : "Save correction"}
            </button>
            <button
              type="button"
              onClick={() => setEditing(false)}
              className="rounded border border-slate-300 px-3 py-1 text-xs text-slate-700 hover:bg-slate-100"
            >
              Cancel
            </button>
          </div>
        </div>
      ) : (
        <p className="text-sm text-slate-800">{clause.plain_language_text}</p>
      )}

      {canDecide && !decided && !editing && (
        <div className="mt-2 flex flex-wrap gap-2">
          <button
            type="button"
            onClick={() => onDecide({ action: "accept" })}
            disabled={deciding}
            data-testid={`accept-${clause.id}`}
            className="rounded border border-green-300 bg-green-50 px-3 py-1 text-xs font-medium text-green-800 hover:bg-green-100 disabled:opacity-50"
          >
            {deciding ? "Applying…" : "Accept"}
          </button>
          <button
            type="button"
            onClick={startEditing}
            disabled={deciding}
            data-testid={`edit-${clause.id}`}
            className="rounded border border-slate-300 px-3 py-1 text-xs font-medium text-slate-700 hover:bg-slate-100 disabled:opacity-50"
          >
            Edit
          </button>
          <button
            type="button"
            onClick={() => setConfirmingReject(true)}
            disabled={deciding}
            data-testid={`reject-${clause.id}`}
            className="rounded border border-red-300 px-3 py-1 text-xs font-medium text-red-700 hover:bg-red-50 disabled:opacity-50"
          >
            Reject
          </button>
        </div>
      )}

      {confirmingReject && !decided && (
        <div
          role="alertdialog"
          aria-label="Confirm rejection"
          data-testid={`confirm-reject-${clause.id}`}
          className="mt-2 rounded border border-red-200 bg-red-50 p-2 text-xs text-red-900"
        >
          <p className="mb-2">
            Reject this clause? It will not become an obligation. Rejected clauses stay visible
            here with their source text for the record.
          </p>
          <div className="flex gap-2">
            <button
              type="button"
              onClick={() => {
                setConfirmingReject(false);
                onDecide({ action: "reject" });
              }}
              disabled={deciding}
              data-testid={`confirm-reject-button-${clause.id}`}
              className="rounded bg-red-700 px-3 py-1 text-xs font-medium text-white hover:bg-red-600 disabled:opacity-50"
            >
              Yes, reject
            </button>
            <button
              type="button"
              onClick={() => setConfirmingReject(false)}
              className="rounded border border-red-300 bg-white px-3 py-1 text-xs text-red-700 hover:bg-red-100"
            >
              Cancel
            </button>
          </div>
        </div>
      )}
    </div>
  );
}
