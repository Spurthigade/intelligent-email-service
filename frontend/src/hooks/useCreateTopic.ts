import { useState } from "react";
import { ApiError } from "../api/client";
import { createTopic, type NewTopic } from "../api/topics";

export function useCreateTopic(onCreated: () => void) {
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState<string | null>(null);

  async function create(topic: NewTopic) {
    setError(null);
    setSaving(true);
    try {
      await createTopic(topic);
      onCreated();
    } catch (e) {
      setError(e instanceof ApiError ? e.message : "Couldn't create the Topic.");
      setSaving(false);
    }
  }

  return { saving, error, create };
}
