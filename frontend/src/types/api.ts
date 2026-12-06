/**
 * API type definitions mirroring backend Pydantic schemas (Phase 14.8).
 *
 * Keep in sync manually for v1 (consider OpenAPI codegen later — plan note).
 * Field names are camelCase on the frontend only where the backend uses
 * them; the backend uses snake_case, so we mirror it exactly to avoid a
 * mapping layer drifting out of sync.
 */

// ── auth ─────────────────────────────────────────────────────────────────────

export interface TokenResponse {
  access_token: string;
  refresh_token: string;
  token_type: string;
}

export interface UserResponse {
  id: string;
  email: string;
  role: "admin" | "member";
  created_at: string;
}

export interface OrganizationResponse {
  id: string;
  name: string;
  created_at: string;
}

export interface RegisterRequest {
  email: string;
  password: string;
  organization_name: string;
}

export interface LoginRequest {
  email: string;
  password: string;
}

// ── documents ────────────────────────────────────────────────────────────────

export interface DocumentResponse {
  id: string;
  filename: string;
  mime_type: string;
  version: number;
  parent_document_id: string | null;
  uploaded_at: string;
}

export type ExtractionStatus =
  | "not_started"
  | "queued"
  | "parsing"
  | "filtering"
  | "extracting"
  | "scoring"
  | "persisting"
  | "completed"
  | "failed";

export interface ExtractionStatusResponse {
  status: ExtractionStatus;
  progress: { done: number; total: number } | null;
  error: string | null;
}

// ── clauses (Phase 13 API) ───────────────────────────────────────────────────

export type ObligationType =
  | "renewal"
  | "termination_notice"
  | "payment_trigger"
  | "evidence_compliance"
  | "other";

export type ClauseStatus = "pending" | "accepted" | "edited" | "rejected";

/** Bounding box in PDF points (x0, y0, x1, y1) — Phase 17.2 decision. */
export interface BBox {
  page_number: number;
  x0: number;
  y0: number;
  x1: number;
  y1: number;
}

export interface ClauseResponse {
  id: string;
  document_id: string;
  obligation_type: ObligationType;
  plain_language_text: string;
  raw_source_text: string;
  page_number: number | null;
  char_start: number;
  char_end: number;
  confidence_score: number;
  status: ClauseStatus;
  created_at: string;
  /** Present for PDF clauses; null/absent for DOCX (text view instead). */
  bbox?: BBox | null;
}

export interface ReviewProgress {
  reviewed: number;
  total: number;
}

export interface ClauseListResponse {
  clauses: ClauseResponse[];
  progress: ReviewProgress;
}

export interface ClauseUpdateRequest {
  action: "accept" | "edit" | "reject";
  plain_language_text?: string;
  obligation_type?: ObligationType;
}

// ── obligations (Phase 19) ───────────────────────────────────────────────────

export interface ObligationResponse {
  id: string;
  document_id: string;
  document_filename: string;
  extracted_clause_id: string | null;
  obligation_type: ObligationType;
  description: string;
  citation_page: number | null;
  citation_offset_start: number;
  citation_offset_end: number;
  verified_at: string;
  created_at: string;
}

// ── tasks (Phase 20/21) ──────────────────────────────────────────────────────

export type TaskStatus = "open" | "in_progress" | "done";

export type RecurrenceRule = "none" | "yearly" | "monthly" | "quarterly";

export interface TaskResponse {
  id: string;
  obligation_id: string | null;
  document_id: string | null;
  document_filename: string | null;
  title: string;
  description: string;
  due_date: string | null;
  recurrence_rule: RecurrenceRule;
  owner_id: string;
  owner_email: string;
  status: TaskStatus;
  is_overdue: boolean;
  created_at: string;
  updated_at: string;
}

export interface TaskCreateRequest {
  obligation_id?: string | null;
  title?: string;
  description?: string;
  due_date?: string | null;
  recurrence_rule?: RecurrenceRule;
  owner_id: string;
}

export interface TaskUpdateRequest {
  title?: string;
  description?: string;
  due_date?: string | null;
  recurrence_rule?: RecurrenceRule;
  owner_id?: string;
  status?: TaskStatus;
}

// ── evidence (Phase 22) ──────────────────────────────────────────────────────

export interface EvidenceResponse {
  id: string;
  task_id: string;
  filename: string;
  mime_type: string;
  size_bytes: number;
  uploaded_by: string;
  uploaded_by_email: string;
  uploaded_at: string;
}

export interface EvidenceContentResponse {
  filename: string;
  mime_type: string;
  size_bytes: number;
  content_base64: string;
}

// ── audit (Phase 23) ────────────────────────────────────────────────────────

export interface TaskAuditEntry {
  id: string;
  actor_id: string;
  actor_email: string;
  entity_type: string;
  entity_id: string;
  action: string;
  timestamp: string;
  details: Record<string, unknown> | null;
}

// ── calendar (Phase 24/25) ──────────────────────────────────────────────────

export interface CalendarEventResponse {
  id: string;
  title: string;
  due_date: string;
  status: TaskStatus;
  owner_id: string;
  owner_email: string;
  obligation_type: string | null;
  document_id: string | null;
  document_filename: string | null;
}

// ── notifications (Phase 28) ─────────────────────────────────────────────────

export type NotificationChannel = "email" | "in_app";
export type NotificationStatus = "scheduled" | "sent" | "failed" | "dismissed";

export interface NotificationResponse {
  id: string;
  task_id: string;
  task_title: string;
  channel: NotificationChannel;
  lead_time_days: number | null;
  scheduled_for: string;
  sent_at: string | null;
  status: NotificationStatus;
  read_at: string | null;
  snoozed_until: string | null;
  dismissed: boolean;
}

export interface NotificationPreferences {
  lead_time_days: number | null;
  email_enabled: boolean;
  in_app_enabled: boolean;
}

export interface NotificationPreferencesUpdate {
  lead_time_days?: number | null;
  email_enabled?: boolean;
  in_app_enabled?: boolean;
}

export interface SnoozeRequest {
  /** Snooze for N days from now (send exactly one of `days`/`until`). */
  days?: number;
  /** Inclusive calendar day (YYYY-MM-DD). */
  until?: string;
}

export interface NotificationScanResponse {
  created: number;
  emails_sent: number;
  emails_failed: number;
  emails_skipped: number;
}

// ── API errors ───────────────────────────────────────────────────────────────

export interface ApiError {
  detail: string | { message: string; current_status?: string } | Array<Record<string, unknown>>;
}
