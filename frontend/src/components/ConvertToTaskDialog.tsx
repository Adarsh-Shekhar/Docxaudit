/** "Convert to task" dialog (Phase 21.2): pre-fills the title from the
 * verified obligation, lets the admin pick owner/due date/recurrence, then
 * lands on the new task's detail page. */
import { useId, useState, type FormEvent } from "react";
import { useNavigate } from "react-router-dom";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { createTask, RECURRENCE_OPTIONS } from "@/api/tasks";
import { listUsers } from "@/api/users";
import { errorMessage } from "@/api/client";
import type { ObligationResponse, RecurrenceRule } from "@/types/api";
import { useAuth } from "@/hooks/useAuth";

interface ConvertToTaskDialogProps {
  obligation: ObligationResponse;
  onClose: () => void;
}

export function ConvertToTaskDialog({ obligation, onClose }: ConvertToTaskDialogProps) {
  const { user } = useAuth();
  const navigate = useNavigate();
  const queryClient = useQueryClient();
  const titleId = useId();

  const members = useQuery({ queryKey: ["users"], queryFn: listUsers });

  const [title, setTitle] = useState(obligation.description.slice(0, 255));
  const [dueDate, setDueDate] = useState("");
  const [recurrence, setRecurrence] = useState<RecurrenceRule>("none");
  const [ownerId, setOwnerId] = useState(user?.id ?? "");

  // Default to the signed-in admin once the member list arrives.
  const effectiveOwnerId =
    ownerId || members.data?.find((m) => m.id === user?.id)?.id || members.data?.[0]?.id || "";

  const mutation = useMutation({
    mutationFn: () =>
      createTask({
        obligation_id: obligation.id,
        title: title.trim(),
        due_date: dueDate || null,
        recurrence_rule: recurrence,
        owner_id: effectiveOwnerId,
      }),
    onSuccess: (task) => {
      void queryClient.invalidateQueries({ queryKey: ["tasks"] });
      navigate(`/tasks/${task.id}`);
    },
  });

  const submit = (event: FormEvent) => {
    event.preventDefault();
    if (!title.trim() || !effectiveOwnerId || mutation.isPending) return;
    mutation.mutate();
  };

  return (
    <div
      className="fixed inset-0 z-50 flex items-center justify-center bg-slate-900/40 p-4"
      onKeyDown={(event) => {
        if (event.key === "Escape") onClose();
      }}
    >
      <div
        role="dialog"
        aria-modal="true"
        aria-labelledby={titleId}
        data-testid="convert-dialog"
        className="w-full max-w-lg rounded-lg bg-white p-6 shadow-xl"
      >
        <h2 id={titleId} className="mb-1 text-lg font-semibold text-slate-900">
          Convert to task
        </h2>
        <p className="mb-4 text-xs text-slate-500">
          From: {obligation.document_filename} · verified obligation. The title is
          pre-filled — edit it so the task is actionable.
        </p>

        <form onSubmit={submit} className="space-y-3">
          <div>
            <label htmlFor="task-title" className="mb-1 block text-xs font-medium text-slate-600">
              Title
            </label>
            <input
              id="task-title"
              value={title}
              maxLength={255}
              onChange={(e) => setTitle(e.target.value)}
              required
              autoFocus
              className="w-full rounded border border-slate-300 px-3 py-2 text-sm"
            />
          </div>

          <div className="grid grid-cols-2 gap-3">
            <div>
              <label htmlFor="task-owner" className="mb-1 block text-xs font-medium text-slate-600">
                Owner
              </label>
              <select
                id="task-owner"
                value={effectiveOwnerId}
                onChange={(e) => setOwnerId(e.target.value)}
                className="w-full rounded border border-slate-300 bg-white px-3 py-2 text-sm"
              >
                {(members.data ?? []).map((member) => (
                  <option key={member.id} value={member.id}>
                    {member.email}
                  </option>
                ))}
                {members.isLoading && <option value="">Loading members…</option>}
              </select>
            </div>
            <div>
              <label htmlFor="task-due" className="mb-1 block text-xs font-medium text-slate-600">
                Due date
              </label>
              <input
                id="task-due"
                type="date"
                value={dueDate}
                onChange={(e) => setDueDate(e.target.value)}
                className="w-full rounded border border-slate-300 px-3 py-2 text-sm"
              />
            </div>
          </div>

          <div>
            <label htmlFor="task-recurrence" className="mb-1 block text-xs font-medium text-slate-600">
              Recurrence
            </label>
            <select
              id="task-recurrence"
              value={recurrence}
              onChange={(e) => setRecurrence(e.target.value as RecurrenceRule)}
              className="w-full rounded border border-slate-300 bg-white px-3 py-2 text-sm"
            >
              {RECURRENCE_OPTIONS.map((option) => (
                <option key={option.value} value={option.value}>
                  {option.label}
                </option>
              ))}
            </select>
          </div>

          {mutation.isError && (
            <p role="alert" className="text-sm text-red-700">
              {errorMessage(mutation.error)}
            </p>
          )}

          <div className="flex justify-end gap-2 pt-2">
            <button
              type="button"
              onClick={onClose}
              className="rounded border border-slate-300 px-4 py-2 text-sm font-medium text-slate-700 hover:bg-slate-50"
            >
              Cancel
            </button>
            <button
              type="submit"
              disabled={mutation.isPending || !effectiveOwnerId}
              data-testid="convert-submit"
              className="rounded bg-brass-500 px-4 py-2 text-sm font-medium text-slate-900 hover:bg-brass-400 disabled:opacity-50"
            >
              {mutation.isPending ? "Creating…" : "Create task"}
            </button>
          </div>
        </form>
      </div>
    </div>
  );
}
