import type { OpenedConversation } from "../api/conversations";
import { useOpenConversation } from "../hooks/useOpenConversation";
import { ReplyComposer } from "./ReplyComposer";

type Props = {
  id: string;
  subject: string;
  onClose: () => void;
  onOpened: (id: string) => void;
  onAuthExpired: () => void;
};

const formatDate = (iso: string) =>
  new Date(iso).toLocaleString(undefined, { month: "short", day: "numeric", hour: "numeric", minute: "2-digit" });

export function ConversationDrawer({ id, subject, onClose, onOpened, onAuthExpired }: Props) {
  const state = useOpenConversation(id, onOpened, onAuthExpired);
  const conversation = state.status === "loaded" ? state.conversation : null;

  return (
    <aside className="drawer" aria-label="Conversation">
      <div className="row between">
        <h3>{conversation?.subject ?? subject}</h3>
        <button type="button" className="link" onClick={onClose}>
          Close ✕
        </button>
      </div>
      {state.status === "error" && (
        <p role="alert" className="error">
          {state.message}
        </p>
      )}
      {state.status === "loading" && <Placeholders />}
      {conversation && <Loaded conversation={conversation} onAuthExpired={onAuthExpired} />}
    </aside>
  );
}

function Placeholders() {
  return (
    <>
      <div className="summary">
        <div className="label">Summary</div>
        <span className="muted">Summarizing…</span>
      </div>
      <p className="muted">Loading Emails…</p>
      <div className="label">Suggested reply</div>
      <p className="muted">Drafting…</p>
    </>
  );
}

function Loaded({ conversation, onAuthExpired }: { conversation: OpenedConversation; onAuthExpired: () => void }) {
  const { id, emails, assistant, assistantError, savedDraft, draftOutdated, recipients, replyAllRecipients } =
    conversation;
  return (
    <>
      <div className="summary">
        <div className="label">Summary</div>
        {assistant && <p>{assistant.summary}</p>}
        {assistantError && (
          <p role="alert" className="error">
            {assistantError}
          </p>
        )}
      </div>
      {emails.map((email, index) => (
        <details key={email.id} className="email" open={index === emails.length - 1}>
          <summary>
            <strong>{email.sender}</strong>{" "}
            <time className="muted small" dateTime={email.receivedAt}>
              {formatDate(email.receivedAt)}
            </time>
          </summary>
          <div className="email-body">{email.body}</div>
        </details>
      ))}
      <ReplyComposer
        conversationId={id}
        latestEmailId={emails.at(-1)?.id ?? ""}
        suggestedReply={assistant?.suggestedReply ?? ""}
        savedDraft={savedDraft}
        draftOutdated={draftOutdated}
        recipients={recipients}
        replyAllRecipients={replyAllRecipients}
        onAuthExpired={onAuthExpired}
      />
    </>
  );
}
