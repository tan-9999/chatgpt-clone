"use client";

import { memo } from "react";
import type { UiMessage } from "@/lib/types";
import { Markdown } from "./Markdown";

export const MessageBubble = memo(function MessageBubble({
  message,
}: {
  message: UiMessage;
}) {
  if (message.role === "user") {
    return (
      <div className="flex justify-end">
        <div className="max-w-[85%] whitespace-pre-wrap break-words rounded-2xl bg-indigo-600 px-4 py-2.5 text-white">
          {message.content}
        </div>
      </div>
    );
  }

  return (
    <div className="min-w-0">
      {message.content ? (
        <Markdown>{message.content}</Markdown>
      ) : message.status === "streaming" ? (
        <span className="animate-pulse text-zinc-400">Thinking…</span>
      ) : null}

      {message.status === "streaming" && message.content && (
        <span className="ml-0.5 inline-block h-4 w-2 animate-pulse bg-zinc-300 align-middle" />
      )}
      {message.status === "cancelled" && (
        <p className="mt-1 text-xs text-zinc-500">Stopped</p>
      )}
      {message.status === "error" && (
        <p className="mt-1 text-xs text-red-400">
          Response failed{message.content ? " (partial answer above)" : ""}
        </p>
      )}

      {message.sources && message.sources.length > 0 && (
        <div className="mt-2 flex flex-wrap items-center gap-1.5">
          <span className="text-xs text-zinc-500">Sources considered:</span>
          {message.sources.map((s) => (
            <span
              key={s.id}
              title={s.snippet}
              className="cursor-help rounded-md border border-zinc-700 bg-zinc-900 px-2 py-0.5 text-xs text-zinc-400"
            >
              [{s.id}] {s.filename}
            </span>
          ))}
        </div>
      )}

      {message.stats && (
        <p className="mt-1 text-xs text-zinc-500">
          {message.stats.tokens} tokens · first token{" "}
          {message.stats.ttft ?? "–"} ms ·{" "}
          {(message.stats.latency / 1000).toFixed(1)} s
        </p>
      )}
    </div>
  );
});
