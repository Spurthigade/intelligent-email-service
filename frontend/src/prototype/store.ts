// PROTOTYPE — in-memory stand-in for the backend API. No persistence.
import { useState } from "react";
import {
  type Conversation, type Digest, type Sort, type SyncJob, type Topic,
  PRIORITY_RANK, TOPIC_NAME_RE, incomingBatch, seedConversations, seedTopics,
  fakeDraft, fakeRefine, fakeSummary,
} from "./data";

const wait = (ms: number) => new Promise((r) => setTimeout(r, ms));

export function sortConversations(list: Conversation[], sort: Sort) {
  const byDate = (a: Conversation, b: Conversation) => b.latestReceivedAt.localeCompare(a.latestReceivedAt);
  return [...list].sort((a, b) =>
    sort === "oldest" ? -byDate(a, b)
    : sort === "newest" ? byDate(a, b)
    : PRIORITY_RANK[a.priority] - PRIORITY_RANK[b.priority] || byDate(a, b));
}

export function useProtoStore() {
  const [topics, setTopics] = useState<Topic[]>(seedTopics);
  const [conversations, setConversations] = useState<Conversation[]>(seedConversations);
  const [job, setJob] = useState<SyncJob | null>({
    id: 1, status: "succeeded", fetched: 10, classified: 10, failed: 1, trashed: 0,
    startedAt: "2026-12-08T22:00:00Z", finishedAt: "2026-12-08T22:01:10Z",
  });
  const [digests, setDigests] = useState<Digest[]>([
    { id: 1, createdAt: "2026-12-05T09:00:00Z", entries: [
      { sender: "MegaMart", subject: "Weekend deals inside", receivedAt: "2026-12-04T10:00:00Z", summary: "Weekend sale, 20% off groceries with code WKND20; ends Dec 6." },
      { sender: "PrizeAlerts", subject: "You've been selected!", receivedAt: "2026-12-04T13:00:00Z", summary: "Unsolicited prize claim; no account or amounts referenced." },
    ] },
  ]);
  const [model, setModel] = useState({ provider: "ollama", model: "qwen2.5:7b" });
  const [toast, setToast] = useState<string | null>(null);

  const flash = (msg: string) => { setToast(msg); setTimeout(() => setToast(null), 2500); };

  async function sync() {
    if (job && (job.status === "queued" || job.status === "running")) {
      flash("A Sync Job is already running.");
      return;
    }
    const id = (job?.id ?? 0) + 1;
    const base: SyncJob = { id, status: "queued", fetched: 0, classified: 0, failed: 0, trashed: 0, startedAt: new Date().toISOString() };
    setJob(base);
    await wait(700);
    setJob({ ...base, status: "running", fetched: incomingBatch.length });
    const fresh = incomingBatch.filter((n) => !conversations.some((c) => c.id === n.id));
    let trashed = 0;
    const entries: Digest["entries"] = [];
    const added: Conversation[] = [];
    for (let i = 0; i < fresh.length; i++) {
      await wait(700);
      const c = fresh[i];
      const t = topics.find((t) => t.name === c.topic);
      const trash = !!t?.autoTrash && c.priority !== "high";
      if (trash) {
        trashed++;
        entries.push({ sender: c.sender, subject: c.subject, receivedAt: c.latestReceivedAt, summary: c.emails[0].body.slice(0, 90) });
      }
      added.push({ ...c, trashed: trash });
      setJob({ ...base, status: "running", fetched: incomingBatch.length, classified: i + 1, trashed });
    }
    setConversations((cs) => [...cs, ...added]);
    if (entries.length) setDigests((ds) => [{ id: Date.now(), createdAt: new Date().toISOString(), entries }, ...ds]);
    setJob({ ...base, status: "succeeded", fetched: incomingBatch.length, classified: fresh.length, trashed, finishedAt: new Date().toISOString() });
    flash(`Sync finished: ${fresh.length} classified, ${trashed} trashed.`);
  }

  function addTopic(name: string, description: string, autoTrash: boolean): string | null {
    if (!TOPIC_NAME_RE.test(name)) return "Use lowercase letters, digits and _ ; start with a letter.";
    if (name.length > 50) return "Max 50 characters.";
    if (topics.some((t) => t.name === name)) return `Topic "${name}" already exists.`;
    if (!description.trim()) return "Add a description so the agent knows what belongs here.";
    setTopics((ts) => [...ts.filter((t) => t.name !== "other"), { name, description, autoTrash }, ts.find((t) => t.name === "other")!]);
    return null;
  }

  const toggleAutoTrash = (name: string) =>
    setTopics((ts) => ts.map((t) => (t.name === name ? { ...t, autoTrash: !t.autoTrash } : t)));

  const visible = (topic: string, sort: Sort) =>
    sortConversations(conversations.filter((c) => c.topic === topic && !c.trashed), sort);

  const count = (topic: string) => conversations.filter((c) => c.topic === topic && !c.trashed).length;

  const markRead = (id: string) =>
    setConversations((cs) => cs.map((c) => (c.id === id ? { ...c, read: true } : c)));

  async function assist(c: Conversation) {
    await wait(900);
    return { summary: fakeSummary(c), draft: fakeDraft(c) };
  }

  async function refine(draft: string, instruction: string) {
    await wait(700);
    return fakeRefine(draft, instruction);
  }

  function sendReply(id: string, body: string, replyAll: boolean) {
    setConversations((cs) => cs.map((c) => c.id === id
      ? { ...c, emails: [...c.emails, { from: "me@example.com", to: replyAll ? "all participants" : c.sender, date: new Date().toISOString(), body }], latestReceivedAt: new Date().toISOString() }
      : c));
    flash("Reply sent.");
  }

  const deleteDigest = (id: number) => setDigests((ds) => ds.filter((d) => d.id !== id));

  return {
    topics, conversations, job, digests, model, toast,
    sync, addTopic, toggleAutoTrash, visible, count, markRead, assist, refine, sendReply, deleteDigest, setModel,
  };
}

export type ProtoStore = ReturnType<typeof useProtoStore>;

export const fmtDate = (iso: string) =>
  new Date(iso).toLocaleString(undefined, { month: "short", day: "numeric", hour: "numeric", minute: "2-digit" });
