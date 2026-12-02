/** Evidence UI tests (Phase 22.4/22.6): list, upload, delete permissions. */
import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { MemoryRouter, Route, Routes } from "react-router-dom";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { beforeEach, describe, expect, it, vi } from "vitest";
import TaskDetailPage from "@/pages/TaskDetailPage";
import * as tasksApi from "@/api/tasks";
import * as usersApi from "@/api/users";
import * as evidenceApi from "@/api/evidence";
import { useAuth } from "@/hooks/useAuth";
import type { EvidenceResponse, TaskResponse } from "@/types/api";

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
const mockUploadEvidence = vi.mocked(evidenceApi.uploadEvidence);
const mockDeleteEvidence = vi.mocked(evidenceApi.deleteEvidence);
const mockUseAuth = vi.mocked(useAuth);

const ADMIN = { id: "u1", email: "admin@example.com", role: "admin" as const, created_at: "" };
const MEMBER = { id: "u2", email: "member@example.com", role: "member" as const, created_at: "" };

function authValue(user: typeof ADMIN | typeof MEMBER) {
  return {
    user,
    org: { id: "o1", name: "Acme", created_at: "" },
    isAuthenticated: true,
    initialized: true,
    login: vi.fn(),
    register: vi.fn(),
    logout: vi.fn(),
  };
}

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
    owner_id: "u2",
    owner_email: "member@example.com",
    status: "open",
    is_overdue: false,
    created_at: "2026-12-01T08:00:00Z",
    updated_at: "2026-12-01T08:00:00Z",
  };
}

function evidence(overrides: Partial<EvidenceResponse> = {}): EvidenceResponse {
  return {
    id: "ev-1",
    task_id: "t1",
    filename: "receipt.txt",
    mime_type: "text/plain",
    size_bytes: 12,
    uploaded_by: "u1",
    uploaded_by_email: "admin@example.com",
    uploaded_at: "2026-12-01T09:00:00Z",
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
  mockUseAuth.mockReturnValue(authValue(ADMIN));
  mockGetTask.mockResolvedValue(task());
  mockTransitions.mockResolvedValue(["done", "in_progress"]);
  mockGetTaskAudit.mockResolvedValue([]);
  mockListUsers.mockResolvedValue([ADMIN, MEMBER]);
  mockListEvidence.mockResolvedValue([evidence()]);
});

describe("TaskEvidencePanel (Phase 22)", () => {
  it("lists evidence and lets an admin delete", async () => {
    mockDeleteEvidence.mockResolvedValue(undefined);
    renderPage();

    expect(await screen.findByText("receipt.txt")).toBeInTheDocument();
    expect(screen.getByText(/admin@example\.com ·/)).toBeInTheDocument();

    fireEvent.click(screen.getByTestId("evidence-delete-ev-1"));
    await waitFor(() => expect(mockDeleteEvidence).toHaveBeenCalledWith("ev-1"));
  });

  it("uploads a selected file", async () => {
    mockUploadEvidence.mockResolvedValue(evidence({ id: "ev-2", filename: "proof.pdf" }));
    renderPage();

    await screen.findByText("receipt.txt");
    const file = new File(["proof"], "proof.pdf", { type: "application/pdf" });
    const input = screen.getByTestId("evidence-input");
    fireEvent.change(input, { target: { files: [file] } });
    fireEvent.click(screen.getByTestId("evidence-upload"));

    await waitFor(() => expect(mockUploadEvidence).toHaveBeenCalledWith("t1", file));
  });

  it("hides delete on other people's evidence for members", async () => {
    mockUseAuth.mockReturnValue(authValue(MEMBER));
    mockListEvidence.mockResolvedValue([
      evidence({ id: "ev-1", uploaded_by: "u1", uploaded_by_email: "admin@example.com" }),
      evidence({ id: "ev-2", uploaded_by: "u2", uploaded_by_email: "member@example.com" }),
    ]);
    renderPage();

    await screen.findAllByText("receipt.txt");
    expect(screen.queryByTestId("evidence-delete-ev-1")).not.toBeInTheDocument();
    expect(screen.getByTestId("evidence-delete-ev-2")).toBeInTheDocument();
  });

  it("shows an empty state when nothing is attached", async () => {
    mockListEvidence.mockResolvedValue([]);
    renderPage();

    expect(await screen.findByText("No evidence attached yet")).toBeInTheDocument();
  });
});
