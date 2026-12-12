import { useState } from "react";
import { isActive } from "./api/sync";
import { AuthControls } from "./components/AuthControls";
import { DigestsPage } from "./components/DigestsPage";
import { NewTopicModal } from "./components/NewTopicModal";
import { SettingsPage } from "./components/SettingsPage";
import { Sidebar } from "./components/Sidebar";
import { SyncStatusPanel } from "./components/SyncStatusPanel";
import { TopicPage } from "./components/TopicPage";
import { useSyncJob } from "./hooks/useSyncJob";
import { useTopics } from "./hooks/useTopics";
import type { View } from "./view";

export function App() {
  const { state, reload } = useTopics();
  const sync = useSyncJob(reload);
  const [selected, setSelected] = useState<View | null>(null);
  const [adding, setAdding] = useState(false);
  const topics = state.status === "loaded" ? state.topics : [];
  const view: View | null = selected ?? (topics[0] ? { kind: "topic", name: topics[0].name } : null);
  const currentTopic = view?.kind === "topic" ? topics.find((t) => t.name === view.name) : undefined;

  return (
    <div className="shell">
      <header className="topbar">
        <strong>Inbox Organizer</strong>
        <AuthControls>
          <button type="button" className="primary" onClick={() => void sync.start()}>
            {isActive(sync.state.job) ? "Syncing…" : "Sync"}
          </button>
        </AuthControls>
      </header>

      <Sidebar topics={topics} view={view} onNavigate={setSelected} onAddTopic={() => setAdding(true)} />

      <main className="main">
        {state.status === "loading" && <p className="muted">Loading…</p>}
        {state.status === "error" && (
          <p role="alert" className="error">
            Couldn't load Topics. Is the backend running?
          </p>
        )}
        {currentTopic && <TopicPage topic={currentTopic} onTopicChanged={reload} />}
        {view?.kind === "digests" && <DigestsPage />}
        {view?.kind === "settings" && <SettingsPage />}
      </main>

      <SyncStatusPanel state={sync.state} />

      {adding && (
        <NewTopicModal
          onClose={() => setAdding(false)}
          onCreated={() => {
            setAdding(false);
            void reload();
          }}
        />
      )}
    </div>
  );
}
