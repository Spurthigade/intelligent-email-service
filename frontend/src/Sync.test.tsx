import { act, render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it } from "vitest";
import { App } from "./App";
import { mockSignedInApi as mockApi } from "./test/mockApi";

const topics = [{ name: "other", description: "Anything else.", auto_trash: false, conversation_count: 0 }];

function job(overrides: Record<string, unknown> = {}) {
  return {
    id: 7,
    status: "queued",
    window_start: null,
    started_at: null,
    finished_at: null,
    fetched: 0,
    classified: 0,
    failed: 0,
    trashed: 0,
    error: null,
    ...overrides,
  };
}

const panel = () => screen.getByRole("complementary", { name: "Sync status" });
const syncButton = () => within(screen.getByRole("banner")).getByRole("button", { name: /Sync/ });

describe("Sync", () => {
  it("shows the latest Sync Job with its counts on load", async () => {
    mockApi({
      "GET /topics": topics,
      "GET /sync/current": job({
        status: "succeeded",
        started_at: "2026-12-09T12:00:00Z",
        finished_at: "2026-12-09T12:01:00Z",
        fetched: 12,
        classified: 9,
        failed: 1,
        trashed: 3,
      }),
    });

    render(<App />);

    expect(await within(panel()).findByText("succeeded")).toBeInTheDocument();
    expect(panel()).toHaveTextContent("Sync #7");
    expect(within(panel()).getByText("Fetched").nextSibling).toHaveTextContent("12");
    expect(within(panel()).getByText("Classified").nextSibling).toHaveTextContent("9");
    expect(within(panel()).getByText("Failed").nextSibling).toHaveTextContent("1");
    expect(within(panel()).getByText("Trashed").nextSibling).toHaveTextContent("3");
  });

  it("starts a Sync and follows its updates live until it finishes", async () => {
    const { calls, sse } = mockApi({
      "GET /topics": topics,
      "GET /sync/current": null,
      "POST /sync": { status: 202, body: job() },
    });
    render(<App />);
    await waitFor(() => expect(sse.isOpen("/sync/events")).toBe(true));
    expect(panel()).toHaveTextContent("No Sync yet");

    await userEvent.click(syncButton());

    expect(calls).toContainEqual(expect.objectContaining({ method: "POST", path: "/sync" }));
    expect(within(panel()).getByText("queued")).toBeInTheDocument();
    expect(syncButton()).toHaveTextContent("Syncing…");

    act(() => sse.emit("/sync/events", job({ status: "running", started_at: "2026-12-09T12:00:00Z", fetched: 2 })));
    expect(within(panel()).getByText("running")).toBeInTheDocument();
    expect(within(panel()).getByText("Fetched").nextSibling).toHaveTextContent("2");

    act(() =>
      sse.emit(
        "/sync/events",
        job({ status: "succeeded", started_at: "2026-12-09T12:00:00Z", finished_at: "2026-12-09T12:01:00Z", fetched: 2, classified: 2 }),
      ),
    );
    expect(within(panel()).getByText("succeeded")).toBeInTheDocument();
    expect(syncButton()).toHaveTextContent(/^Sync$/);
    await waitFor(() => expect(calls.filter((c) => c.path === "/topics")).toHaveLength(2));
  });

  it("updates Topic counts in the sidebar while a Sync runs, at most once a second", async () => {
    const routes: Record<string, unknown> = {
      "GET /topics": topics,
      "GET /sync/current": null,
      "POST /sync": { status: 202, body: job() },
    };
    const { calls, sse } = mockApi(routes);
    const topicLoads = () => calls.filter((c) => c.path === "/topics").length;
    const sidebar = () => screen.getByRole("navigation");
    render(<App />);
    await waitFor(() => expect(sse.isOpen("/sync/events")).toBe(true));
    await userEvent.click(syncButton());

    routes["GET /topics"] = [{ ...topics[0], conversation_count: 1 }];
    act(() => sse.emit("/sync/events", job({ status: "running", fetched: 1, classified: 1 })));

    await waitFor(() => expect(within(sidebar()).getByRole("button", { name: /other/ })).toHaveTextContent("1"));
    act(() => sse.emit("/sync/events", job({ status: "running", fetched: 2, classified: 2 })));
    expect(topicLoads()).toBe(2);
  });

  it("says a Sync is already running when one is in progress", async () => {
    mockApi({
      "GET /topics": topics,
      "GET /sync/current": null,
      "POST /sync": { status: 409, body: job({ id: 3, status: "running" }) },
    });
    render(<App />);
    await within(panel()).findByText("No Sync yet.");

    await userEvent.click(syncButton());

    expect(await within(panel()).findByText("A Sync is already running.")).toBeInTheDocument();
    expect(panel()).toHaveTextContent("Sync #3");
    expect(within(panel()).getByText("running")).toBeInTheDocument();
  });

  it("shows why a failed Sync Job failed", async () => {
    mockApi({
      "GET /topics": topics,
      "GET /sync/current": job({ status: "failed", error: "Gmail is unreachable" }),
    });

    render(<App />);

    expect(await within(panel()).findByText("failed")).toBeInTheDocument();
    expect(panel()).toHaveTextContent("Gmail is unreachable");
  });

  it("asks to sign in again when a Sync fails because Google rejected the login", async () => {
    const routes: Record<string, unknown> = {
      "GET /topics": topics,
      "GET /sync/current": null,
      "POST /sync": { status: 202, body: job() },
    };
    const { sse } = mockApi(routes);
    render(<App />);
    await waitFor(() => expect(sse.isOpen("/sync/events")).toBe(true));
    await userEvent.click(syncButton());

    routes["GET /auth/status"] = { status: "needs_reauth" };
    act(() =>
      sse.emit("/sync/events", job({ status: "failed", error: "Google rejected the saved login; sign in again" })),
    );

    const banner = screen.getByRole("banner");
    expect(await within(banner).findByRole("link", { name: "Sign in with Google" })).toBeInTheDocument();
    expect(banner).toHaveTextContent("Your Google sign-in expired");
  });

  it("can't start a Sync until the model is downloaded, and re-checks when I come back", async () => {
    const routes: Record<string, unknown> = {
      "GET /topics": topics,
      "GET /sync/current": null,
      "GET /settings/model/status": { problem: "gemma4:12b isn't downloaded. Run: ollama pull gemma4:12b" },
    };
    mockApi(routes);
    render(<App />);

    expect(await screen.findByText(/ollama pull gemma4:12b/)).toBeInTheDocument();
    expect(syncButton()).toBeDisabled();

    routes["GET /settings/model/status"] = { problem: null };
    act(() => void window.dispatchEvent(new Event("focus")));
    await waitFor(() => expect(syncButton()).toBeEnabled());
    expect(screen.queryByText(/ollama pull/)).not.toBeInTheDocument();
  });

  it("stops a running Sync", async () => {
    const { calls } = mockApi({
      "GET /topics": topics,
      "GET /sync/current": job({ status: "running" }),
      "POST /sync/stop": job({ status: "failed", error: "Stopped. The next Sync picks up the rest." }),
    });
    render(<App />);

    await userEvent.click(await screen.findByRole("button", { name: "Stop" }));

    expect(calls).toContainEqual(expect.objectContaining({ method: "POST", path: "/sync/stop" }));
    expect(await within(panel()).findByText(/Stopped\./)).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Stop" })).not.toBeInTheDocument();
    expect(syncButton()).toBeEnabled();
  });

  it("catches up after the backend restarted during a Sync", async () => {
    const routes: Record<string, unknown> = { "GET /topics": topics, "GET /sync/current": job({ status: "running" }) };
    const { sse } = mockApi(routes);
    render(<App />);
    await screen.findByRole("button", { name: "Stop" });
    act(() => sse.open("/sync/events"));

    routes["GET /sync/current"] = job({ status: "failed", error: "Interrupted" });
    act(() => sse.open("/sync/events"));

    expect(await within(panel()).findByText("Interrupted")).toBeInTheDocument();
    expect(syncButton()).toBeEnabled();
  });
});
