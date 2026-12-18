import { useState } from "react";
import { isActive } from "./api/sync";
import { AuthControls } from "./components/AuthControls";
import { DigestsPage } from "./components/DigestsPage";
import { NewTopicModal } from "./components/NewTopicModal";
import { SettingsPage } from "./components/SettingsPage";
import { Sidebar } from "./components/Sidebar";
import { SyncStatusPanel } from "./components/SyncStatusPanel";
import { TopicPage } from "./components/TopicPage";
import { useAuth } from "./hooks/useAuth";
import { useModelProblem } from "./hooks/useModelProblem";
import { useSyncJob } from "./hooks/useSyncJob";
import { useTopics } from "./hooks/useTopics";
import type { View } from "./view";

export function App() {
  const { state, reload } = useTopics();
  const auth = useAuth();
  const model = useModelProblem();
  const sync = useSyncJob(
    (job) => {
      void reload();
      if (job.status === "failed") {
        void auth.refresh();
        void model.refresh();
      }
    },
    () => void reload(),
  );
  const syncing = isActive(sync.state.job);
  const [selected, setSelected] = useState<View | null>(null);
  const [adding, setAdding] = useState(false);
  const topics = state.status === "loaded" ? state.topics : [];
  const view: View | null = selected ?? (topics[0] ? { kind: "topic", name: topics[0].name } : null);
  const currentTopic = view?.kind === "topic" ? topics.find((t) => t.name === view.name) : undefined;

  return (
    <div className="shell">
      <header className="topbar">
        <strong>Inbox Organizer</strong>
        <AuthControls state={auth.state} onLogout={() => void auth.logout()}>
          {model.problem && !syncing && <span className="muted small">{model.problem}</span>}
          <button
            type="button"
            className="primary"
            disabled={syncing || model.problem !== null}
            onClick={() => void sync.start()}
          >
            {syncing ? "Syncing…" : "Sync"}
          </button>
          {syncing && (
            <button type="button" onClick={() => void sync.stop()}>
              Stop
            </button>
          )}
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
        {currentTopic && <TopicPage topic={currentTopic} onTopicChanged={reload} onAuthExpired={() => void auth.refresh()} />}
        {view?.kind === "digests" && <DigestsPage />}
        {view?.kind === "settings" && <SettingsPage onSaved={() => void model.refresh()} />}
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
