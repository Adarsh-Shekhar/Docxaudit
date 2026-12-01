/** Org member listing (Phase 21: task owner dropdown). */
import { api } from "./client";
import type { UserResponse } from "@/types/api";

export async function listUsers(): Promise<UserResponse[]> {
  const { data } = await api.get<UserResponse[]>("/users");
  return data;
}
