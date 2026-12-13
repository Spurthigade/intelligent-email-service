import { useEffect, useState } from "react";
import { deleteDigest, fetchDigestEntries, fetchDigests, type DigestEntry, type DigestSummary } from "../api/digests";

type DigestsState = { status: "loading" } | { status: "error" } | { status: "loaded"; digests: DigestSummary[] };

export function useDigests() {
  const [state, setState] = useState<DigestsState>({ status: "loading" });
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
    try {
      await deleteDigest(id);
      setError(null);
      setState((s) => (s.status === "loaded" ? { ...s, digests: s.digests.filter((d) => d.id !== id) } : s));
    } catch (e) {
      setError(e instanceof Error ? e.message : "Couldn't delete the Trash Digest.");
    }
  }

  return { state, error, remove };
}

/** The entries of one Trash Digest, loaded on demand; null until `show` is called. */
export function useDigestEntries(digestId: number) {
  const [entries, setEntries] = useState<DigestEntry[] | "loading" | "error" | null>(null);

  async function show() {
    setEntries("loading");
    try {
      setEntries(await fetchDigestEntries(digestId));
    } catch {
      setEntries("error");
    }
  }

  return { entries, show };
}
