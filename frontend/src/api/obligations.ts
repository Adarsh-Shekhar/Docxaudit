/** Obligations endpoints (Phase 19). Read-only: obligations exist only via
 * human clause decisions; task conversion arrives in Phase 21. */
import { api } from "./client";
import type { ObligationResponse, ObligationType } from "@/types/api";

export interface ObligationFilters {
  documentId?: string;
  obligationType?: ObligationType;
  /** Calendar dates, YYYY-MM-DD — inclusive range on verified_at (UTC). */
  verifiedFrom?: string;
  verifiedTo?: string;
}

export async function listObligations(
  filters: ObligationFilters = {},
): Promise<ObligationResponse[]> {
  const params: Record<string, string> = {};
  if (filters.documentId) params.document_id = filters.documentId;
  if (filters.obligationType) params.obligation_type = filters.obligationType;
  if (filters.verifiedFrom) params.verified_from = filters.verifiedFrom;
  if (filters.verifiedTo) params.verified_to = filters.verifiedTo;

  const { data } = await api.get<ObligationResponse[]>("/obligations", { params });
  return data;
}

export async function getObligation(obligationId: string): Promise<ObligationResponse> {
  const { data } = await api.get<ObligationResponse>(`/obligations/${obligationId}`);
  return data;
}
