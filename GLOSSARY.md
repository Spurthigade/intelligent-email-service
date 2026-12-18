# Glossary

## Mail

**Mailbox**
The user's single connected Gmail account. The only source of Emails.
_Avoid_: account, inbox

**Email**
One message in the Mailbox.
_Avoid_: message, mail

**Conversation**
All Emails that share a Gmail thread, ordered by date. Shown as one row in the UI. Its **First Email** is the earliest one.
_Avoid_: thread

## Classification

**Topic**
A user-defined category the agent can assign to a Conversation, identified by a unique user-chosen name and described for the agent. Topics are local to the app and never written to the Mailbox.
_Avoid_: label, category

**Other Topic**
The reserved Topic `other`, assigned when no user-defined Topic reasonably matches, or when classification fails.
_Avoid_: fallback topic

**Priority**
How urgently a Conversation needs attention: `high`, `medium` or `low`.

**Classification**
The Topic and Priority the agent assigns to a Conversation, judged on its First Email only. A Classification is assigned once and never recomputed: later replies don't change it, and a Topic added later applies only to Conversations first synced after it was added.

**Failed Classification**
A Classification the agent could not produce. This includes a Conversation whose classification errored on 3 Syncs in a row. The Conversation is placed in the Other Topic and marked as failed; it is not retried.

## Sync

**Sync**
Pulling new Emails from the whole Mailbox (including Spam) and classifying any new Conversations.

**Sync Job**
One run of a Sync, with a status (`queued`, `running`, `succeeded`, `failed`) and counts of Emails fetched, classified, failed and trashed. Only one Sync Job runs at a time. A Sync Job that is still running when the app stops is marked `failed`. If some Conversations couldn't be synced, the others still are and the Sync Job fails, so the next Sync retries them. After 3 Syncs that failed on the same Conversation, the Sync gives up on it.

**Sync Window**
The range of Emails a Sync pulls, by received time: the last 3 days on the first Sync, and everything since the previous Sync after that.

## Cleanup

**Auto-Trash**
A setting on a Topic, off by default. During a Sync, Conversations classified into an Auto-Trash Topic are moved to Gmail Trash, unless their Priority is High. Changing it affects only Conversations synced afterwards. Trash is never permanent deletion.

**Trash Digest**
A record produced by a Sync Job that trashed anything. It has one concise entry per trashed Email with the key facts, never the full content. Deleting a Trash Digest removes only the app's record.

## Models

**Classifier Model**
The model that assigns Classifications. It picks a Topic and a Priority; it never writes text.
_Avoid_: triage model

**Assistant Model**
The model that writes text: Trash Digest entries, Conversation summaries, suggested replies and draft revisions.
_Avoid_: triage model, digest model
