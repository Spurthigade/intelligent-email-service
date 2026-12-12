import { act, render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it } from "vitest";
import { App } from "./App";
import { mockSignedInApi } from "./test/mockApi";

const receipts = { name: "receipts", description: "Receipts.", auto_trash: false, conversation_count: 2 };

function conversation(id: string, overrides: Record<string, unknown> = {}) {
  return {
    id,
    topic: "receipts",
    priority: "low",
    classification_failed: false,
    first_sender: `${id}@example.com`,
    subject: `Subject ${id}`,
    snippet: `Snippet ${id}`,
    first_received_at: "2026-12-08T10:00:00Z",
    latest_received_at: "2026-12-08T10:00:00Z",
    email_count: 1,
    is_read: false,
    ...overrides,
  };
}

const path = (sort: string) => `GET /topics/receipts/conversations?sort=${sort}`;

function renderApp(routes: Record<string, unknown>) {
  const api = mockSignedInApi(Object.assign(routes, { "GET /topics": [receipts], "GET /sync/current": null }));
  render(<App />);
  return api;
}

function rowSubjects() {
  const [, ...rows] = screen.getAllByRole("row");
  return rows.map((row) => within(row).getAllByRole("cell")[2].textContent);
}

describe("Conversation table", () => {
  it("shows a Topic's Conversations sorted by Priority by default", async () => {
    renderApp({
      [path("priority")]: [
        conversation("a", { priority: "high" }),
        conversation("b", { priority: "low" }),
      ],
    });

    await screen.findByText("Subject a");
    expect(rowSubjects()).toEqual(["Subject a — Snippet a", "Subject b — Snippet b"]);
    const [first] = screen.getAllByRole("row").slice(1);
    expect(within(first).getByText("high")).toBeInTheDocument();
    expect(within(first).getByText("a@example.com")).toBeInTheDocument();
    expect(screen.getByLabelText("Sort")).toHaveValue("priority");
  });

  it("re-sorts from the Sort dropdown", async () => {
    renderApp({
      [path("priority")]: [conversation("a"), conversation("b")],
      [path("oldest")]: [conversation("b"), conversation("a")],
    });
    await screen.findByText("Subject a");

    await userEvent.selectOptions(screen.getByLabelText("Sort"), "Oldest first");

    await waitFor(() => expect(rowSubjects()).toEqual(["Subject b — Snippet b", "Subject a — Snippet a"]));
  });

  it("toggles newest and oldest from the Date header and returns to Priority from its header", async () => {
    const { calls } = renderApp({
      [path("priority")]: [conversation("a")],
      [path("newest")]: [conversation("a")],
      [path("oldest")]: [conversation("a")],
    });
    await screen.findByText("Subject a");

    await userEvent.click(screen.getByRole("button", { name: /^Date/ }));
    expect(await screen.findByLabelText("Sort")).toHaveValue("newest");
    await userEvent.click(await screen.findByRole("button", { name: /^Date/ }));
    expect(screen.getByLabelText("Sort")).toHaveValue("oldest");
    await userEvent.click(await screen.findByRole("button", { name: /^Priority/ }));
    expect(screen.getByLabelText("Sort")).toHaveValue("priority");

    await screen.findByText("Subject a");
    const sorts = calls.filter((c) => c.path.startsWith("/topics/receipts/")).map((c) => c.path.split("=")[1]);
    expect(sorts).toEqual(["priority", "newest", "oldest", "priority"]);
  });

  it("marks failed Classifications, read Conversations and multi-Email Conversations", async () => {
    renderApp({
      [path("priority")]: [
        conversation("failed", { classification_failed: true }),
        conversation("read", { is_read: true, email_count: 3 }),
      ],
    });
    await screen.findByText("Subject failed");

    const [failed, read] = screen.getAllByRole("row").slice(1);
    expect(within(failed).getByText("failed")).toBeInTheDocument();
    expect(failed).not.toHaveClass("read");
    expect(read).toHaveClass("read");
    expect(within(read).getByText("(3)")).toBeInTheDocument();
    expect(within(read).queryByText("failed")).not.toBeInTheDocument();
    expect(within(failed).queryByText(/\(\d+\)/)).not.toBeInTheDocument();
  });

  it("shows a loading state, then an empty state", async () => {
    renderApp({ [path("priority")]: [] });

    await screen.findByText("Loading Conversations…");
    expect(await screen.findByText("No Conversations.")).toBeInTheDocument();
    expect(screen.queryByRole("table")).not.toBeInTheDocument();
  });

  it("shows an error when the Conversations can't be loaded", async () => {
    renderApp({ [path("priority")]: { status: 500, body: { detail: "boom" } } });

    expect(await screen.findByRole("alert")).toHaveTextContent("Couldn't load Conversations.");
  });

  it("reloads the Conversations when a Sync Job finishes", async () => {
    const job = { id: 1, status: "running", window_start: "2026-12-06T12:00:00Z", started_at: "2026-12-09T12:00:00Z",
      finished_at: null, fetched: 0, classified: 0, failed: 0, trashed: 0, error: null };
    const routes: Record<string, unknown> = { [path("priority")]: [] };
    const { sse } = renderApp(routes);
    await screen.findByText("No Conversations.");
    await waitFor(() => expect(sse.isOpen("/sync/events")).toBe(true));

    routes[path("priority")] = [conversation("new")];
    act(() => sse.emit("/sync/events", { ...job, status: "succeeded", finished_at: "2026-12-09T12:01:00Z" }));

    expect(await screen.findByText("Subject new")).toBeInTheDocument();
  });
});
