"use client";

import { useCallback, useEffect, useRef, useState } from "react";
import Link from "next/link";
import { api, ApiError } from "@/lib/api";
import { clearOpenDocs, peekOpenDocs, takePendingMessage } from "@/lib/pending";
import type { Conversation, Message, UiMessage } from "@/lib/types";
import { useChatStream } from "@/hooks/useChatStream";
import { useConversations } from "./ConversationsProvider";
import { Composer } from "./Composer";
import { DocumentsPanel } from "./DocumentsPanel";
import { MessageBubble } from "./MessageBubble";
import { ModelSelect } from "./ModelSelect";

const toUi = (m: Message): UiMessage => ({
  key: `m-${m.id}`,
  role: m.role as "user" | "assistant",
  content: m.content,
  status: m.status,
  sources: m.sources,
});

export function ChatView({ conversationId }: { conversationId: string }) {
  const { patch } = useConversations();
  const { start, stop, isStreaming } = useChatStream();

  const [conversation, setConversation] = useState<Conversation | null>(null);
  const [messages, setMessages] = useState<UiMessage[]>([]);
  const [loaded, setLoaded] = useState(false);
  const [notFound, setNotFound] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [docsOpen, setDocsOpen] = useState(() => peekOpenDocs(conversationId));

  const bottomRef = useRef<HTMLDivElement>(null);
  const stickToBottom = useRef(true);

  useEffect(() => {
    clearOpenDocs(conversationId);
  }, [conversationId]);

  // Load the conversation and its history.
  useEffect(() => {
    let cancelled = false;
    Promise.all([
      api.getConversation(conversationId),
      api.listMessages(conversationId),
    ])
      .then(([conv, page]) => {
        if (cancelled) return;
        setConversation(conv);
        setMessages(page.results.filter((m) => m.role !== "system").map(toUi));
        setLoaded(true);
      })
      .catch((err) => {
        if (cancelled) return;
        if (err instanceof ApiError && err.status === 404) setNotFound(true);
        else
          setError(
            err instanceof Error
              ? err.message
              : "Failed to load the conversation.",
          );
      });
    return () => {
      cancelled = true;
    };
  }, [conversationId]);

  const send = useCallback(
    async (text: string) => {
      setError(null);
      stickToBottom.current = true;
      const stamp = Date.now();
      const assistantKey = `a-${stamp}`;

      setMessages((prev) => [
        ...prev,
        { key: `u-${stamp}`, role: "user", content: text, status: "complete" },
        {
          key: assistantKey,
          role: "assistant",
          content: "",
          status: "streaming",
        },
      ]);
      const update = (fn: (m: UiMessage) => UiMessage) =>
        setMessages((prev) =>
          prev.map((m) => (m.key === assistantKey ? fn(m) : m)),
        );

      await start(conversationId, text, {
        onMeta: (meta) => {
          patch(conversationId, {
            title: meta.title,
            updated_at: new Date().toISOString(),
          });
          update((m) => ({ ...m, sources: meta.sources ?? [] }));
        },
        onDelta: (t) => update((m) => ({ ...m, content: m.content + t })),
        onDone: (d) =>
          update((m) => ({
            ...m,
            status: "complete",
            stats: {
              tokens: d.usage.completion_tokens,
              ttft: d.ttft_ms,
              latency: d.latency_ms,
            },
          })),
        onError: (detail) => {
          update((m) => ({ ...m, status: "error" }));
          setError(detail);
        },
        onAbort: () => update((m) => ({ ...m, status: "cancelled" })),
      });
    },
    [conversationId, patch, start],
  );

  // If this conversation was just created from /chat, send its first message now.
  useEffect(() => {
    if (!loaded) return;
    const first = takePendingMessage(conversationId);
    if (first) void send(first);
  }, [loaded, conversationId, send]);

  // Keep the latest text in view unless the user scrolled up.
  useEffect(() => {
    if (stickToBottom.current)
      bottomRef.current?.scrollIntoView({ block: "end" });
  }, [messages]);

  const changeModel = async (slug: string) => {
    try {
      setConversation(
        await api.updateConversation(conversationId, { model: slug }),
      );
    } catch (e) {
      setError(e instanceof Error ? e.message : "Could not change the model.");
    }
  };

  if (notFound) {
    return (
      <div className="flex h-dvh flex-col items-center justify-center gap-3 text-zinc-400">
        <p>Conversation not found.</p>
        <Link href="/chat" className="text-indigo-400 hover:underline">
          Start a new chat
        </Link>
      </div>
    );
  }

  return (
    <div className="flex h-dvh flex-col">
      <header className="flex items-center justify-between gap-3 border-b border-zinc-800 px-4 py-3">
        <h1 className="truncate text-sm font-medium text-zinc-200">
          {conversation?.title ?? "…"}
        </h1>
        <div className="flex shrink-0 items-center gap-2">
          <button
            onClick={() => setDocsOpen((o) => !o)}
            className={`rounded-lg border px-2.5 py-1.5 text-sm hover:bg-zinc-800 ${
              docsOpen
                ? "border-indigo-500 text-indigo-300"
                : "border-zinc-700 text-zinc-200"
            }`}
          >
            📎 Documents
          </button>
          <ModelSelect
            value={conversation?.model ?? null}
            onChange={(slug) => void changeModel(slug)}
            disabled={isStreaming || !conversation}
          />
        </div>
      </header>

      {docsOpen && <DocumentsPanel conversationId={conversationId} />}

      <div
        className="flex-1 overflow-y-auto"
        onScroll={(e) => {
          const el = e.currentTarget;
          stickToBottom.current =
            el.scrollHeight - el.scrollTop - el.clientHeight < 120;
        }}
      >
        <div className="mx-auto max-w-3xl space-y-6 px-4 py-6">
          {loaded && messages.length === 0 && (
            <p className="pt-24 text-center text-zinc-500">
              Send a message to start the conversation.
            </p>
          )}
          {messages.map((m) => (
            <MessageBubble key={m.key} message={m} />
          ))}
          <div ref={bottomRef} />
        </div>
      </div>

      {error && (
        <div className="mx-auto w-full max-w-3xl px-4 pb-2 text-sm text-red-400">
          {error}
        </div>
      )}

      <Composer
        onSend={(t) => void send(t)}
        onStop={stop}
        isStreaming={isStreaming}
        disabled={!loaded}
      />
    </div>
  );
}
