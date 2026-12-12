import { isActive } from "../api/sync";
import type { SyncState } from "../hooks/useSyncJob";

function formatTime(iso: string | null): string {
  return iso ? new Date(iso).toLocaleString() : "—";
}

export function SyncStatusPanel({ state }: { state: SyncState }) {
  const { job, loaded, notice } = state;
  return (
    <aside className="status-panel" aria-label="Sync status">
      <div className="label">Sync status</div>
      {notice && <p className="muted small">{notice}</p>}
      {!loaded && <p className="muted">Loading…</p>}
      {loaded && !job && <p className="muted">No Sync yet.</p>}
      {job && (
        <div className="sync-status">
          <div>
            Sync #{job.id}: <strong>{job.status}</strong>
          </div>
          <dl>
            <dt>Fetched</dt>
            <dd>{job.fetched}</dd>
            <dt>Classified</dt>
            <dd>{job.classified}</dd>
            <dt>Failed</dt>
            <dd>{job.failed}</dd>
            <dt>Trashed</dt>
            <dd>{job.trashed}</dd>
          </dl>
          {job.error && <p className="error small">{job.error}</p>}
          <p className="muted small">
            {isActive(job) ? `Started ${formatTime(job.startedAt)}` : `Finished ${formatTime(job.finishedAt)}`}
          </p>
        </div>
      )}
    </aside>
  );
}
