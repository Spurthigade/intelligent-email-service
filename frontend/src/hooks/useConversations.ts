import { useCallback, useEffect, useState } from "react";
import { fetchConversations, type ConversationSort, type ConversationSummary } from "../api/conversations";
import type { Topic } from "../api/topics";

type ConversationsState =
  | { status: "loading" }
  | { status: "error" }
  | { status: "loaded"; conversations: ConversationSummary[] };

/** Refetches whenever `topic` is a new object, i.e. after every Topics reload (e.g. a finished Sync). */
export function useConversations(topic: Topic, sort: ConversationSort) {
  const [state, setState] = useState<ConversationsState>({ status: "loading" });

  useEffect(() => {
    let current = true;
    setState({ status: "loading" });
    fetchConversations(topic.name, sort).then(
      (conversations) => current && setState({ status: "loaded", conversations }),
      () => current && setState({ status: "error" }),
    );
    return () => {
      current = false;
    };
  }, [topic, sort]);

  const markRead = useCallback((id: string) => {
    setState((prev) =>
      prev.status === "loaded"
        ? { ...prev, conversations: prev.conversations.map((c) => (c.id === id ? { ...c, isRead: true } : c)) }
        : prev,
    );
  }, []);

  return { state, markRead };
}
