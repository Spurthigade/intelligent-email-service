import { invalid, isRecord, request } from "./client";

export type AuthStatus = "signed_out" | "signed_in" | "needs_reauth";

export const LOGIN_URL = "/api/auth/login";

function parseAuthStatus(data: unknown): AuthStatus {
  if (!isRecord(data)) return invalid("auth status");
  const { status } = data;
  if (status === "signed_out" || status === "signed_in" || status === "needs_reauth") return status;
  return invalid("auth status");
}

export function fetchAuthStatus(): Promise<AuthStatus> {
  return request("GET", "/auth/status", parseAuthStatus);
}

export function signOut(): Promise<AuthStatus> {
  return request("POST", "/auth/logout", parseAuthStatus);
}
