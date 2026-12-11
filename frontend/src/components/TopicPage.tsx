import type { Topic } from "../api/topics";

export function TopicPage({ topic }: { topic: Topic }) {
  return (
    <section>
      <h2>{topic.name}</h2>
      <p className="muted small">{topic.description}</p>
      {topic.conversationCount === 0 && <p className="muted">No Conversations.</p>}
    </section>
  );
}
