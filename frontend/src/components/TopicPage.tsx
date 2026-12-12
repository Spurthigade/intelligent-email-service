import type { Topic } from "../api/topics";
import { AutoTrashToggle } from "./AutoTrashToggle";

type Props = { topic: Topic; onTopicChanged: () => Promise<void> };

export function TopicPage({ topic, onTopicChanged }: Props) {
  return (
    <section>
      <div className="row between">
        <div>
          <h2>{topic.name}</h2>
          <p className="muted small">{topic.description}</p>
        </div>
        <AutoTrashToggle key={topic.name} topic={topic} onChanged={onTopicChanged} />
      </div>
      {topic.conversationCount === 0 && <p className="muted">No Conversations.</p>}
    </section>
  );
}
