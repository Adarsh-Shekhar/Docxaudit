/** Unread notification bell (Phase 28.1/28.3).
 *
 * Polls the unread list every 30s (and on window focus) so the badge tracks
 * alerts without a dedicated count endpoint. The dropdown shows the most
 * recent unread items; the full centre lives at `/notifications`. */
import { useState, type ReactNode } from "react";
import { Link } from "react-router-dom";
import { useQuery } from "@tanstack/react-query";
import { listNotifications } from "@/api/notifications";
import { errorMessage } from "@/api/client";
import { formatNotificationTime } from "@/lib/notifications";

const POLL_MS = 30_000;
const RECENT_LIMIT = 5;

export function NotificationBell(): ReactNode {
  const [open, setOpen] = useState(false);

  const unreadQuery = useQuery({
    queryKey: ["notifications", "unread"],
    queryFn: () => listNotifications({ read: false, limit: 200 }),
    refetchInterval: POLL_MS,
    refetchOnWindowFocus: true,
  });

  const unread = unreadQuery.data ?? [];
  const count = unread.length;
  const recent = unread.slice(0, RECENT_LIMIT);
  const badgeText = count > 99 ? "99+" : String(count);

  return (
    <div className="relative">
      <button
        type="button"
        data-testid="notification-bell"
        aria-label={count > 0 ? `Notifications (${count} unread)` : "Notifications"}
        aria-expanded={open}
        onClick={() => setOpen((value) => !value)}
        className="relative flex items-center rounded px-2 py-2 text-lg hover:bg-slate-800"
      >
        <span aria-hidden="true">🔔</span>
        {count > 0 && (
          <span
            data-testid="notification-badge"
            className="absolute -right-1 -top-1 min-w-[1.1rem] rounded-full bg-red-600 px-1 text-center text-[10px] font-semibold leading-[1.1rem] text-white"
          >
            {badgeText}
          </span>
        )}
      </button>

      {open && (
        <div
          data-testid="notification-dropdown"
          className="absolute right-0 z-20 mt-1 w-80 rounded border border-slate-200 bg-white py-1 shadow-lg"
        >
          <div className="flex items-center justify-between border-b border-slate-100 px-3 py-2">
            <span className="text-xs font-semibold uppercase tracking-wide text-slate-500">
              Notifications
            </span>
            <Link
              to="/notifications"
              onClick={() => setOpen(false)}
              className="text-xs text-blue-700 underline"
            >
              View all
            </Link>
          </div>

          {unreadQuery.isLoading ? (
            <p className="px-3 py-3 text-xs text-slate-500">Loading…</p>
          ) : unreadQuery.isError ? (
            <p role="alert" className="px-3 py-3 text-xs text-red-700">
              {errorMessage(unreadQuery.error)}
            </p>
          ) : recent.length === 0 ? (
            <p data-testid="notification-dropdown-empty" className="px-3 py-3 text-xs text-slate-500">
              You&apos;re all caught up.
            </p>
          ) : (
            <ul className="divide-y divide-slate-100">
              {recent.map((notification) => (
                <li key={notification.id}>
                  <Link
                    to={`/tasks/${notification.task_id}`}
                    onClick={() => setOpen(false)}
                    data-testid="notification-bell-item"
                    className="block px-3 py-2 hover:bg-slate-50"
                  >
                    <span className="block truncate text-sm text-slate-800">
                      {notification.task_title}
                    </span>
                    <span className="block text-xs text-slate-500">
                      {formatNotificationTime(notification.scheduled_for)}
                    </span>
                  </Link>
                </li>
              ))}
            </ul>
          )}
        </div>
      )}
    </div>
  );
}
