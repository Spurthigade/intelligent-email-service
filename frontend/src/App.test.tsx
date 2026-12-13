import { render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, describe, expect, it } from "vitest";
import { App } from "./App";
import { mockApi, mockSignedInApi } from "./test/mockApi";

const topics = [
  { name: "newsletters", description: "Newsletters.", auto_trash: false, conversation_count: 3 },
  { name: "promotions", description: "Marketing.", auto_trash: true, conversation_count: 0 },
  { name: "other", description: "Anything else.", auto_trash: false, conversation_count: 1 },
];
const signedIn = { status: "signed_in" };

describe("App shell", () => {
  it("shows the top bar, Topics sidebar with counts and an empty Sync status panel", async () => {
    mockApi({ "GET /topics": topics, "GET /auth/status": signedIn, "GET /sync/current": null });

    render(<App />);

    expect(screen.getByRole("banner")).toHaveTextContent("Inbox Organizer");
    expect(await within(screen.getByRole("banner")).findByRole("button", { name: "Sync" })).toBeInTheDocument();

    const sidebar = screen.getByRole("navigation");
    expect(within(sidebar).getByText("Topics")).toBeInTheDocument();
    expect(within(sidebar).getByRole("button", { name: "+ Topic" })).toBeInTheDocument();
    const newsletters = await within(sidebar).findByRole("button", { name: /newsletters/ });
    expect(newsletters).toHaveTextContent("3");
    const promotions = within(sidebar).getByRole("button", { name: /promotions/ });
    expect(promotions).toHaveTextContent("auto-trash");
    expect(within(sidebar).getByRole("button", { name: /newsletters/ })).not.toHaveTextContent("auto-trash");
    expect(within(sidebar).getByRole("button", { name: "Trash Digests" })).toBeInTheDocument();
    expect(within(sidebar).getByRole("button", { name: "Settings" })).toBeInTheDocument();

    const status = screen.getByRole("complementary", { name: "Sync status" });
    expect(status).toHaveTextContent("No Sync yet");
  });

  it("shows the first Topic by default and another Topic when clicked", async () => {
    mockApi({ "GET /topics": topics, "GET /auth/status": signedIn, "GET /sync/current": null });
    render(<App />);

    expect(await screen.findByRole("heading", { level: 2, name: "newsletters" })).toBeInTheDocument();

    await userEvent.click(screen.getByRole("button", { name: /other/ }));

    expect(screen.getByRole("heading", { level: 2, name: "other" })).toBeInTheDocument();
    expect(screen.getByText("Anything else.")).toBeInTheDocument();
  });

  it("opens the empty Trash Digests and Settings pages", async () => {
    mockSignedInApi({ "GET /topics": topics, "GET /sync/current": null, "GET /digests": [] });
    render(<App />);
    await screen.findByRole("heading", { level: 2, name: "newsletters" });

    await userEvent.click(screen.getByRole("button", { name: "Trash Digests" }));
    expect(screen.getByRole("heading", { level: 2, name: "Trash Digests" })).toBeInTheDocument();
    expect(await screen.findByText("Nothing trashed yet.")).toBeInTheDocument();

    await userEvent.click(screen.getByRole("button", { name: "Settings" }));
    expect(screen.getByRole("heading", { level: 2, name: "Settings" })).toBeInTheDocument();
  });

  it("shows an error when Topics can't be loaded", async () => {
    mockApi({ "GET /topics": { status: 500, body: { detail: "boom" } }, "GET /auth/status": signedIn });
    render(<App />);

    expect(await screen.findByRole("alert")).toHaveTextContent("Couldn't load Topics");
  });
});

describe("Sign-in gate", () => {
  afterEach(() => window.history.replaceState(null, "", "/"));

  it("offers Google sign-in and hides Sync when signed out", async () => {
    mockApi({ "GET /topics": topics, "GET /auth/status": { status: "signed_out" } });
    render(<App />);

    const banner = screen.getByRole("banner");
    const signIn = await within(banner).findByRole("link", { name: "Sign in with Google" });
    expect(signIn).toHaveAttribute("href", "/api/auth/login");
    expect(within(banner).queryByRole("button", { name: "Sync" })).not.toBeInTheDocument();
  });

  it("shows Sync and Sign out when signed in", async () => {
    mockApi({ "GET /topics": topics, "GET /auth/status": signedIn });
    render(<App />);

    const banner = screen.getByRole("banner");
    expect(await within(banner).findByRole("button", { name: "Sync" })).toBeInTheDocument();
    expect(within(banner).getByRole("button", { name: "Sign out" })).toBeInTheDocument();
    expect(within(banner).queryByRole("link", { name: "Sign in with Google" })).not.toBeInTheDocument();
  });

  it("signs out and offers sign-in again", async () => {
    const { calls } = mockApi({
      "GET /topics": topics,
      "GET /auth/status": signedIn,
      "POST /auth/logout": { status: "signed_out" },
    });
    render(<App />);

    await userEvent.click(await screen.findByRole("button", { name: "Sign out" }));

    expect(await screen.findByRole("link", { name: "Sign in with Google" })).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Sync" })).not.toBeInTheDocument();
    expect(calls).toContainEqual({ method: "POST", path: "/auth/logout", body: undefined });
  });

  it("asks to sign in again when Google rejected the saved login", async () => {
    mockApi({ "GET /topics": topics, "GET /auth/status": { status: "needs_reauth" } });
    render(<App />);

    const banner = screen.getByRole("banner");
    expect(await within(banner).findByRole("link", { name: "Sign in with Google" })).toBeInTheDocument();
    expect(banner).toHaveTextContent("Your Google sign-in expired");
    expect(within(banner).queryByRole("button", { name: "Sync" })).not.toBeInTheDocument();
  });

  it("explains a failed sign-in", async () => {
    window.history.replaceState(null, "", "/?auth_error=access_denied");
    mockApi({ "GET /topics": topics, "GET /auth/status": { status: "signed_out" } });
    render(<App />);

    expect(await screen.findByRole("alert")).toHaveTextContent("Sign-in with Google failed (access_denied)");
  });
});
