// PROTOTYPE — throwaway mock data. Synthetic only.
export type Priority = "high" | "medium" | "low";
export type Sort = "priority" | "newest" | "oldest";

export interface Topic {
  name: string;
  description: string;
  autoTrash: boolean;
}

export interface EmailMsg {
  from: string;
  to: string;
  date: string;
  body: string;
}

export interface Conversation {
  id: string;
  topic: string;
  priority: Priority;
  failed: boolean;
  sender: string;
  subject: string;
  snippet: string;
  latestReceivedAt: string;
  read: boolean;
  trashed: boolean;
  emails: EmailMsg[];
}

export interface SyncJob {
  id: number;
  status: "queued" | "running" | "succeeded" | "failed";
  fetched: number;
  classified: number;
  failed: number;
  trashed: number;
  startedAt: string;
  finishedAt?: string;
}

export interface DigestEntry {
  sender: string;
  subject: string;
  receivedAt: string;
  summary: string;
}

export interface Digest {
  id: number;
  createdAt: string;
  entries: DigestEntry[];
}

export const PRIORITY_RANK: Record<Priority, number> = { high: 0, medium: 1, low: 2 };

export const TOPIC_NAME_RE = /^[a-z][a-z0-9_]*$/;

export const seedTopics: Topic[] = [
  { name: "newsletters", description: "Subscribed newsletters and digests", autoTrash: false },
  { name: "promotions", description: "Marketing, sales and discount offers", autoTrash: false },
  { name: "receipts", description: "Order confirmations, invoices, payment receipts", autoTrash: false },
  { name: "social", description: "Social network notifications", autoTrash: false },
  { name: "other", description: "Anything that matches no other topic", autoTrash: false },
];

const conv = (
  id: string,
  topic: string,
  priority: Priority,
  sender: string,
  subject: string,
  snippet: string,
  latestReceivedAt: string,
  emails: EmailMsg[],
  extra: Partial<Conversation> = {},
): Conversation => ({
  id, topic, priority, failed: false, sender, subject, snippet, latestReceivedAt,
  read: false, trashed: false, emails, ...extra,
});

const one = (from: string, date: string, body: string): EmailMsg[] => [{ from, to: "me@example.com", date, body }];

export const seedConversations: Conversation[] = [
  conv("c1", "receipts", "medium", "Acme Store", "Your order #48213 has shipped",
    "Your package is on the way and should arrive Friday.", "2026-12-08T09:12:00Z",
    one("orders@acme.example", "2026-12-08T09:12:00Z", "Hi, your order #48213 (wireless keyboard, $59.00) has shipped via UPS. Expected delivery: Friday, Dec 11. Tracking: 1Z999AA10123456784.")),
  conv("c2", "receipts", "high", "City Power", "Payment failed for December bill",
    "We couldn't process your payment of $84.20. Please update...", "2026-12-08T14:40:00Z",
    one("billing@citypower.example", "2026-12-08T14:40:00Z", "We couldn't process your payment of $84.20 for account 5521-0090. Please update your card by Dec 15 to avoid a late fee.")),
  conv("c3", "receipts", "low", "Coffee Co", "Receipt for your purchase",
    "Thanks for stopping by. Total: $4.75", "2026-12-07T08:03:00Z",
    one("receipts@coffee.example", "2026-12-07T08:03:00Z", "Thanks for stopping by! Flat white — $4.75. Paid with card ending 4421.")),
  conv("c4", "newsletters", "low", "The Weekly Byte", "Issue #212: Rust in the kernel",
    "This week: Rust drivers land, a new SQLite release...", "2026-12-08T06:00:00Z",
    one("hello@weeklybyte.example", "2026-12-08T06:00:00Z", "This week: Rust drivers land upstream, SQLite 3.52 ships, and a deep dive into SSE vs WebSockets.")),
  conv("c5", "newsletters", "medium", "Design Notes", "Your annual subscription renews in 7 days",
    "Your plan renews on Dec 15 for $48.", "2026-12-07T17:30:00Z",
    one("team@designnotes.example", "2026-12-07T17:30:00Z", "Heads up: your annual plan renews on Dec 15 for $48. Manage or cancel anytime from your account page.")),
  conv("c6", "promotions", "low", "ShoeHub", "48-hour flash sale: 40% off",
    "Our biggest sale of the year ends Thursday.", "2026-12-08T11:00:00Z",
    one("deals@shoehub.example", "2026-12-08T11:00:00Z", "Our biggest sale of the year: 40% off everything with code FLASH40. Ends Thursday midnight.")),
  conv("c7", "promotions", "low", "TravelNow", "Fares to Lisbon from $299",
    "Winter getaways are here. Book by Sunday.", "2026-12-06T19:20:00Z",
    one("offers@travelnow.example", "2026-12-06T19:20:00Z", "Winter getaways: round trips to Lisbon from $299. Book by Sunday.")),
  conv("c8", "social", "low", "Photogram", "Sam and 3 others liked your photo",
    "See who's engaging with your posts.", "2026-12-08T20:15:00Z",
    one("notify@photogram.example", "2026-12-08T20:15:00Z", "Sam and 3 others liked your photo from the hiking trip.")),
  conv("c9", "other", "high", "Priya Raman", "Re: Saturday plans",
    "Works for me! Can you confirm the address by tomorrow?", "2026-12-08T21:05:00Z",
    [
      { from: "me@example.com", to: "priya@example.com", date: "2026-12-07T10:00:00Z", body: "Hey Priya, are you free for dinner Saturday around 7? Thinking of the new Thai place." },
      { from: "priya@example.com", to: "me@example.com", date: "2026-12-08T21:05:00Z", body: "Works for me! Can you confirm the address by tomorrow? I'll book a cab." },
    ]),
  conv("c10", "other", "medium", "noreply@unknown.example", "Account notice",
    "Important information about your account.", "2026-12-07T12:00:00Z",
    one("noreply@unknown.example", "2026-12-07T12:00:00Z", "Important information about your account. Click here to review."),
    { failed: true }),
];

export const incomingBatch: Conversation[] = [
  conv("n1", "promotions", "low", "GadgetWorld", "Cyber week deals extended",
    "Save up to 60% on headphones.", "2026-12-09T08:00:00Z",
    one("sales@gadgetworld.example", "2026-12-09T08:00:00Z", "Cyber week extended: up to 60% off headphones, code CW60, ends Dec 12.")),
  conv("n2", "newsletters", "low", "Morning Brief", "Wednesday: markets, weather, more",
    "Markets opened flat; rain expected this afternoon.", "2026-12-09T06:30:00Z",
    one("brief@morning.example", "2026-12-09T06:30:00Z", "Markets opened flat; rain expected this afternoon. Plus: five things to know today.")),
  conv("n3", "receipts", "high", "Landlord Co", "Rent due Dec 10 — action required",
    "Your rent of $1,450 is due tomorrow.", "2026-12-09T07:45:00Z",
    one("rent@landlord.example", "2026-12-09T07:45:00Z", "Reminder: rent of $1,450 for unit 4B is due Dec 10. Late fee of $50 applies after Dec 12.")),
];

export const fakeSummary = (c: Conversation) =>
  c.emails.length === 1
    ? `${c.sender} writes: ${c.emails[0].body.split(". ")[0]}.`
    : `${c.emails.length} emails. You proposed dinner Saturday at 7; Priya agreed and asked you to confirm the address by tomorrow.`;

export const fakeDraft = (c: Conversation) =>
  `Hi ${c.sender.split(" ")[0]},\n\nThanks for your email — I've noted this and will follow up shortly.\n\nBest,\nMe`;

export const fakeRefine = (draft: string, instruction: string) => {
  const i = instruction.toLowerCase();
  if (i.includes("short")) return draft.split("\n\n").slice(0, 2).join("\n\n") + "\n\nThanks!";
  if (i.includes("decline")) return "Hi,\n\nThanks for thinking of me, but I'll have to pass this time.\n\nBest,\nMe";
  if (i.includes("formal")) return draft.replace("Hi", "Dear").replace("Best,", "Kind regards,");
  return draft.replace("\n\nBest,", `\n\n(${instruction})\n\nBest,`);
};
