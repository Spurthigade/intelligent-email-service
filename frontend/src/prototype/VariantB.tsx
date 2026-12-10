// PROTOTYPE — Variant B: Topic tabs across the top, dense sortable table, right "activity" rail, slide-over drawer.
import { useState } from "react";
import type { Sort } from "./data";
import type { ProtoStore } from "./store";
import { fmtDate } from "./store";
import { AutoTrashToggle, ConversationWorkspace, DigestView, PriorityBadge, SettingsForm, SyncStatus, TopicForm } from "./shared";

export const name = "Tabs + table + drawer";

export function VariantB({ store }: { store: ProtoStore }) {
  const [topic, setTopic] = useState(store.topics[0].name);
  const [sort, setSort] = useState<Sort>("priority");
  const [openId, setOpenId] = useState<string | null>(null);
  const [dialog, setDialog] = useState<"topic" | "settings" | null>(null);
  const [digestId, setDigestId] = useState<number | null>(null);
  const open = store.conversations.find((c) => c.id === openId);
  const digest = store.digests.find((d) => d.id === digestId);
  const running = store.job?.status === "queued" || store.job?.status === "running";

  const sortHeader = (label: string, key: Sort) => (
    <th className={`sortable ${sort === key ? "on" : ""}`} onClick={() => setSort(key)}>{label}{sort === key ? " ▾" : ""}</th>
  );

  return (
    <div className="b-shell">
      <header className="b-top">
        <strong>Inbox Organizer</strong>
        <div className="row">
          <button className="link" onClick={() => setDialog("settings")}>⚙ {store.model.model}</button>
        </div>
      </header>

      <div className="b-tabs">
        {store.topics.map((t) => (
          <button key={t.name} className={`tab ${t.name === topic ? "on" : ""}`} onClick={() => setTopic(t.name)}>
            {t.name} <span className="muted">{store.count(t.name)}</span>
          </button>
        ))}
        <button className="tab add" onClick={() => setDialog("topic")}>+ Topic</button>
      </div>

      <div className="b-body">
        <main>
          <div className="row between b-toolbar">
            <span className="muted small">{store.topics.find((t) => t.name === topic)?.description}</span>
            <AutoTrashToggle store={store} name={topic} />
          </div>
          <table className="b-table">
            <thead>
              <tr>
                {sortHeader("Priority", "priority")}
                <th>From</th>
                <th>Subject</th>
                {sortHeader("Newest", "newest")}
                {sortHeader("Oldest", "oldest")}
              </tr>
            </thead>
            <tbody>
              {store.visible(topic, sort).map((c) => (
                <tr key={c.id} className={`${c.read ? "read" : ""} ${c.id === openId ? "sel" : ""}`} onClick={() => setOpenId(c.id)}>
                  <td><PriorityBadge p={c.priority} /></td>
                  <td>{c.sender}{c.emails.length > 1 && <span className="muted"> ({c.emails.length})</span>}</td>
                  <td>{c.subject} {c.failed && <span className="tag warn">failed</span>}<span className="muted"> — {c.snippet}</span></td>
                  <td colSpan={2} className="muted small nowrap">{fmtDate(c.latestReceivedAt)}</td>
                </tr>
              ))}
            </tbody>
          </table>
          {store.visible(topic, sort).length === 0 && <p className="muted">No conversations.</p>}
        </main>

        <aside className="b-rail">
          <button className="primary block" onClick={store.sync}>{running ? "Syncing…" : "Sync"}</button>
          <SyncStatus job={store.job} />
          <div className="label">Trash Digests</div>
          {store.digests.length === 0 && <p className="muted small">None yet.</p>}
          {store.digests.map((d) => (
            <button key={d.id} className="nav" onClick={() => setDigestId(d.id)}>
              <span>{fmtDate(d.createdAt)}</span><span className="muted">{d.entries.length} trashed</span>
            </button>
          ))}
        </aside>
      </div>

      {open && (
        <div className="drawer">
          <div className="row between">
            <h3>{open.subject}</h3>
            <button className="link" onClick={() => setOpenId(null)}>Close ✕</button>
          </div>
          <ConversationWorkspace store={store} c={open} />
        </div>
      )}

      {(dialog || digest) && (
        <div className="backdrop" onClick={() => { setDialog(null); setDigestId(null); }}>
          <div className="modal narrow" onClick={(e) => e.stopPropagation()}>
            {dialog === "topic" && (<><h3>New topic</h3><TopicForm store={store} onDone={() => setDialog(null)} /></>)}
            {dialog === "settings" && (<><h3>Settings</h3><SettingsForm store={store} /></>)}
            {digest && <DigestView digest={digest} onDelete={() => { store.deleteDigest(digest.id); setDigestId(null); }} />}
          </div>
        </div>
      )}
    </div>
  );
}
