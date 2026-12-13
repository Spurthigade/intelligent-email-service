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
