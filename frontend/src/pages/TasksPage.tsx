/** Tasks list (Phase 21.1/21.4/21.5): filterable table of tasks with owner,
 * due date, status, and a link back to the source document. Row titles open
 * the task detail page (status transitions + edits). */
import { useState, type ReactNode } from "react";
import { Link } from "react-router-dom";
import { useQuery } from "@tanstack/react-query";
import { listTasks, type TaskFilters } from "@/api/tasks";
import { listUsers } from "@/api/users";
import { listDocuments } from "@/api/documents";
import { errorMessage } from "@/api/client";
import type { TaskStatus } from "@/types/api";
import {
  RECURRENCE_LABEL,
  TASK_STATUS_BADGE_CLASS,
  TASK_STATUS_LABEL,
  formatDueDate,
  nextOccurrenceDate,
} from "@/lib/tasks";
import { EmptyState, ErrorState } from "@/components/ErrorState";
import { InlineSpinner } from "@/components/FullPageLoader";

const STATUS_OPTIONS: TaskStatus[] = ["open", "in_progress", "done"];

export default function TasksPage(): ReactNode {
  const [filters, setFilters] = useState<TaskFilters>({});

  const tasks = useQuery({
    queryKey: ["tasks", filters],
    queryFn: () => listTasks(filters),
  });
  const members = useQuery({ queryKey: ["users"], queryFn: listUsers });
  const documents = useQuery({ queryKey: ["documents"], queryFn: listDocuments });

  const update = (patch: Partial<TaskFilters>) =>
    setFilters((current) => {
      const next = { ...current, ...patch };
      (Object.keys(next) as Array<keyof TaskFilters>).forEach((key) => {
        if (!next[key]) delete next[key];
      });
      return next;
    });

  const hasFilters = Object.keys(filters).length > 0;

  return (
    <div className="mx-auto max-w-5xl">
      <div className="mb-4">
        <h1 className="text-2xl font-bold text-slate-900">Tasks</h1>
        <p className="text-xs text-slate-500">
          Accountability in one place — owners, due dates, recurrence, and a link to the
          contract clause each task came from.
        </p>
      </div>

      <div className="mb-4 flex flex-wrap items-end gap-3 rounded border border-slate-700 bg-navy p-3">
        <div>
          <label htmlFor="task-filter-status" className="mb-1 block text-xs font-medium text-slate-300">
            Status
          </label>
          <select
            id="task-filter-status"
            value={filters.status ?? ""}
            onChange={(e) => update({ status: (e.target.value || undefined) as TaskStatus | undefined })}
            className="rounded border border-slate-300 bg-white px-2 py-1 text-sm"
          >
            <option value="">All statuses</option>
            {STATUS_OPTIONS.map((status) => (
              <option key={status} value={status}>
                {TASK_STATUS_LABEL[status]}
              </option>
            ))}
          </select>
        </div>
        <div>
          <label htmlFor="task-filter-owner" className="mb-1 block text-xs font-medium text-slate-300">
            Owner
          </label>
          <select
            id="task-filter-owner"
            value={filters.ownerId ?? ""}
            onChange={(e) => update({ ownerId: e.target.value || undefined })}
            className="rounded border border-slate-300 bg-white px-2 py-1 text-sm"
          >
            <option value="">Anyone</option>
            {(members.data ?? []).map((member) => (
              <option key={member.id} value={member.id}>
                {member.email}
              </option>
            ))}
          </select>
        </div>
        <div>
          <label htmlFor="task-filter-from" className="mb-1 block text-xs font-medium text-slate-300">
            Due from
          </label>
          <input
            id="task-filter-from"
            type="date"
            value={filters.dueFrom ?? ""}
            onChange={(e) => update({ dueFrom: e.target.value || undefined })}
            className="rounded border border-slate-300 bg-white px-2 py-1 text-sm"
          />
        </div>
        <div>
          <label htmlFor="task-filter-to" className="mb-1 block text-xs font-medium text-slate-300">
            Due to
          </label>
          <input
            id="task-filter-to"
            type="date"
            value={filters.dueTo ?? ""}
            onChange={(e) => update({ dueTo: e.target.value || undefined })}
            className="rounded border border-slate-300 bg-white px-2 py-1 text-sm"
          />
        </div>
        <div>
          <label htmlFor="task-filter-document" className="mb-1 block text-xs font-medium text-slate-300">
            Source document
          </label>
          <select
            id="task-filter-document"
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
        {hasFilters && (
          <button
            type="button"
            onClick={() => setFilters({})}
            data-testid="clear-task-filters"
            className="rounded border border-slate-300 bg-white px-3 py-1 text-xs font-medium text-slate-700 hover:bg-slate-100"
          >
            Clear filters
          </button>
        )}
      </div>

      {tasks.isLoading ? (
        <InlineSpinner label="Loading tasks…" />
      ) : tasks.isError ? (
        <ErrorState message={errorMessage(tasks.error)} onRetry={() => void tasks.refetch()} />
      ) : (tasks.data ?? []).length === 0 ? (
        <EmptyState
          title="No tasks yet"
          hint="Open a document's review page, accept a clause, then use “Convert to task” on the Obligations page."
        />
      ) : (
        <table className="w-full rounded-lg border border-slate-200 text-left">
          <thead>
            <tr className="border-b border-slate-200 bg-navy text-xs uppercase tracking-wide text-slate-300">
              <th className="px-4 py-2">Task</th>
              <th className="px-4 py-2">Owner</th>
              <th className="px-4 py-2">Due</th>
              <th className="px-4 py-2">Status</th>
              <th className="px-4 py-2">Source</th>
            </tr>
          </thead>
          <tbody>
            {(tasks.data ?? []).map((task) => (
              <tr
                key={task.id}
                data-testid="task-row"
                className={`border-b border-slate-100 ${task.is_overdue ? "bg-red-50/50" : ""}`}
              >
                <td className="px-4 py-3">
                  <Link
                    to={`/tasks/${task.id}`}
                    className="text-sm font-medium text-slate-900 underline"
                    data-testid={`task-link-${task.id}`}
                  >
                    {task.title}
                  </Link>
                  {task.recurrence_rule !== "none" && (
                    <div className="text-xs text-slate-500" data-testid={`task-recurrence-${task.id}`}>
                      Repeats {RECURRENCE_LABEL[task.recurrence_rule].toLowerCase()}
                      {task.due_date &&
                        ` · next ${formatDueDate(
                          nextOccurrenceDate(task.due_date, task.recurrence_rule),
                        )}`}
                    </div>
                  )}
                </td>
                <td className="px-4 py-3 text-xs text-slate-700">{task.owner_email}</td>
                <td className="px-4 py-3 text-xs text-slate-700">
                  <span className="font-mono">{formatDueDate(task.due_date)}</span>
                  {task.is_overdue && (
                    <span className="ml-2 rounded bg-red-100 px-1.5 py-0.5 text-[11px] font-medium text-red-800">
                      Overdue
                    </span>
                  )}
                </td>
                <td className="px-4 py-3">
                  <span
                    className={`rounded px-2 py-0.5 text-xs font-medium ${TASK_STATUS_BADGE_CLASS[task.status]}`}
                  >
                    {TASK_STATUS_LABEL[task.status]}
                  </span>
                </td>
                <td className="px-4 py-3 text-xs text-slate-600">
                  {task.document_id ? (
                    <Link
                      to={`/documents/${task.document_id}`}
                      className="underline"
                      data-testid={`task-source-${task.id}`}
                    >
                      {task.document_filename}
                    </Link>
                  ) : (
                    <span className="text-slate-500">Standalone</span>
                  )}
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      )}
    </div>
  );
}
