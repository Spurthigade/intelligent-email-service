import { invalid, isRecord, request } from "./client";

export type DigestSummary = { id: number; syncJobId: number; createdAt: string; entryCount: number };

export type DigestEntry = { id: number; sender: string; subject: string; receivedAt: string; summary: string; trashPending: boolean };

function parseSummary(data: unknown): DigestSummary {
  if (
    !isRecord(data) ||
    typeof data.id !== "number" ||
    typeof data.sync_job_id !== "number" ||
    typeof data.created_at !== "string" ||
    typeof data.entry_count !== "number"
  ) {
    return invalid("Trash Digest");
  }
  return { id: data.id, syncJobId: data.sync_job_id, createdAt: data.created_at, entryCount: data.entry_count };
}

function parseEntry(data: unknown): DigestEntry {
  if (
    !isRecord(data) ||
    typeof data.id !== "number" ||
    typeof data.sender !== "string" ||
    typeof data.subject !== "string" ||
    typeof data.received_at !== "string" ||
    typeof data.summary !== "string" ||
    typeof data.trash_pending !== "boolean"
  ) {
    return invalid("Trash Digest entry");
  }
  return {
    id: data.id,
    sender: data.sender,
    subject: data.subject,
    receivedAt: data.received_at,
    summary: data.summary,
    trashPending: data.trash_pending,
  };
}

export function fetchDigests(): Promise<DigestSummary[]> {
  return request("GET", "/digests", (data) =>
    Array.isArray(data) ? data.map(parseSummary) : invalid("Trash Digest list"),
  );
}

export function fetchDigestEntries(id: number): Promise<DigestEntry[]> {
  return request("GET", `/digests/${id}`, (data) =>
    isRecord(data) && Array.isArray(data.entries) ? data.entries.map(parseEntry) : invalid("Trash Digest"),
  );
}

export function deleteDigest(id: number): Promise<void> {
  return request("DELETE", `/digests/${id}`, () => undefined);
}
