"use client";

import {
  createContext,
  useCallback,
  useContext,
  useEffect,
  useMemo,
  useRef,
  useState,
} from "react";
import { api } from "@/lib/api";
import type { Conversation } from "@/lib/types";

interface ConversationsCtx {
  conversations: Conversation[];
  hasMore: boolean;
  loading: boolean;
  loadMore: () => Promise<void>;
  add: (c: Conversation) => void;
  patch: (id: string, changes: Partial<Conversation>) => void;
  remove: (id: string) => void;
}

const Ctx = createContext<ConversationsCtx | null>(null);

export function useConversations() {
  const ctx = useContext(Ctx);
  if (!ctx)
    throw new Error(
      "useConversations must be used inside ConversationsProvider",
    );
  return ctx;
}

const newestFirst = (list: Conversation[]) =>
  [...list].sort((a, b) => b.updated_at.localeCompare(a.updated_at));

export function ConversationsProvider({
  children,
}: {
  children: React.ReactNode;
}) {
  const [conversations, setConversations] = useState<Conversation[]>([]);
  const [hasMore, setHasMore] = useState(false);
  const [loading, setLoading] = useState(true);
  const page = useRef(1);

  useEffect(() => {
    let cancelled = false;
    api
      .listConversations(1)
      .then((data) => {
        if (cancelled) return;
        page.current = 1;
        setConversations(data.results);
        setHasMore(Boolean(data.next));
      })
      .catch(() => {})
      .finally(() => {
        if (!cancelled) setLoading(false);
      });
    return () => {
      cancelled = true;
    };
  }, []);

  const loadMore = useCallback(async () => {
    const data = await api.listConversations(page.current + 1);
    page.current += 1;
    setConversations((prev) => {
      const seen = new Set(prev.map((c) => c.id));
      return [...prev, ...data.results.filter((c) => !seen.has(c.id))];
    });
    setHasMore(Boolean(data.next));
  }, []);

  const add = useCallback((c: Conversation) => {
    setConversations((prev) => [c, ...prev.filter((x) => x.id !== c.id)]);
  }, []);

  const patch = useCallback((id: string, changes: Partial<Conversation>) => {
    setConversations((prev) =>
      newestFirst(prev.map((c) => (c.id === id ? { ...c, ...changes } : c))),
    );
  }, []);

  const remove = useCallback((id: string) => {
    setConversations((prev) => prev.filter((c) => c.id !== id));
  }, []);

  const value = useMemo(
    () => ({ conversations, hasMore, loading, loadMore, add, patch, remove }),
    [conversations, hasMore, loading, loadMore, add, patch, remove],
  );

  return <Ctx.Provider value={value}>{children}</Ctx.Provider>;
}
