/** Notification endpoints (Phase 28), backed by the Phase 26/27 API. */
import { api } from "./client";
import type {
  NotificationChannel,
  NotificationPreferences,
  NotificationPreferencesUpdate,
  NotificationResponse,
  SnoozeRequest,
} from "@/types/api";

export interface NotificationFilters {
  read?: boolean;
  channel?: NotificationChannel;
  includeSnoozed?: boolean;
  limit?: number;
}

export async function listNotifications(
  filters: NotificationFilters = {},
): Promise<NotificationResponse[]> {
  const params: Record<string, string | number | boolean> = {};
  if (filters.read !== undefined) params.read = filters.read;
  if (filters.channel) params.channel = filters.channel;
  if (filters.includeSnoozed) params.include_snoozed = true;
  if (filters.limit !== undefined) params.limit = filters.limit;

  const { data } = await api.get<NotificationResponse[]>("/notifications", { params });
  return data;
}

export async function markNotificationRead(
  notificationId: string,
): Promise<NotificationResponse> {
  const { data } = await api.patch<NotificationResponse>(
    `/notifications/${notificationId}/read`,
  );
  return data;
}

export async function dismissNotification(
  notificationId: string,
): Promise<NotificationResponse> {
  const { data } = await api.post<NotificationResponse>(
    `/notifications/${notificationId}/dismiss`,
  );
  return data;
}

export async function snoozeNotification(
  notificationId: string,
  body: SnoozeRequest,
): Promise<NotificationResponse> {
  const { data } = await api.post<NotificationResponse>(
    `/notifications/${notificationId}/snooze`,
    body,
  );
  return data;
}

export async function getNotificationPreferences(): Promise<NotificationPreferences> {
  const { data } = await api.get<NotificationPreferences>("/notifications/preferences");
  return data;
}

export async function updateNotificationPreferences(
  body: NotificationPreferencesUpdate,
): Promise<NotificationPreferences> {
  const { data } = await api.patch<NotificationPreferences>(
    "/notifications/preferences",
    body,
  );
  return data;
}
