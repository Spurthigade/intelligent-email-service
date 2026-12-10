// PROTOTYPE — Variant D (combined): A's sidebar + Sync layout, B's table, B's topic modal and drawer.
import { useState } from "react";
import type { Sort } from "./data";
import type { ProtoStore } from "./store";
import { fmtDate } from "./store";
import { AutoTrashToggle, ConversationWorkspace, DigestView, PriorityBadge, SettingsForm, SyncStatus, TopicForm } from "./shared";

export const name = "Combined: sidebar + table + drawer";

type View = { kind: "topic"; name: string } | { kind: "digests" } | { kind: "settings" };

export function VariantD({ store }: { store: ProtoStore }) {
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
        <div className="row between">
          <div className="label">Topics</div>
          <button className="link small" onClick={() => setAdding(true)}>+ Topic</button>
        </div>
        {store.topics.map((t) => (
          <button key={t.name} className={`nav ${view.kind === "topic" && view.name === t.name ? "active" : ""}`}
            onClick={() => { setView({ kind: "topic", name: t.name }); setOpenId(null); }}>
            <span>{t.name}{t.autoTrash && <span className="tag">auto-trash</span>}</span>
            <span className="muted">{store.count(t.name)}</span>
          </button>
        ))}
        <hr />
        <button className={`nav ${view.kind === "digests" ? "active" : ""}`} onClick={() => { setView({ kind: "digests" }); setOpenId(null); }}>
          <span>Trash Digests</span><span className="muted">{store.digests.length}</span>
        </button>
        <button className={`nav ${view.kind === "settings" ? "active" : ""}`} onClick={() => { setView({ kind: "settings" }); setOpenId(null); }}>Settings</button>
      </nav>

      <main className="a-main">
        {view.kind === "topic" && (
          <>
            <div className="row between">
              <div>
                <h2>{view.name}</h2>
                <span className="muted small">{store.topics.find((t) => t.name === view.name)?.description}</span>
              </div>
              <div className="row">
                <AutoTrashToggle store={store} name={view.name} />
                <label className="row small">Sort
                  <select value={sort} onChange={(e) => setSort(e.target.value as Sort)}>
                    <option value="priority">Priority (high first)</option>
                    <option value="newest">Newest first</option>
                    <option value="oldest">Oldest first</option>
                  </select>
                </label>
              </div>
            </div>
            <table className="b-table">
              <thead>
                <tr>
                  <th className={`sortable ${sort === "priority" ? "on" : ""}`} onClick={() => setSort("priority")}>Priority{sort === "priority" ? " ▾" : ""}</th>
                  <th>From</th>
                  <th>Subject</th>
                  <th className={`sortable ${sort !== "priority" ? "on" : ""}`} onClick={() => setSort(sort === "newest" ? "oldest" : "newest")}>
                    Date{sort === "newest" ? " ↓ newest" : sort === "oldest" ? " ↑ oldest" : ""}
                  </th>
                </tr>
              </thead>
              <tbody>
                {store.visible(view.name, sort).map((c) => (
                  <tr key={c.id} className={`${c.read ? "read" : ""} ${c.id === openId ? "sel" : ""}`} onClick={() => setOpenId(c.id)}>
                    <td><PriorityBadge p={c.priority} /></td>
                    <td>{c.sender}{c.emails.length > 1 && <span className="muted"> ({c.emails.length})</span>}</td>
                    <td>{c.subject} {c.failed && <span className="tag warn">failed</span>}<span className="muted"> — {c.snippet}</span></td>
                    <td className="muted small nowrap">{fmtDate(c.latestReceivedAt)}</td>
                  </tr>
                ))}
              </tbody>
            </table>
            {store.visible(view.name, sort).length === 0 && <p className="muted">No conversations.</p>}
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
        <div className="drawer">
          <div className="row between">
            <h3>{open.subject}</h3>
            <button className="link" onClick={() => setOpenId(null)}>Close ✕</button>
          </div>
          <ConversationWorkspace store={store} c={open} />
        </div>
      )}

      {adding && (
        <div className="backdrop" onClick={() => setAdding(false)}>
          <div className="modal narrow" onClick={(e) => e.stopPropagation()}>
            <h3>New topic</h3>
            <TopicForm store={store} onDone={() => setAdding(false)} />
          </div>
        </div>
      )}
    </div>
  );
}
