import { useCallback, useEffect, useState } from "react";
import { fetchAuthStatus, signOut, type AuthStatus } from "../api/auth";

export type AuthState = { status: "loading" } | { status: "error" } | { status: AuthStatus };

export function useAuth() {
  const [state, setState] = useState<AuthState>({ status: "loading" });

  useEffect(() => {
    let cancelled = false;
    fetchAuthStatus().then(
      (status) => !cancelled && setState({ status }),
      () => !cancelled && setState({ status: "error" }),
    );
    return () => {
      cancelled = true;
    };
  }, []);

  /** Re-checks the status, e.g. after Google may have rejected the saved login. */
  const refresh = useCallback(async () => {
    try {
      setState({ status: await fetchAuthStatus() });
    } catch {
      setState({ status: "error" });
    }
  }, []);

  const logout = useCallback(async () => {
    try {
      setState({ status: await signOut() });
    } catch {
      setState({ status: "error" });
    }
  }, []);

  return { state, logout, refresh };
}

/** Reads and clears the `auth_error` the backend adds after a failed sign-in. */
export function useSignInError(): string | null {
  const [error] = useState(() => new URLSearchParams(window.location.search).get("auth_error"));

  useEffect(() => {
    if (error) window.history.replaceState(null, "", window.location.pathname);
  }, [error]);

  return error;
}
