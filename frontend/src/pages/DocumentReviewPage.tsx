/** Document review page (Phases 17–18): two-pane verification workspace —
 * clause list with Accept/Edit/Reject + progress (Phase 18) beside the
 * document viewer (PDF highlight overlay or highlighted DOCX text, Phase 17).
 *
 * Alpha DoD: upload → extraction progress → review/verify each clause →
 * confirmed obligations listed with a conscious full-review acknowledgment.
 */
import { useState, type ReactNode } from "react";
import { Link, useParams, useSearchParams } from "react-router-dom";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { decideClause, getDocumentText, listClauses } from "@/api/documents";
import { fetchDocumentBytes } from "@/api/content";
import { errorMessage } from "@/api/client";
import { useAuth } from "@/hooks/useAuth";
import type { ClauseUpdateRequest } from "@/types/api";
import { EmptyState, ErrorState } from "@/components/ErrorState";
import { InlineSpinner } from "@/components/FullPageLoader";
import ClauseList from "@/components/ClauseList";
import ReviewCompletePanel from "@/components/ReviewCompletePanel";
import DocumentViewer from "@/components/DocumentViewer";
import TextViewer from "@/components/TextViewer";
import { TYPE_LABEL } from "@/lib/clauses";

interface DecideArgs {
  clauseId: string;
  decision: ClauseUpdateRequest;
}

export default function DocumentReviewPage(): ReactNode {
  const { documentId } = useParams<{ documentId: string }>();
  const { user } = useAuth();
  const queryClient = useQueryClient();
  // Deep link from the obligations list: ?clauseId=<id> pre-selects and
  // highlights the clause's source span (Phase 19.2 citation links).
  const [searchParams] = useSearchParams();
  const [selectedClauseId, setSelectedClauseId] = useState<string | null>(
    searchParams.get("clauseId"),
  );

  const canDecide = user?.role === "admin";

  const clauses = useQuery({
    queryKey: ["clauses", documentId],
    queryFn: () => listClauses(documentId!),
    enabled: documentId !== undefined,
  });

  const documentText = useQuery({
    queryKey: ["document-text", documentId],
    queryFn: () => getDocumentText(documentId!),
    enabled: documentId !== undefined,
  });

  const documentBytes = useQuery({
    queryKey: ["document-bytes", documentId],
    queryFn: () => fetchDocumentBytes(documentId!),
    enabled: documentId !== undefined,
    staleTime: Infinity,
  });

  // Phase 18.3: wire decisions to PATCH /clauses/{id}; refresh progress on
  // success — and on failure too, since a 409 means someone already decided
  // it and our copy is stale.
  const decide = useMutation({
    mutationFn: ({ clauseId, decision }: DecideArgs) => decideClause(clauseId, decision),
    onSettled: () => {
      void queryClient.invalidateQueries({ queryKey: ["clauses", documentId] });
    },
  });

  // Full-review acknowledgment (Phase 18.5) — per-browser, see component note.
  const ackKey = documentId ? `obt.review-ack.${documentId}` : null;
  const [ackSyncedKey, setAckSyncedKey] = useState<string | null>(null);
  const [acknowledgedAt, setAcknowledgedAt] = useState<string | null>(null);
  if (ackKey !== ackSyncedKey) {
    setAckSyncedKey(ackKey);
    setAcknowledgedAt(ackKey ? localStorage.getItem(ackKey) : null);
  }
  const acknowledge = () => {
    if (!ackKey) return;
    const now = new Date().toISOString();
    localStorage.setItem(ackKey, now);
    setAcknowledgedAt(now);
  };

  if (clauses.isLoading || documentText.isLoading) {
    return <InlineSpinner label="Loading review…" />;
  }
  if (clauses.isError) {
    return <ErrorState message={errorMessage(clauses.error)} onRetry={() => void clauses.refetch()} />;
  }
  if (documentText.isError) {
    return (
      <ErrorState message={errorMessage(documentText.error)} onRetry={() => void documentText.refetch()} />
    );
  }

  const isPdf = (documentText.data?.mime_type ?? "").endsWith("pdf");
  const clauseList = clauses.data?.clauses ?? [];
  const progress = clauses.data?.progress ?? { reviewed: 0, total: clauseList.length };
  const selectedClause = clauseList.find((c) => c.id === selectedClauseId) ?? null;
  const decidingClauseId = decide.isPending ? (decide.variables?.clauseId ?? null) : null;
  const fullyReviewed = progress.total > 0 && progress.reviewed === progress.total;

  return (
    <div className="mx-auto max-w-6xl">
      <div className="mb-3 flex items-center justify-between">
        <div>
          <h1 className="text-2xl font-bold text-slate-900">{documentText.data?.filename}</h1>
          <p className="text-xs text-slate-500">
            Click a clause to highlight its source span. Accept, correct, or reject each clause —
            nothing is confirmed without a human decision.
          </p>
        </div>
        <Link to="/documents" className="text-sm text-slate-600 underline">
          ← All documents
        </Link>
      </div>

      {/* R-1 / Phase 18.6: disclaimer adjacent to the extracted text itself,
          not only in the global banner. */}
      <p
        role="note"
        data-testid="review-disclaimer"
        className="mb-3 rounded border border-amber-200 bg-amber-50 px-3 py-1.5 text-xs text-amber-900"
      >
        ⚠️ Automated summaries — not legal advice. Each summary is descriptive; verify it against
        the highlighted source text before accepting.
      </p>

      {/* Screen-reader announcement for the selected clause (Phase 33.4):
          highlights move visually; this live region says what is selected. */}
      <p className="sr-only" aria-live="polite" data-testid="clause-announcement">
        {selectedClause
          ? `Selected clause: ${TYPE_LABEL[selectedClause.obligation_type] ?? selectedClause.obligation_type}, ${
              selectedClause.page_number !== null
                ? `page ${selectedClause.page_number}`
                : "text location"
            }. ${selectedClause.plain_language_text}`
          : ""}
      </p>

      {decide.isError && (
        <p
          role="alert"
          data-testid="decision-error"
          className="mb-3 rounded border border-red-200 bg-red-50 px-3 py-2 text-sm text-red-800"
        >
          {errorMessage(decide.error)}
        </p>
      )}

      {fullyReviewed && (
        <ReviewCompletePanel
          clauses={clauseList}
          acknowledgedAt={acknowledgedAt}
          onAcknowledge={acknowledge}
        />
      )}

      <div className="grid grid-cols-1 gap-4 lg:grid-cols-[380px_1fr]">
        <aside
          role="region"
          aria-label="Clause review list, scrollable"
          tabIndex={0}
          className="flex max-h-[75vh] flex-col gap-2 overflow-auto pr-1"
        >
          {clauseList.length === 0 ? (
            <EmptyState
              title="No clauses extracted yet"
              hint="Run extraction from the Documents page."
            />
          ) : (
            <>
              {!canDecide && (
                <p
                  data-testid="read-only-note"
                  className="rounded border border-slate-200 bg-slate-50 px-3 py-2 text-xs text-slate-600"
                >
                  Read-only: only an admin can accept, edit, or reject clauses. You can still open
                  each clause to review its source text.
                </p>
              )}
              <ClauseList
                clauses={clauseList}
                progress={progress}
                selectedClauseId={selectedClauseId}
                canDecide={canDecide}
                decidingClauseId={decidingClauseId}
                onSelect={setSelectedClauseId}
                onDecide={(clauseId, decision) => decide.mutate({ clauseId, decision })}
              />
            </>
          )}
        </aside>

        <section className="rounded border border-slate-700 bg-slate-900 p-3">
          {isPdf ? (
            documentBytes.data ? (
              <DocumentViewer
                fileData={documentBytes.data}
                clauses={clauseList}
                selectedClause={selectedClause}
                onSelectClause={(clause) => setSelectedClauseId(clause.id)}
              />
            ) : documentBytes.isError ? (
              <ErrorState
                message={errorMessage(documentBytes.error)}
                onRetry={() => void documentBytes.refetch()}
              />
            ) : (
              <InlineSpinner label="Loading document…" className="text-slate-300" />
            )
          ) : (
            <TextViewer
              text={documentText.data?.text ?? ""}
              clauses={clauseList}
              selectedClause={selectedClause}
              onSelectClause={(clause) => setSelectedClauseId(clause.id)}
            />
          )}
        </section>
      </div>
    </div>
  );
}
