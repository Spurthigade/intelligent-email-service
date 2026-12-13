import { useState } from "react";
import { setAutoTrash, type Topic } from "../api/topics";

export function useAutoTrash(topic: Topic, onChanged: () => Promise<void>) {
  const [saving, setSaving] = useState(false);
  const [failed, setFailed] = useState(false);

  async function toggle() {
    setSaving(true);
    setFailed(false);
    try {
      await setAutoTrash(topic.name, !topic.autoTrash);
      await onChanged();
    } catch {
      setFailed(true);
    } finally {
      setSaving(false);
    }
  }

  return { saving, failed, toggle };
}
