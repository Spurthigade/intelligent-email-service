import { invalid, isRecord, request } from "./client";

export type Priority = "high" | "medium" | "low";
export type ConversationSort = "priority" | "newest" | "oldest";

export type ConversationSummary = {
  id: string;
  priority: Priority;
  classificationFailed: boolean;
  firstSender: string;
  subject: string;
  snippet: string;
  latestReceivedAt: string;
  emailCount: number;
  isRead: boolean;
};

const PRIORITIES: readonly string[] = ["high", "medium", "low"];
const SORTS: readonly string[] = ["priority", "newest", "oldest"];

export function isConversationSort(value: unknown): value is ConversationSort {
  return typeof value === "string" && SORTS.includes(value);
}

function isPriority(value: unknown): value is Priority {
  return typeof value === "string" && PRIORITIES.includes(value);
}

function parseConversation(data: unknown): ConversationSummary {
  if (
    !isRecord(data) ||
    typeof data.id !== "string" ||
    !isPriority(data.priority) ||
    typeof data.classification_failed !== "boolean" ||
    typeof data.first_sender !== "string" ||
    typeof data.subject !== "string" ||
    typeof data.snippet !== "string" ||
    typeof data.latest_received_at !== "string" ||
    typeof data.email_count !== "number" ||
    typeof data.is_read !== "boolean"
  ) {
    return invalid("Conversation");
  }
  return {
    id: data.id,
    priority: data.priority,
    classificationFailed: data.classification_failed,
    firstSender: data.first_sender,
    subject: data.subject,
    snippet: data.snippet,
    latestReceivedAt: data.latest_received_at,
    emailCount: data.email_count,
    isRead: data.is_read,
  };
}

export function fetchConversations(topic: string, sort: ConversationSort): Promise<ConversationSummary[]> {
  return request("GET", `/topics/${encodeURIComponent(topic)}/conversations?sort=${sort}`, (data) =>
    Array.isArray(data) ? data.map(parseConversation) : invalid("Conversation list"),
  );
}

export type ConversationEmail = {
  id: string;
  sender: string;
  to: string[];
  cc: string[];
  subject: string;
  body: string;
  receivedAt: string;
};

export type Assistance = { summary: string; suggestedReply: string };

export type ChatTurn = { role: "user" | "assistant"; content: string };

/** The draft and revision chat as the user left them; kept by the backend in memory only. */
export type SavedDraft = { draft: string; history: ChatTurn[]; latestEmailId: string };

export type Recipients = { to: string[]; cc: string[] };

export type OpenedConversation = {
  id: string;
  subject: string;
  recipients: Recipients;
  replyAllRecipients: Recipients;
  emails: ConversationEmail[];
  /** Set only when the backend still remembers it; otherwise ask with `requestAssistance`. */
  assistant: Assistance | null;
  savedDraft: SavedDraft | null;
  /** A new email arrived after the draft was saved. */
  draftOutdated: boolean;
};

const isStringList = (value: unknown): value is string[] =>
  Array.isArray(value) && value.every((item) => typeof item === "string");

function parseEmail(data: unknown): ConversationEmail {
  if (
    !isRecord(data) ||
    typeof data.id !== "string" ||
    typeof data.sender !== "string" ||
    !isStringList(data.to) ||
    !isStringList(data.cc) ||
    typeof data.subject !== "string" ||
    typeof data.body !== "string" ||
    typeof data.received_at !== "string"
  ) {
    return invalid("Email");
  }
  return {
    id: data.id,
    sender: data.sender,
    to: data.to,
    cc: data.cc,
    subject: data.subject,
    body: data.body,
    receivedAt: data.received_at,
  };
}

function parseAssistance(data: unknown): Assistance {
  if (!isRecord(data) || typeof data.summary !== "string" || typeof data.suggested_reply !== "string") {
    return invalid("summary");
  }
  return { summary: data.summary, suggestedReply: data.suggested_reply };
}

const isChatTurn = (value: unknown): value is ChatTurn =>
  isRecord(value) && (value.role === "user" || value.role === "assistant") && typeof value.content === "string";

function parseSavedDraft(data: unknown): SavedDraft | null {
  if (data === null) return null;
  if (
    !isRecord(data) ||
    typeof data.draft !== "string" ||
    !Array.isArray(data.history) ||
    !data.history.every(isChatTurn) ||
    typeof data.latest_email_id !== "string"
  ) {
    return invalid("saved draft");
  }
  return { draft: data.draft, history: data.history, latestEmailId: data.latest_email_id };
}

function parseRecipients(data: unknown): Recipients {
  if (!isRecord(data) || !isStringList(data.to) || !isStringList(data.cc)) return invalid("recipients");
  return { to: data.to, cc: data.cc };
}

function parseOpenedConversation(data: unknown): OpenedConversation {
  if (
    !isRecord(data) ||
    typeof data.id !== "string" ||
    typeof data.subject !== "string" ||
    !Array.isArray(data.emails) ||
    typeof data.draft_outdated !== "boolean"
  ) {
    return invalid("Conversation");
  }
  return {
    id: data.id,
    subject: data.subject,
    recipients: parseRecipients(data.recipients),
    replyAllRecipients: parseRecipients(data.reply_all_recipients),
    emails: data.emails.map(parseEmail),
    assistant: data.assistant === null ? null : parseAssistance(data.assistant),
    savedDraft: parseSavedDraft(data.saved_draft),
    draftOutdated: data.draft_outdated,
  };
}

/** Fetches the Conversation live and marks it read, without waiting for the model. */
export function openConversation(id: string): Promise<OpenedConversation> {
  return request("GET", `/conversations/${encodeURIComponent(id)}`, parseOpenedConversation);
}

/** Asks the model for the summary and suggested reply. */
export function requestAssistance(id: string): Promise<Assistance> {
  return request("POST", `/conversations/${encodeURIComponent(id)}/assistance`, parseAssistance);
}

/** Asks the model for a new draft; the server keeps nothing, so the client sends the whole chat. */
export function reviseDraft(
  id: string,
  revision: { history: ChatTurn[]; draft: string; instruction: string },
): Promise<string> {
  return request(
    "POST",
    `/conversations/${encodeURIComponent(id)}/drafts`,
    (data) => (isRecord(data) && typeof data.draft === "string" ? data.draft : invalid("draft")),
    revision,
  );
}

export function saveDraft(id: string, saved: SavedDraft): Promise<void> {
  return request("PUT", `/conversations/${encodeURIComponent(id)}/draft`, () => undefined, {
    draft: saved.draft,
    history: saved.history,
    latest_email_id: saved.latestEmailId,
  });
}

/** Sends the reply in the Conversation's Gmail thread; `to` and `cc` are comma-separated addresses. */
export function sendReply(id: string, body: string, to: string, cc: string): Promise<void> {
  return request("POST", `/conversations/${encodeURIComponent(id)}/replies`, () => undefined, {
    body,
    to,
    cc,
  });
}
