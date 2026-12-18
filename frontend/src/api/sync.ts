import { ApiError, invalid, isRecord, request } from "./client";

export type SyncStatus = "queued" | "running" | "succeeded" | "failed";

export type SyncJob = {
  id: number;
  status: SyncStatus;
  startedAt: string | null;
  finishedAt: string | null;
  fetched: number;
  classified: number;
  failed: number;
  trashed: number;
  error: string | null;
};

const STATUSES: readonly string[] = ["queued", "running", "succeeded", "failed"];

function isSyncStatus(value: unknown): value is SyncStatus {
  return typeof value === "string" && STATUSES.includes(value);
}

export function isActive(job: SyncJob | null): boolean {
  return job?.status === "queued" || job?.status === "running";
}

function optionalString(value: unknown): value is string | null {
  return value === null || typeof value === "string";
}

export function parseSyncJob(data: unknown): SyncJob {
  if (
    !isRecord(data) ||
    typeof data.id !== "number" ||
    !isSyncStatus(data.status) ||
    !optionalString(data.started_at) ||
    !optionalString(data.finished_at) ||
    !optionalString(data.error) ||
    typeof data.fetched !== "number" ||
    typeof data.classified !== "number" ||
    typeof data.failed !== "number" ||
    typeof data.trashed !== "number"
  ) {
    return invalid("Sync Job");
  }
  return {
    id: data.id,
    status: data.status,
    startedAt: data.started_at,
    finishedAt: data.finished_at,
    fetched: data.fetched,
    classified: data.classified,
    failed: data.failed,
    trashed: data.trashed,
    error: data.error,
  };
}

export function fetchCurrentSync(): Promise<SyncJob | null> {
  return request("GET", "/sync/current", (data) => (data === null ? null : parseSyncJob(data)));
}

/** Starts a Sync Job; if one is already running, returns that one instead. */
export async function startSync(): Promise<{ job: SyncJob; alreadyRunning: boolean }> {
  try {
    return { job: await request("POST", "/sync", parseSyncJob), alreadyRunning: false };
  } catch (error) {
    if (error instanceof ApiError && error.status === 409) {
      return { job: parseSyncJob(error.data), alreadyRunning: true };
    }
    throw error;
  }
}

/** Stops the running Sync Job; returns the latest one. */
export function stopSync(): Promise<SyncJob | null> {
  return request("POST", "/sync/stop", (data) => (data === null ? null : parseSyncJob(data)));
}

/** `onReconnect` runs when a dropped stream is back; updates sent meanwhile were missed. */
export function subscribeToSyncJobs(onJob: (job: SyncJob) => void, onReconnect: () => void): () => void {
  const source = new EventSource("/api/sync/events");
  let opened = false;
  source.onopen = () => {
    if (opened) onReconnect();
    opened = true;
  };
  source.onmessage = (event: MessageEvent<string>) => onJob(parseSyncJob(JSON.parse(event.data)));
  return () => source.close();
}
