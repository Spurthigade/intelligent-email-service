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

export type NewTopic = { name: string; description: string; autoTrash: boolean };

export function createTopic(topic: NewTopic): Promise<Topic> {
  return request("POST", "/topics", parseTopic, {
    name: topic.name,
    description: topic.description,
    auto_trash: topic.autoTrash,
  });
}

export function setAutoTrash(name: string, autoTrash: boolean): Promise<Topic> {
  return request("PATCH", `/topics/${encodeURIComponent(name)}`, parseTopic, { auto_trash: autoTrash });
}
