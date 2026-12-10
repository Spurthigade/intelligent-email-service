// PROTOTYPE — small widgets reused by every variant. Layout is NOT shared.
import { useEffect, useState } from "react";
import type { Conversation, Digest, Priority, SyncJob } from "./data";
import { type ProtoStore, fmtDate } from "./store";

export function PriorityBadge({ p }: { p: Priority }) {
  return <span className={`pri pri-${p}`}>{p}</span>;
}

export function SyncStatus({ job }: { job: SyncJob | null }) {
  if (!job) return <p className="muted">No Sync yet.</p>;
  const active = job.status === "queued" || job.status === "running";
  return (
    <div className="sync-status">
      <div><span className={`dot dot-${job.status}`} /> Sync #{job.id}: <strong>{job.status}</strong></div>
      <dl>
        <dt>Fetched</dt><dd>{job.fetched}</dd>
        <dt>Classified</dt><dd>{job.classified}</dd>
        <dt>Failed</dt><dd>{job.failed}</dd>
        <dt>Trashed</dt><dd>{job.trashed}</dd>
      </dl>
      <p className="muted small">{active ? `Started ${fmtDate(job.startedAt)}` : `Finished ${fmtDate(job.finishedAt ?? job.startedAt)}`}</p>
    </div>
  );
}

export function TopicForm({ store, onDone }: { store: ProtoStore; onDone?: () => void }) {
  const [name, setName] = useState("");
  const [description, setDescription] = useState("");
  const [autoTrash, setAutoTrash] = useState(false);
  const [error, setError] = useState<string | null>(null);
  return (
    <form className="topic-form" onSubmit={(e) => {
      e.preventDefault();
      const err = store.addTopic(name, description, autoTrash);
      setError(err);
      if (!err) { setName(""); setDescription(""); setAutoTrash(false); onDone?.(); }
    }}>
      <input placeholder="name, e.g. job_applications" value={name} onChange={(e) => setName(e.target.value)} />
      <textarea placeholder="What belongs in this topic?" rows={2} value={description} onChange={(e) => setDescription(e.target.value)} />
      <label className="check"><input type="checkbox" checked={autoTrash} onChange={(e) => setAutoTrash(e.target.checked)} /> Auto-Trash</label>
      {error && <p className="error">{error}</p>}
      <p className="muted small">Applies only to mail synced from now on.</p>
      <button type="submit">Add topic</button>
    </form>
  );
}

export function AutoTrashToggle({ store, name }: { store: ProtoStore; name: string }) {
  const t = store.topics.find((t) => t.name === name)!;
  return (
    <label className="check small" title="Changes apply only to mail synced afterwards">
      <input type="checkbox" checked={t.autoTrash} onChange={() => store.toggleAutoTrash(name)} /> Auto-Trash
    </label>
  );
}

export function DigestView({ digest, onDelete }: { digest: Digest; onDelete: () => void }) {
  return (
    <section className="digest">
      <header>
        <strong>Trash Digest · {fmtDate(digest.createdAt)}</strong>
        <button className="link danger" onClick={() => confirm("Delete this digest? Gmail is not affected.") && onDelete()}>Delete digest</button>
      </header>
      <ul>
        {digest.entries.map((e, i) => (
          <li key={i}>
            <div><strong>{e.sender}</strong> — {e.subject} <span className="muted small">{fmtDate(e.receivedAt)}</span></div>
            <div className="muted">{e.summary}</div>
          </li>
        ))}
      </ul>
    </section>
  );
}

export function SettingsForm({ store }: { store: ProtoStore }) {
  const models: Record<string, string[]> = {
    ollama: ["qwen2.5:7b", "llama3.1:8b"],
    anthropic: ["claude-haiku-5-5", "claude-sonnet-5-5"],
    openai: ["gpt-mini", "gpt-large"],
  };
  const { provider, model } = store.model;
  return (
    <div className="settings">
      <label>Provider
        <select value={provider} onChange={(e) => store.setModel({ provider: e.target.value, model: models[e.target.value][0] })}>
          <option value="ollama">Ollama (local, free)</option>
          <option value="anthropic">Anthropic</option>
          <option value="openai">OpenAI</option>
        </select>
      </label>
      <label>Model
        <select value={model} onChange={(e) => store.setModel({ provider, model: e.target.value })}>
          {models[provider].map((m) => <option key={m}>{m}</option>)}
        </select>
      </label>
      {provider !== "ollama" && (
        <label>API key <input type="password" placeholder="Saved to OS keychain" /></label>
      )}
      <p className="muted small">Signed in as me@example.com · <button className="link">Sign out</button></p>
    </div>
  );
}

/** Summary + live thread + draft + chat + send. `split` puts the reply on the right. */
export function ConversationWorkspace({ store, c, split = false }: { store: ProtoStore; c: Conversation; split?: boolean }) {
  const [summary, setSummary] = useState<string | null>(null);
  const [draft, setDraft] = useState("");
  const [chat, setChat] = useState<{ role: "me" | "agent"; text: string }[]>([]);
  const [instruction, setInstruction] = useState("");
  const [busy, setBusy] = useState(true);
  const [replyAll, setReplyAll] = useState(false);
  const [sent, setSent] = useState(false);

  useEffect(() => {
    store.markRead(c.id);
    store.assist(c).then((r) => { setSummary(r.summary); setDraft(r.draft); setBusy(false); });
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [c.id]);

  async function refine() {
    if (!instruction.trim()) return;
    setChat((h) => [...h, { role: "me", text: instruction }]);
    setInstruction("");
    setBusy(true);
    const next = await store.refine(draft, instruction);
    setDraft(next);
    setChat((h) => [...h, { role: "agent", text: "Updated the draft." }]);
    setBusy(false);
  }

  const thread = (
    <div className="thread">
      <div className="summary">
        <div className="label">Summary</div>
        {summary ?? <span className="muted">Summarizing…</span>}
      </div>
      {c.emails.map((m, i) => (
        <details key={i} open={i === c.emails.length - 1}>
          <summary><strong>{m.from}</strong> <span className="muted small">{fmtDate(m.date)}</span></summary>
          <p>{m.body}</p>
        </details>
      ))}
    </div>
  );

  const reply = (
    <div className="reply">
      <div className="label">Suggested reply</div>
      {sent ? <p>Reply sent ✓</p> : (
        <>
          <textarea rows={8} value={draft} disabled={busy} onChange={(e) => setDraft(e.target.value)} placeholder={busy ? "Drafting…" : ""} />
          <div className="chat">
            {chat.map((m, i) => <div key={i} className={`msg msg-${m.role}`}>{m.text}</div>)}
          </div>
          <form className="row" onSubmit={(e) => { e.preventDefault(); refine(); }}>
            <input placeholder='Ask for changes, e.g. "shorter", "decline politely"' value={instruction} onChange={(e) => setInstruction(e.target.value)} />
            <button type="submit" disabled={busy}>Revise</button>
          </form>
          <div className="row between">
            <label className="check small"><input type="checkbox" checked={replyAll} onChange={(e) => setReplyAll(e.target.checked)} /> Reply all</label>
            <button className="primary" disabled={busy || !draft.trim()} onClick={() => {
              if (confirm(`Send reply to ${replyAll ? "all participants" : c.sender}?`)) { store.sendReply(c.id, draft, replyAll); setSent(true); }
            }}>Send</button>
          </div>
        </>
      )}
    </div>
  );

  return <div className={split ? "workspace split" : "workspace"}>{thread}{reply}</div>;
}

export function Toast({ msg }: { msg: string | null }) {
  return msg ? <div className="toast">{msg}</div> : null;
}
