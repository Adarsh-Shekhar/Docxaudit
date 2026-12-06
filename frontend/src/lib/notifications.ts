/** Display helpers for notification rows (Phase 28). */
import type { NotificationChannel, NotificationStatus } from "@/types/api";

export const CHANNEL_LABEL: Record<NotificationChannel, string> = {
  email: "Email",
  in_app: "In-app",
};

export const NOTIFICATION_STATUS_BADGE_CLASS: Record<NotificationStatus, string> = {
  scheduled: "bg-amber-100 text-amber-800",
  sent: "bg-green-100 text-green-800",
  failed: "bg-red-100 text-red-800",
  dismissed: "bg-slate-100 text-slate-600",
};

/** Human-readable timestamp; falls back to the raw value if unparseable. */
export function formatNotificationTime(value: string | null): string {
  if (!value) return "—";
  const parsed = new Date(value);
  if (Number.isNaN(parsed.getTime())) return value;
  return parsed.toLocaleString(undefined, {
    dateStyle: "medium",
    timeStyle: "short",
  });
}
