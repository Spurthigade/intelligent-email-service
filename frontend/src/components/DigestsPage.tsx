import type { DigestSummary } from "../api/digests";
import { useDigestEntries, useDigests } from "../hooks/useDigests";

function formatTime(iso: string): string {
  return new Date(iso).toLocaleString();
}

export function DigestsPage() {
  const { state, error, remove } = useDigests();

  function confirmRemove(id: number) {
    if (window.confirm("Delete this digest? Gmail is not affected.")) void remove(id);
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
        state.digests.map((digest) => <DigestView key={digest.id} digest={digest} onDelete={() => confirmRemove(digest.id)} />)}
    </section>
  );
}

function DigestView({ digest, onDelete }: { digest: DigestSummary; onDelete: () => void }) {
  const { entries, show } = useDigestEntries(digest.id);
  const titleId = `digest-${digest.id}`;

  return (
    <section className="digest" aria-labelledby={titleId}>
      <header>
        <strong id={titleId}>Trash Digest · {formatTime(digest.createdAt)}</strong>
        <span className="row">
          <span className="muted small">
            {digest.entryCount} {digest.entryCount === 1 ? "entry" : "entries"}
          </span>
          {entries === null && (
            <button type="button" className="link" onClick={() => void show()}>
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
                {entry.trashPending && <span className="tag warn">not trashed yet, still in Gmail</span>}
              </div>
              <div className="muted">{entry.summary}</div>
            </li>
          ))}
        </ul>
      )}
    </section>
  );
}
