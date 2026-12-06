/** Calendar UI tests (Phase 25.5): events, navigation, digest, states. */
import { fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import { MemoryRouter, Route, Routes } from "react-router-dom";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { beforeEach, describe, expect, it, vi } from "vitest";
import CalendarPage from "@/pages/CalendarPage";
import * as calendarApi from "@/api/calendar";
import * as tasksApi from "@/api/tasks";
import type { CalendarEventResponse, TaskResponse } from "@/types/api";

vi.mock("@/api/calendar", () => ({ listCalendarEvents: vi.fn() }));
vi.mock("@/api/tasks", () => ({ listTasks: vi.fn() }));

const mockListEvents = vi.mocked(calendarApi.listCalendarEvents);
const mockListTasks = vi.mocked(tasksApi.listTasks);

const TODAY = new Date();

function isoLocal(date: Date): string {
  const month = String(date.getMonth() + 1).padStart(2, "0");
  const day = String(date.getDate()).padStart(2, "0");
  return `${date.getFullYear()}-${month}-${day}`;
}

function dayThisMonth(day: number): Date {
  return new Date(TODAY.getFullYear(), TODAY.getMonth(), day);
}

function calendarEvent(overrides: Partial<CalendarEventResponse> = {}): CalendarEventResponse {
  return {
    id: "t1",
    title: "Pay quarterly invoice",
    due_date: isoLocal(dayThisMonth(10)),
    status: "open",
    owner_id: "u1",
    owner_email: "admin@example.com",
    obligation_type: "payment_trigger",
    document_id: null,
    document_filename: null,
    ...overrides,
  };
}

function task(overrides: Partial<TaskResponse> = {}): TaskResponse {
  return {
    id: "t1",
    obligation_id: null,
    document_id: null,
    document_filename: null,
    title: "Pay quarterly invoice",
    description: "",
    due_date: isoLocal(dayThisMonth(10)),
    recurrence_rule: "none",
    owner_id: "u1",
    owner_email: "admin@example.com",
    status: "open",
    is_overdue: false,
    created_at: "2026-01-01T00:00:00Z",
    updated_at: "2026-01-01T00:00:00Z",
    ...overrides,
  };
}

function renderPage() {
  const queryClient = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  return render(
    <QueryClientProvider client={queryClient}>
      <MemoryRouter initialEntries={["/calendar"]}>
        <Routes>
          <Route path="/calendar" element={<CalendarPage />} />
          <Route path="/tasks/:taskId" element={<p>Task detail marker</p>} />
        </Routes>
      </MemoryRouter>
    </QueryClientProvider>,
  );
}

beforeEach(() => {
  vi.clearAllMocks();
  mockListEvents.mockResolvedValue([
    calendarEvent(),
    calendarEvent({ id: "t2", title: "File annual report", due_date: isoLocal(dayThisMonth(20)) }),
  ]);
  mockListTasks.mockResolvedValue([]);
});

describe("CalendarPage (Phase 25)", () => {
  it("renders events returned for the visible range", async () => {
    renderPage();

    // react-big-calendar renders the titleAccessor string, so match the prefix.
    expect(await screen.findByText(/Pay quarterly invoice/)).toBeInTheDocument();
    expect(screen.getByText(/File annual report/)).toBeInTheDocument();
    expect(screen.queryByTestId("calendar-empty")).not.toBeInTheDocument();
  });

  it("opens the task detail when an event is clicked", async () => {
    renderPage();
    fireEvent.click(await screen.findByText(/Pay quarterly invoice/));
    expect(await screen.findByText("Task detail marker")).toBeInTheDocument();
  });

  it("shows a notice when the range has no tasks", async () => {
    mockListEvents.mockResolvedValue([]);
    renderPage();

    expect(await screen.findByTestId("calendar-empty")).toHaveTextContent(
      "No tasks are due in this range",
    );
  });

  it("surfaces a load error and retries", async () => {
    mockListEvents.mockRejectedValueOnce(new Error("boom")).mockResolvedValueOnce([calendarEvent()]);
    renderPage();

    fireEvent.click(await screen.findByRole("button", { name: /retry/i }));
    await waitFor(() => expect(mockListEvents).toHaveBeenCalledTimes(2));
    expect(await screen.findByText(/Pay quarterly invoice/)).toBeInTheDocument();
  });

  it("digest lists overdue tasks and tasks due within 7 days", async () => {
    mockListTasks.mockResolvedValue([
      task({
        id: "overdue",
        title: "Escalate missed payment",
        due_date: isoLocal(new Date(TODAY.getFullYear(), TODAY.getMonth(), TODAY.getDate() - 2)),
        is_overdue: true,
      }),
      task({
        id: "soon",
        title: "Renew certificate",
        due_date: isoLocal(new Date(TODAY.getFullYear(), TODAY.getMonth(), TODAY.getDate() + 3)),
      }),
      task({
        id: "far",
        title: "Annual filing",
        due_date: isoLocal(new Date(TODAY.getFullYear(), TODAY.getMonth(), TODAY.getDate() + 30)),
      }),
      task({
        id: "done",
        title: "Completed review",
        due_date: isoLocal(new Date(TODAY.getFullYear(), TODAY.getMonth(), TODAY.getDate() + 2)),
        status: "done",
      }),
    ]);

    renderPage();

    const digest = await screen.findByTestId("task-digest");
    expect(await screen.findByText("Escalate missed payment")).toBeInTheDocument();
    expect(screen.getByText("Renew certificate")).toBeInTheDocument();
    expect(screen.queryByText("Annual filing")).not.toBeInTheDocument();
    expect(screen.queryByText("Completed review")).not.toBeInTheDocument();
    expect(digest).toHaveTextContent("Overdue (1)");
    expect(digest).toHaveTextContent("Due in the next 7 days (1)");
    expect(within(digest).getAllByRole("link", { name: "Open" }).map((link) => link.getAttribute("href"))).toEqual([
      "/tasks/overdue",
      "/tasks/soon",
    ]);
  });
});
