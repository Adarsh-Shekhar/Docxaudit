/** Task endpoints (Phase 21), backed by the Phase 20 API. */
import { api } from "./client";
import type {
  RecurrenceRule,
  TaskAuditEntry,
  TaskCreateRequest,
  TaskResponse,
  TaskStatus,
  TaskUpdateRequest,
} from "@/types/api";

export interface TaskFilters {
  status?: TaskStatus;
  ownerId?: string;
  /** Inclusive ISO dates (YYYY-MM-DD). */
  dueFrom?: string;
  dueTo?: string;
  documentId?: string;
}

export async function listTasks(filters: TaskFilters = {}): Promise<TaskResponse[]> {
  const params: Record<string, string> = {};
  if (filters.status) params.status = filters.status;
  if (filters.ownerId) params.owner_id = filters.ownerId;
  if (filters.dueFrom) params.due_from = filters.dueFrom;
  if (filters.dueTo) params.due_to = filters.dueTo;
  if (filters.documentId) params.document_id = filters.documentId;

  const { data } = await api.get<TaskResponse[]>("/tasks", { params });
  return data;
}

export async function createTask(body: TaskCreateRequest): Promise<TaskResponse> {
  const { data } = await api.post<TaskResponse>("/tasks", body);
  return data;
}

export async function getTask(taskId: string): Promise<TaskResponse> {
  const { data } = await api.get<TaskResponse>(`/tasks/${taskId}`);
  return data;
}

export async function updateTask(
  taskId: string,
  body: TaskUpdateRequest,
): Promise<TaskResponse> {
  const { data } = await api.patch<TaskResponse>(`/tasks/${taskId}`, body);
  return data;
}

/** Valid next statuses from the server's transition table (Phase 20.2). */
export async function getTaskTransitions(taskId: string): Promise<TaskStatus[]> {
  const { data } = await api.get<TaskStatus[]>(`/tasks/${taskId}/transitions`);
  return data;
}

/** Task change history: task mutations + evidence events (Phase 23). */
export async function getTaskAudit(taskId: string, limit = 50): Promise<TaskAuditEntry[]> {
  const { data } = await api.get<TaskAuditEntry[]>(`/tasks/${taskId}/audit`, {
    params: { limit },
  });
  return data;
}

export const RECURRENCE_OPTIONS: Array<{ value: RecurrenceRule; label: string }> = [
  { value: "none", label: "Does not repeat" },
  { value: "yearly", label: "Yearly" },
  { value: "quarterly", label: "Quarterly" },
  { value: "monthly", label: "Monthly" },
];
