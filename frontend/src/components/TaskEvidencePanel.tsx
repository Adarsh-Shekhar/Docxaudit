/** Evidence panel (Phase 22.4): upload proof of completion, list attachments,
 * download, and delete (uploader or admin). Members may upload — this is the
 * write path FR-5.1 grants them. */
import { useRef, useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import {
  deleteEvidence,
  downloadEvidence,
  formatBytes,
  listEvidence,
  saveEvidenceFile,
  uploadEvidence,
} from "@/api/evidence";
import { errorMessage } from "@/api/client";
import { useAuth } from "@/hooks/useAuth";
import { EmptyState, ErrorState } from "@/components/ErrorState";
import { InlineSpinner } from "@/components/FullPageLoader";

export function TaskEvidencePanel({ taskId }: { taskId: string }) {
  const { user } = useAuth();
  const queryClient = useQueryClient();
  const inputRef = useRef<HTMLInputElement>(null);
  const [file, setFile] = useState<File | null>(null);

  const evidence = useQuery({
    queryKey: ["evidence", taskId],
    queryFn: () => listEvidence(taskId),
  });

  const upload = useMutation({
    mutationFn: (selected: File) => uploadEvidence(taskId, selected),
    onSuccess: () => {
      setFile(null);
      if (inputRef.current) inputRef.current.value = "";
      void queryClient.invalidateQueries({ queryKey: ["evidence", taskId] });
      void queryClient.invalidateQueries({ queryKey: ["task-audit", taskId] });
    },
  });

  const remove = useMutation({
    mutationFn: (evidenceId: string) => deleteEvidence(evidenceId),
    onSuccess: () => {
      void queryClient.invalidateQueries({ queryKey: ["evidence", taskId] });
      void queryClient.invalidateQueries({ queryKey: ["task-audit", taskId] });
    },
  });

  const download = useMutation({
    mutationFn: (evidenceId: string) => downloadEvidence(evidenceId),
    onSuccess: saveEvidenceFile,
  });

  const canDelete = (uploadedBy: string) => user?.role === "admin" || user?.id === uploadedBy;

  return (
    <section
      data-testid="evidence-panel"
      className="mb-4 rounded border border-slate-200 p-4"
    >
      <h2 className="mb-1 text-sm font-semibold text-slate-800">Evidence</h2>
      <p className="mb-3 text-xs text-slate-500">
        Attach proof of completion (PDF, DOCX, PNG/JPEG, or text; up to 10 MB).
      </p>

      <div className="mb-4 flex flex-wrap items-center gap-2">
        <input
          ref={inputRef}
          type="file"
          data-testid="evidence-input"
          aria-label="Evidence file"
          accept=".pdf,.docx,.png,.jpg,.jpeg,.txt"
          onChange={(e) => setFile(e.target.files?.[0] ?? null)}
          className="text-xs"
        />
        <button
          type="button"
          disabled={!file || upload.isPending}
          onClick={() => file && upload.mutate(file)}
          data-testid="evidence-upload"
          className="rounded bg-brass-500 px-3 py-1.5 text-xs font-medium text-slate-900 hover:bg-brass-400 disabled:opacity-50"
        >
          {upload.isPending ? "Uploading…" : "Upload evidence"}
        </button>
        {upload.isError && (
          <span role="alert" className="text-xs text-red-700">
            {errorMessage(upload.error)}
          </span>
        )}
      </div>

      {evidence.isLoading ? (
        <InlineSpinner label="Loading evidence…" />
      ) : evidence.isError ? (
        <ErrorState
          message={errorMessage(evidence.error)}
          onRetry={() => void evidence.refetch()}
        />
      ) : (evidence.data ?? []).length === 0 ? (
        <EmptyState title="No evidence attached yet" />
      ) : (
        <ul className="divide-y divide-slate-100" data-testid="evidence-list">
          {(evidence.data ?? []).map((item) => (
            <li key={item.id} className="flex flex-wrap items-center gap-2 py-2">
              <div className="min-w-0 flex-1">
                <p className="truncate text-sm text-slate-800">{item.filename}</p>
                <p className="text-xs text-slate-500">
                  <span className="font-mono">{formatBytes(item.size_bytes)}</span> · {item.uploaded_by_email} ·{" "}
                  {new Date(item.uploaded_at).toLocaleDateString()}
                </p>
              </div>
              <button
                type="button"
                onClick={() => download.mutate(item.id)}
                disabled={download.isPending}
                data-testid={`evidence-download-${item.id}`}
                className="rounded border border-slate-300 px-3 py-1 text-xs font-medium text-slate-700 hover:bg-slate-50 disabled:opacity-50"
              >
                Download
              </button>
              {canDelete(item.uploaded_by) && (
                <button
                  type="button"
                  onClick={() => remove.mutate(item.id)}
                  disabled={remove.isPending}
                  data-testid={`evidence-delete-${item.id}`}
                  className="rounded border border-red-200 px-3 py-1 text-xs font-medium text-red-700 hover:bg-red-50 disabled:opacity-50"
                >
                  Delete
                </button>
              )}
            </li>
          ))}
        </ul>
      )}

      {remove.isError && (
        <p role="alert" className="mt-2 text-xs text-red-700">
          {errorMessage(remove.error)}
        </p>
      )}
      {download.isError && (
        <p role="alert" className="mt-2 text-xs text-red-700">
          {errorMessage(download.error)}
        </p>
      )}
    </section>
  );
}
