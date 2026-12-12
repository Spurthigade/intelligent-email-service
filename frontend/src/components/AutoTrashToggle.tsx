import { useState } from "react";
import { setAutoTrash, type Topic } from "../api/topics";

type Props = { topic: Topic; onChanged: () => Promise<void> };

export function AutoTrashToggle({ topic, onChanged }: Props) {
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

  return (
    <div>
      <label className="row small" title="Changes apply only to Conversations synced afterwards">
        <input type="checkbox" checked={topic.autoTrash} disabled={saving} onChange={toggle} />
        Auto-Trash
      </label>
      {failed && (
        <p role="alert" className="error small">
          Couldn't update Auto-Trash. Try again.
        </p>
      )}
    </div>
  );
}
