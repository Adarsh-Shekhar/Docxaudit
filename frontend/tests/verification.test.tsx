/** Verification UI tests (Phase 18.7): accept/edit/reject flows, progress
 * updates, low-confidence flagging + sort order, member read-only view, and
 * the fully-reviewed checkpoint. API layer mocked — no backend.
 */
import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter, Route, Routes } from "react-router-dom";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { beforeEach, describe, expect, it, vi } from "vitest";
import DocumentReviewPage from "@/pages/DocumentReviewPage";
import * as documentsApi from "@/api/documents";
import { useAuth } from "@/hooks/useAuth";
import type { ClauseListResponse, ClauseResponse } from "@/types/api";

vi.mock("@/api/documents", () => ({
  listClauses: vi.fn(),
  decideClause: vi.fn(),
  getDocumentText: vi.fn(),
}));

vi.mock("@/api/content", () => ({
  fetchDocumentBytes: vi.fn(async () => new Uint8Array([1, 2, 3])),
}));

vi.mock("@/hooks/useAuth", () => ({ useAuth: vi.fn() }));

// react-pdf never loads in jsdom; the review page renders the DOCX text view
// in these tests anyway, so the PDF viewer is stubbed.
vi.mock("@/components/DocumentViewer", () => ({
  default: () => <div data-testid="pdf-viewer-stub" />,
}));

const mockListClauses = vi.mocked(documentsApi.listClauses);
const mockDecide = vi.mocked(documentsApi.decideClause);
const mockGetText = vi.mocked(documentsApi.getDocumentText);
const mockUseAuth = vi.mocked(useAuth);

const DOCX = {
  filename: "contract.docx",
  mime_type: "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
  text: "The contract renews annually unless cancelled. Fees are due quarterly.",
};

function clause(overrides: Partial<ClauseResponse> = {}): ClauseResponse {
  return {
    id: "c1",
    document_id: "doc-1",
    obligation_type: "renewal",
    plain_language_text: "The contract renews annually unless cancelled.",
    raw_source_text: "The contract renews annually unless cancelled.",
    page_number: 1,
    char_start: 0,
    char_end: 46,
    confidence_score: 0.9,
    status: "pending",
    created_at: "2026-01-01T00:00:00Z",
    bbox: null,
    ...overrides,
  };
}

function listResponse(clauses: ClauseResponse[]): ClauseListResponse {
  return {
    clauses,
    progress: {
      reviewed: clauses.filter((c) => c.status !== "pending").length,
      total: clauses.length,
    },
  };
}

function renderPage() {
  const queryClient = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  return render(
    <QueryClientProvider client={queryClient}>
      <MemoryRouter initialEntries={["/documents/doc-1"]}>
        <Routes>
          <Route path="/documents/:documentId" element={<DocumentReviewPage />} />
        </Routes>
      </MemoryRouter>
    </QueryClientProvider>,
  );
}

function authValue(role: "admin" | "member") {
  return {
    user: {
      id: "u1",
      email: "user@example.com",
      role,
      organization_id: "o1",
      created_at: "2026-01-01T00:00:00Z",
    },
    org: { id: "o1", name: "Acme", created_at: "2026-01-01T00:00:00Z" },
    isAuthenticated: true,
    initialized: true,
    login: vi.fn(),
    register: vi.fn(),
    logout: vi.fn(),
  };
}

beforeEach(() => {
  vi.clearAllMocks();
  localStorage.clear();
  mockUseAuth.mockReturnValue(authValue("admin"));
  mockGetText.mockResolvedValue(DOCX);
  mockDecide.mockImplementation(async (clauseId) => clause({ id: clauseId, status: "accepted" }));
});

describe("DocumentReviewPage — verification UI (Phase 18)", () => {
  it("flags low-confidence clauses and sorts them to the top (never hides)", async () => {
    const high = clause({ id: "high", confidence_score: 0.92 });
    const low = clause({ id: "low", confidence_score: 0.45, char_start: 50 });
    mockListClauses.mockResolvedValue(listResponse([high, low]));

    renderPage();

    await screen.findByTestId("clause-card-low");

    // Progress (18.4) starts at zero.
    expect(screen.getByTestId("review-progress")).toHaveTextContent("0 of 2 clauses reviewed");

    // Low confidence is flagged; high confidence is not (18.1).
    expect(screen.getByTestId("low-confidence-low")).toHaveTextContent(/low confidence/i);
    expect(screen.queryByTestId("low-confidence-high")).not.toBeInTheDocument();

    // Sorted toward the top for review, but BOTH clauses are rendered (R-4).
    const cardIds = screen
      .getAllByTestId(/^clause-card-/)
      .map((card) => card.getAttribute("data-testid"));
    expect(cardIds).toEqual(["clause-card-low", "clause-card-high"]);

    // Disclaimer sits next to the extracted text (18.6).
    expect(screen.getByTestId("review-disclaimer")).toHaveTextContent(/not legal advice/i);
  });

  it("accepts a clause and refreshes progress (18.2/18.3)", async () => {
    const c1 = clause({ id: "c1" });
    const c2 = clause({ id: "c2", char_start: 50, plain_language_text: "Fees are due quarterly." });

    mockListClauses
      .mockResolvedValueOnce(listResponse([c1, c2]))
      .mockResolvedValue(listResponse([{ ...c1, status: "accepted" }, c2]));
    mockDecide.mockResolvedValue({ ...c1, status: "accepted" });

    renderPage();
    const user = userEvent.setup();

    await screen.findByTestId("clause-card-c1");
    await user.click(screen.getByTestId("accept-c1"));

    await waitFor(() => expect(mockDecide).toHaveBeenCalledWith("c1", { action: "accept" }));
    await waitFor(() =>
      expect(screen.getByTestId("review-progress")).toHaveTextContent("1 of 2 clauses reviewed"),
    );
    expect(await screen.findByTestId("clause-status-c1")).toHaveTextContent("Accepted");
  });

  it("edits the plain-language text and type inline (18.2/18.3)", async () => {
    const c1 = clause({ id: "c1" });
    mockListClauses.mockResolvedValue(listResponse([c1]));
    renderPage();
    const user = userEvent.setup();

    await screen.findByTestId("clause-card-c1");
    await user.click(screen.getByTestId("edit-c1"));

    const textarea = screen.getByLabelText("Plain-language summary");
    await user.clear(textarea);
    await user.type(textarea, "Renews yearly unless cancelled with 30 days notice.");
    await user.selectOptions(screen.getByLabelText("Obligation type"), "termination_notice");
    await user.click(screen.getByTestId("save-edit-c1"));

    await waitFor(() =>
      expect(mockDecide).toHaveBeenCalledWith("c1", {
        action: "edit",
        plain_language_text: "Renews yearly unless cancelled with 30 days notice.",
        obligation_type: "termination_notice",
      }),
    );
  });

  it("requires confirmation before rejecting (18.2)", async () => {
    const c1 = clause({ id: "c1" });
    mockListClauses.mockResolvedValue(listResponse([c1]));
    renderPage();
    const user = userEvent.setup();

    await screen.findByTestId("clause-card-c1");
    await user.click(screen.getByTestId("reject-c1"));

    expect(screen.getByTestId("confirm-reject-c1")).toBeInTheDocument();
    expect(mockDecide).not.toHaveBeenCalled();

    await user.click(screen.getByTestId("confirm-reject-button-c1"));
    await waitFor(() => expect(mockDecide).toHaveBeenCalledWith("c1", { action: "reject" }));
  });

  it("surfaces a 409 (already decided) without breaking the page (18.3)", async () => {
    const c1 = clause({ id: "c1" });
    mockListClauses.mockResolvedValue(listResponse([c1]));
    mockDecide.mockRejectedValue(
      Object.assign(new Error("conflict"), {
        isAxiosError: true,
        response: { status: 409, data: { detail: { message: "Clause already decided" } } },
      }),
    );
    renderPage();
    const user = userEvent.setup();

    await screen.findByTestId("clause-card-c1");
    await user.click(screen.getByTestId("accept-c1"));

    expect(await screen.findByTestId("decision-error")).toHaveTextContent("Clause already decided");
  });

  it("shows a read-only view for members (18.7)", async () => {
    mockUseAuth.mockReturnValue(authValue("member"));
    mockListClauses.mockResolvedValue(listResponse([clause({ id: "c1" })]));

    renderPage();
    await screen.findByTestId("clause-card-c1");

    expect(screen.getByTestId("read-only-note")).toHaveTextContent(/read-only/i);
    expect(screen.queryByTestId("accept-c1")).not.toBeInTheDocument();
    expect(screen.queryByTestId("edit-c1")).not.toBeInTheDocument();
    expect(screen.queryByTestId("reject-c1")).not.toBeInTheDocument();
  });

  it("shows the fully-reviewed checkpoint and records acknowledgment (18.5)", async () => {
    const accepted = clause({ id: "a1", status: "accepted" });
    const rejected = clause({
      id: "r1",
      status: "rejected",
      char_start: 50,
      plain_language_text: "Fees are due quarterly.",
    });
    mockListClauses.mockResolvedValue(listResponse([accepted, rejected]));

    renderPage();
    const user = userEvent.setup();

    const panel = await screen.findByTestId("review-complete-panel");
    expect(panel).toHaveTextContent("All 2 clauses reviewed");
    expect(screen.getByTestId("confirmed-obligations")).toHaveTextContent(
      "The contract renews annually unless cancelled.",
    );
    expect(screen.getByTestId("review-progress")).toHaveTextContent("2 of 2 clauses reviewed");

    await user.click(screen.getByTestId("acknowledge-review"));

    expect(await screen.findByTestId("review-acknowledged")).toHaveTextContent(
      /you acknowledged this review/i,
    );
    expect(localStorage.getItem("obt.review-ack.doc-1")).toBeTruthy();
  });

  it("selects a clause from the keyboard and announces it (33.2/33.4)", async () => {
    const c1 = clause({ id: "c1" });
    mockListClauses.mockResolvedValue(listResponse([c1]));
    renderPage();
    const user = userEvent.setup();

    await screen.findByTestId("clause-card-c1");
    screen.getByTestId("select-c1").focus();
    await user.keyboard("{Enter}");

    expect(screen.getByTestId("clause-card-c1")).toHaveAttribute("data-selected", "true");
    expect(screen.getByTestId("clause-announcement")).toHaveTextContent(
      "Selected clause: Renewal, page 1",
    );
  });
});
