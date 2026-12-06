/** Calendar endpoint (Phase 25), backed by the Phase 24 API. */
import { api } from "./client";
import type { CalendarEventResponse } from "@/types/api";

/** Tasks due in `[from, to]` (inclusive ISO dates; server caps the range). */
export async function listCalendarEvents(
  from: string,
  to: string,
): Promise<CalendarEventResponse[]> {
  const { data } = await api.get<CalendarEventResponse[]>("/calendar", {
    params: { from, to },
  });
  return data;
}
