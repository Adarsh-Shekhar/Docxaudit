/** Task change history (Phase 23.3): reads `GET /tasks/{id}/audit` and
 * renders human sentences ("admin@… changed status from Open to Done").
 * Task and evidence events share one timeline; evidence rows survive
 * deletion because the server matches them through `details.task_id`. */
import { useQuery } from "@tanstack/react-query";
import { errorMessage } from "@/api/client";
import { getTaskAudit } from "@/api/tasks";
import { EmptyState, ErrorState } from "@/components/ErrorState";
import { InlineSpinner } from "@/components/FullPageLoader";
import type { TaskAuditEntry } from "@/types/api";

const FIELD_LABELS: Record<string, string> = {
  title: "title",
  description: "description",
  due_date: "due date",
  recurrence_rule: "recurrence",
  owner_id: "owner",
};

const STATUS_LABELS: Record<string, string> = {
  open: "Open",
  in_progress: "In progress",
  done: "Done",
};

type FieldChange = { from?: unknown; to?: unknown };

function statusLabel(value: unknown): string {
  return typeof value === "string" ? (STATUS_LABELS[value] ?? value) : "—";
}

function evidenceFilename(details: TaskAuditEntry["details"]): string {
  const filename = details?.filename;
  return typeof filename === "string" ? filename : "a file";
}

/** Turn one audit row into the sentence shown next to the actor's email. */
export function describeAuditEntry(entry: TaskAuditEntry): string {
  if (entry.action === "task.created") return "created this task";

  if (entry.action === "task.updated") {
    const changes = (entry.details?.changes ?? {}) as Record<string, FieldChange>;
    const parts: string[] = [];
    if (changes.status) {
      parts.push(
        `changed status from ${statusLabel(changes.status.from)} to ${statusLabel(changes.status.to)}`,
      );
    }
    const fields = Object.keys(changes)
      .filter((field) => field !== "status")
      .map((field) => FIELD_LABELS[field] ?? field.replace(/_/g, " "));
    if (fields.length > 0) parts.push(`updated ${fields.join(", ")}`);
    return parts.join(" and ") || "updated this task";
  }

  if (entry.action === "evidence.uploaded") {
    return `attached evidence “${evidenceFilename(entry.details)}”`;
  }
  if (entry.action === "evidence.deleted") {
    return `removed evidence “${evidenceFilename(entry.details)}”`;
  }

  if (entry.action === "task.recurred") {
    // The row lives on the successor's timeline (Phase 29.3).
    const due = entry.details?.due_date;
    if (typeof due === "string") {
      const [year, month, day] = due.split("-").map(Number);
      if (year && month && day) {
        const rendered = new Date(year, month - 1, day).toLocaleDateString();
        return `completed the previous occurrence and auto-created this one, due ${rendered}`;
      }
    }
    return "completed the previous occurrence and auto-created this one";
  }

  return entry.action.replace(/[._]/g, " ");
}

export function TaskAuditTimeline({ taskId }: { taskId: string }) {
  const audit = useQuery({
    queryKey: ["task-audit", taskId],
    queryFn: () => getTaskAudit(taskId),
  });

  return (
    <section data-testid="task-audit" className="rounded border border-slate-200 p-4">
      <h2 className="mb-1 text-sm font-semibold text-slate-800">Change history</h2>
      <p className="mb-3 text-xs text-slate-500">
        Every task and evidence change is recorded with who made it and when.
      </p>

      {audit.isLoading ? (
        <InlineSpinner label="Loading change history…" />
      ) : audit.isError ? (
        <ErrorState message={errorMessage(audit.error)} onRetry={() => void audit.refetch()} />
      ) : (audit.data ?? []).length === 0 ? (
        <EmptyState title="No changes recorded yet" />
      ) : (
        <ol className="space-y-3">
          {(audit.data ?? []).map((entry) => (
            <li key={entry.id} className="flex gap-3" data-testid="audit-entry">
              <span aria-hidden className="mt-1.5 h-2 w-2 shrink-0 rounded-full bg-slate-300" />
              <div>
                <p className="text-sm text-slate-800">
                  <span className="font-medium">{entry.actor_email}</span>{" "}
                  {describeAuditEntry(entry)}
                </p>
                <time dateTime={entry.timestamp} className="text-xs text-slate-500">
                  {new Date(entry.timestamp).toLocaleString()}
                </time>
              </div>
            </li>
          ))}
        </ol>
      )}
    </section>
  );
}
