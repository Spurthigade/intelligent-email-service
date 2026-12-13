import { useEffect, useRef, useState } from "react";
import { ApiError } from "../api/client";
import { openConversation, type OpenedConversation } from "../api/conversations";

export type OpenConversationState =
  | { status: "loading" }
  | { status: "error"; message: string }
  | { status: "loaded"; conversation: OpenedConversation };

/** Opens the Conversation once per id; `onOpened` runs after the backend has marked it read. */
export function useOpenConversation(id: string, onOpened: (id: string) => void): OpenConversationState {
  const [state, setState] = useState<OpenConversationState>({ status: "loading" });
  const onOpenedRef = useRef(onOpened);
  onOpenedRef.current = onOpened;

  useEffect(() => {
    let current = true;
    setState({ status: "loading" });
    openConversation(id).then(
      (conversation) => {
        if (!current) return;
        setState({ status: "loaded", conversation });
        onOpenedRef.current(id);
      },
      (error: unknown) => {
        if (!current) return;
        const message = error instanceof ApiError ? error.message : "Couldn't reach the backend.";
        setState({ status: "error", message });
      },
    );
    return () => {
      current = false;
    };
  }, [id]);

  return state;
}
