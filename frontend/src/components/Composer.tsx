"use client";

import { useEffect, useRef, useState } from "react";

const MAX_CHARS = 8000; // matches MAX_USER_MESSAGE_CHARS on the backend

interface Props {
  onSend: (text: string) => void;
  onStop?: () => void;
  isStreaming?: boolean;
  disabled?: boolean;
}

export function Composer({
  onSend,
  onStop,
  isStreaming = false,
  disabled = false,
}: Props) {
  const [text, setText] = useState("");
  const ref = useRef<HTMLTextAreaElement>(null);

  useEffect(() => {
    const el = ref.current;
    if (!el) return;
    el.style.height = "auto";
    el.style.height = `${Math.min(el.scrollHeight, 200)}px`; // auto-grow, capped
  }, [text]);

  const submit = () => {
    const value = text.trim();
    if (!value || isStreaming || disabled) return;
    onSend(value);
    setText("");
  };

  return (
    <div className="border-t border-zinc-800 p-3">
      <div className="mx-auto flex max-w-3xl items-end gap-2">
        <textarea
          ref={ref}
          value={text}
          rows={1}
          maxLength={MAX_CHARS}
          disabled={disabled}
          placeholder="Message the assistant…  (Enter to send, Shift+Enter for a new line)"
          onChange={(e) => setText(e.target.value)}
          onKeyDown={(e) => {
            if (
              e.key === "Enter" &&
              !e.shiftKey &&
              !e.nativeEvent.isComposing
            ) {
              e.preventDefault();
              submit();
            }
          }}
          className="max-h-52 flex-1 resize-none rounded-xl border border-zinc-700 bg-zinc-900 px-3 py-2.5 text-zinc-100 outline-none focus:border-indigo-500 disabled:opacity-50"
        />
        {isStreaming ? (
          <button
            onClick={onStop}
            className="rounded-xl bg-zinc-200 px-4 py-2.5 font-medium text-zinc-900 hover:bg-white"
          >
            Stop
          </button>
        ) : (
          <button
            onClick={submit}
            disabled={disabled || !text.trim()}
            className="rounded-xl bg-indigo-600 px-4 py-2.5 font-medium text-white hover:bg-indigo-500 disabled:opacity-40"
          >
            Send
          </button>
        )}
      </div>
      {text.length > MAX_CHARS - 500 && (
        <p className="mx-auto mt-1 max-w-3xl text-right text-xs text-zinc-500">
          {text.length}/{MAX_CHARS}
        </p>
      )}
    </div>
  );
}
