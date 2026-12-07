/** Task display helpers (Phase 21). */
import type { RecurrenceRule, TaskStatus } from "@/types/api";

export const TASK_STATUS_LABEL: Record<TaskStatus, string> = {
  open: "Open",
  in_progress: "In progress",
  done: "Done",
};

export const TASK_STATUS_BADGE_CLASS: Record<TaskStatus, string> = {
  open: "bg-amber-100 text-amber-900",
  in_progress: "bg-blue-100 text-blue-800",
  done: "bg-green-100 text-green-800",
};

export const RECURRENCE_LABEL: Record<RecurrenceRule, string> = {
  none: "Does not repeat",
  yearly: "Yearly",
  quarterly: "Quarterly",
  monthly: "Monthly",
};

/** "Mark as …" label for a transition button. */
export function transitionLabel(status: TaskStatus): string {
  if (status === "open") return "Reopen";
  if (status === "in_progress") return "Mark in progress";
  return "Mark done";
}

export function formatDueDate(dueDate: string | null): string {
  if (!dueDate) return "No due date";
  // Parse as local calendar date — `new Date("YYYY-MM-DD")` is UTC midnight
  // and can render as the previous day west of Greenwich.
  const parts = dueDate.split("-");
  return new Date(Number(parts[0]), Number(parts[1]) - 1, Number(parts[2])).toLocaleDateString();
}

function isoDate(year: number, month: number, day: number): string {
  return `${year}-${String(month).padStart(2, "0")}-${String(day).padStart(2, "0")}`;
}

/** Next occurrence preview (Phase 29.3), mirroring the server clamp rules. */
export function nextOccurrenceDate(
  dueDate: string | null,
  rule: RecurrenceRule,
): string | null {
  if (!dueDate || rule === "none") return null;
  const [year, month, day] = dueDate.split("-").map(Number);
  if (!year || !month || !day) return null;
  const months = rule === "yearly" ? 12 : rule === "quarterly" ? 3 : 1;
  const index = year * 12 + (month - 1) + months;
  const nextYear = Math.floor(index / 12);
  const nextMonth = (index % 12) + 1;
  const lastDay = new Date(nextYear, nextMonth, 0).getDate();
  return isoDate(nextYear, nextMonth, Math.min(day, lastDay));
}
