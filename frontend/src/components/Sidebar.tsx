import type { Topic } from "../api/topics";
import type { View } from "../view";

type Props = {
  topics: Topic[];
  view: View | null;
  onNavigate: (view: View) => void;
  onAddTopic: () => void;
};

export function Sidebar({ topics, view, onNavigate, onAddTopic }: Props) {
  const isActive = (target: View) =>
    view?.kind === target.kind && (target.kind !== "topic" || (view.kind === "topic" && view.name === target.name));

  return (
    <nav className="sidebar">
      <div className="row between">
        <div className="label">Topics</div>
        <button type="button" className="link small" onClick={onAddTopic}>
          + Topic
        </button>
      </div>
      {topics.map((topic) => (
        <button
          key={topic.name}
          type="button"
          className={`nav ${isActive({ kind: "topic", name: topic.name }) ? "active" : ""}`}
          onClick={() => onNavigate({ kind: "topic", name: topic.name })}
        >
          <span>
            {topic.name}
            {topic.autoTrash && <span className="tag">auto-trash</span>}
          </span>
          <span className="muted">{topic.conversationCount}</span>
        </button>
      ))}
      <hr />
      <button
        type="button"
        className={`nav ${isActive({ kind: "digests" }) ? "active" : ""}`}
        onClick={() => onNavigate({ kind: "digests" })}
      >
        Trash Digests
      </button>
      <button
        type="button"
        className={`nav ${isActive({ kind: "settings" }) ? "active" : ""}`}
        onClick={() => onNavigate({ kind: "settings" })}
      >
        Settings
      </button>
    </nav>
  );
}
