import { useEffect, useState } from "react";
import { ApiError } from "../api/client";
import { requestAssistance, type Assistance } from "../api/conversations";

export type AssistanceState =
  | { status: "loading" }
  | { status: "error"; message: string }
  | { status: "loaded"; assistance: Assistance };

/** The summary and suggested reply: `remembered` if there is one, otherwise asked from the model. */
export function useAssistance(conversationId: string, remembered: Assistance | null): AssistanceState {
  const [state, setState] = useState<AssistanceState>(
    remembered ? { status: "loaded", assistance: remembered } : { status: "loading" },
  );

  useEffect(() => {
    if (remembered) return;
    let current = true;
    requestAssistance(conversationId).then(
      (assistance) => current && setState({ status: "loaded", assistance }),
      (error: unknown) => {
        const message = error instanceof ApiError ? error.message : "Couldn't reach the backend.";
        if (current) setState({ status: "error", message });
      },
    );
    return () => {
      current = false;
    };
  }, [conversationId, remembered]);

  return state;
}
