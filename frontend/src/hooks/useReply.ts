import { useEffect, useRef, useState } from "react";
import { ApiError } from "../api/client";
import { reviseDraft, saveDraft, sendReply, type ChatTurn, type SavedDraft } from "../api/conversations";

export type ReplyStatus = "editing" | "revising" | "confirming" | "sending" | "sent";

const messageOf = (error: unknown) => (error instanceof ApiError ? error.message : "Couldn't reach the backend.");

const SAVE_DELAY_MS = 500;

/**
 * The draft, the revision chat and sending. Changes are saved to the backend shortly after
 * they're made and when the drawer closes, so reopening the Conversation brings them back.
 */
export function useReply(
  conversationId: string,
  suggestedReply: string,
  savedDraft: SavedDraft | null,
  onAuthExpired: () => void,
) {
  const [draft, setDraft] = useState(savedDraft?.draft ?? suggestedReply);
  const [history, setHistory] = useState<ChatTurn[]>(savedDraft?.history ?? []);
  const [status, setStatus] = useState<ReplyStatus>("editing");
  const [error, setError] = useState<string | null>(null);
  const initial = useRef({ draft, history });
  const unsaved = useRef<{ id: string; saved: SavedDraft } | null>(null);
  const sent = useRef(false);

  const flush = useRef(() => {
    const pending = unsaved.current;
    unsaved.current = null;
    if (pending && !sent.current) saveDraft(pending.id, pending.saved).catch(() => {});
  });

  const touched = useRef(false);

  useEffect(() => {
    if (!touched.current && draft === initial.current.draft && history === initial.current.history) return;
    touched.current = true;
    unsaved.current = { id: conversationId, saved: { draft, history } };
    const timer = setTimeout(flush.current, SAVE_DELAY_MS);
    return () => clearTimeout(timer);
  }, [conversationId, draft, history]);

  useEffect(() => () => flush.current(), []);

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
      sent.current = true;
      await sendReply(conversationId, draft, replyAll);
      setStatus("sent");
    } catch (caught) {
      sent.current = false;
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
