/** Obligations list tests (Phase 19.2/19.3 frontend): rows show citations and
 * deep-link to the exact source clause; filters hit the API with params. */
import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter } from "react-router-dom";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { beforeEach, describe, expect, it, vi } from "vitest";
import ObligationsPage from "@/pages/ObligationsPage";
import * as obligationsApi from "@/api/obligations";
import * as documentsApi from "@/api/documents";
import { useAuth } from "@/hooks/useAuth";
import type { ObligationResponse } from "@/types/api";

vi.mock("@/api/obligations", () => ({
  listObligations: vi.fn(),
  getObligation: vi.fn(),
}));

vi.mock("@/api/documents", () => ({
  listDocuments: vi.fn(),
}));

vi.mock("@/api/users", () => ({ listUsers: vi.fn() }));
vi.mock("@/hooks/useAuth", () => ({ useAuth: vi.fn() }));

const mockListObligations = vi.mocked(obligationsApi.listObligations);
const mockListDocuments = vi.mocked(documentsApi.listDocuments);
const mockUseAuth = vi.mocked(useAuth);

function obligation(overrides: Partial<ObligationResponse> = {}): ObligationResponse {
  return {
    id: "ob-1",
    document_id: "doc-1",
    document_filename: "contract.pdf",
    extracted_clause_id: "clause-1",
    obligation_type: "renewal",
    description: "The contract renews annually unless cancelled with notice.",
    citation_page: 2,
    citation_offset_start: 120,
    citation_offset_end: 170,
    verified_at: "2026-12-01T08:00:00Z",
    created_at: "2026-12-01T08:00:00Z",
    ...overrides,
  };
}

function renderPage() {
  const queryClient = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  return render(
    <QueryClientProvider client={queryClient}>
      <MemoryRouter>
        <ObligationsPage />
      </MemoryRouter>
    </QueryClientProvider>,
  );
}

beforeEach(() => {
  vi.clearAllMocks();
  mockListDocuments.mockResolvedValue([]);
  mockListObligations.mockResolvedValue([obligation()]);
  mockUseAuth.mockReturnValue({
    user: {
      id: "u1",
      email: "admin@example.com",
      role: "admin",
      created_at: "2026-01-01T00:00:00Z",
    },
    org: { id: "o1", name: "Acme", created_at: "2026-01-01T00:00:00Z" },
    isAuthenticated: true,
    initialized: true,
    login: vi.fn(),
    register: vi.fn(),
    logout: vi.fn(),
  });
});

describe("ObligationsPage (Phase 19)", () => {
  it("lists obligations with citation and links to the highlighted source clause", async () => {
    renderPage();

    await screen.findByText("The contract renews annually unless cancelled with notice.");
    expect(screen.getByTestId("obligation-row")).toBeInTheDocument();
    expect(screen.getByText(/p\. 2 · chars 120–170/)).toBeInTheDocument();

    const link = screen.getByTestId("source-link-ob-1");
    expect(link).toHaveAttribute("href", "/documents/doc-1?clauseId=clause-1");

    // Task conversion is available to admins since Phase 21.
    expect(screen.getByTestId("convert-ob-1")).toBeEnabled();
  });

  it("filters by type through the API layer", async () => {
    renderPage();
    const user = userEvent.setup();

    await screen.findByText("The contract renews annually unless cancelled with notice.");
    expect(mockListObligations).toHaveBeenCalledWith({});

    await user.selectOptions(screen.getByLabelText("Type"), "payment_trigger");

    await waitFor(() =>
      expect(mockListObligations).toHaveBeenLastCalledWith({ obligationType: "payment_trigger" }),
    );
    expect(screen.getByTestId("clear-filters")).toBeInTheDocument();
  });

  it("shows an empty state when no obligations exist", async () => {
    mockListObligations.mockResolvedValue([]);
    renderPage();

    expect(await screen.findByTestId("empty-state")).toHaveTextContent("No obligations yet");
  });
});
