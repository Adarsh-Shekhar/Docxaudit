/** Task detail (Phase 21.3): status transitions, editable fields (admin),
 * evidence placeholder (Phase 22), and audit placeholder (Phase 23).
 *
 * Members can be task owners and view everything, but mutations are
 * admin-only in v1 (FR-5.1 role decision, documented in backend/api/tasks.py).
 */
import { useState, type ReactNode } from "react";
import { Link, useParams } from "react-router-dom";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { getTask, getTaskTransitions, RECURRENCE_OPTIONS, updateTask } from "@/api/tasks";
import { listUsers } from "@/api/users";
import { errorMessage } from "@/api/client";
import type { RecurrenceRule, TaskResponse, TaskStatus, UserResponse } from "@/types/api";
import {
  RECURRENCE_LABEL,
  TASK_STATUS_BADGE_CLASS,
  TASK_STATUS_LABEL,
  formatDueDate,
  transitionLabel,
} from "@/lib/tasks";
import { useAuth } from "@/hooks/useAuth";
import { ErrorState } from "@/components/ErrorState";
import { InlineSpinner } from "@/components/FullPageLoader";

interface TaskEditFormProps {
  task: TaskResponse;
  members: UserResponse[];
  onSaved: (updated: TaskResponse) => void;
}

/** Fields are initialized once per task version (`key` on the parent), so
 * no state-syncing effect is needed after a refetch. */
function TaskEditForm({ task, members, onSaved }: TaskEditFormProps) {
  const [title, setTitle] = useState(task.title);
  const [description, setDescription] = useState(task.description);
  const [dueDate, setDueDate] = useState(task.due_date ?? "");
  const [recurrence, setRecurrence] = useState<RecurrenceRule>(task.recurrence_rule);
  const [ownerId, setOwnerId] = useState(task.owner_id);

  const save = useMutation({
    mutationFn: () =>
      updateTask(task.id, {
        title: title.trim(),
        description,
        due_date: dueDate || null,
        recurrence_rule: recurrence,
        owner_id: ownerId,
      }),
    onSuccess: onSaved,
  });

  return (
    <section className="mb-4 rounded border border-slate-200 p-4">
      <h2 className="mb-3 text-sm font-semibold text-slate-800">Details</h2>
      <form
        onSubmit={(event) => {
          event.preventDefault();
          if (!title.trim() || save.isPending) return;
          save.mutate();
        }}
        className="space-y-3"
      >
        <div>
          <label htmlFor="detail-title" className="mb-1 block text-xs font-medium text-slate-600">
            Title
          </label>
          <input
            id="detail-title"
            value={title}
            maxLength={255}
            onChange={(e) => setTitle(e.target.value)}
            required
            className="w-full rounded border border-slate-300 px-3 py-2 text-sm"
          />
        </div>
        <div>
          <label htmlFor="detail-description" className="mb-1 block text-xs font-medium text-slate-600">
            Description
          </label>
          <textarea
            id="detail-description"
            value={description}
            rows={4}
            onChange={(e) => setDescription(e.target.value)}
            className="w-full rounded border border-slate-300 px-3 py-2 text-sm"
          />
        </div>
        <div className="grid grid-cols-2 gap-3">
          <div>
            <label htmlFor="detail-owner" className="mb-1 block text-xs font-medium text-slate-600">
              Owner
            </label>
            <select
              id="detail-owner"
              value={ownerId}
              onChange={(e) => setOwnerId(e.target.value)}
              className="w-full rounded border border-slate-300 bg-white px-3 py-2 text-sm"
            >
              {members.map((member) => (
                <option key={member.id} value={member.id}>
                  {member.email}
                </option>
              ))}
            </select>
          </div>
          <div>
            <label htmlFor="detail-due" className="mb-1 block text-xs font-medium text-slate-600">
              Due date
            </label>
            <input
              id="detail-due"
              type="date"
              value={dueDate}
              onChange={(e) => setDueDate(e.target.value)}
              className="w-full rounded border border-slate-300 px-3 py-2 text-sm"
            />
          </div>
        </div>
        <div>
          <label htmlFor="detail-recurrence" className="mb-1 block text-xs font-medium text-slate-600">
            Recurrence
          </label>
          <select
            id="detail-recurrence"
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
        {save.isError && (
          <p role="alert" className="text-xs text-red-700">
            {errorMessage(save.error)}
          </p>
        )}
        {save.isSuccess && (
          <p className="text-xs text-green-700" data-testid="task-saved">
            Saved.
          </p>
        )}
        <button
          type="submit"
          disabled={save.isPending || !title.trim()}
          data-testid="task-save"
          className="rounded bg-slate-900 px-4 py-2 text-sm font-medium text-white hover:bg-slate-800 disabled:opacity-50"
        >
          {save.isPending ? "Saving…" : "Save changes"}
        </button>
      </form>
    </section>
  );
}

export default function TaskDetailPage(): ReactNode {
  const { taskId } = useParams<{ taskId: string }>();
  const { user } = useAuth();
  const queryClient = useQueryClient();
  const isAdmin = user?.role === "admin";

  const taskQuery = useQuery({
    queryKey: ["task", taskId],
    queryFn: () => getTask(taskId as string),
    enabled: Boolean(taskId),
  });
  const transitions = useQuery({
    queryKey: ["task-transitions", taskId],
    queryFn: () => getTaskTransitions(taskId as string),
    enabled: Boolean(taskId),
  });
  const members = useQuery({ queryKey: ["users"], queryFn: listUsers, enabled: isAdmin });

  const task = taskQuery.data;

  const syncTask = (updated: TaskResponse) => {
    queryClient.setQueryData(["task", taskId], updated);
    void queryClient.invalidateQueries({ queryKey: ["tasks"] });
  };

  const changeStatus = useMutation({
    mutationFn: (status: TaskStatus) => updateTask(taskId as string, { status }),
    onSuccess: (updated) => {
      syncTask(updated);
      void queryClient.invalidateQueries({ queryKey: ["task-transitions", taskId] });
    },
  });

  if (taskQuery.isLoading) return <InlineSpinner label="Loading task…" />;
  if (taskQuery.isError || !task) {
    return (
      <ErrorState
        message={taskQuery.isError ? errorMessage(taskQuery.error) : "Task not found"}
        onRetry={() => void taskQuery.refetch()}
      />
    );
  }

  return (
    <div className="mx-auto max-w-3xl">
      <div className="mb-4">
        <Link to="/tasks" className="text-xs text-slate-500 underline">
          ← All tasks
        </Link>
        <div className="mt-2 flex flex-wrap items-center gap-3">
          <h1 className="text-2xl font-bold text-slate-900">{task.title}</h1>
          <span
            data-testid="task-status"
            className={`rounded px-2 py-0.5 text-xs font-medium ${TASK_STATUS_BADGE_CLASS[task.status]}`}
          >
            {TASK_STATUS_LABEL[task.status]}
          </span>
          {task.is_overdue && (
            <span className="rounded bg-red-100 px-2 py-0.5 text-xs font-medium text-red-800">
              Overdue
            </span>
          )}
        </div>
        <p className="mt-1 text-xs text-slate-500">
          Owner {task.owner_email} · {formatDueDate(task.due_date)} ·{" "}
          {RECURRENCE_LABEL[task.recurrence_rule]}
          {task.document_id && (
            <>
              {" · "}
              <Link to={`/documents/${task.document_id}`} className="underline">
                {task.document_filename}
              </Link>
            </>
          )}
        </p>
      </div>

      <section className="mb-4 rounded border border-slate-200 p-4">
        <h2 className="mb-2 text-sm font-semibold text-slate-800">Status</h2>
        {isAdmin ? (
          <div className="flex flex-wrap gap-2">
            {(transitions.data ?? []).map((status) => (
              <button
                key={status}
                type="button"
                onClick={() => changeStatus.mutate(status)}
                disabled={changeStatus.isPending}
                data-testid={`transition-${status}`}
                className="rounded border border-slate-300 px-3 py-1.5 text-xs font-medium text-slate-700 hover:bg-slate-50 disabled:opacity-50"
              >
                {transitionLabel(status)}
              </button>
            ))}
            {changeStatus.isError && (
              <p role="alert" className="w-full text-xs text-red-700">
                {errorMessage(changeStatus.error)}
              </p>
            )}
          </div>
        ) : (
          <p className="text-xs text-slate-500">
            Only an admin can change task status in v1. You can still view the task and its
            evidence.
          </p>
        )}
      </section>

      {isAdmin ? (
        <TaskEditForm
          key={`${task.id}:${task.updated_at}`}
          task={task}
          members={members.data ?? []}
          onSaved={syncTask}
        />
      ) : (
        <section className="mb-4 rounded border border-slate-200 p-4">
          <h2 className="mb-2 text-sm font-semibold text-slate-800">Details</h2>
          <p className="whitespace-pre-wrap text-sm text-slate-700">{task.description || "—"}</p>
        </section>
      )}

      <section className="mb-4 rounded border border-dashed border-slate-300 p-4">
        <h2 className="mb-1 text-sm font-semibold text-slate-800">Evidence</h2>
        <p className="text-xs text-slate-500">
          Evidence attachments arrive in Phase 22. When they do, proof of completion will live
          here.
        </p>
      </section>

      <section className="rounded border border-dashed border-slate-300 p-4">
        <h2 className="mb-1 text-sm font-semibold text-slate-800">Change history</h2>
        <p className="text-xs text-slate-500">
          Every change is already written to the audit log. The timeline view arrives in Phase
          23.
        </p>
      </section>
    </div>
  );
}
