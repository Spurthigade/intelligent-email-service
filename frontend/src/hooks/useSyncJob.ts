import { useCallback, useEffect, useRef, useState } from "react";
import { fetchCurrentSync, isActive, startSync, stopSync, subscribeToSyncJobs, type SyncJob } from "../api/sync";

export type SyncState = {
  job: SyncJob | null;
  loaded: boolean;
  notice: string | null;
};

const PROGRESS_INTERVAL_MS = 1000;

const NO_COUNTS = "0/0/0";
const counts = (job: SyncJob) => `${job.classified}/${job.failed}/${job.trashed}`;

/** `onProgress` runs while a Sync is active, when its counts changed, at most once a second. */
export function useSyncJob(onFinished: (job: SyncJob) => void, onProgress: () => void = () => {}) {
  const [state, setState] = useState<SyncState>({ job: null, loaded: false, notice: null });
  const onFinishedRef = useRef(onFinished);
  const onProgressRef = useRef(onProgress);
  useEffect(() => {
    onFinishedRef.current = onFinished;
    onProgressRef.current = onProgress;
  }, [onFinished, onProgress]);
  const lastProgress = useRef({ at: 0, counts: NO_COUNTS });

  useEffect(() => {
    let cancelled = false;
    fetchCurrentSync()
      .then((job) => !cancelled && setState((s) => ({ ...s, job: s.job ?? job, loaded: true })))
      .catch(() => !cancelled && setState((s) => ({ ...s, loaded: true, notice: "Couldn't load the Sync status." })));
    const onJob = (job: SyncJob) => {
      setState({ job, loaded: true, notice: null });
      if (!isActive(job)) {
        onFinishedRef.current(job);
        lastProgress.current = { at: 0, counts: NO_COUNTS };
        return;
      }
      const now = Date.now();
      const last = lastProgress.current;
      if (counts(job) !== last.counts && now - last.at >= PROGRESS_INTERVAL_MS) {
        lastProgress.current = { at: now, counts: counts(job) };
        onProgressRef.current();
      }
    };
    const unsubscribe = subscribeToSyncJobs(onJob, () => {
      fetchCurrentSync().then(
        (job) => !cancelled && job && onJob(job),
        () => {},
      );
    });
    return () => {
      cancelled = true;
      unsubscribe();
    };
  }, []);

  const start = useCallback(async () => {
    try {
      const { job, alreadyRunning } = await startSync();
      setState({ job, loaded: true, notice: alreadyRunning ? "A Sync is already running." : null });
    } catch {
      setState((s) => ({ ...s, notice: "Couldn't start a Sync." }));
    }
  }, []);

  const stop = useCallback(async () => {
    try {
      const job = await stopSync();
      setState({ job, loaded: true, notice: null });
    } catch {
      setState((s) => ({ ...s, notice: "Couldn't stop the Sync." }));
    }
  }, []);

  return { state, start, stop };
}
