import { render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it } from "vitest";
import { App } from "./App";
import { mockApi as mockBackend } from "./test/mockApi";

function mockApi(routes: Record<string, unknown>) {
  routes["GET /auth/status"] = { status: "signed_in" };
  return mockBackend(routes);
}

const newsletters = { name: "newsletters", description: "Newsletters.", auto_trash: false, conversation_count: 3 };
const other = { name: "other", description: "Anything else.", auto_trash: false, conversation_count: 1 };
const jobs = { name: "job_apps", description: "Job applications.", auto_trash: true, conversation_count: 0 };

async function openModal() {
  render(<App />);
  await screen.findByRole("heading", { level: 2, name: "newsletters" });
  await userEvent.click(screen.getByRole("button", { name: "+ Topic" }));
  return screen.getByRole("dialog", { name: "New Topic" });
}

describe("New Topic modal", () => {
  it("creates a Topic and shows it in the sidebar", async () => {
    const routes: Record<string, unknown> = {
      "GET /topics": [newsletters, other],
      "POST /topics": { status: 201, body: jobs },
    };
    const { calls } = mockApi(routes);
    const dialog = await openModal();

    await userEvent.type(within(dialog).getByLabelText("Name"), "job_apps");
    await userEvent.type(within(dialog).getByLabelText("Description"), "Job applications.");
    await userEvent.click(within(dialog).getByLabelText("Auto-Trash"));
    routes["GET /topics"] = [newsletters, jobs, other];
    await userEvent.click(within(dialog).getByRole("button", { name: "Add Topic" }));

    const created = await within(screen.getByRole("navigation")).findByRole("button", { name: /job_apps/ });
    expect(created).toHaveTextContent("auto-trash");
    expect(screen.queryByRole("dialog")).not.toBeInTheDocument();
    expect(calls.find((c) => c.method === "POST")?.body).toEqual({
      name: "job_apps",
      description: "Job applications.",
      auto_trash: true,
    });
  });

  it.each([
    ["an uppercase name", "Jobs", "x", "Name must start with a lowercase letter"],
    ["a name starting with a digit", "1jobs", "x", "Name must start with a lowercase letter"],
    ["a name with a hyphen", "job-apps", "x", "Name must start with a lowercase letter"],
    ["a 51-character name", "a".repeat(51), "x", "Name must be at most 50 characters"],
    ["an empty name", "", "x", "Name is required"],
    ["a blank description", "jobs", "   ", "Description is required"],
    ["a 501-character description", "jobs", "x".repeat(501), "Description must be at most 500 characters"],
  ])("shows an inline error for %s", async (_case, name, description, message) => {
    const { calls } = mockApi({ "GET /topics": [newsletters, other] });
    const dialog = await openModal();

    if (name) await userEvent.type(within(dialog).getByLabelText("Name"), name);
    await userEvent.click(within(dialog).getByLabelText("Description"));
    await userEvent.paste(description);
    await userEvent.click(within(dialog).getByRole("button", { name: "Add Topic" }));

    expect(within(dialog).getByRole("alert")).toHaveTextContent(message);
    expect(calls.some((c) => c.method === "POST")).toBe(false);
  });

  it("shows the server's message when the name already exists", async () => {
    mockApi({
      "GET /topics": [newsletters, other],
      "POST /topics": { status: 409, body: { detail: "A Topic named 'newsletters' already exists." } },
    });
    const dialog = await openModal();

    await userEvent.type(within(dialog).getByLabelText("Name"), "newsletters");
    await userEvent.type(within(dialog).getByLabelText("Description"), "Again.");
    await userEvent.click(within(dialog).getByRole("button", { name: "Add Topic" }));

    expect(await within(dialog).findByRole("alert")).toHaveTextContent(
      "A Topic named 'newsletters' already exists.",
    );
    expect(screen.getByRole("dialog", { name: "New Topic" })).toBeInTheDocument();
  });

  it("closes without creating when cancelled", async () => {
    const { calls } = mockApi({ "GET /topics": [newsletters, other] });
    const dialog = await openModal();

    await userEvent.click(within(dialog).getByRole("button", { name: "Cancel" }));

    expect(screen.queryByRole("dialog")).not.toBeInTheDocument();
    expect(calls.some((c) => c.method === "POST")).toBe(false);
  });
});

describe("Auto-Trash toggle", () => {
  it("turns Auto-Trash on for the current Topic", async () => {
    const routes: Record<string, unknown> = {
      "GET /topics": [newsletters, other],
      "PATCH /topics/other": { ...other, auto_trash: true },
    };
    const { calls } = mockApi(routes);
    render(<App />);
    await screen.findByRole("heading", { level: 2, name: "newsletters" });
    await userEvent.click(screen.getByRole("button", { name: /other/ }));

    const toggle = screen.getByRole("checkbox", { name: "Auto-Trash" });
    expect(toggle).not.toBeChecked();
    routes["GET /topics"] = [newsletters, { ...other, auto_trash: true }];
    await userEvent.click(toggle);

    expect(await within(screen.getByRole("navigation")).findByText("auto-trash")).toBeInTheDocument();
    expect(screen.getByRole("checkbox", { name: "Auto-Trash" })).toBeChecked();
    expect(calls.find((c) => c.method === "PATCH")).toEqual({
      method: "PATCH",
      path: "/topics/other",
      body: { auto_trash: true },
    });
  });

  it("turns Auto-Trash off", async () => {
    const promotions = { name: "promotions", description: "Marketing.", auto_trash: true, conversation_count: 0 };
    const routes: Record<string, unknown> = {
      "GET /topics": [promotions, other],
      "PATCH /topics/promotions": { ...promotions, auto_trash: false },
    };
    mockApi(routes);
    render(<App />);
    const toggle = await screen.findByRole("checkbox", { name: "Auto-Trash" });
    expect(toggle).toBeChecked();

    routes["GET /topics"] = [{ ...promotions, auto_trash: false }, other];
    await userEvent.click(toggle);

    expect(await screen.findByRole("checkbox", { name: "Auto-Trash" })).not.toBeChecked();
    expect(within(screen.getByRole("navigation")).queryByText("auto-trash")).not.toBeInTheDocument();
  });

  it("shows an error and keeps the old value when the update fails", async () => {
    mockApi({
      "GET /topics": [newsletters, other],
      "PATCH /topics/newsletters": { status: 500, body: { detail: "boom" } },
    });
    render(<App />);
    const toggle = await screen.findByRole("checkbox", { name: "Auto-Trash" });

    await userEvent.click(toggle);

    expect(await screen.findByRole("alert")).toHaveTextContent("Couldn't update Auto-Trash");
    expect(screen.getByRole("checkbox", { name: "Auto-Trash" })).not.toBeChecked();
  });
});
