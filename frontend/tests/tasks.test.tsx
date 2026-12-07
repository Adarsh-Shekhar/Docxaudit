/** Task UI tests (Phase 21.6): list + filters, convert-to-task flow, status
 * transitions, edits, and the member read-only view. API layer mocked. */
import { fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter, Route, Routes } from "react-router-dom";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { beforeEach, describe, expect, it, vi } from "vitest";
import type { ReactNode } from "react";
import TasksPage from "@/pages/TasksPage";
import TaskDetailPage from "@/pages/TaskDetailPage";
import ObligationsPage from "@/pages/ObligationsPage";
import * as tasksApi from "@/api/tasks";
import * as usersApi from "@/api/users";
import * as evidenceApi from "@/api/evidence";
import * as documentsApi from "@/api/documents";
import * as obligationsApi from "@/api/obligations";
import { useAuth } from "@/hooks/useAuth";
import { formatDueDate, nextOccurrenceDate } from "@/lib/tasks";
import type { ObligationResponse, TaskResponse } from "@/types/api";

vi.mock("@/api/tasks", () => ({
  listTasks: vi.fn(),
  createTask: vi.fn(),
  getTask: vi.fn(),
  updateTask: vi.fn(),
  getTaskTransitions: vi.fn(),
  getTaskAudit: vi.fn(),
  RECURRENCE_OPTIONS: [
    { value: "none", label: "Does not repeat" },
    { value: "yearly", label: "Yearly" },
    { value: "quarterly", label: "Quarterly" },
    { value: "monthly", label: "Monthly" },
  ],
}));

vi.mock("@/api/users", () => ({ listUsers: vi.fn() }));
vi.mock("@/api/evidence", () => ({
  listEvidence: vi.fn(),
  uploadEvidence: vi.fn(),
  deleteEvidence: vi.fn(),
  downloadEvidence: vi.fn(),
  saveEvidenceFile: vi.fn(),
  formatBytes: (size: number) => `${size} B`,
}));
vi.mock("@/api/documents", () => ({ listDocuments: vi.fn() }));
vi.mock("@/api/obligations", () => ({ listObligations: vi.fn(), getObligation: vi.fn() }));
vi.mock("@/hooks/useAuth", () => ({ useAuth: vi.fn() }));

const mockListTasks = vi.mocked(tasksApi.listTasks);
const mockCreateTask = vi.mocked(tasksApi.createTask);
const mockGetTask = vi.mocked(tasksApi.getTask);
const mockUpdateTask = vi.mocked(tasksApi.updateTask);
const mockTransitions = vi.mocked(tasksApi.getTaskTransitions);
const mockGetTaskAudit = vi.mocked(tasksApi.getTaskAudit);
const mockListUsers = vi.mocked(usersApi.listUsers);
const mockListEvidence = vi.mocked(evidenceApi.listEvidence);
const mockListDocuments = vi.mocked(documentsApi.listDocuments);
const mockListObligations = vi.mocked(obligationsApi.listObligations);
const mockUseAuth = vi.mocked(useAuth);

const ADMIN = {
  id: "u1",
  email: "admin@example.com",
  role: "admin" as const,
  created_at: "2026-01-01T00:00:00Z",
};
const MEMBER = {
  id: "u2",
  email: "member@example.com",
  role: "member" as const,
  created_at: "2026-01-01T00:00:00Z",
};

function authValue(role: "admin" | "member") {
  return {
    user: role === "admin" ? ADMIN : MEMBER,
    org: { id: "o1", name: "Acme", created_at: "2026-01-01T00:00:00Z" },
    isAuthenticated: true,
    initialized: true,
    login: vi.fn(),
    register: vi.fn(),
    logout: vi.fn(),
  };
}

function task(overrides: Partial<TaskResponse> = {}): TaskResponse {
  return {
    id: "t1",
    obligation_id: "ob-1",
    document_id: "doc-1",
    document_filename: "contract.pdf",
    title: "Give 60 days' renewal notice",
    description: "Give 60 days' renewal notice.",
    due_date: "2026-12-20",
    recurrence_rule: "yearly",
    owner_id: "u2",
    owner_email: "member@example.com",
    status: "open",
    is_overdue: false,
    created_at: "2026-12-01T08:00:00Z",
    updated_at: "2026-12-01T08:00:00Z",
    ...overrides,
  };
}

function obligation(overrides: Partial<ObligationResponse> = {}): ObligationResponse {
  return {
    id: "ob-1",
    document_id: "doc-1",
    document_filename: "contract.pdf",
    extracted_clause_id: "c1",
    obligation_type: "renewal",
    description: "The contract renews unless cancelled 60 days before renewal.",
    citation_page: 1,
    citation_offset_start: 0,
    citation_offset_end: 60,
    verified_at: "2026-12-01T08:00:00Z",
    created_at: "2026-12-01T08:00:00Z",
    ...overrides,
  };
}

function renderAt(ui: ReactNode, path: string) {
  const queryClient = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  return render(
    <QueryClientProvider client={queryClient}>
      <MemoryRouter initialEntries={[path]}>
        <Routes>
          <Route path="/tasks" element={ui} />
          <Route path="/tasks/:taskId" element={ui} />
          <Route path="/documents" element={<div />} />
          <Route path="/obligations" element={ui} />
        </Routes>
      </MemoryRouter>
    </QueryClientProvider>,
  );
}

beforeEach(() => {
  vi.clearAllMocks();
  mockUseAuth.mockReturnValue(authValue("admin"));
  mockListUsers.mockResolvedValue([ADMIN, MEMBER]);
  mockListEvidence.mockResolvedValue([]);
  mockListDocuments.mockResolvedValue([]);
  mockListObligations.mockResolvedValue([obligation()]);
  mockListTasks.mockResolvedValue([task()]);
  mockGetTask.mockResolvedValue(task());
  mockTransitions.mockResolvedValue(["done", "in_progress"]);
  mockGetTaskAudit.mockResolvedValue([]);
});

describe("TasksPage (Phase 21.1/21.4)", () => {
  it("lists tasks with owner, due date, status, and source; filters via API", async () => {
    const user = userEvent.setup();
    renderAt(<TasksPage />, "/tasks");

    await screen.findByText("Give 60 days' renewal notice");
    const row = within(screen.getByTestId("task-row"));
    expect(row.getByText("member@example.com")).toBeInTheDocument();
    expect(row.getByText("Open")).toBeInTheDocument();
    expect(row.getByText(formatDueDate("2026-12-20"))).toBeInTheDocument();
    const recurrence = row.getByTestId("task-recurrence-t1");
    expect(recurrence).toHaveTextContent(/Repeats yearly · next/);
    expect(recurrence).toHaveTextContent(/2027/);
    expect(screen.getByTestId("task-source-t1")).toHaveAttribute("href", "/documents/doc-1");

    expect(mockListTasks).toHaveBeenCalledWith({});
    await user.selectOptions(screen.getByLabelText("Status"), "in_progress");
    await waitFor(() =>
      expect(mockListTasks).toHaveBeenLastCalledWith({ status: "in_progress" }),
    );
    expect(screen.getByTestId("clear-task-filters")).toBeInTheDocument();
  });

  it("flags overdue tasks", async () => {
    mockListTasks.mockResolvedValue([task({ is_overdue: true, due_date: "2026-11-01" })]);
    renderAt(<TasksPage />, "/tasks");

    expect(await screen.findByText("Overdue")).toBeInTheDocument();
  });
});

describe("Convert to task (Phase 21.2)", () => {
  it("pre-fills the obligation summary and creates a task", async () => {
    const user = userEvent.setup();
    mockCreateTask.mockResolvedValue(task());
    renderAt(<ObligationsPage />, "/obligations");

    await screen.findByText("The contract renews unless cancelled 60 days before renewal.");
    const convert = screen.getByTestId("convert-ob-1");
    expect(convert).toBeEnabled();
    await user.click(convert);

    expect(screen.getByTestId("convert-dialog")).toBeInTheDocument();
    const titleInput = screen.getByLabelText("Title");
    expect(titleInput).toHaveValue("The contract renews unless cancelled 60 days before renewal.");

    await user.selectOptions(screen.getByLabelText("Owner"), "u2");
    fireEvent.change(screen.getByLabelText("Due date"), { target: { value: "2027-01-15" } });
    await user.selectOptions(screen.getByLabelText("Recurrence"), "quarterly");
    await user.click(screen.getByTestId("convert-submit"));

    await waitFor(() =>
      expect(mockCreateTask).toHaveBeenCalledWith({
        obligation_id: "ob-1",
        title: "The contract renews unless cancelled 60 days before renewal.",
        due_date: "2027-01-15",
        recurrence_rule: "quarterly",
        owner_id: "u2",
      }),
    );
  });

  it("disables conversion for members", async () => {
    mockUseAuth.mockReturnValue(authValue("member"));
    renderAt(<ObligationsPage />, "/obligations");

    await screen.findByText("The contract renews unless cancelled 60 days before renewal.");
    expect(screen.getByTestId("convert-ob-1")).toBeDisabled();
  });
});

describe("TaskDetailPage (Phase 21.3)", () => {
  it("moves a task through server-provided transitions", async () => {
    const user = userEvent.setup();
    mockUpdateTask.mockResolvedValue(task({ status: "done" }));
    renderAt(<TaskDetailPage />, "/tasks/t1");

    expect(await screen.findByTestId("task-status")).toHaveTextContent("Open");
    await user.click(screen.getByTestId("transition-done"));

    await waitFor(() => expect(mockUpdateTask).toHaveBeenCalledWith("t1", { status: "done" }));
    await waitFor(() =>
      expect(screen.getByTestId("task-status")).toHaveTextContent("Done"),
    );
  });

  it("saves edited fields", async () => {
    const user = userEvent.setup();
    mockUpdateTask.mockResolvedValue(task({ title: "Renewal notice — Q1" }));
    renderAt(<TaskDetailPage />, "/tasks/t1");

    const title = await screen.findByLabelText("Title");
    await user.clear(title);
    await user.type(title, "Renewal notice — Q1");
    await user.click(screen.getByTestId("task-save"));

    await waitFor(() =>
      expect(mockUpdateTask).toHaveBeenCalledWith(
        "t1",
        expect.objectContaining({ title: "Renewal notice — Q1", owner_id: "u2" }),
      ),
    );
  });

  it("gives members a read-only view", async () => {
    mockUseAuth.mockReturnValue(authValue("member"));
    renderAt(<TaskDetailPage />, "/tasks/t1");

    await screen.findByText("Give 60 days' renewal notice.");
    expect(screen.queryByTestId("transition-done")).not.toBeInTheDocument();
    expect(screen.queryByTestId("task-save")).not.toBeInTheDocument();
    expect(screen.getByText(/Only an admin can change task status/)).toBeInTheDocument();
    expect(await screen.findByText("No evidence attached yet")).toBeInTheDocument();
  });
});

describe("nextOccurrenceDate (Phase 29.3)", () => {
  it("advances by rule and clamps calendar dates", () => {
    expect(nextOccurrenceDate("2026-06-15", "yearly")).toBe("2027-06-15");
    expect(nextOccurrenceDate("2024-02-29", "yearly")).toBe("2025-02-28");
    expect(nextOccurrenceDate("2026-01-31", "monthly")).toBe("2026-02-28");
    expect(nextOccurrenceDate("2026-11-30", "quarterly")).toBe("2027-02-28");
  });

  it("returns null when the task does not repeat or has no due date", () => {
    expect(nextOccurrenceDate("2026-06-15", "none")).toBeNull();
    expect(nextOccurrenceDate(null, "yearly")).toBeNull();
  });
});
