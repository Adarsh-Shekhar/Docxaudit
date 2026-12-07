/** Audit timeline UI tests (Phase 23.3/23.4). */
import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { MemoryRouter, Route, Routes } from "react-router-dom";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { beforeEach, describe, expect, it, vi } from "vitest";
import TaskDetailPage from "@/pages/TaskDetailPage";
import { describeAuditEntry } from "@/components/TaskAuditTimeline";
import * as tasksApi from "@/api/tasks";
import * as usersApi from "@/api/users";
import * as evidenceApi from "@/api/evidence";
import { useAuth } from "@/hooks/useAuth";
import type { TaskAuditEntry, TaskResponse } from "@/types/api";

vi.mock("@/api/tasks", () => ({
  getTask: vi.fn(),
  getTaskTransitions: vi.fn(),
  getTaskAudit: vi.fn(),
  updateTask: vi.fn(),
  listTasks: vi.fn(),
  createTask: vi.fn(),
  RECURRENCE_OPTIONS: [
    { value: "none", label: "Does not repeat" },
    { value: "yearly", label: "Yearly" },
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
vi.mock("@/hooks/useAuth", () => ({ useAuth: vi.fn() }));

const mockGetTask = vi.mocked(tasksApi.getTask);
const mockTransitions = vi.mocked(tasksApi.getTaskTransitions);
const mockGetTaskAudit = vi.mocked(tasksApi.getTaskAudit);
const mockListUsers = vi.mocked(usersApi.listUsers);
const mockListEvidence = vi.mocked(evidenceApi.listEvidence);
const mockUseAuth = vi.mocked(useAuth);

const ADMIN = { id: "u1", email: "admin@example.com", role: "admin" as const, created_at: "" };

function task(): TaskResponse {
  return {
    id: "t1",
    obligation_id: "ob-1",
    document_id: "doc-1",
    document_filename: "contract.pdf",
    title: "Give 60 days' renewal notice",
    description: "Give 60 days' renewal notice.",
    due_date: "2026-12-20",
    recurrence_rule: "yearly",
    owner_id: "u1",
    owner_email: "admin@example.com",
    status: "open",
    is_overdue: false,
    created_at: "2026-12-01T08:00:00Z",
    updated_at: "2026-12-01T08:00:00Z",
  };
}

function entry(overrides: Partial<TaskAuditEntry> = {}): TaskAuditEntry {
  return {
    id: "a1",
    actor_id: "u1",
    actor_email: "admin@example.com",
    entity_type: "task",
    entity_id: "t1",
    action: "task.created",
    timestamp: "2026-12-01T08:00:00Z",
    details: { title: "Give 60 days' renewal notice" },
    ...overrides,
  };
}

function renderPage() {
  const queryClient = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  return render(
    <QueryClientProvider client={queryClient}>
      <MemoryRouter initialEntries={["/tasks/t1"]}>
        <Routes>
          <Route path="/tasks/:taskId" element={<TaskDetailPage />} />
        </Routes>
      </MemoryRouter>
    </QueryClientProvider>,
  );
}

beforeEach(() => {
  vi.clearAllMocks();
  mockUseAuth.mockReturnValue({
    user: ADMIN,
    org: { id: "o1", name: "Acme", created_at: "" },
    isAuthenticated: true,
    initialized: true,
    login: vi.fn(),
    register: vi.fn(),
    logout: vi.fn(),
  });
  mockGetTask.mockResolvedValue(task());
  mockTransitions.mockResolvedValue(["done", "in_progress"]);
  mockListUsers.mockResolvedValue([ADMIN]);
  mockListEvidence.mockResolvedValue([]);
  mockGetTaskAudit.mockResolvedValue([entry()]);
});

describe("TaskAuditTimeline (Phase 23)", () => {
  it("renders task, status, and evidence events as sentences", async () => {
    mockGetTaskAudit.mockResolvedValue([
      entry({
        id: "a4",
        action: "evidence.deleted",
        entity_type: "evidence_attachment",
        details: { task_id: "t1", filename: "receipt.txt" },
      }),
      entry({
        id: "a3",
        action: "task.updated",
        details: { changes: { status: { from: "open", to: "done" } } },
      }),
      entry({
        id: "a2",
        action: "evidence.uploaded",
        entity_type: "evidence_attachment",
        details: { task_id: "t1", filename: "receipt.txt" },
      }),
      entry(),
    ]);

    renderPage();

    expect(await screen.findByText(/changed status from Open to Done/)).toBeInTheDocument();
    expect(screen.getByText(/attached evidence “receipt.txt”/)).toBeInTheDocument();
    expect(screen.getByText(/removed evidence “receipt.txt”/)).toBeInTheDocument();
    expect(screen.getByText(/created this task/)).toBeInTheDocument();
    expect(screen.getAllByTestId("audit-entry")).toHaveLength(4);
  });

  it("shows an empty state when nothing is recorded", async () => {
    mockGetTaskAudit.mockResolvedValue([]);
    renderPage();

    expect(await screen.findByText("No changes recorded yet")).toBeInTheDocument();
  });

  it("surfaces a load error and retries", async () => {
    mockGetTaskAudit.mockRejectedValueOnce(new Error("boom")).mockResolvedValueOnce([entry()]);
    renderPage();

    fireEvent.click(await screen.findByRole("button", { name: /retry/i }));
    await waitFor(() => expect(mockGetTaskAudit).toHaveBeenCalledTimes(2));
    expect(await screen.findByText(/created this task/)).toBeInTheDocument();
  });
});

describe("describeAuditEntry", () => {
  it("lists edited fields with readable labels", () => {
    expect(
      describeAuditEntry(
        entry({
          action: "task.updated",
          details: {
            changes: {
              due_date: { from: "2026-12-01", to: "2026-12-20" },
              recurrence_rule: { from: "none", to: "yearly" },
            },
          },
        }),
      ),
    ).toBe("updated due date, recurrence");
  });

  it("describes an auto-generated next occurrence", () => {
    expect(
      describeAuditEntry(
        entry({
          action: "task.recurred",
          details: { recurrence_rule: "yearly", due_date: "2027-06-15" },
        }),
      ),
    ).toMatch(/^completed the previous occurrence and auto-created this one, due .*2027/);
  });
});
