import { useEffect, useState } from "react";
import { type DigestEntry, type DigestSummary, deleteDigest, fetchDigestEntries, fetchDigests } from "../api/digests";

type State = { status: "loading" } | { status: "error" } | { status: "loaded"; digests: DigestSummary[] };

function formatTime(iso: string): string {
  return new Date(iso).toLocaleString();
}

export function DigestsPage() {
  const [state, setState] = useState<State>({ status: "loading" });
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    let cancelled = false;
    fetchDigests().then(
      (digests) => !cancelled && setState({ status: "loaded", digests }),
      () => !cancelled && setState({ status: "error" }),
    );
    return () => {
      cancelled = true;
    };
  }, []);

  async function remove(id: number) {
    if (!window.confirm("Delete this digest? Gmail is not affected.")) return;
    try {
      await deleteDigest(id);
      setError(null);
      setState((s) => (s.status === "loaded" ? { ...s, digests: s.digests.filter((d) => d.id !== id) } : s));
    } catch (e) {
      setError(e instanceof Error ? e.message : "Couldn't delete the Trash Digest.");
    }
  }

  return (
    <section>
      <h2>Trash Digests</h2>
      {state.status === "loading" && <p className="muted">Loading…</p>}
      {state.status === "error" && (
        <p role="alert" className="error">
          Couldn't load Trash Digests.
        </p>
      )}
      {error && (
        <p role="alert" className="error">
          {error}
        </p>
      )}
      {state.status === "loaded" && state.digests.length === 0 && <p className="muted">Nothing trashed yet.</p>}
      {state.status === "loaded" &&
        state.digests.map((digest) => <DigestView key={digest.id} digest={digest} onDelete={() => remove(digest.id)} />)}
    </section>
  );
}

function DigestView({ digest, onDelete }: { digest: DigestSummary; onDelete: () => void }) {
  const [entries, setEntries] = useState<DigestEntry[] | "loading" | "error" | null>(null);
  const titleId = `digest-${digest.id}`;

  async function showEntries() {
    setEntries("loading");
    try {
      setEntries(await fetchDigestEntries(digest.id));
    } catch {
      setEntries("error");
    }
  }

  return (
    <section className="digest" aria-labelledby={titleId}>
      <header>
        <strong id={titleId}>Trash Digest · {formatTime(digest.createdAt)}</strong>
        <span className="row">
          <span className="muted small">
            {digest.entryCount} {digest.entryCount === 1 ? "entry" : "entries"}
          </span>
          {entries === null && (
            <button type="button" className="link" onClick={() => void showEntries()}>
              Show entries
            </button>
          )}
          <button type="button" className="link danger" onClick={onDelete}>
            Delete digest
          </button>
        </span>
      </header>
      {entries === "loading" && <p className="muted">Loading…</p>}
      {entries === "error" && (
        <p role="alert" className="error small">
          Couldn't load entries.
        </p>
      )}
      {Array.isArray(entries) && (
        <ul>
          {entries.map((entry) => (
            <li key={entry.id}>
              <div>
                <strong>{entry.sender}</strong> — {entry.subject}{" "}
                <span className="muted small">{formatTime(entry.receivedAt)}</span>
              </div>
              <div className="muted">{entry.summary}</div>
            </li>
          ))}
        </ul>
      )}
    </section>
  );
}
