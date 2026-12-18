import { useState, type FormEvent } from "react";
import type { Recipients, SavedDraft } from "../api/conversations";
import { useReply } from "../hooks/useReply";

type Props = {
  conversationId: string;
  latestEmailId: string;
  suggestedReply: string;
  savedDraft: SavedDraft | null;
  draftOutdated: boolean;
  recipients: Recipients;
  replyAllRecipients: Recipients;
  onAuthExpired: () => void;
};

const describe = ({ to, cc }: Recipients) =>
  `To: ${to.join(", ")}` + (cc.length > 0 ? ` · Cc: ${cc.join(", ")}` : "");

export function ReplyComposer({
  conversationId,
  latestEmailId,
  suggestedReply,
  savedDraft,
  draftOutdated,
  recipients,
  replyAllRecipients,
  onAuthExpired,
}: Props) {
  const reply = useReply(conversationId, latestEmailId, suggestedReply, savedDraft, draftOutdated, onAuthExpired);
  const [instruction, setInstruction] = useState("");
  const [replyAll, setReplyAll] = useState(false);
  const sent = reply.status === "sent";
  const busy = reply.status !== "editing";
  const shown = replyAll ? replyAllRecipients : recipients;

  async function onRevise(event: FormEvent) {
    event.preventDefault();
    if (await reply.revise(instruction.trim())) setInstruction("");
  }

  return (
    <div className="composer">
      {reply.outdated && !sent && (
        <p role="status" className="row small">
          A new email arrived after you saved this draft.
          {suggestedReply && (
            <button type="button" className="link small" onClick={reply.takeSuggestion}>
              Use new suggested reply
            </button>
          )}
        </p>
      )}
      <label className="reply">
        <span className="label">Reply</span>
        <textarea rows={8} value={reply.draft} readOnly={busy} onChange={(e) => reply.setDraft(e.target.value)} />
      </label>
      <p className="muted small">{describe(shown)}</p>
      {!sent && (
        <>
          <label className="row small">
            <input type="checkbox" checked={replyAll} disabled={busy} onChange={(e) => setReplyAll(e.target.checked)} />
            Reply all
          </label>
          {reply.instructions.length > 0 && (
            <ol className="chat small">
              {reply.instructions.map((text, index) => (
                <li key={index}>{text}</li>
              ))}
            </ol>
          )}
          <form className="row" onSubmit={onRevise}>
            <input
              aria-label="Revise the reply"
              placeholder="e.g. make it shorter"
              value={instruction}
              disabled={busy}
              onChange={(e) => setInstruction(e.target.value)}
            />
            <button type="submit" disabled={busy || !instruction.trim()}>
              {reply.status === "revising" ? "Revising…" : "Revise"}
            </button>
          </form>
        </>
      )}
      {reply.error && (
        <p role="alert" className="error">
          {reply.error}
        </p>
      )}
      {sent && <p role="status">Reply sent.</p>}
      {(reply.status === "editing" || reply.status === "revising") && (
        <button
          type="button"
          className="primary"
          disabled={reply.status === "revising" || !reply.draft.trim()}
          onClick={reply.askToConfirm}
        >
          Send
        </button>
      )}
      {(reply.status === "confirming" || reply.status === "sending") && (
        <div className="row">
          <span>Send this reply to {shown.to.join(", ")}?</span>
          <button
            type="button"
            className="primary"
            disabled={reply.status === "sending"}
            onClick={() => reply.send(replyAll)}
          >
            Confirm send
          </button>
          <button type="button" disabled={reply.status === "sending"} onClick={reply.cancel}>
            Cancel
          </button>
        </div>
      )}
    </div>
  );
}
