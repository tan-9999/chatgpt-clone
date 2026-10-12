"use client";

import { useCallback, useRef, useState } from "react";
import { ApiError, authFetch, errorMessage } from "@/lib/api";
import { readSSE } from "@/lib/sse";
import type { DoneEvent, MetaEvent } from "@/lib/types";

export interface StreamHandlers {
  onMeta?: (meta: MetaEvent) => void;
  onDelta: (text: string) => void;
  onDone: (done: DoneEvent) => void;
  onError: (detail: string) => void;
  onAbort?: () => void;
}

export function useChatStream() {
  const controllerRef = useRef<AbortController | null>(null);
  const [isStreaming, setIsStreaming] = useState(false);

  const start = useCallback(
    async (conversationId: string, content: string, h: StreamHandlers) => {
      const controller = new AbortController();
      controllerRef.current = controller;
      setIsStreaming(true);
      let finished = false;

      try {
        const res = await authFetch(
          `/conversations/${conversationId}/stream/`,
          {
            method: "POST",
            body: JSON.stringify({ content }),
            signal: controller.signal,
          },
        );
        if (!res.ok || !res.body)
          throw new ApiError(res.status, await errorMessage(res));

        for await (const ev of readSSE(res.body)) {
          if (ev.event === "meta") h.onMeta?.(ev.data);
          else if (ev.event === "delta") h.onDelta(ev.data.text);
          else if (ev.event === "done") {
            finished = true;
            h.onDone(ev.data);
          } else if (ev.event === "error") {
            finished = true;
            h.onError(ev.data.detail);
          }
        }
        if (!finished)
          h.onError("Connection lost before the response finished.");
      } catch (err) {
        if (err instanceof DOMException && err.name === "AbortError")
          h.onAbort?.();
        else
          h.onError(
            err instanceof Error ? err.message : "Something went wrong.",
          );
      } finally {
        controllerRef.current = null;
        setIsStreaming(false);
      }
    },
    [],
  );

  const stop = useCallback(() => controllerRef.current?.abort(), []);

  return { start, stop, isStreaming };
}
