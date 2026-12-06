/** Calendar page (Phase 25): month/week views over `/calendar`, plus the
 * "This week" digest (overdue + due in the next 7 days, FR-4.4).
 *
 * The server owns the date-range rule (≤ 90 days, inclusive). The calendar
 * is controlled: `view` and `date` live in React state, and the visible
 * range is derived from them, so the fetched range always matches what is
 * on screen. Events are tasks — click one to open its detail page. */
import { useState, type ReactNode } from "react";
import { Link, useNavigate } from "react-router-dom";
import { useQuery } from "@tanstack/react-query";
import { Calendar, dateFnsLocalizer, Views, type View } from "react-big-calendar";
import {
  addDays,
  endOfMonth,
  format,
  getDay,
  parse,
  startOfMonth,
  startOfWeek,
} from "date-fns";
import { enUS } from "date-fns/locale";
import "react-big-calendar/lib/css/react-big-calendar.css";
import { listCalendarEvents } from "@/api/calendar";
import { listTasks } from "@/api/tasks";
import { errorMessage } from "@/api/client";
import { ErrorState } from "@/components/ErrorState";
import { InlineSpinner } from "@/components/FullPageLoader";
import {
  TASK_STATUS_BADGE_CLASS,
  TASK_STATUS_LABEL,
  formatDueDate,
} from "@/lib/tasks";
import type { CalendarEventResponse, TaskResponse } from "@/types/api";

const localizer = dateFnsLocalizer({
  format,
  parse,
  startOfWeek,
  getDay,
  locales: { "en-US": enUS },
});

const STATUS_COLOR: Record<CalendarEventResponse["status"], string> = {
  open: "#d97706",
  in_progress: "#2563eb",
  done: "#15803d",
};

interface CalendarItem {
  id: string;
  title: string;
  start: Date;
  end: Date;
  allDay: boolean;
  resource: CalendarEventResponse;
}

function parseIsoDate(value: string): Date {
  const parts = value.split("-").map(Number);
  return new Date(parts[0] ?? 1970, (parts[1] ?? 1) - 1, parts[2] ?? 1);
}

function isoDate(value: Date): string {
  return format(value, "yyyy-MM-dd");
}

/** Inclusive range for the controlled view, derived from the anchor date. */
function visibleRange(view: View, date: Date): { start: Date; end: Date } {
  if (view === Views.WEEK) {
    const start = startOfWeek(date, { weekStartsOn: 0 });
    return { start, end: addDays(start, 6) };
  }
  return { start: startOfMonth(date), end: endOfMonth(date) };
}

function taskDueOnOrBefore(task: TaskResponse, limit: Date): boolean {
  return task.due_date !== null && parseIsoDate(task.due_date).getTime() <= limit.getTime();
}

function DigestTask({ task }: { task: TaskResponse }) {
  return (
    <li className="flex items-center justify-between gap-2 py-1.5">
      <div className="min-w-0">
        <p className="truncate text-sm text-slate-800">{task.title}</p>
        <p className="text-xs text-slate-500">
          {formatDueDate(task.due_date)} ·{" "}
          <span className={`rounded px-1.5 py-0.5 text-[11px] ${TASK_STATUS_BADGE_CLASS[task.status]}`}>
            {TASK_STATUS_LABEL[task.status]}
          </span>
        </p>
      </div>
      <Link
        to={`/tasks/${task.id}`}
        className="shrink-0 rounded border border-slate-300 px-2 py-1 text-xs text-slate-700 hover:bg-slate-50"
      >
        Open
      </Link>
    </li>
  );
}

function ThisWeekDigest() {
  const tasksQuery = useQuery({ queryKey: ["tasks", "digest"], queryFn: () => listTasks() });
  const tasks = tasksQuery.data ?? [];
  const today = new Date();
  const weekLimit = addDays(today, 7);

  const overdue = tasks.filter((task) => task.is_overdue);
  const dueSoon = tasks
    .filter(
      (task) =>
        task.status !== "done" &&
        !task.is_overdue &&
        taskDueOnOrBefore(task, weekLimit) &&
        parseIsoDate(task.due_date as string).getTime() >= new Date(today.getFullYear(), today.getMonth(), today.getDate()).getTime(),
    )
    .sort((a, b) => (a.due_date ?? "").localeCompare(b.due_date ?? ""));

  return (
    <section data-testid="task-digest" className="mt-6 rounded border border-slate-200 p-4">
      <h2 className="mb-3 text-sm font-semibold text-slate-800">This week</h2>

      {tasksQuery.isLoading ? (
        <InlineSpinner label="Loading digest…" />
      ) : tasksQuery.isError ? (
        <p role="alert" className="text-xs text-red-700">
          {errorMessage(tasksQuery.error)}
        </p>
      ) : (
        <div className="grid gap-6 md:grid-cols-2">
          <div>
            <h3 className="mb-1 text-xs font-semibold uppercase tracking-wide text-red-700">
              Overdue ({overdue.length})
            </h3>
            {overdue.length === 0 ? (
              <p className="text-xs text-slate-500">Nothing overdue.</p>
            ) : (
              <ul className="divide-y divide-slate-100">
                {overdue.map((task) => (
                  <DigestTask key={task.id} task={task} />
                ))}
              </ul>
            )}
          </div>
          <div>
            <h3 className="mb-1 text-xs font-semibold uppercase tracking-wide text-slate-600">
              Due in the next 7 days ({dueSoon.length})
            </h3>
            {dueSoon.length === 0 ? (
              <p className="text-xs text-slate-500">Nothing due in the next 7 days.</p>
            ) : (
              <ul className="divide-y divide-slate-100">
                {dueSoon.map((task) => (
                  <DigestTask key={task.id} task={task} />
                ))}
              </ul>
            )}
          </div>
        </div>
      )}
    </section>
  );
}

export default function CalendarPage(): ReactNode {
  const navigate = useNavigate();
  const [view, setView] = useState<View>(Views.MONTH);
  const [date, setDate] = useState(() => new Date());

  const range = visibleRange(view, date);
  const from = isoDate(range.start);
  const to = isoDate(range.end);

  const eventsQuery = useQuery({
    queryKey: ["calendar", from, to],
    queryFn: () => listCalendarEvents(from, to),
  });

  const events: CalendarItem[] = (eventsQuery.data ?? []).map((event) => {
    const date = parseIsoDate(event.due_date);
    return {
      id: event.id,
      title: event.title,
      start: date,
      end: date,
      allDay: true,
      resource: event,
    };
  });

  return (
    <div className="mx-auto max-w-6xl">
      <div className="mb-4 flex flex-wrap items-end justify-between gap-2">
        <div>
          <h1 className="text-2xl font-bold text-slate-900">Calendar</h1>
          <p className="text-xs text-slate-500">
            Tasks by due date. Click an event to open the task.
          </p>
        </div>
        <Link to="/tasks" className="text-xs text-slate-500 underline">
          View all tasks
        </Link>
      </div>

      {eventsQuery.isLoading ? (
        <InlineSpinner label="Loading calendar…" />
      ) : eventsQuery.isError ? (
        <ErrorState
          message={errorMessage(eventsQuery.error)}
          onRetry={() => void eventsQuery.refetch()}
        />
      ) : events.length === 0 ? (
        <p
          data-testid="calendar-empty"
          className="mb-2 rounded border border-slate-200 bg-slate-50 px-3 py-2 text-xs text-slate-600"
        >
          No tasks are due in this range.
        </p>
      ) : null}

      <div data-testid="calendar" className="rounded border border-slate-200 p-2">
        <Calendar<CalendarItem>
          localizer={localizer}
          events={events}
          views={[Views.MONTH, Views.WEEK]}
          view={view}
          date={date}
          onView={setView}
          onNavigate={setDate}
          startAccessor="start"
          endAccessor="end"
          allDayAccessor="allDay"
          titleAccessor={(item) =>
            `${item.title} · ${TASK_STATUS_LABEL[item.resource.status]} · ${item.resource.owner_email}`
          }
          onSelectEvent={(item) => void navigate(`/tasks/${item.id}`)}
          eventPropGetter={(item) => ({
            style: {
              backgroundColor: STATUS_COLOR[item.resource.status],
              borderColor: STATUS_COLOR[item.resource.status],
              color: "#ffffff",
            },
          })}
          style={{ minHeight: 560 }}
        />
      </div>

      <ThisWeekDigest />
    </div>
  );
}
