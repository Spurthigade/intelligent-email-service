import { useEffect, useState, type FormEvent } from "react";
import {
  PROVIDERS,
  fetchModelSettings,
  saveApiKey,
  saveModel,
  type ModelSettings,
  type Provider,
} from "../api/settings";

const PROVIDER_LABELS: Record<Provider, string> = {
  ollama: "Ollama (local, free)",
  anthropic: "Anthropic",
  openai: "OpenAI",
};

const SUGGESTED_MODELS: Record<Provider, string[]> = {
  ollama: ["qwen2.5:7b", "llama3.1:8b"],
  anthropic: ["claude-haiku-5-5", "claude-sonnet-5-5", "claude-opus-5-5"],
  openai: ["gpt-6-luna", "gpt-6.1-terra", "gpt-6.2-sol"],
};

type SaveState = { status: "idle" | "saving" | "saved" } | { status: "error"; message: string };

export function SettingsPage() {
  const [saved, setSaved] = useState<ModelSettings | null>(null);
  const [loadFailed, setLoadFailed] = useState(false);
  const [provider, setProvider] = useState<Provider>("ollama");
  const [model, setModel] = useState("");
  const [apiKey, setApiKey] = useState("");
  const [save, setSave] = useState<SaveState>({ status: "idle" });

  useEffect(() => {
    fetchModelSettings().then(
      (settings) => {
        setSaved(settings);
        setProvider(settings.provider);
        setModel(settings.model);
      },
      () => setLoadFailed(true),
    );
  }, []);

  function changeProvider(value: string) {
    const next = PROVIDERS.find((p) => p === value);
    if (!next) return;
    setProvider(next);
    setModel(next === saved?.provider ? saved.model : SUGGESTED_MODELS[next][0]);
    setApiKey("");
    setSave({ status: "idle" });
  }

  async function submit(event: FormEvent) {
    event.preventDefault();
    setSave({ status: "saving" });
    try {
      if (provider !== "ollama" && apiKey.trim()) {
        await saveApiKey(provider, apiKey.trim());
      }
      setSaved(await saveModel(provider, model.trim()));
      setApiKey("");
      setSave({ status: "saved" });
    } catch (error) {
      setSave({ status: "error", message: error instanceof Error ? error.message : "Couldn't save" });
    }
  }

  return (
    <section>
      <h2>Settings</h2>
      {loadFailed && (
        <p role="alert" className="error">
          Couldn't load model settings. Is the backend running?
        </p>
      )}
      {saved && (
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
            <button type="submit" className="primary" disabled={save.status === "saving"}>
              Save
            </button>
          </div>
          {save.status === "saved" && (
            <p role="status" className="muted small">
              Saved. New calls use {saved.model}.
            </p>
          )}
          {save.status === "error" && (
            <p role="alert" className="error">
              {save.message}
            </p>
          )}
          <p className="muted small">Switching models never reclassifies existing Conversations.</p>
        </form>
      )}
    </section>
  );
}
