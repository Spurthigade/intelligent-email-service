import type { Topic } from "../api/topics";
import { useAutoTrash } from "../hooks/useAutoTrash";

type Props = { topic: Topic; onChanged: () => Promise<void> };

export function AutoTrashToggle({ topic, onChanged }: Props) {
  const { saving, failed, toggle } = useAutoTrash(topic, onChanged);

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
