import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it } from "vitest";
import { mockApi } from "../test/mockApi";
import { SettingsPage } from "./SettingsPage";

const ollama = {
  provider: "ollama",
  model: "qwen2.5:7b",
  api_keys: { anthropic: false, openai: false },
};

describe("Settings page", () => {
  it("shows the active provider and model, with no API key field for Ollama", async () => {
    mockApi({ "GET /settings/model": ollama });
    render(<SettingsPage onSaved={() => {}} />);

    expect(await screen.findByLabelText("Provider")).toHaveValue("ollama");
    expect(screen.getByLabelText("Model")).toHaveValue("qwen2.5:7b");
    expect(screen.queryByLabelText(/API key/)).not.toBeInTheDocument();
  });

  it("saves a new API key to the keychain, then switches to that provider", async () => {
    const saved = {
      provider: "anthropic",
      model: "claude-haiku-5-5",
      api_keys: { anthropic: true, openai: false },
    };
    const { calls } = mockApi({
      "GET /settings/model": ollama,
      "PUT /settings/api-keys/anthropic": { status: 204, body: undefined },
      "PUT /settings/model": saved,
    });
    render(<SettingsPage onSaved={() => {}} />);

    await userEvent.selectOptions(await screen.findByLabelText("Provider"), "anthropic");
    expect(screen.getByLabelText("Model")).toHaveValue("claude-haiku-5-5");
    await userEvent.type(screen.getByLabelText(/API key/), "sk-ant-secret");
    await userEvent.click(screen.getByRole("button", { name: "Save" }));

    expect(await screen.findByRole("status")).toHaveTextContent("Saved");
    const writes = calls.filter((c) => c.method === "PUT");
    expect(writes).toEqual([
      { method: "PUT", path: "/settings/api-keys/anthropic", body: { api_key: "sk-ant-secret" } },
      { method: "PUT", path: "/settings/model", body: { provider: "anthropic", model: "claude-haiku-5-5" } },
    ]);
    expect(screen.getByLabelText(/API key/)).toHaveValue("");
    expect(screen.getByLabelText(/API key/)).toHaveAttribute("placeholder", expect.stringMatching(/saved/i));
  });

  it("switches to a provider whose key is already saved without asking for it again", async () => {
    const { calls } = mockApi({
      "GET /settings/model": { ...ollama, api_keys: { anthropic: false, openai: true } },
      "PUT /settings/model": { provider: "openai", model: "gpt-6.1-terra", api_keys: { anthropic: false, openai: true } },
    });
    render(<SettingsPage onSaved={() => {}} />);

    await userEvent.selectOptions(await screen.findByLabelText("Provider"), "openai");
    await userEvent.clear(screen.getByLabelText("Model"));
    await userEvent.type(screen.getByLabelText("Model"), "gpt-6.1-terra");
    await userEvent.click(screen.getByRole("button", { name: "Save" }));

    expect(await screen.findByRole("status")).toHaveTextContent("Saved");
    expect(calls.filter((c) => c.method === "PUT")).toEqual([
      { method: "PUT", path: "/settings/model", body: { provider: "openai", model: "gpt-6.1-terra" } },
    ]);
  });

  it("shows the server's reason when saving fails", async () => {
    mockApi({
      "GET /settings/model": ollama,
      "PUT /settings/model": { status: 409, body: { detail: "Save an API key for openai first" } },
    });
    render(<SettingsPage onSaved={() => {}} />);

    await userEvent.selectOptions(await screen.findByLabelText("Provider"), "openai");
    await userEvent.click(screen.getByRole("button", { name: "Save" }));

    expect(await screen.findByRole("alert")).toHaveTextContent("Save an API key for openai first");
  });

  it("shows an error when settings can't be loaded", async () => {
    mockApi({ "GET /settings/model": { status: 500, body: { detail: "boom" } } });
    render(<SettingsPage onSaved={() => {}} />);

    expect(await screen.findByRole("alert")).toHaveTextContent("Couldn't load model settings");
  });
});
