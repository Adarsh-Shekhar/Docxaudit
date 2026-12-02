/** Evidence endpoints (Phase 22): upload, list, download (base64 JSON),
 * delete. Access is org-scoped server-side; deletion is uploader-or-admin. */
import { api } from "./client";
import type { EvidenceContentResponse, EvidenceResponse } from "@/types/api";

export async function listEvidence(taskId: string): Promise<EvidenceResponse[]> {
  const { data } = await api.get<EvidenceResponse[]>(`/tasks/${taskId}/evidence`);
  return data;
}

export async function uploadEvidence(taskId: string, file: File): Promise<EvidenceResponse> {
  const form = new FormData();
  form.append("file", file);
  const { data } = await api.post<EvidenceResponse>(`/tasks/${taskId}/evidence`, form);
  return data;
}

export async function deleteEvidence(evidenceId: string): Promise<void> {
  await api.delete(`/evidence/${evidenceId}`);
}

export async function downloadEvidence(evidenceId: string): Promise<EvidenceContentResponse> {
  const { data } = await api.get<EvidenceContentResponse>(`/evidence/${evidenceId}`);
  return data;
}

/** Save a downloaded base64 payload as a file in the browser. */
export function saveEvidenceFile(payload: EvidenceContentResponse): void {
  const binary = atob(payload.content_base64);
  const bytes = new Uint8Array(binary.length);
  for (let i = 0; i < binary.length; i += 1) {
    bytes[i] = binary.charCodeAt(i);
  }
  const blob = new Blob([bytes], { type: payload.mime_type });
  const url = URL.createObjectURL(blob);
  const anchor = document.createElement("a");
  anchor.href = url;
  anchor.download = payload.filename;
  anchor.click();
  URL.revokeObjectURL(url);
}

export function formatBytes(size: number): string {
  if (size < 1024) return `${size} B`;
  if (size < 1024 * 1024) return `${(size / 1024).toFixed(1)} KB`;
  return `${(size / (1024 * 1024)).toFixed(1)} MB`;
}
