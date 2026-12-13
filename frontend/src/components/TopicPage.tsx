import { useState } from "react";
import { isConversationSort, type ConversationSort, type ConversationSummary } from "../api/conversations";
import type { Topic } from "../api/topics";
import { useConversations } from "../hooks/useConversations";
import { AutoTrashToggle } from "./AutoTrashToggle";
import { ConversationDrawer } from "./ConversationDrawer";
import { ConversationTable } from "./ConversationTable";

type Props = { topic: Topic; onTopicChanged: () => Promise<void>; onAuthExpired: () => void };

type Opened = { topic: string; id: string; subject: string };

export function TopicPage({ topic, onTopicChanged, onAuthExpired }: Props) {
  const [sort, setSort] = useState<ConversationSort>("priority");
  const [opened, setOpened] = useState<Opened | null>(null);
  const { state, markRead } = useConversations(topic, sort);
  const open = opened?.topic === topic.name ? opened : null;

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
            <select value={sort} onChange={(e) => isConversationSort(e.target.value) && setSort(e.target.value)}>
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
        <ConversationTable
          conversations={state.conversations}
          sort={sort}
          onSort={setSort}
          selectedId={open?.id ?? null}
          onOpen={(c: ConversationSummary) => setOpened({ topic: topic.name, id: c.id, subject: c.subject })}
        />
      )}
      {open && (
        <ConversationDrawer
          key={open.id}
          id={open.id}
          subject={open.subject}
          onClose={() => setOpened(null)}
          onOpened={markRead}
          onAuthExpired={onAuthExpired}
        />
      )}
    </section>
  );
}
