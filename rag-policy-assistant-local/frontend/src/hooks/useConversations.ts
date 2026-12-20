import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { sendChatMessage } from "../services/chatApi";
import type { Conversation, Message } from "../types";

const STORAGE_KEY = "rag-assistant-conversations-v2";
const LEGACY_KEY = "rag-assistant-chat-v1";
const MAX_CONVERSATIONS = 50;
const MAX_MESSAGES = 100;

function makeId(): string {
  return `${Date.now().toString(36)}-${Math.random().toString(36).slice(2, 8)}`;
}

export function titleFrom(text: string): string {
  const clean = text.replace(/\s+/g, " ").trim();
  return clean.length > 48 ? `${clean.slice(0, 47)}…` : clean || "New chat";
}

function load(): Conversation[] {
  try {
    const raw = localStorage.getItem(STORAGE_KEY);
    if (raw) return JSON.parse(raw) as Conversation[];

    const legacy = localStorage.getItem(LEGACY_KEY);
    if (legacy) {
      const messages = JSON.parse(legacy) as Message[];
      const firstUser = messages.find((m) => m.role === "user");
      if (messages.length && firstUser) {
        return [
          {
            id: makeId(),
            title: titleFrom(firstUser.content),
            messages,
            createdAt: messages[0].createdAt,
            updatedAt: messages[messages.length - 1].createdAt,
          },
        ];
      }
    }
  } catch {
    // corrupted storage: start fresh
  }
  return [];
}

function byRecent(a: Conversation, b: Conversation): number {
  return b.updatedAt - a.updatedAt;
}

export function useConversations() {
  const [conversations, setConversations] = useState<Conversation[]>(load);
  const [activeId, setActiveId] = useState<string | null>(() => [...load()].sort(byRecent)[0]?.id ?? null);
  const [loadingIds, setLoadingIds] = useState<string[]>([]);
  const controllers = useRef(new Map<string, AbortController>());

  useEffect(() => {
    try {
      const trimmed = [...conversations]
        .sort(byRecent)
        .slice(0, MAX_CONVERSATIONS)
        .map((c) => ({ ...c, messages: c.messages.slice(-MAX_MESSAGES) }));
      localStorage.setItem(STORAGE_KEY, JSON.stringify(trimmed));
      localStorage.removeItem(LEGACY_KEY);
    } catch {
      // storage full or unavailable; chats still work in memory
    }
  }, [conversations]);

  const sorted = useMemo(() => [...conversations].sort(byRecent), [conversations]);
  const active = conversations.find((c) => c.id === activeId) ?? null;

  const patch = useCallback((id: string, fn: (c: Conversation) => Conversation) => {
    setConversations((prev) => prev.map((c) => (c.id === id ? { ...fn(c), updatedAt: Date.now() } : c)));
  }, []);

  const ask = useCallback(
    async (id: string, query: string) => {
      const controller = new AbortController();
      controllers.current.set(id, controller);
      setLoadingIds((prev) => [...prev, id]);

      try {
        const response = await sendChatMessage(query, controller.signal);
        patch(id, (c) => ({
          ...c,
          messages: [
            ...c.messages,
            { id: makeId(), role: "assistant", content: response.answer, citations: response.citations, createdAt: Date.now() },
          ],
        }));
      } catch (err) {
        if (err instanceof DOMException && err.name === "AbortError") return;
        patch(id, (c) => ({
          ...c,
          messages: [
            ...c.messages,
            {
              id: makeId(),
              role: "error",
              content: err instanceof Error ? err.message : "Unable to process your request.",
              createdAt: Date.now(),
            },
          ],
        }));
      } finally {
        if (controllers.current.get(id) === controller) controllers.current.delete(id);
        setLoadingIds((prev) => prev.filter((x) => x !== id));
      }
    },
    [patch],
  );

  const send = useCallback(
    (text: string) => {
      const query = text.trim();
      if (!query) return;
      if (activeId && controllers.current.has(activeId)) return;

      const userMessage: Message = { id: makeId(), role: "user", content: query, createdAt: Date.now() };
      let id = activeId;

      if (id && conversations.some((c) => c.id === id)) {
        patch(id, (c) => ({ ...c, messages: [...c.messages, userMessage] }));
      } else {
        id = makeId();
        const now = Date.now();
        setConversations((prev) => [
          { id: id!, title: titleFrom(query), messages: [userMessage], createdAt: now, updatedAt: now },
          ...prev,
        ]);
        setActiveId(id);
      }
      void ask(id, query);
    },
    [activeId, conversations, patch, ask],
  );

  const retry = useCallback(() => {
    if (!active || controllers.current.has(active.id)) return;
    const lastUser = [...active.messages].reverse().find((m) => m.role === "user");
    if (!lastUser) return;
    patch(active.id, (c) => ({
      ...c,
      messages: c.messages[c.messages.length - 1]?.role === "error" ? c.messages.slice(0, -1) : c.messages,
    }));
    void ask(active.id, lastUser.content);
  }, [active, patch, ask]);

  const newChat = useCallback(() => setActiveId(null), []);

  const select = useCallback((id: string) => setActiveId(id), []);

  const remove = useCallback((id: string) => {
    controllers.current.get(id)?.abort();
    controllers.current.delete(id);
    setLoadingIds((prev) => prev.filter((x) => x !== id));
    setConversations((prev) => prev.filter((c) => c.id !== id));
    setActiveId((current) => (current === id ? null : current));
  }, []);

  const rename = useCallback((id: string, title: string) => {
    const clean = title.replace(/\s+/g, " ").trim();
    if (!clean) return;
    setConversations((prev) => prev.map((c) => (c.id === id ? { ...c, title: clean.slice(0, 80) } : c)));
  }, []);

  const clearAll = useCallback(() => {
    controllers.current.forEach((c) => c.abort());
    controllers.current.clear();
    setLoadingIds([]);
    setConversations([]);
    setActiveId(null);
  }, []);

  return {
    conversations: sorted,
    active,
    activeId: active?.id ?? null,
    messages: active?.messages ?? [],
    isLoading: active ? loadingIds.includes(active.id) : false,
    loadingIds,
    send,
    retry,
    newChat,
    select,
    remove,
    rename,
    clearAll,
  };
}
