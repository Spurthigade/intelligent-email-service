import { useState } from "react";
import { ApiError } from "../api/client";
import { reviseDraft, sendReply, type ChatTurn } from "../api/conversations";

export type ReplyStatus = "editing" | "revising" | "confirming" | "sending" | "sent";

const messageOf = (error: unknown) => (error instanceof ApiError ? error.message : "Couldn't reach the backend.");

/** The draft, the revision chat and sending, all kept only while the drawer is open. */
export function useReply(conversationId: string, suggestedReply: string, onAuthExpired: () => void) {
  const [draft, setDraft] = useState(suggestedReply);
  const [history, setHistory] = useState<ChatTurn[]>([]);
  const [status, setStatus] = useState<ReplyStatus>("editing");
  const [error, setError] = useState<string | null>(null);

  async function revise(instruction: string): Promise<boolean> {
    setStatus("revising");
    setError(null);
    try {
      const revised = await reviseDraft(conversationId, { history, draft, instruction });
      setHistory([...history, { role: "user", content: instruction }, { role: "assistant", content: revised }]);
      setDraft(revised);
      return true;
    } catch (caught) {
      setError(messageOf(caught));
      return false;
    } finally {
      setStatus("editing");
    }
  }

  async function send(replyAll: boolean) {
    setStatus("sending");
    setError(null);
    try {
      await sendReply(conversationId, draft, replyAll);
      setStatus("sent");
    } catch (caught) {
      if (caught instanceof ApiError && caught.status === 401) onAuthExpired();
      setError(messageOf(caught));
      setStatus("editing");
    }
  }

  return {
    draft,
    setDraft,
    instructions: history.filter((turn) => turn.role === "user").map((turn) => turn.content),
    status,
    error,
    revise,
    send,
    askToConfirm: () => setStatus("confirming"),
    cancel: () => setStatus("editing"),
  };
}
