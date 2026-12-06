/** Notification UI tests (Phase 28.4): bell badge/dropdown, filters, mark
 * read (badge updates), dismiss, and snooze. The API module is mocked. */
import { fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import { MemoryRouter, Route, Routes } from "react-router-dom";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { NotificationBell } from "@/components/NotificationBell";
import NotificationsPage from "@/pages/NotificationsPage";
import * as notificationsApi from "@/api/notifications";
import type { NotificationResponse } from "@/types/api";

vi.mock("@/api/notifications", () => ({
  listNotifications: vi.fn(),
  markNotificationRead: vi.fn(),
  dismissNotification: vi.fn(),
  snoozeNotification: vi.fn(),
}));

const mockList = vi.mocked(notificationsApi.listNotifications);
const mockMarkRead = vi.mocked(notificationsApi.markNotificationRead);
const mockDismiss = vi.mocked(notificationsApi.dismissNotification);
const mockSnooze = vi.mocked(notificationsApi.snoozeNotification);

function notification(overrides: Partial<NotificationResponse> = {}): NotificationResponse {
  return {
    id: "n1",
    task_id: "t1",
    task_title: "Renew compliance certificate",
    channel: "in_app",
    lead_time_days: 7,
    scheduled_for: "2026-12-01T08:00:00Z",
    sent_at: "2026-12-01T08:00:00Z",
    status: "sent",
    read_at: null,
    snoozed_until: null,
    dismissed: false,
    ...overrides,
  };
}

function newQueryClient(): QueryClient {
  return new QueryClient({ defaultOptions: { queries: { retry: false } } });
}

function renderBell() {
  return render(
    <QueryClientProvider client={newQueryClient()}>
      <MemoryRouter initialEntries={["/"]}>
        <Routes>
          <Route path="/" element={<NotificationBell />} />
          <Route path="/notifications" element={<p>Centre marker</p>} />
          <Route path="/tasks/:taskId" element={<p>Task marker</p>} />
        </Routes>
      </MemoryRouter>
    </QueryClientProvider>,
  );
}

function renderPage() {
  const queryClient = newQueryClient();
  return render(
    <QueryClientProvider client={queryClient}>
      <MemoryRouter initialEntries={["/notifications"]}>
        <Routes>
          <Route path="/notifications" element={<NotificationsPage />} />
          <Route path="/tasks/:taskId" element={<p>Task marker</p>} />
        </Routes>
      </MemoryRouter>
    </QueryClientProvider>,
  );
}

function renderPageWithBell() {
  const queryClient = newQueryClient();
  return render(
    <QueryClientProvider client={queryClient}>
      <MemoryRouter initialEntries={["/notifications"]}>
        <Routes>
          <Route
            path="/notifications"
            element={
              <>
                <NotificationBell />
                <NotificationsPage />
              </>
            }
          />
          <Route path="/tasks/:taskId" element={<p>Task marker</p>} />
        </Routes>
      </MemoryRouter>
    </QueryClientProvider>,
  );
}

beforeEach(() => {
  vi.clearAllMocks();
  mockMarkRead.mockImplementation(async (id: string) =>
    notification({ id, read_at: "2026-12-02T09:00:00Z" }),
  );
  mockDismiss.mockImplementation(async (id: string) =>
    notification({ id, dismissed: true, status: "dismissed" }),
  );
  mockSnooze.mockImplementation(async (id: string, body) =>
    notification({ id, snoozed_until: `${body.until}T08:00:00Z` }),
  );
});

describe("NotificationBell (Phase 28.1/28.3)", () => {
  it("shows the unread count and recent items in a dropdown", async () => {
    mockList.mockResolvedValue([
      notification(),
      notification({ id: "n2", task_id: "t2", task_title: "Pay supplier invoice" }),
    ]);
    renderBell();

    expect(await screen.findByTestId("notification-badge")).toHaveTextContent("2");
    fireEvent.click(screen.getByTestId("notification-bell"));

    const dropdown = await screen.findByTestId("notification-dropdown");
    expect(within(dropdown).getAllByTestId("notification-bell-item")).toHaveLength(2);
    expect(within(dropdown).getByText("Renew compliance certificate")).toBeInTheDocument();
    expect(within(dropdown).getByRole("link", { name: "View all" })).toHaveAttribute(
      "href",
      "/notifications",
    );
    expect(mockList).toHaveBeenCalledWith(expect.objectContaining({ read: false }));
  });

  it("hides the badge and shows an empty state at zero unread", async () => {
    mockList.mockResolvedValue([]);
    renderBell();

    await screen.findByTestId("notification-bell");
    await waitFor(() => expect(mockList).toHaveBeenCalled());
    expect(screen.queryByTestId("notification-badge")).not.toBeInTheDocument();

    fireEvent.click(screen.getByTestId("notification-bell"));
    expect(await screen.findByTestId("notification-dropdown-empty")).toHaveTextContent(
      "caught up",
    );
  });
});

describe("NotificationsPage (Phase 28.2/28.4)", () => {
  it("passes read, channel, and snoozed filters to the API", async () => {
    mockList.mockResolvedValue([notification()]);
    renderPage();

    expect(await screen.findAllByTestId("notification-row")).toHaveLength(1);
    await waitFor(() => expect(mockList).toHaveBeenCalled());

    fireEvent.change(screen.getByTestId("notification-filter-read"), {
      target: { value: "unread" },
    });
    await waitFor(() =>
      expect(mockList).toHaveBeenLastCalledWith(expect.objectContaining({ read: false })),
    );

    fireEvent.change(screen.getByTestId("notification-filter-channel"), {
      target: { value: "email" },
    });
    await waitFor(() =>
      expect(mockList).toHaveBeenLastCalledWith(
        expect.objectContaining({ read: false, channel: "email" }),
      ),
    );

    fireEvent.click(screen.getByTestId("notification-show-snoozed"));
    await waitFor(() =>
      expect(mockList).toHaveBeenLastCalledWith(
        expect.objectContaining({ read: false, channel: "email", includeSnoozed: true }),
      ),
    );
  });

  it("marks a notification read and clears the bell badge", async () => {
    let unread = [notification()];
    mockList.mockImplementation(async (filters = {}) => {
      if (filters.read === false) return unread;
      return [notification({ read_at: unread.length === 0 ? "2026-12-02T09:00:00Z" : null })];
    });
    mockMarkRead.mockImplementation(async (id: string) => {
      unread = [];
      return notification({ id, read_at: "2026-12-02T09:00:00Z" });
    });

    renderPageWithBell();

    expect(await screen.findByTestId("notification-badge")).toHaveTextContent("1");
    const row = (await screen.findAllByTestId("notification-row"))[0]!;
    expect(row).toHaveTextContent("Unread");

    fireEvent.click(within(row).getByTestId("notification-mark-read"));

    await waitFor(() => expect(mockMarkRead).toHaveBeenCalledWith("n1"));
    await waitFor(() =>
      expect(screen.queryByTestId("notification-badge")).not.toBeInTheDocument(),
    );
    await waitFor(() => {
      const updated = screen.getAllByTestId("notification-row")[0];
      expect(updated).not.toHaveTextContent("Unread");
      expect(updated).toHaveTextContent("Read");
    });
  });

  it("dismisses a notification and removes it from the default view", async () => {
    mockList.mockResolvedValueOnce([notification()]).mockResolvedValue([]);
    renderPage();

    const row = (await screen.findAllByTestId("notification-row"))[0]!;
    fireEvent.click(within(row).getByTestId("notification-dismiss"));

    await waitFor(() => expect(mockDismiss).toHaveBeenCalledWith("n1"));
    expect(await screen.findByTestId("empty-state")).toHaveTextContent("No notifications");
    expect(screen.queryByTestId("notification-row")).not.toBeInTheDocument();
  });

  it("snoozes until a chosen date and hides the row", async () => {
    const future = new Date();
    future.setDate(future.getDate() + 3);
    const iso = `${future.getFullYear()}-${String(future.getMonth() + 1).padStart(2, "0")}-${String(
      future.getDate(),
    ).padStart(2, "0")}`;

    mockList.mockResolvedValueOnce([notification()]).mockResolvedValue([]);
    renderPage();

    const row = (await screen.findAllByTestId("notification-row"))[0]!;
    fireEvent.change(within(row).getByTestId("notification-snooze-date"), {
      target: { value: iso },
    });
    fireEvent.click(within(row).getByTestId("notification-snooze"));

    await waitFor(() =>
      expect(mockSnooze).toHaveBeenCalledWith("n1", { until: iso }),
    );
    expect(await screen.findByTestId("empty-state")).toHaveTextContent("No notifications");
  });
});
