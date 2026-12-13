import { useEffect, useState } from "react";
import { fetchModelSettings, saveApiKey, saveModel, type ModelSettings, type Provider } from "../api/settings";

export function useModelSettings() {
  const [saved, setSaved] = useState<ModelSettings | null>(null);
  const [loadFailed, setLoadFailed] = useState(false);

  useEffect(() => {
    let cancelled = false;
    fetchModelSettings().then(
      (settings) => !cancelled && setSaved(settings),
      () => !cancelled && setLoadFailed(true),
    );
    return () => {
      cancelled = true;
    };
  }, []);

  /** Saves the API key (when given, for a paid provider), then makes the model active. */
  async function save(provider: Provider, model: string, apiKey: string) {
    if (provider !== "ollama" && apiKey) await saveApiKey(provider, apiKey);
    setSaved(await saveModel(provider, model));
  }

  return { saved, loadFailed, save };
}
