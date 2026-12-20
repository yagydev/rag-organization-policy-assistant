import { useMemo, useRef, useState } from "react";
import type { Conversation } from "../types";

interface Props {
  conversations: Conversation[];
  activeId: string | null;
  loadingIds: string[];
  open: boolean;
  onNew: () => void;
  onSelect: (id: string) => void;
  onDelete: (id: string) => void;
  onRename: (id: string, title: string) => void;
  onClearAll: () => void;
  onClose: () => void;
}

const BUCKETS = ["Today", "Yesterday", "Previous 7 days", "Older"] as const;
const DAY = 86_400_000;

function bucketOf(ts: number): (typeof BUCKETS)[number] {
  const start = new Date();
  start.setHours(0, 0, 0, 0);
  const today = start.getTime();
  if (ts >= today) return "Today";
  if (ts >= today - DAY) return "Yesterday";
  if (ts >= today - 7 * DAY) return "Previous 7 days";
  return "Older";
}

export default function Sidebar({
  conversations,
  activeId,
  loadingIds,
  open,
  onNew,
  onSelect,
  onDelete,
  onRename,
  onClearAll,
  onClose,
}: Props) {
  const [query, setQuery] = useState("");
  const [editingId, setEditingId] = useState<string | null>(null);
  const [draft, setDraft] = useState("");
  const cancelled = useRef(false);

  const groups = useMemo(() => {
    const q = query.trim().toLowerCase();
    const matches = q
      ? conversations.filter(
          (c) => c.title.toLowerCase().includes(q) || c.messages.some((m) => m.content.toLowerCase().includes(q)),
        )
      : conversations;

    return BUCKETS.map((label) => ({ label, items: matches.filter((c) => bucketOf(c.updatedAt) === label) })).filter(
      (g) => g.items.length > 0,
    );
  }, [conversations, query]);

  const startEdit = (c: Conversation) => {
    cancelled.current = false;
    setEditingId(c.id);
    setDraft(c.title);
  };

  const finishEdit = () => {
    if (editingId && !cancelled.current) onRename(editingId, draft);
    setEditingId(null);
  };

  const confirmDelete = (c: Conversation) => {
    if (window.confirm(`Delete "${c.title}"? This can't be undone.`)) onDelete(c.id);
  };

  const confirmClearAll = () => {
    if (window.confirm("Delete all conversations? This can't be undone.")) onClearAll();
  };

  return (
    <aside className={`sidebar ${open ? "is-open" : ""}`} aria-label="Conversation history">
      <div className="sidebar-top">
        <div className="brand">
          <div className="brand-mark" aria-hidden="true">
            <svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round">
              <path d="M4 5a2 2 0 0 1 2-2h12a2 2 0 0 1 2 2v9a2 2 0 0 1-2 2H9l-5 4z" />
              <path d="M8 8h8M8 11h5" />
            </svg>
          </div>
          <span className="brand-name">Interview Prep</span>
        </div>
        <button type="button" className="icon-btn sidebar-close" onClick={onClose} aria-label="Close sidebar">
          ✕
        </button>
      </div>

      <button type="button" className="new-chat" onClick={onNew}>
        <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2.2" strokeLinecap="round" aria-hidden="true">
          <path d="M12 5v14M5 12h14" />
        </svg>
        New chat
      </button>

      {conversations.length > 0 && (
        <input
          type="search"
          className="sidebar-search"
          placeholder="Search chats"
          aria-label="Search chats"
          value={query}
          onChange={(e) => setQuery(e.target.value)}
        />
      )}

      <nav className="history">
        {conversations.length === 0 && <p className="history-empty">Your conversations will show up here.</p>}
        {conversations.length > 0 && groups.length === 0 && <p className="history-empty">No chats match "{query}".</p>}

        {groups.map((group) => (
          <section key={group.label}>
            <h3 className="history-label">{group.label}</h3>
            <ul>
              {group.items.map((c) => {
                const isActive = c.id === activeId;
                return (
                  <li key={c.id} className={`convo ${isActive ? "is-active" : ""}`}>
                    {editingId === c.id ? (
                      <input
                        className="convo-edit"
                        autoFocus
                        value={draft}
                        maxLength={80}
                        aria-label="Chat title"
                        onChange={(e) => setDraft(e.target.value)}
                        onFocus={(e) => e.target.select()}
                        onBlur={finishEdit}
                        onKeyDown={(e) => {
                          if (e.key === "Enter") e.currentTarget.blur();
                          if (e.key === "Escape") {
                            cancelled.current = true;
                            e.currentTarget.blur();
                          }
                        }}
                      />
                    ) : (
                      <>
                        <button
                          type="button"
                          className="convo-main"
                          onClick={() => onSelect(c.id)}
                          onDoubleClick={() => startEdit(c)}
                          aria-current={isActive ? "true" : undefined}
                          title={c.title}
                        >
                          <span className="convo-title">{c.title}</span>
                          {loadingIds.includes(c.id) && <span className="convo-spinner" role="status" aria-label="Answering" />}
                        </button>
                        <div className="convo-actions">
                          <button type="button" className="icon-btn" onClick={() => startEdit(c)} aria-label={`Rename ${c.title}`} title="Rename">
                            <svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
                              <path d="M12 20h9" />
                              <path d="M16.5 3.5a2.1 2.1 0 0 1 3 3L7 19l-4 1 1-4z" />
                            </svg>
                          </button>
                          <button type="button" className="icon-btn" onClick={() => confirmDelete(c)} aria-label={`Delete ${c.title}`} title="Delete">
                            <svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
                              <path d="M3 6h18M8 6V4h8v2M6 6l1 14h10l1-14" />
                            </svg>
                          </button>
                        </div>
                      </>
                    )}
                  </li>
                );
              })}
            </ul>
          </section>
        ))}
      </nav>

      {conversations.length > 0 && (
        <button type="button" className="clear-all" onClick={confirmClearAll}>
          Clear all history
        </button>
      )}
    </aside>
  );
}
