import { useState, type FormEvent } from "react";
import { ApiError } from "../api/client";
import { createTopic, type NewTopic } from "../api/topics";

const NAME_PATTERN = /^[a-z][a-z0-9_]*$/;

export function validateTopic({ name, description }: NewTopic): string | null {
  if (!name) return "Name is required.";
  if (name.length > 50) return "Name must be at most 50 characters.";
  if (!NAME_PATTERN.test(name)) {
    return "Name must start with a lowercase letter and use only lowercase letters, digits and underscores.";
  }
  if (!description.trim()) return "Description is required.";
  if (description.trim().length > 500) return "Description must be at most 500 characters.";
  return null;
}

type Props = { onCreated: () => void; onClose: () => void };

export function NewTopicModal({ onCreated, onClose }: Props) {
  const [name, setName] = useState("");
  const [description, setDescription] = useState("");
  const [autoTrash, setAutoTrash] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [saving, setSaving] = useState(false);

  async function handleSubmit(event: FormEvent) {
    event.preventDefault();
    const topic = { name, description: description.trim(), autoTrash };
    const invalid = validateTopic(topic);
    setError(invalid);
    if (invalid) return;
    setSaving(true);
    try {
      await createTopic(topic);
      onCreated();
    } catch (e) {
      setError(e instanceof ApiError ? e.message : "Couldn't create the Topic.");
      setSaving(false);
    }
  }

  return (
    <div className="backdrop" onClick={onClose}>
      <div
        className="modal narrow"
        role="dialog"
        aria-modal="true"
        aria-labelledby="new-topic-title"
        onClick={(e) => e.stopPropagation()}
      >
        <h3 id="new-topic-title">New Topic</h3>
        <form className="topic-form" onSubmit={handleSubmit} noValidate>
          <label>
            Name
            <input
              placeholder="e.g. job_applications"
              value={name}
              onChange={(e) => setName(e.target.value)}
              autoFocus
            />
          </label>
          <label>
            Description
            <textarea
              placeholder="What belongs in this Topic?"
              rows={3}
              value={description}
              onChange={(e) => setDescription(e.target.value)}
            />
          </label>
          <label className="row">
            <input type="checkbox" checked={autoTrash} onChange={(e) => setAutoTrash(e.target.checked)} />
            Auto-Trash
          </label>
          {error && (
            <p role="alert" className="error">
              {error}
            </p>
          )}
          <p className="muted small">Applies only to Conversations synced from now on.</p>
          <div className="row">
            <button type="submit" className="primary" disabled={saving}>
              Add Topic
            </button>
            <button type="button" onClick={onClose}>
              Cancel
            </button>
          </div>
        </form>
      </div>
    </div>
  );
}
