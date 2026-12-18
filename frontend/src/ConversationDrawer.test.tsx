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
  recipients: { to: ["ann@example.com"], cc: [] },
  reply_all_recipients: { to: ["ann@example.com", "bob@example.com"], cc: ["cat@example.com"] },
  emails: [
    email("e1", "ann@example.com", "Can we meet Friday?", "2026-12-07T10:00:00Z"),
    email("e2", "ann@example.com", "3pm works.", "2026-12-09T10:00:00Z"),
  ],
  assistant: { summary: "Ann proposes Friday at 3pm.", suggested_reply: "Friday at 3pm is great." },
  saved_draft: null,
  draft_outdated: false,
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
  it("shows the Emails at once, then the summary and a suggested reply to the sender", async () => {
    renderApp({
      "GET /conversations/c1": { ...opened, assistant: null },
      "POST /conversations/c1/assistance": opened.assistant,
    });
    const release = holdRequests("/conversations/c1/assistance");

    const drawer = await openRow();

    expect(await within(drawer).findByText("3pm works.")).toBeInTheDocument();
    expect(within(drawer).getByText("Summarizing…")).toBeInTheDocument();
    expect(within(drawer).getByText("Drafting…")).toBeInTheDocument();
    release();
    expect(await within(drawer).findByText("Ann proposes Friday at 3pm.")).toBeInTheDocument();
    expect(within(drawer).getByRole("heading", { name: "Meeting" })).toBeInTheDocument();
    expect(within(drawer).getByText("Can we meet Friday?")).toBeInTheDocument();
    expect(within(drawer).getByText("3pm works.")).toBeInTheDocument();
    expect(within(drawer).getByLabelText("Reply")).toHaveValue("Friday at 3pm is great.");
    expect(within(drawer).getByLabelText("To")).toHaveValue("ann@example.com");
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

  it("shows the Emails with a clear error and an empty reply when the model is unreachable", async () => {
    renderApp({
      "GET /conversations/c1": { ...opened, assistant: null },
      "POST /conversations/c1/assistance": {
        status: 502,
        body: { detail: "Couldn't get a summary and reply from the model: Ollama is down" },
      },
    });

    const drawer = await openRow();

    expect(await within(drawer).findByRole("alert")).toHaveTextContent("Ollama is down");
    expect(within(drawer).getByText("Can we meet Friday?")).toBeInTheDocument();
    expect(within(drawer).getByLabelText("Reply")).toHaveValue("");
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

  it("asks to sign in again when Google rejected the saved login", async () => {
    const routes: Record<string, unknown> = {
      "GET /conversations/c1": { status: 401, body: { detail: "Google rejected the saved login; sign in again" } },
    };
    renderApp(routes);
    await screen.findByRole("button", { name: "Sign out" });
    routes["GET /auth/status"] = { status: "needs_reauth" };

    await openRow();

    const banner = screen.getByRole("banner");
    expect(await within(banner).findByRole("link", { name: "Sign in with Google" })).toBeInTheDocument();
  });
});

const DRAFTS = "POST /conversations/c1/drafts";
const REPLIES = "POST /conversations/c1/replies";

async function openLoaded(routes: Record<string, unknown> = {}) {
  const api = renderApp(Object.assign(routes, { "GET /conversations/c1": opened }));
  const drawer = await openRow();
  await within(drawer).findByText("Ann proposes Friday at 3pm.");
  return { api, drawer };
}

async function instruct(drawer: HTMLElement, instruction: string) {
  await userEvent.type(within(drawer).getByLabelText("Revise the reply"), instruction);
  await userEvent.click(within(drawer).getByRole("button", { name: "Revise" }));
}

describe("Revising and sending a reply", () => {
  it("revises the draft with each instruction, sending the chat so far", async () => {
    const routes: Record<string, unknown> = { [DRAFTS]: { draft: "3pm works!" } };
    const { api, drawer } = await openLoaded(routes);

    await instruct(drawer, "Shorter");
    expect(await within(drawer).findByDisplayValue("3pm works!")).toBeInTheDocument();
    routes[DRAFTS] = { draft: "3pm works! Bringing the agenda." };
    await instruct(drawer, "Mention the agenda");

    expect(await within(drawer).findByDisplayValue("3pm works! Bringing the agenda.")).toBeInTheDocument();
    const bodies = api.calls.filter((c) => `${c.method} ${c.path}` === DRAFTS).map((c) => c.body);
    expect(bodies).toEqual([
      { history: [], draft: "Friday at 3pm is great.", instruction: "Shorter" },
      {
        history: [
          { role: "user", content: "Shorter" },
          { role: "assistant", content: "3pm works!" },
        ],
        draft: "3pm works!",
        instruction: "Mention the agenda",
      },
    ]);
    expect(within(drawer).getByText("Shorter")).toBeInTheDocument();
    expect(within(drawer).getByLabelText("Revise the reply")).toHaveValue("");
  });

  it("revises the draft as I edited it by hand", async () => {
    const { api, drawer } = await openLoaded({ [DRAFTS]: { draft: "Revised." } });
    const reply = within(drawer).getByLabelText("Reply");

    await userEvent.clear(reply);
    await userEvent.type(reply, "My own words.");
    await instruct(drawer, "Polish it");

    expect(api.calls.find((c) => c.path === "/conversations/c1/drafts")?.body).toMatchObject({
      draft: "My own words.",
    });
  });

  it("keeps the draft and shows the error when a revision fails", async () => {
    const { drawer } = await openLoaded({
      [DRAFTS]: { status: 502, body: { detail: "Couldn't revise the reply: Ollama is down" } },
    });

    await instruct(drawer, "Shorter");

    expect(await within(drawer).findByRole("alert")).toHaveTextContent("Ollama is down");
    expect(within(drawer).getByLabelText("Reply")).toHaveValue("Friday at 3pm is great.");
  });

  it("sends to the sender after one confirmation", async () => {
    const { api, drawer } = await openLoaded({ [REPLIES]: { status: 204, body: null } });

    await userEvent.click(within(drawer).getByRole("button", { name: "Send" }));
    expect(api.calls.some((c) => c.path === "/conversations/c1/replies")).toBe(false);
    await userEvent.click(within(drawer).getByRole("button", { name: "Confirm send" }));

    expect(await within(drawer).findByText("Reply sent.")).toBeInTheDocument();
    expect(api.calls.filter((c) => c.path === "/conversations/c1/replies").map((c) => c.body)).toEqual([
      { body: "Friday at 3pm is great.", to: "ann@example.com", cc: "" },
    ]);
    expect(within(drawer).queryByRole("button", { name: "Send" })).not.toBeInTheDocument();
  });

  it("can reply to everyone, showing who will receive it", async () => {
    const { api, drawer } = await openLoaded({ [REPLIES]: { status: 204, body: null } });

    await userEvent.click(within(drawer).getByLabelText("Reply all"));

    expect(within(drawer).getByLabelText("To")).toHaveValue("ann@example.com, bob@example.com");
    expect(within(drawer).getByLabelText("Cc")).toHaveValue("cat@example.com");
    await userEvent.click(within(drawer).getByRole("button", { name: "Send" }));
    await userEvent.click(within(drawer).getByRole("button", { name: "Confirm send" }));
    await within(drawer).findByText("Reply sent.");
    expect(api.calls.find((c) => c.path === "/conversations/c1/replies")?.body).toEqual({
      body: "Friday at 3pm is great.",
      to: "ann@example.com, bob@example.com",
      cc: "cat@example.com",
    });
  });

  it("sends to the addresses I typed, after showing them in the confirmation", async () => {
    const { api, drawer } = await openLoaded({ [REPLIES]: { status: 204, body: null } });
    const to = within(drawer).getByLabelText("To");

    await userEvent.clear(to);
    expect(within(drawer).getByRole("button", { name: "Send" })).toBeDisabled();
    await userEvent.type(to, "dan@example.com");
    await userEvent.type(within(drawer).getByLabelText("Cc"), "eve@example.com");
    await userEvent.click(within(drawer).getByRole("button", { name: "Send" }));
    expect(within(drawer).getByText(/Send this reply to dan@example.com, with eve@example.com in Cc/)).toBeInTheDocument();
    await userEvent.click(within(drawer).getByRole("button", { name: "Confirm send" }));

    await within(drawer).findByText("Reply sent.");
    expect(api.calls.find((c) => c.path === "/conversations/c1/replies")?.body).toEqual({
      body: "Friday at 3pm is great.",
      to: "dan@example.com",
      cc: "eve@example.com",
    });
  });

  it("does not send when the confirmation is cancelled", async () => {
    const { api, drawer } = await openLoaded();

    await userEvent.click(within(drawer).getByRole("button", { name: "Send" }));
    await userEvent.click(within(drawer).getByRole("button", { name: "Cancel" }));

    expect(within(drawer).getByRole("button", { name: "Send" })).toBeInTheDocument();
    expect(api.calls.some((c) => c.path === "/conversations/c1/replies")).toBe(false);
  });

  it("can't send a blank reply", async () => {
    const { drawer } = await openLoaded();

    await userEvent.clear(within(drawer).getByLabelText("Reply"));

    expect(within(drawer).getByRole("button", { name: "Send" })).toBeDisabled();
  });

  it("shows the error and keeps the draft when sending fails", async () => {
    const { drawer } = await openLoaded({
      [REPLIES]: { status: 502, body: { detail: "Couldn't send the reply: Couldn't reach Gmail" } },
    });

    await userEvent.click(within(drawer).getByRole("button", { name: "Send" }));
    await userEvent.click(within(drawer).getByRole("button", { name: "Confirm send" }));

    expect(await within(drawer).findByRole("alert")).toHaveTextContent("Couldn't reach Gmail");
    expect(within(drawer).getByLabelText("Reply")).toHaveValue("Friday at 3pm is great.");
    expect(within(drawer).getByRole("button", { name: "Send" })).toBeInTheDocument();
  });

  it("asks to sign in again when sending is refused by Google", async () => {
    const routes: Record<string, unknown> = {
      [REPLIES]: { status: 401, body: { detail: "Google rejected the saved login; sign in again" } },
    };
    const { drawer } = await openLoaded(routes);
    routes["GET /auth/status"] = { status: "needs_reauth" };

    await userEvent.click(within(drawer).getByRole("button", { name: "Send" }));
    await userEvent.click(within(drawer).getByRole("button", { name: "Confirm send" }));

    const banner = screen.getByRole("banner");
    expect(await within(banner).findByRole("link", { name: "Sign in with Google" })).toBeInTheDocument();
  });

  it("saves the edited draft and chat when the drawer closes and brings them back on reopen", async () => {
    const routes: Record<string, unknown> = {
      [DRAFTS]: { draft: "3pm works!" },
      "PUT /conversations/c1/draft": { status: 204, body: null },
    };
    const { api, drawer } = await openLoaded(routes);
    await instruct(drawer, "Shorter");
    await within(drawer).findByDisplayValue("3pm works!");
    await userEvent.type(within(drawer).getByLabelText("Reply"), " See you.");

    await userEvent.click(within(drawer).getByRole("button", { name: /Close/ }));

    const saved = {
      draft: "3pm works! See you.",
      history: [
        { role: "user", content: "Shorter" },
        { role: "assistant", content: "3pm works!" },
      ],
      latest_email_id: "e2",
    };
    const saves = api.calls.filter((c) => c.method === "PUT" && c.path === "/conversations/c1/draft");
    expect(saves.at(-1)?.body).toEqual(saved);

    routes["GET /conversations/c1"] = { ...opened, saved_draft: saved };
    const reopened = await openRow();
    expect(await within(reopened).findByDisplayValue("3pm works! See you.")).toBeInTheDocument();
    expect(within(reopened).getByText("Shorter")).toBeInTheDocument();
    expect(within(reopened).queryByText(/new email arrived/)).not.toBeInTheDocument();
  });

  it("says a new email arrived after the draft was saved and can switch to the new suggestion", async () => {
    const saved = { draft: "Old draft.", history: [{ role: "user", content: "Shorter" }], latest_email_id: "e1" };
    renderApp({ "GET /conversations/c1": { ...opened, saved_draft: saved, draft_outdated: true } });
    const drawer = await openRow();
    await within(drawer).findByText("Ann proposes Friday at 3pm.");

    expect(within(drawer).getByLabelText("Reply")).toHaveValue("Old draft.");
    expect(within(drawer).getByRole("status")).toHaveTextContent("A new email arrived after you saved this draft.");

    await userEvent.click(within(drawer).getByRole("button", { name: "Use new suggested reply" }));

    expect(within(drawer).getByLabelText("Reply")).toHaveValue("Friday at 3pm is great.");
    expect(within(drawer).queryByText("Shorter")).not.toBeInTheDocument();
    expect(within(drawer).queryByText(/new email arrived/)).not.toBeInTheDocument();
  });

  it("saves the draft only when the drawer closes", async () => {
    const { api, drawer } = await openLoaded({ "PUT /conversations/c1/draft": { status: 204, body: null } });
    const saves = () => api.calls.filter((c) => c.method === "PUT");

    await userEvent.type(within(drawer).getByLabelText("Reply"), " See you.");
    await new Promise((resolve) => setTimeout(resolve, 600));
    expect(saves()).toHaveLength(0);

    await userEvent.click(within(drawer).getByRole("button", { name: /Close/ }));
    expect(saves().map((c) => c.body)).toEqual([
      { draft: "Friday at 3pm is great. See you.", history: [], latest_email_id: "e2" },
    ]);
  });

  it("saves nothing when an edit is undone before closing", async () => {
    const { api, drawer } = await openLoaded({});

    await userEvent.type(within(drawer).getByLabelText("Reply"), " x{Backspace}{Backspace}");
    await userEvent.click(within(drawer).getByRole("button", { name: /Close/ }));

    expect(api.calls.some((c) => c.method === "PUT")).toBe(false);
  });

  it("saves nothing when the drawer closes untouched", async () => {
    const { api, drawer } = await openLoaded({});

    await userEvent.click(within(drawer).getByRole("button", { name: /Close/ }));

    expect(api.calls.some((c) => c.method === "PUT")).toBe(false);
  });
});
