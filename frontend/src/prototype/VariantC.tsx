// PROTOTYPE — Variant C: overview hub (Sync front and centre), drill into a Topic grouped by Priority,
// full-screen reply workspace with thread on the left and reply on the right.
import { useState } from "react";
import type { Priority, Sort } from "./data";
import type { ProtoStore } from "./store";
import { fmtDate } from "./store";
import { AutoTrashToggle, ConversationWorkspace, DigestView, PriorityBadge, SettingsForm, SyncStatus, TopicForm } from "./shared";

export const name = "Overview hub + full-screen";

type Page = { kind: "home" } | { kind: "topic"; name: string } | { kind: "digests" } | { kind: "settings" };

export function VariantC({ store }: { store: ProtoStore }) {
  const [page, setPage] = useState<Page>({ kind: "home" });
  const [sort, setSort] = useState<Sort>("priority");
  const [openId, setOpenId] = useState<string | null>(null);
  const open = store.conversations.find((c) => c.id === openId);
  const running = store.job?.status === "queued" || store.job?.status === "running";

  const pcount = (topic: string, p: Priority) =>
    store.conversations.filter((c) => c.topic === topic && !c.trashed && c.priority === p).length;

  if (open) {
    return (
      <div className="c-full">
        <div className="row between c-fullbar">
          <button className="link" onClick={() => setOpenId(null)}>← Back to {open.topic}</button>
          <strong>{open.subject}</strong>
          <PriorityBadge p={open.priority} />
        </div>
        <ConversationWorkspace store={store} c={open} split />
      </div>
    );
  }

  return (
    <div className="c-shell">
      <header className="c-top">
        <button className="link strong" onClick={() => setPage({ kind: "home" })}>Inbox Organizer</button>
        <nav className="row">
          <button className="link" onClick={() => setPage({ kind: "digests" })}>Trash Digests ({store.digests.length})</button>
          <button className="link" onClick={() => setPage({ kind: "settings" })}>Settings</button>
        </nav>
      </header>

      {page.kind === "home" && (
        <div className="c-home">
          <section className="c-sync">
            <button className="primary big" onClick={store.sync}>{running ? "Syncing…" : "Sync now"}</button>
            <SyncStatus job={store.job} />
          </section>
          <section>
            <table className="c-topics">
              <thead><tr><th>Topic</th><th>High</th><th>Medium</th><th>Low</th><th>Auto-Trash</th></tr></thead>
              <tbody>
                {store.topics.map((t) => (
                  <tr key={t.name}>
                    <td><button className="link strong" onClick={() => setPage({ kind: "topic", name: t.name })}>{t.name}</button>
                      <div className="muted small">{t.description}</div></td>
                    <td>{pcount(t.name, "high") || ""}</td>
                    <td>{pcount(t.name, "medium") || ""}</td>
                    <td>{pcount(t.name, "low") || ""}</td>
                    <td><AutoTrashToggle store={store} name={t.name} /></td>
                  </tr>
                ))}
              </tbody>
            </table>
            <details className="c-add">
              <summary>+ New topic</summary>
              <TopicForm store={store} />
            </details>
          </section>
        </div>
      )}

      {page.kind === "topic" && (
        <div className="c-page">
          <div className="row between">
            <div><button className="link" onClick={() => setPage({ kind: "home" })}>← All topics</button><h2>{page.name}</h2></div>
            <div className="seg">
              {(["priority", "newest", "oldest"] as Sort[]).map((s) => (
                <button key={s} className={sort === s ? "on" : ""} onClick={() => setSort(s)}>{s}</button>
              ))}
            </div>
          </div>
          {(sort === "priority" ? (["high", "medium", "low"] as Priority[]) : [null]).map((p) => {
            const rows = store.visible(page.name, sort).filter((c) => !p || c.priority === p);
            if (p && rows.length === 0) return null;
            return (
              <section key={p ?? "all"}>
                {p && <h4 className={`grp grp-${p}`}>{p} priority</h4>}
                {rows.map((c) => (
                  <div key={c.id} className={`c-row ${c.read ? "read" : ""}`} onClick={() => setOpenId(c.id)}>
                    {!p && <PriorityBadge p={c.priority} />}
                    <span className="c-from">{c.sender}{c.emails.length > 1 && ` (${c.emails.length})`}</span>
                    <span className="grow">{c.subject} {c.failed && <span className="tag warn">failed</span>}</span>
                    <span className="muted small nowrap">{fmtDate(c.latestReceivedAt)}</span>
                  </div>
                ))}
              </section>
            );
          })}
          {store.visible(page.name, sort).length === 0 && <p className="muted">No conversations.</p>}
        </div>
      )}

      {page.kind === "digests" && (
        <div className="c-page">
          <h2>Trash Digests</h2>
          {store.digests.length === 0 && <p className="muted">Nothing trashed yet.</p>}
          {store.digests.map((d) => <DigestView key={d.id} digest={d} onDelete={() => store.deleteDigest(d.id)} />)}
        </div>
      )}

      {page.kind === "settings" && (<div className="c-page"><h2>Settings</h2><SettingsForm store={store} /></div>)}
    </div>
  );
}
