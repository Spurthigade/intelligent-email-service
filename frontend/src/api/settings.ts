import { invalid, isRecord, request } from "./client";

export const PROVIDERS = ["ollama", "anthropic", "openai"] as const;
export type Provider = (typeof PROVIDERS)[number];
export type KeyedProvider = Exclude<Provider, "ollama">;

export type ModelSettings = {
  provider: Provider;
  model: string;
  apiKeys: Record<KeyedProvider, boolean>;
};

function isProvider(value: unknown): value is Provider {
  return PROVIDERS.some((p) => p === value);
}

function parseModelSettings(data: unknown): ModelSettings {
  if (
    !isRecord(data) ||
    !isProvider(data.provider) ||
    typeof data.model !== "string" ||
    !isRecord(data.api_keys) ||
    typeof data.api_keys.anthropic !== "boolean" ||
    typeof data.api_keys.openai !== "boolean"
  ) {
    return invalid("model settings");
  }
  return {
    provider: data.provider,
    model: data.model,
    apiKeys: { anthropic: data.api_keys.anthropic, openai: data.api_keys.openai },
  };
}

export function fetchModelSettings(): Promise<ModelSettings> {
  return request("GET", "/settings/model", parseModelSettings);
}

/** Why the active model can't be used right now, or null if it looks usable. */
export function fetchModelProblem(): Promise<string | null> {
  return request("GET", "/settings/model/status", (data) =>
    isRecord(data) && (data.problem === null || typeof data.problem === "string")
      ? data.problem
      : invalid("model status"),
  );
}

export function saveModel(provider: Provider, model: string): Promise<ModelSettings> {
  return request("PUT", "/settings/model", parseModelSettings, { provider, model });
}

export function saveApiKey(provider: KeyedProvider, apiKey: string): Promise<void> {
  return request("PUT", `/settings/api-keys/${provider}`, () => undefined, { api_key: apiKey });
}
