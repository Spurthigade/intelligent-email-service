import type { ConversationSort, ConversationSummary } from "../api/conversations";

type Props = {
  conversations: ConversationSummary[];
  sort: ConversationSort;
  onSort: (sort: ConversationSort) => void;
};

const formatDate = (iso: string) =>
  new Date(iso).toLocaleString(undefined, { month: "short", day: "numeric", hour: "numeric", minute: "2-digit" });

export function ConversationTable({ conversations, sort, onSort }: Props) {
  const dateLabel = sort === "newest" ? "Date ↓ newest" : sort === "oldest" ? "Date ↑ oldest" : "Date";
  return (
    <table className="b-table">
      <thead>
        <tr>
          <th>
            <button type="button" className={`sortable ${sort === "priority" ? "on" : ""}`} onClick={() => onSort("priority")}>
              {sort === "priority" ? "Priority ▾" : "Priority"}
            </button>
          </th>
          <th>From</th>
          <th>Subject</th>
          <th>
            <button
              type="button"
              className={`sortable ${sort !== "priority" ? "on" : ""}`}
              onClick={() => onSort(sort === "newest" ? "oldest" : "newest")}
            >
              {dateLabel}
            </button>
          </th>
        </tr>
      </thead>
      <tbody>
        {conversations.map((c) => (
          <tr key={c.id} className={c.isRead ? "read" : undefined}>
            <td>
              <span className={`pri pri-${c.priority}`}>{c.priority}</span>
            </td>
            <td>
              {c.firstSender}
              {c.emailCount > 1 && <span className="muted"> ({c.emailCount})</span>}
            </td>
            <td>
              <strong>{c.subject}</strong>
              {c.classificationFailed && <span className="tag warn">failed</span>}
              <span className="muted"> — {c.snippet}</span>
            </td>
            <td className="muted small nowrap">
              <time dateTime={c.latestReceivedAt}>{formatDate(c.latestReceivedAt)}</time>
            </td>
          </tr>
        ))}
      </tbody>
    </table>
  );
}
