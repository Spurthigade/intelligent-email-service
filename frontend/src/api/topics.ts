import { invalid, isRecord, request } from "./client";

export type Topic = {
  name: string;
  description: string;
  autoTrash: boolean;
  conversationCount: number;
};

function parseTopic(data: unknown): Topic {
  if (
    !isRecord(data) ||
    typeof data.name !== "string" ||
    typeof data.description !== "string" ||
    typeof data.auto_trash !== "boolean" ||
    typeof data.conversation_count !== "number"
  ) {
    return invalid("Topic");
  }
  return {
    name: data.name,
    description: data.description,
    autoTrash: data.auto_trash,
    conversationCount: data.conversation_count,
  };
}

export function fetchTopics(): Promise<Topic[]> {
  return request("GET", "/topics", (data) =>
    Array.isArray(data) ? data.map(parseTopic) : invalid("Topic list"),
  );
}
