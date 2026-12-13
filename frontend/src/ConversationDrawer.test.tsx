import { render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it, vi } from "vitest";
import { App } from "./App";
import { mockSignedInApi } from "./test/mockApi";

const receipts = { name: "receipts", description: "Receipts.", auto_trash: false, conversation_count: 1 };

const row = {
  id: "c1",
  topic: "receipts",
  priority: "medium",
  classification_failed: false,
  first_sender: "ann@example.com",
  subject: "Meeting",
  snippet: "3pm works.",
  first_received_at: "2026-12-07T10:00:00Z",
  latest_received_at: "2026-12-09T10:00:00Z",
  email_count: 2,
  is_read: false,
};

function email(id: string, sender: string, body: string, receivedAt: string) {
  return { id, sender, to: [], cc: [], subject: "Meeting", body, received_at: receivedAt };
}

const opened = {
  id: "c1",
  subject: "Meeting",
  reply_to: "ann@example.com",
  emails: [
    email("e1", "ann@example.com", "Can we meet Friday?", "2026-12-07T10:00:00Z"),
    email("e2", "ann@example.com", "3pm works.", "2026-12-09T10:00:00Z"),
  ],
  assistant: { summary: "Ann proposes Friday at 3pm.", suggested_reply: "Friday at 3pm is great." },
  assistant_error: null,
};

const LIST = "GET /topics/receipts/conversations?sort=priority";

function renderApp(routes: Record<string, unknown>) {
  const api = mockSignedInApi(
    Object.assign(routes, { "GET /topics": [receipts], "GET /sync/current": null, [LIST]: [row] }),
  );
  render(<App />);
  return api;
}

/** Holds requests to `path` until the returned release function is called. */
function holdRequests(path: string) {
  let release!: () => void;
  const released = new Promise<void>((resolve) => (release = resolve));
  const mocked = globalThis.fetch;
  vi.stubGlobal("fetch", async (input: RequestInfo | URL, init?: RequestInit) => {
    if (String(input) === `/api${path}`) await released;
    return mocked(input, init);
  });
  return release;
}

async function openRow() {
  await userEvent.click(await screen.findByText("Meeting"));
  return screen.findByRole("complementary", { name: "Conversation" });
}

describe("Conversation drawer", () => {
  it("opens from a row with the summary, the Emails and a suggested reply to the sender", async () => {
    renderApp({ "GET /conversations/c1": opened });
    const release = holdRequests("/conversations/c1");

    const drawer = await openRow();

    expect(within(drawer).getByText("Summarizing…")).toBeInTheDocument();
    expect(within(drawer).getByText("Drafting…")).toBeInTheDocument();
    release();
    expect(await within(drawer).findByText("Ann proposes Friday at 3pm.")).toBeInTheDocument();
    expect(within(drawer).getByRole("heading", { name: "Meeting" })).toBeInTheDocument();
    expect(within(drawer).getByText("Can we meet Friday?")).toBeInTheDocument();
    expect(within(drawer).getByText("3pm works.")).toBeInTheDocument();
    expect(within(drawer).getByLabelText("Suggested reply to ann@example.com")).toHaveValue("Friday at 3pm is great.");
  });

  it("marks the row read and keeps it highlighted while the drawer is open", async () => {
    renderApp({ "GET /conversations/c1": opened });
    const tableRow = () => screen.getByRole("row", { name: /Meeting/ });

    const drawer = await openRow();
    await within(drawer).findByText("Ann proposes Friday at 3pm.");

    expect(tableRow()).toHaveClass("read");
    expect(tableRow()).toHaveAttribute("aria-selected", "true");
    await userEvent.click(within(drawer).getByRole("button", { name: /Close/ }));
    expect(screen.queryByRole("complementary", { name: "Conversation" })).not.toBeInTheDocument();
    expect(tableRow()).toHaveAttribute("aria-selected", "false");
    expect(tableRow()).toHaveClass("read");
  });

  it("renders Email content as text, never as HTML", async () => {
    const html = '<b>Bold</b><img src="x" onerror="alert(1)">';
    renderApp({
      "GET /conversations/c1": { ...opened, emails: [email("e1", "ann@example.com", html, "2026-12-09T10:00:00Z")] },
    });

    const drawer = await openRow();

    expect(await within(drawer).findByText(html)).toBeInTheDocument();
    expect(drawer.querySelector("b, img")).toBeNull();
  });

  it("shows the Emails with a clear error when the model is unreachable", async () => {
    renderApp({
      "GET /conversations/c1": {
        ...opened,
        assistant: null,
        assistant_error: "Couldn't get a summary and reply from the model: Ollama is down",
      },
    });

    const drawer = await openRow();

    expect(await within(drawer).findByRole("alert")).toHaveTextContent("Ollama is down");
    expect(within(drawer).getByText("Can we meet Friday?")).toBeInTheDocument();
    expect(within(drawer).queryByRole("textbox")).not.toBeInTheDocument();
  });

  it("shows a clear error when the Mailbox is unreachable and leaves the row unread", async () => {
    renderApp({
      "GET /conversations/c1": { status: 502, body: { detail: "Couldn't open the Conversation: Couldn't reach Gmail" } },
    });

    const drawer = await openRow();

    expect(await within(drawer).findByRole("alert")).toHaveTextContent("Couldn't reach Gmail");
    expect(within(drawer).queryByText("Summarizing…")).not.toBeInTheDocument();
    expect(screen.getByRole("row", { name: /Meeting/ })).not.toHaveClass("read");
  });
});
