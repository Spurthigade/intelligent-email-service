import { render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, describe, expect, it, vi } from "vitest";
import { mockApi } from "../test/mockApi";
import { DigestsPage } from "./DigestsPage";

const newer = { id: 2, sync_job_id: 7, created_at: "2026-12-10T09:00:00Z", entry_count: 1 };
const older = { id: 1, sync_job_id: 3, created_at: "2026-12-08T09:00:00Z", entry_count: 2 };
const newerDetail = {
  id: 2,
  sync_job_id: 7,
  created_at: newer.created_at,
  entries: [
    {
      id: 5,
      sender: "shop@example.com",
      subject: "Your receipt",
      received_at: "2026-12-10T08:00:00Z",
      summary: "Paid $12.40 for order #1234 on Dec 10.",
      trash_pending: false,
    },
  ],
};

describe("Trash Digests page", () => {
  afterEach(() => vi.restoreAllMocks());

  it("says nothing was trashed when there are no Digests", async () => {
    mockApi({ "GET /digests": [] });
    render(<DigestsPage />);

    expect(await screen.findByText("Nothing trashed yet.")).toBeInTheDocument();
  });

  it("lists Digests in the order the server returns (newest first) and shows a Digest's entries", async () => {
    mockApi({ "GET /digests": [newer, older], "GET /digests/2": newerDetail });
    render(<DigestsPage />);

    const digests = await screen.findAllByRole("region");
    expect(digests).toHaveLength(2);
    expect(digests[0]).toHaveTextContent("1 entry");
    expect(digests[1]).toHaveTextContent("2 entries");

    await userEvent.click(within(digests[0]).getByRole("button", { name: "Show entries" }));

    const entry = await within(digests[0]).findByRole("listitem");
    expect(entry).toHaveTextContent("shop@example.com");
    expect(entry).toHaveTextContent("Your receipt");
    expect(entry).toHaveTextContent("Paid $12.40 for order #1234 on Dec 10.");
  });

  it("marks an entry whose Email is still in Gmail", async () => {
    const [entry] = newerDetail.entries;
    const pending = { ...newerDetail, entries: [{ ...entry, trash_pending: true }] };
    mockApi({ "GET /digests": [newer], "GET /digests/2": pending });
    render(<DigestsPage />);

    await userEvent.click(await screen.findByRole("button", { name: "Show entries" }));

    expect(await screen.findByRole("listitem")).toHaveTextContent("still in Gmail");
  });

  it("deletes a Digest after confirmation", async () => {
    const confirm = vi.spyOn(window, "confirm").mockReturnValue(true);
    const { calls } = mockApi({
      "GET /digests": [newer, older],
      "DELETE /digests/2": { status: 204, body: undefined },
    });
    render(<DigestsPage />);

    const [first] = await screen.findAllByRole("region");
    await userEvent.click(within(first).getByRole("button", { name: "Delete digest" }));

    expect(confirm).toHaveBeenCalledWith(expect.stringMatching(/Gmail is not affected/));
    expect(calls).toContainEqual({ method: "DELETE", path: "/digests/2", body: undefined });
    await waitFor(() => expect(screen.getAllByRole("region")).toHaveLength(1));
    expect(screen.getByRole("region")).toHaveTextContent("2 entries");
  });

  it("keeps the Digest when deletion is not confirmed", async () => {
    vi.spyOn(window, "confirm").mockReturnValue(false);
    const { calls } = mockApi({ "GET /digests": [newer] });
    render(<DigestsPage />);

    await userEvent.click(await screen.findByRole("button", { name: "Delete digest" }));

    expect(calls.some((c) => c.method === "DELETE")).toBe(false);
    expect(screen.getAllByRole("region")).toHaveLength(1);
  });

  it("shows an error when Digests can't be loaded", async () => {
    mockApi({ "GET /digests": { status: 500, body: { detail: "boom" } } });
    render(<DigestsPage />);

    expect(await screen.findByRole("alert")).toHaveTextContent("Couldn't load Trash Digests");
  });
});
