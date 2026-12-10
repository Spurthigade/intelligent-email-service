// PROTOTYPE — Variant A: persistent left sidebar, list in the middle, status panel on the right, centered modal.
import { useState } from "react";
import type { Sort } from "./data";
import type { ProtoStore } from "./store";
import { fmtDate } from "./store";
import { AutoTrashToggle, ConversationWorkspace, DigestView, PriorityBadge, SettingsForm, SyncStatus, TopicForm } from "./shared";

export const name = "Sidebar + modal";

type View = { kind: "topic"; name: string } | { kind: "digests" } | { kind: "settings" };

export function VariantA({ store }: { store: ProtoStore }) {
  const [view, setView] = useState<View>({ kind: "topic", name: store.topics[0].name });
  const [sort, setSort] = useState<Sort>("priority");
  const [openId, setOpenId] = useState<string | null>(null);
  const [adding, setAdding] = useState(false);
  const open = store.conversations.find((c) => c.id === openId);
  const running = store.job?.status === "queued" || store.job?.status === "running";

  return (
    <div className="a-shell">
      <header className="a-top">
        <strong>Inbox Organizer</strong>
        <button className="primary" onClick={store.sync}>{running ? "Syncing…" : "Sync"}</button>
      </header>

      <nav className="a-side">
        <div className="label">Topics</div>
        {store.topics.map((t) => (
          <button key={t.name} className={`nav ${view.kind === "topic" && view.name === t.name ? "active" : ""}`}
            onClick={() => setView({ kind: "topic", name: t.name })}>
            <span>{t.name}{t.autoTrash && <span className="tag">auto-trash</span>}</span>
            <span className="muted">{store.count(t.name)}</span>
          </button>
        ))}
        {adding ? <TopicForm store={store} onDone={() => setAdding(false)} /> : <button className="link" onClick={() => setAdding(true)}>+ New topic</button>}
        <hr />
        <button className={`nav ${view.kind === "digests" ? "active" : ""}`} onClick={() => setView({ kind: "digests" })}>
          <span>Trash Digests</span><span className="muted">{store.digests.length}</span>
        </button>
        <button className={`nav ${view.kind === "settings" ? "active" : ""}`} onClick={() => setView({ kind: "settings" })}>Settings</button>
      </nav>

      <main className="a-main">
        {view.kind === "topic" && (
          <>
            <div className="row between">
              <h2>{view.name}</h2>
              <div className="row">
                <AutoTrashToggle store={store} name={view.name} />
                <select value={sort} onChange={(e) => setSort(e.target.value as Sort)}>
                  <option value="priority">Priority</option>
                  <option value="newest">Newest first</option>
                  <option value="oldest">Oldest first</option>
                </select>
              </div>
            </div>
            <ul className="a-list">
              {store.visible(view.name, sort).map((c) => (
                <li key={c.id} className={c.read ? "read" : ""} onClick={() => setOpenId(c.id)}>
                  <PriorityBadge p={c.priority} />
                  <div className="grow">
                    <div className="row between">
                      <strong>{c.sender}{c.emails.length > 1 && <span className="muted"> ({c.emails.length})</span>}</strong>
                      <span className="muted small">{fmtDate(c.latestReceivedAt)}</span>
                    </div>
                    <div>{c.subject} {c.failed && <span className="tag warn">classification failed</span>}</div>
                    <div className="muted small">{c.snippet}</div>
                  </div>
                </li>
              ))}
              {store.visible(view.name, sort).length === 0 && <li className="muted">No conversations.</li>}
            </ul>
          </>
        )}
        {view.kind === "digests" && (
          <>
            <h2>Trash Digests</h2>
            {store.digests.length === 0 && <p className="muted">Nothing trashed yet.</p>}
            {store.digests.map((d) => <DigestView key={d.id} digest={d} onDelete={() => store.deleteDigest(d.id)} />)}
          </>
        )}
        {view.kind === "settings" && (<><h2>Settings</h2><SettingsForm store={store} /></>)}
      </main>

      <aside className="a-status">
        <div className="label">Sync status</div>
        <SyncStatus job={store.job} />
      </aside>

      {open && (
        <div className="backdrop" onClick={() => setOpenId(null)}>
          <div className="modal" onClick={(e) => e.stopPropagation()}>
            <div className="row between">
              <h3>{open.subject}</h3>
              <button className="link" onClick={() => setOpenId(null)}>Close ✕</button>
            </div>
            <ConversationWorkspace store={store} c={open} />
          </div>
        </div>
      )}
    </div>
  );
}
