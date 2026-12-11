import { render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it } from "vitest";
import { App } from "./App";
import { mockApi } from "./test/mockApi";

const topics = [
  { name: "newsletters", description: "Newsletters.", auto_trash: false, conversation_count: 3 },
  { name: "promotions", description: "Marketing.", auto_trash: true, conversation_count: 0 },
  { name: "other", description: "Anything else.", auto_trash: false, conversation_count: 1 },
];

describe("App shell", () => {
  it("shows the top bar, Topics sidebar with counts and an empty Sync status panel", async () => {
    mockApi({ "GET /topics": topics, "GET /sync/current": null });

    render(<App />);

    expect(screen.getByRole("banner")).toHaveTextContent("Inbox Organizer");
    expect(within(screen.getByRole("banner")).getByRole("button", { name: "Sync" })).toBeInTheDocument();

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
    mockApi({ "GET /topics": topics, "GET /sync/current": null });
    render(<App />);

    expect(await screen.findByRole("heading", { level: 2, name: "newsletters" })).toBeInTheDocument();

    await userEvent.click(screen.getByRole("button", { name: /other/ }));

    expect(screen.getByRole("heading", { level: 2, name: "other" })).toBeInTheDocument();
    expect(screen.getByText("Anything else.")).toBeInTheDocument();
  });

  it("opens the empty Trash Digests and Settings pages", async () => {
    mockApi({ "GET /topics": topics, "GET /sync/current": null });
    render(<App />);
    await screen.findByRole("heading", { level: 2, name: "newsletters" });

    await userEvent.click(screen.getByRole("button", { name: "Trash Digests" }));
    expect(screen.getByRole("heading", { level: 2, name: "Trash Digests" })).toBeInTheDocument();
    expect(screen.getByText("Nothing trashed yet.")).toBeInTheDocument();

    await userEvent.click(screen.getByRole("button", { name: "Settings" }));
    expect(screen.getByRole("heading", { level: 2, name: "Settings" })).toBeInTheDocument();
  });

  it("shows an error when Topics can't be loaded", async () => {
    mockApi({ "GET /topics": { status: 500, body: { detail: "boom" } } });
    render(<App />);

    expect(await screen.findByRole("alert")).toHaveTextContent("Couldn't load Topics");
  });
});
