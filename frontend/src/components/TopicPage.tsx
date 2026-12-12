import { useState } from "react";
import type { ConversationSort } from "../api/conversations";
import type { Topic } from "../api/topics";
import { useConversations } from "../hooks/useConversations";
import { AutoTrashToggle } from "./AutoTrashToggle";
import { ConversationTable } from "./ConversationTable";

type Props = { topic: Topic; onTopicChanged: () => Promise<void> };

export function TopicPage({ topic, onTopicChanged }: Props) {
  const [sort, setSort] = useState<ConversationSort>("priority");
  const state = useConversations(topic, sort);

  return (
    <section>
      <div className="row between">
        <div>
          <h2>{topic.name}</h2>
          <p className="muted small">{topic.description}</p>
        </div>
        <div className="row">
          <AutoTrashToggle key={topic.name} topic={topic} onChanged={onTopicChanged} />
          <label className="row small">
            Sort
            <select value={sort} onChange={(e) => setSort(e.target.value as ConversationSort)}>
              <option value="priority">Priority (high first)</option>
              <option value="newest">Newest first</option>
              <option value="oldest">Oldest first</option>
            </select>
          </label>
        </div>
      </div>
      {state.status === "loading" && <p className="muted">Loading Conversations…</p>}
      {state.status === "error" && (
        <p role="alert" className="error">
          Couldn't load Conversations.
        </p>
      )}
      {state.status === "loaded" && state.conversations.length === 0 && <p className="muted">No Conversations.</p>}
      {state.status === "loaded" && state.conversations.length > 0 && (
        <ConversationTable conversations={state.conversations} sort={sort} onSort={setSort} />
      )}
    </section>
  );
}
