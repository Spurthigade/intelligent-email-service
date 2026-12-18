import type { OpenedConversation } from "../api/conversations";
import { useAssistance } from "../hooks/useAssistance";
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
      {state.status === "loading" && <p className="muted">Loading Emails…</p>}
      {conversation && <Loaded conversation={conversation} onAuthExpired={onAuthExpired} />}
    </aside>
  );
}

function Loaded({ conversation, onAuthExpired }: { conversation: OpenedConversation; onAuthExpired: () => void }) {
  const { id, emails, savedDraft, draftOutdated, recipients, replyAllRecipients } = conversation;
  const assistance = useAssistance(id, conversation.assistant);
  const suggestedReply = assistance.status === "loaded" ? assistance.assistance.suggestedReply : "";
  return (
    <>
      <div className="summary">
        <div className="label">Summary</div>
        {assistance.status === "loading" && <span className="muted">Summarizing…</span>}
        {assistance.status === "loaded" && <p>{assistance.assistance.summary}</p>}
        {assistance.status === "error" && (
          <p role="alert" className="error">
            {assistance.message}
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
      {assistance.status === "loading" && !savedDraft ? (
        <>
          <div className="label">Suggested reply</div>
          <p className="muted">Drafting…</p>
        </>
      ) : (
        <ReplyComposer
          conversationId={id}
          latestEmailId={emails.at(-1)?.id ?? ""}
          suggestedReply={suggestedReply}
          savedDraft={savedDraft}
          draftOutdated={draftOutdated}
          recipients={recipients}
          replyAllRecipients={replyAllRecipients}
          onAuthExpired={onAuthExpired}
        />
      )}
    </>
  );
}
