import type { ReactNode } from "react";
import { LOGIN_URL } from "../api/auth";
import { useSignInError, type AuthState } from "../hooks/useAuth";

type Props = { state: AuthState; onLogout: () => void; children?: ReactNode };

export function AuthControls({ state, onLogout, children }: Props) {
  const signInError = useSignInError();

  return (
    <div className="row">
      {signInError && (
        <span role="alert" className="error">
          Sign-in with Google failed ({signInError}).
        </span>
      )}
      {state.status === "error" && (
        <span role="alert" className="error">
          Couldn't check sign-in.
        </span>
      )}
      {state.status === "needs_reauth" && <span className="muted">Your Google sign-in expired.</span>}
      {(state.status === "signed_out" || state.status === "needs_reauth") && (
        <a className="button primary" href={LOGIN_URL}>
          Sign in with Google
        </a>
      )}
      {state.status === "signed_in" && (
        <>
          {children}
          <button type="button" onClick={onLogout}>
            Sign out
          </button>
        </>
      )}
    </div>
  );
}
