# No email bodies at rest

The local database stores only Email metadata (Gmail ids, sender, subject, date, snippet), Classifications and Trash Digests, never full email bodies. Bodies are held in memory during a Sync for classification and fetched live from Gmail when a Conversation is opened. We chose privacy and a small database over offline access and fewer Gmail calls.

## Consequences

- Opening a Conversation, summarizing it and drafting replies require network access to Gmail.
- Storing bodies later would require a backfill from Gmail for already-synced Conversations.
- Summaries, suggested replies and the user's drafts are kept in the backend's memory only, so reopening a Conversation is fast until the app restarts.
