"use client";

import { useState } from "react";
import Link from "next/link";
import { usePathname, useRouter } from "next/navigation";
import { api } from "@/lib/api";
import type { Conversation } from "@/lib/types";
import { useAuth } from "./AuthProvider";
import { useConversations } from "./ConversationsProvider";

export function Sidebar() {
  const { conversations, hasMore, loading, loadMore, patch, remove } =
    useConversations();
  const { user, logout } = useAuth();
  const pathname = usePathname();
  const router = useRouter();
  const [editingId, setEditingId] = useState<string | null>(null);
  const [draft, setDraft] = useState("");

  const commitRename = async (c: Conversation) => {
    const title = draft.trim();
    setEditingId(null);
    if (!title || title === c.title) return;
    try {
      const updated = await api.updateConversation(c.id, { title });
      patch(c.id, { title: updated.title });
    } catch {
      alert("Could not rename the conversation.");
    }
  };

  const onDelete = async (c: Conversation) => {
    if (!confirm(`Delete "${c.title}"? This can't be undone.`)) return;
    try {
      await api.deleteConversation(c.id);
      remove(c.id);
      if (pathname === `/chat/${c.id}`) router.push("/chat");
    } catch {
      alert("Could not delete the conversation.");
    }
  };

  return (
    <aside className="flex h-dvh w-72 shrink-0 flex-col border-r border-zinc-800 bg-zinc-900">
      <div className="p-3">
        <Link
          href="/chat"
          className="block rounded-lg border border-zinc-700 px-3 py-2 text-center text-sm font-medium hover:bg-zinc-800"
        >
          + New chat
        </Link>
      </div>

      <nav className="flex-1 space-y-0.5 overflow-y-auto px-2">
        {loading && <p className="px-3 py-2 text-sm text-zinc-500">Loading…</p>}
        {!loading && conversations.length === 0 && (
          <p className="px-3 py-2 text-sm text-zinc-500">
            No conversations yet.
          </p>
        )}

        {conversations.map((c) => {
          const active = pathname === `/chat/${c.id}`;
          return (
            <div
              key={c.id}
              className={`group relative rounded-lg ${active ? "bg-zinc-800" : "hover:bg-zinc-800/60"}`}
            >
              {editingId === c.id ? (
                <input
                  autoFocus
                  value={draft}
                  maxLength={200}
                  onChange={(e) => setDraft(e.target.value)}
                  onBlur={() => setEditingId(null)}
                  onKeyDown={(e) => {
                    if (e.key === "Enter") void commitRename(c);
                    if (e.key === "Escape") setEditingId(null);
                  }}
                  className="w-full rounded-lg border border-indigo-500 bg-zinc-950 px-3 py-2 text-sm outline-none"
                />
              ) : (
                <>
                  <Link
                    href={`/chat/${c.id}`}
                    className="block truncate px-3 py-2 pr-16 text-sm text-zinc-200"
                  >
                    {c.title}
                  </Link>
                  <div className="absolute right-1 top-1/2 flex -translate-y-1/2 gap-0.5 opacity-0 group-hover:opacity-100">
                    <button
                      title="Rename"
                      onClick={() => {
                        setDraft(c.title);
                        setEditingId(c.id);
                      }}
                      className="rounded px-1.5 py-1 text-xs text-zinc-400 hover:bg-zinc-700 hover:text-white"
                    >
                      ✎
                    </button>
                    <button
                      title="Delete"
                      onClick={() => void onDelete(c)}
                      className="rounded px-1.5 py-1 text-xs text-zinc-400 hover:bg-zinc-700 hover:text-red-400"
                    >
                      ✕
                    </button>
                  </div>
                </>
              )}
            </div>
          );
        })}

        {hasMore && (
          <button
            onClick={() => void loadMore()}
            className="w-full px-3 py-2 text-left text-sm text-indigo-400 hover:underline"
          >
            Load more…
          </button>
        )}
      </nav>

      <div className="border-t border-zinc-800 p-3 text-sm">
        <p className="mb-2 truncate text-zinc-400">{user?.email}</p>
        <div className="flex items-center justify-between">
          <Link href="/chat/usage" className="text-zinc-300 hover:text-white">
            Usage
          </Link>
          <button
            onClick={() => void logout()}
            className="text-zinc-300 hover:text-white"
          >
            Log out
          </button>
        </div>
      </div>
    </aside>
  );
}
