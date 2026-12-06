/** Notification centre (Phase 28.2/28.4): filter by read state and channel,
 * mark read, snooze until a date, or dismiss. Dismissing hides the row from
 * the default view without touching the task due date (FR-4.5). */
import { useState, type ReactNode } from "react";
import { Link } from "react-router-dom";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import {
  dismissNotification,
  listNotifications,
  markNotificationRead,
  snoozeNotification,
  type NotificationFilters,
} from "@/api/notifications";
import { errorMessage } from "@/api/client";
import { EmptyState, ErrorState } from "@/components/ErrorState";
import { InlineSpinner } from "@/components/FullPageLoader";
import {
  CHANNEL_LABEL,
  NOTIFICATION_STATUS_BADGE_CLASS,
  formatNotificationTime,
} from "@/lib/notifications";
import type { NotificationChannel, NotificationResponse } from "@/types/api";

type ReadFilter = "all" | "unread" | "read";
type ChannelFilter = "all" | NotificationChannel;

function isoDate(value: Date): string {
  const month = String(value.getMonth() + 1).padStart(2, "0");
  const day = String(value.getDate()).padStart(2, "0");
  return `${value.getFullYear()}-${month}-${day}`;
}

function tomorrowIso(): string {
  const date = new Date();
  date.setDate(date.getDate() + 1);
  return isoDate(date);
}

interface NotificationRowProps {
  notification: NotificationResponse;
  onChanged: () => void;
}

function NotificationRow({ notification, onChanged }: NotificationRowProps): ReactNode {
  const [until, setUntil] = useState("");

  const markRead = useMutation({
    mutationFn: () => markNotificationRead(notification.id),
    onSuccess: onChanged,
  });
  const dismiss = useMutation({
    mutationFn: () => dismissNotification(notification.id),
    onSuccess: onChanged,
  });
  const snooze = useMutation({
    mutationFn: () => snoozeNotification(notification.id, { until }),
    onSuccess: () => {
      setUntil("");
      onChanged();
    },
  });

  const unread = notification.read_at === null;

  return (
    <li
      data-testid="notification-row"
      className={`flex flex-col gap-3 border-b border-slate-100 px-4 py-3 md:flex-row md:items-start md:justify-between ${
        unread ? "bg-blue-50/40" : ""
      }`}
    >
      <div className="min-w-0">
        <div className="flex flex-wrap items-center gap-2">
          <Link
            to={`/tasks/${notification.task_id}`}
            className="text-sm font-medium text-slate-900 underline"
          >
            {notification.task_title}
          </Link>
          <span className="rounded bg-slate-100 px-1.5 py-0.5 text-[11px] font-medium text-slate-700">
            {CHANNEL_LABEL[notification.channel]}
          </span>
          <span
            className={`rounded px-1.5 py-0.5 text-[11px] font-medium ${
              NOTIFICATION_STATUS_BADGE_CLASS[notification.status]
            }`}
          >
            {notification.status}
          </span>
          {unread ? (
            <span className="rounded bg-blue-100 px-1.5 py-0.5 text-[11px] font-medium text-blue-800">
              Unread
            </span>
          ) : (
            <span className="text-[11px] text-slate-500">Read</span>
          )}
        </div>
        <p className="mt-1 text-xs text-slate-500">
          Alert {formatNotificationTime(notification.scheduled_for)}
          {notification.lead_time_days !== null && ` · ${notification.lead_time_days}-day lead`}
          {notification.snoozed_until && ` · snoozed until ${formatNotificationTime(notification.snoozed_until)}`}
        </p>
        {(markRead.isError || dismiss.isError || snooze.isError) && (
          <p role="alert" className="mt-1 text-xs text-red-700">
            {errorMessage(markRead.error ?? dismiss.error ?? snooze.error)}
          </p>
        )}
      </div>

      <div className="flex shrink-0 flex-wrap items-center gap-2">
        {unread && (
          <button
            type="button"
            onClick={() => markRead.mutate()}
            disabled={markRead.isPending}
            data-testid="notification-mark-read"
            className="rounded border border-slate-300 bg-white px-2 py-1 text-xs text-slate-700 hover:bg-slate-50 disabled:opacity-50"
          >
            Mark read
          </button>
        )}
        <label className="sr-only" htmlFor={`snooze-${notification.id}`}>
          Snooze until
        </label>
        <input
          id={`snooze-${notification.id}`}
          type="date"
          min={tomorrowIso()}
          value={until}
          onChange={(event) => setUntil(event.target.value)}
          data-testid="notification-snooze-date"
          className="rounded border border-slate-300 bg-white px-2 py-1 text-xs"
        />
        <button
          type="button"
          onClick={() => snooze.mutate()}
          disabled={!until || snooze.isPending}
          data-testid="notification-snooze"
          className="rounded border border-slate-300 bg-white px-2 py-1 text-xs text-slate-700 hover:bg-slate-50 disabled:opacity-50"
        >
          Snooze
        </button>
        <button
          type="button"
          onClick={() => dismiss.mutate()}
          disabled={dismiss.isPending}
          data-testid="notification-dismiss"
          className="rounded border border-red-300 bg-white px-2 py-1 text-xs text-red-700 hover:bg-red-50 disabled:opacity-50"
        >
          Dismiss
        </button>
      </div>
    </li>
  );
}

export default function NotificationsPage(): ReactNode {
  const queryClient = useQueryClient();
  const [readFilter, setReadFilter] = useState<ReadFilter>("all");
  const [channelFilter, setChannelFilter] = useState<ChannelFilter>("all");
  const [showSnoozed, setShowSnoozed] = useState(false);

  const filters: NotificationFilters = { limit: 200 };
  if (readFilter === "unread") filters.read = false;
  if (readFilter === "read") filters.read = true;
  if (channelFilter !== "all") filters.channel = channelFilter;
  if (showSnoozed) filters.includeSnoozed = true;

  const notifications = useQuery({
    queryKey: ["notifications", "list", readFilter, channelFilter, showSnoozed],
    queryFn: () => listNotifications(filters),
  });

  const refresh = () => {
    void queryClient.invalidateQueries({ queryKey: ["notifications"] });
  };

  const hasFilters = readFilter !== "all" || channelFilter !== "all" || showSnoozed;
  const rows = notifications.data ?? [];

  return (
    <div className="mx-auto max-w-4xl">
      <div className="mb-4">
        <h1 className="text-2xl font-bold text-slate-900">Notifications</h1>
        <p className="text-xs text-slate-500">
          Alerts for tasks approaching or past their due date. Snoozing or dismissing never changes
          the task itself.
        </p>
      </div>

      <div className="mb-4 flex flex-wrap items-end gap-3 rounded border border-slate-200 bg-slate-50 p-3">
        <div>
          <label
            htmlFor="notification-filter-read"
            className="mb-1 block text-xs font-medium text-slate-600"
          >
            Read state
          </label>
          <select
            id="notification-filter-read"
            value={readFilter}
            onChange={(event) => setReadFilter(event.target.value as ReadFilter)}
            data-testid="notification-filter-read"
            className="rounded border border-slate-300 bg-white px-2 py-1 text-sm"
          >
            <option value="all">All</option>
            <option value="unread">Unread</option>
            <option value="read">Read</option>
          </select>
        </div>
        <div>
          <label
            htmlFor="notification-filter-channel"
            className="mb-1 block text-xs font-medium text-slate-600"
          >
            Channel
          </label>
          <select
            id="notification-filter-channel"
            value={channelFilter}
            onChange={(event) => setChannelFilter(event.target.value as ChannelFilter)}
            data-testid="notification-filter-channel"
            className="rounded border border-slate-300 bg-white px-2 py-1 text-sm"
          >
            <option value="all">All channels</option>
            <option value="email">Email</option>
            <option value="in_app">In-app</option>
          </select>
        </div>
        <label className="flex items-center gap-2 pb-1 text-xs text-slate-600">
          <input
            type="checkbox"
            checked={showSnoozed}
            onChange={(event) => setShowSnoozed(event.target.checked)}
            data-testid="notification-show-snoozed"
            className="h-4 w-4 rounded border-slate-300"
          />
          Show snoozed
        </label>
        {hasFilters && (
          <button
            type="button"
            onClick={() => {
              setReadFilter("all");
              setChannelFilter("all");
              setShowSnoozed(false);
            }}
            data-testid="clear-notification-filters"
            className="rounded border border-slate-300 bg-white px-3 py-1 text-xs font-medium text-slate-700 hover:bg-slate-100"
          >
            Clear filters
          </button>
        )}
      </div>

      {notifications.isLoading ? (
        <InlineSpinner label="Loading notifications…" />
      ) : notifications.isError ? (
        <ErrorState
          message={errorMessage(notifications.error)}
          onRetry={() => void notifications.refetch()}
        />
      ) : rows.length === 0 ? (
        <EmptyState
          title="No notifications"
          hint="You're all caught up. New alerts appear here when tasks enter their lead window."
        />
      ) : (
        <ul
          data-testid="notification-list"
          className="overflow-hidden rounded-lg border border-slate-200"
        >
          {rows.map((notification) => (
            <NotificationRow
              key={notification.id}
              notification={notification}
              onChanged={refresh}
            />
          ))}
        </ul>
      )}
    </div>
  );
}
