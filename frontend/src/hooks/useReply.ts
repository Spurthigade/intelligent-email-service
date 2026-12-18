import { useEffect, useRef, useState } from "react";
import { ApiError } from "../api/client";
import { reviseDraft, saveDraft, sendReply, type ChatTurn, type SavedDraft } from "../api/conversations";

export type ReplyStatus = "editing" | "revising" | "confirming" | "sending" | "sent";

const messageOf = (error: unknown) => (error instanceof ApiError ? error.message : "Couldn't reach the backend.");

/**
 * The draft, the revision chat and sending. When the drawer closes, a changed draft is saved
 * to the backend, so reopening the Conversation brings it back.
 */
export function useReply(
  conversationId: string,
  latestEmailId: string,
  suggestedReply: string,
  savedDraft: SavedDraft | null,
  draftOutdated: boolean,
  onAuthExpired: () => void,
) {
  const [draft, setDraft] = useState(savedDraft?.draft ?? suggestedReply);
  const [history, setHistory] = useState<ChatTurn[]>(savedDraft?.history ?? []);
  const [status, setStatus] = useState<ReplyStatus>("editing");
  const [error, setError] = useState<string | null>(null);
  const [outdated, setOutdated] = useState(draftOutdated);
  const initial = useRef({ draft, history });
  const latest = useRef({ draft, history });
  latest.current = { draft, history };
  const sent = useRef(false);

  useEffect(
    () => () => {
      const changed = latest.current.draft !== initial.current.draft || latest.current.history !== initial.current.history;
      if (changed && !sent.current) saveDraft(conversationId, { ...latest.current, latestEmailId }).catch(() => {});
    },
    [conversationId, latestEmailId],
  );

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

  async function send(to: string, cc: string) {
    setStatus("sending");
    setError(null);
    try {
      sent.current = true;
      await sendReply(conversationId, draft, to, cc);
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
    outdated,
    takeSuggestion: () => {
      setDraft(suggestedReply);
      setHistory([]);
      setOutdated(false);
    },
    askToConfirm: () => setStatus("confirming"),
    cancel: () => setStatus("editing"),
  };
}
