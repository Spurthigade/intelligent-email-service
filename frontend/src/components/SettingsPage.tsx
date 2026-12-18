import { useState, type FormEvent } from "react";
import { PROVIDERS, type ModelSettings, type Provider } from "../api/settings";
import { useModelSettings } from "../hooks/useModelSettings";

const PROVIDER_LABELS: Record<Provider, string> = {
  ollama: "Ollama (local, free)",
  anthropic: "Anthropic",
  openai: "OpenAI",
};

const SUGGESTED_MODELS: Record<Provider, string[]> = {
  ollama: ["gemma4:12b", "qwen2.5:7b", "llama3.1:8b"],
  anthropic: ["claude-haiku-5-5", "claude-sonnet-5-5", "claude-opus-5-5"],
  openai: ["gpt-6-luna", "gpt-6.1-terra", "gpt-6.2-sol"],
};

type SaveState = { status: "idle" | "saving" | "saved" } | { status: "error"; message: string };

export function SettingsPage({ onSaved }: { onSaved: () => void }) {
  const { saved, loadFailed, save } = useModelSettings();

  return (
    <section>
      <h2>Settings</h2>
      {loadFailed && (
        <p role="alert" className="error">
          Couldn't load model settings. Is the backend running?
        </p>
      )}
      {saved && <ModelForm saved={saved} save={save} onSaved={onSaved} />}
    </section>
  );
}

type FormProps = {
  saved: ModelSettings;
  save: (provider: Provider, model: string, apiKey: string) => Promise<void>;
  onSaved: () => void;
};

function ModelForm({ saved, save, onSaved }: FormProps) {
  const [provider, setProvider] = useState<Provider>(saved.provider);
  const [model, setModel] = useState(saved.model);
  const [apiKey, setApiKey] = useState("");
  const [saveState, setSaveState] = useState<SaveState>({ status: "idle" });

  function changeProvider(value: string) {
    const next = PROVIDERS.find((p) => p === value);
    if (!next) return;
    setProvider(next);
    setModel(next === saved.provider ? saved.model : SUGGESTED_MODELS[next][0]);
    setApiKey("");
    setSaveState({ status: "idle" });
  }

  async function submit(event: FormEvent) {
    event.preventDefault();
    setSaveState({ status: "saving" });
    try {
      await save(provider, model.trim(), apiKey.trim());
      setApiKey("");
      setSaveState({ status: "saved" });
      onSaved();
    } catch (error) {
      setSaveState({ status: "error", message: error instanceof Error ? error.message : "Couldn't save" });
    }
  }

  return (
    <form className="settings" onSubmit={submit}>
      <label>
        Provider
        <select value={provider} onChange={(e) => changeProvider(e.target.value)}>
          {PROVIDERS.map((p) => (
            <option key={p} value={p}>
              {PROVIDER_LABELS[p]}
            </option>
          ))}
        </select>
      </label>
      <label>
        Model
        <input list="model-suggestions" value={model} onChange={(e) => setModel(e.target.value)} required />
        <datalist id="model-suggestions">
          {SUGGESTED_MODELS[provider].map((m) => (
            <option key={m} value={m} />
          ))}
        </datalist>
      </label>
      {provider !== "ollama" && (
        <label>
          API key
          <input
            type="password"
            autoComplete="off"
            value={apiKey}
            onChange={(e) => setApiKey(e.target.value)}
            placeholder={saved.apiKeys[provider] ? "Saved in OS keychain. Type to replace." : "Saved to OS keychain"}
          />
        </label>
      )}
      <div>
        <button type="submit" className="primary" disabled={saveState.status === "saving"}>
          Save
        </button>
      </div>
      {saveState.status === "saved" && (
        <p role="status" className="muted small">
          Saved. New calls use {saved.model}.
        </p>
      )}
      {saveState.status === "error" && (
        <p role="alert" className="error">
          {saveState.message}
        </p>
      )}
      <p className="muted small">Switching models never reclassifies existing Conversations.</p>
    </form>
  );
}
