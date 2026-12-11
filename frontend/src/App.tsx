import { useState } from "react";
import { DigestsPage } from "./components/DigestsPage";
import { SettingsPage } from "./components/SettingsPage";
import { Sidebar } from "./components/Sidebar";
import { SyncStatusPanel } from "./components/SyncStatusPanel";
import { TopicPage } from "./components/TopicPage";
import { useTopics } from "./hooks/useTopics";
import type { View } from "./view";

export function App() {
  const { state } = useTopics();
  const [selected, setSelected] = useState<View | null>(null);
  const topics = state.status === "loaded" ? state.topics : [];
  const view: View | null = selected ?? (topics[0] ? { kind: "topic", name: topics[0].name } : null);
  const currentTopic = view?.kind === "topic" ? topics.find((t) => t.name === view.name) : undefined;

  return (
    <div className="shell">
      <header className="topbar">
        <strong>Inbox Organizer</strong>
        <button type="button" className="primary" disabled>
          Sync
        </button>
      </header>

      <Sidebar topics={topics} view={view} onNavigate={setSelected} onAddTopic={() => {}} />

      <main className="main">
        {state.status === "loading" && <p className="muted">Loading…</p>}
        {state.status === "error" && (
          <p role="alert" className="error">
            Couldn't load Topics. Is the backend running?
          </p>
        )}
        {currentTopic && <TopicPage topic={currentTopic} />}
        {view?.kind === "digests" && <DigestsPage />}
        {view?.kind === "settings" && <SettingsPage />}
      </main>

      <SyncStatusPanel />
    </div>
  );
}
