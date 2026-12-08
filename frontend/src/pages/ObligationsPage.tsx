/** Obligations list (Phase 19.2): verified obligations with filters and
 * citations. Rows link back to the source document with the exact clause
 * pre-selected (highlighted span in the review viewer).
 *
 * "Convert to task" opens the Phase 21 dialog (admins); members see the
 * action disabled because task creation is admin-only in v1.
 */
import { useState, type ReactNode } from "react";
import { Link } from "react-router-dom";
import { useQuery } from "@tanstack/react-query";
import { listObligations, type ObligationFilters } from "@/api/obligations";
import { listDocuments } from "@/api/documents";
import { errorMessage } from "@/api/client";
import type { ObligationResponse, ObligationType } from "@/types/api";
import { TYPE_LABEL } from "@/lib/clauses";
import { ConvertToTaskDialog } from "@/components/ConvertToTaskDialog";
import { EmptyState, ErrorState } from "@/components/ErrorState";
import { InlineSpinner } from "@/components/FullPageLoader";
import { useAuth } from "@/hooks/useAuth";

const TYPE_OPTIONS: ObligationType[] = [
  "renewal",
  "termination_notice",
  "payment_trigger",
  "evidence_compliance",
  "other",
];

export function sourceLink(documentId: string, clauseId: string | null): string {
  // The review page reads ?clauseId= to pre-select and highlight the span.
  return clauseId ? `/documents/${documentId}?clauseId=${clauseId}` : `/documents/${documentId}`;
}

export default function ObligationsPage(): ReactNode {
  const { user } = useAuth();
  const isAdmin = user?.role === "admin";
  const [filters, setFilters] = useState<ObligationFilters>({});
  const [converting, setConverting] = useState<ObligationResponse | null>(null);

  const documents = useQuery({ queryKey: ["documents"], queryFn: listDocuments });

  const obligations = useQuery({
    queryKey: ["obligations", filters],
    queryFn: () => listObligations(filters),
  });

  const update = (patch: Partial<ObligationFilters>) =>
    setFilters((current) => {
      const next = { ...current, ...patch };
      // Keep URL/query params tidy: drop empty values.
      (Object.keys(next) as Array<keyof ObligationFilters>).forEach((key) => {
        if (!next[key]) delete next[key];
      });
      return next;
    });

  const hasFilters = Object.keys(filters).length > 0;

  return (
    <div className="mx-auto max-w-5xl">
      <div className="mb-4 flex items-center justify-between">
        <div>
          <h1 className="text-2xl font-bold text-slate-900">Obligations</h1>
          <p className="text-xs text-slate-500">
            Verified obligations only — each one comes from a clause a human accepted or edited.
            Every row traces to its exact source span.
          </p>
        </div>
      </div>

      <div className="mb-4 flex flex-wrap items-end gap-3 rounded border border-slate-700 bg-navy p-3">
        <div>
          <label htmlFor="filter-document" className="mb-1 block text-xs font-medium text-slate-300">
            Document
          </label>
          <select
            id="filter-document"
            value={filters.documentId ?? ""}
            onChange={(e) => update({ documentId: e.target.value || undefined })}
            className="rounded border border-slate-300 bg-white px-2 py-1 text-sm"
          >
            <option value="">All documents</option>
            {(documents.data ?? []).map((doc) => (
              <option key={doc.id} value={doc.id}>
                {doc.filename}
              </option>
            ))}
          </select>
        </div>
        <div>
          <label htmlFor="filter-type" className="mb-1 block text-xs font-medium text-slate-300">
            Type
          </label>
          <select
            id="filter-type"
            value={filters.obligationType ?? ""}
            onChange={(e) =>
              update({ obligationType: (e.target.value || undefined) as ObligationType | undefined })
            }
            className="rounded border border-slate-300 bg-white px-2 py-1 text-sm"
          >
            <option value="">All types</option>
            {TYPE_OPTIONS.map((type) => (
              <option key={type} value={type}>
                {TYPE_LABEL[type]}
              </option>
            ))}
          </select>
        </div>
        <div>
          <label htmlFor="filter-from" className="mb-1 block text-xs font-medium text-slate-300">
            Verified from
          </label>
          <input
            id="filter-from"
            type="date"
            value={filters.verifiedFrom ?? ""}
            onChange={(e) => update({ verifiedFrom: e.target.value || undefined })}
            className="rounded border border-slate-300 bg-white px-2 py-1 text-sm"
          />
        </div>
        <div>
          <label htmlFor="filter-to" className="mb-1 block text-xs font-medium text-slate-300">
            Verified to
          </label>
          <input
            id="filter-to"
            type="date"
            value={filters.verifiedTo ?? ""}
            onChange={(e) => update({ verifiedTo: e.target.value || undefined })}
            className="rounded border border-slate-300 bg-white px-2 py-1 text-sm"
          />
        </div>
        {hasFilters && (
          <button
            type="button"
            onClick={() => setFilters({})}
            data-testid="clear-filters"
            className="rounded border border-slate-300 bg-white px-3 py-1 text-xs font-medium text-slate-700 hover:bg-slate-100"
          >
            Clear filters
          </button>
        )}
      </div>

      {obligations.isLoading ? (
        <InlineSpinner label="Loading obligations…" />
      ) : obligations.isError ? (
        <ErrorState
          message={errorMessage(obligations.error)}
          onRetry={() => void obligations.refetch()}
        />
      ) : (obligations.data ?? []).length === 0 ? (
        <EmptyState
          title="No obligations yet"
          hint="Accept or edit clauses in a document's review page — confirmed obligations appear here."
        />
      ) : (
        <table className="w-full rounded-lg border border-slate-200 text-left">
          <thead>
            <tr className="border-b border-slate-200 bg-navy text-xs uppercase tracking-wide text-slate-300">
              <th className="px-4 py-2">Obligation</th>
              <th className="px-4 py-2">Source</th>
              <th className="px-4 py-2">Verified</th>
              <th className="px-4 py-2 text-right">Actions</th>
            </tr>
          </thead>
          <tbody>
            {(obligations.data ?? []).map((obligation) => (
              <tr key={obligation.id} data-testid="obligation-row" className="border-b border-slate-100">
                <td className="px-4 py-3">
                  <span className="mb-1 inline-block rounded bg-slate-100 px-2 py-0.5 text-xs font-medium text-slate-700">
                    {TYPE_LABEL[obligation.obligation_type] ?? obligation.obligation_type}
                  </span>
                  <p className="text-sm text-slate-800">{obligation.description}</p>
                </td>
                <td className="px-4 py-3 text-xs text-slate-600">
                  <Link
                    to={sourceLink(obligation.document_id, obligation.extracted_clause_id)}
                    className="font-medium text-slate-800 underline"
                    data-testid={`source-link-${obligation.id}`}
                  >
                    {obligation.document_filename}
                  </Link>
                  <div className="font-mono text-[11px]">
                    {obligation.citation_page !== null
                      ? `p. ${obligation.citation_page} · chars ${obligation.citation_offset_start}–${obligation.citation_offset_end}`
                      : `chars ${obligation.citation_offset_start}–${obligation.citation_offset_end}`}
                  </div>
                </td>
                <td className="px-4 py-3 text-xs text-slate-500">
                  <time>{new Date(obligation.verified_at).toLocaleDateString()}</time>
                </td>
                <td className="px-4 py-3 text-right">
                  <Link
                    to={sourceLink(obligation.document_id, obligation.extracted_clause_id)}
                    className="rounded border border-slate-300 px-3 py-1.5 text-xs font-medium text-slate-700 hover:bg-slate-50"
                  >
                    View source
                  </Link>
                  <button
                    type="button"
                    disabled={!isAdmin}
                    title={isAdmin ? undefined : "Only an admin can create tasks"}
                    onClick={() => setConverting(obligation)}
                    data-testid={`convert-${obligation.id}`}
                    className={`ml-2 rounded border border-slate-300 px-3 py-1.5 text-xs font-medium ${
                      isAdmin ? "text-slate-700 hover:bg-slate-50" : "text-slate-500"
                    }`}
                  >
                    Convert to task
                  </button>
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      )}

      {converting && (
        <ConvertToTaskDialog obligation={converting} onClose={() => setConverting(null)} />
      )}
    </div>
  );
}
