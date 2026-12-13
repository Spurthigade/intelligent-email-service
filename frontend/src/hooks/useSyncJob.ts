import { useCallback, useEffect, useRef, useState } from "react";
import { fetchCurrentSync, isActive, startSync, subscribeToSyncJobs, type SyncJob } from "../api/sync";

export type SyncState = {
  job: SyncJob | null;
  loaded: boolean;
  notice: string | null;
};

export function useSyncJob(onFinished: (job: SyncJob) => void) {
  const [state, setState] = useState<SyncState>({ job: null, loaded: false, notice: null });
  const onFinishedRef = useRef(onFinished);
  useEffect(() => {
    onFinishedRef.current = onFinished;
  }, [onFinished]);

  useEffect(() => {
    let cancelled = false;
    fetchCurrentSync()
      .then((job) => !cancelled && setState((s) => ({ ...s, job: s.job ?? job, loaded: true })))
      .catch(() => !cancelled && setState((s) => ({ ...s, loaded: true, notice: "Couldn't load the Sync status." })));
    const unsubscribe = subscribeToSyncJobs((job) => {
      setState({ job, loaded: true, notice: null });
      if (!isActive(job)) onFinishedRef.current(job);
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

  return { state, start };
}
