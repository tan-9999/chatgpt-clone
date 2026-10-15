"use client";

import { useCallback, useEffect, useRef, useState } from "react";
import { api } from "@/lib/api";
import type { DocumentInfo } from "@/lib/types";

const MAX_BYTES = 5 * 1024 * 1024;
const fmtSize = (n: number) =>
  n < 1024 * 1024
    ? `${Math.max(1, Math.round(n / 1024))} KB`
    : `${(n / 1024 / 1024).toFixed(1)} MB`;

export function DocumentsPanel({ conversationId }: { conversationId: string }) {
  const [docs, setDocs] = useState<DocumentInfo[]>([]);
  const [error, setError] = useState<string | null>(null);
  const [uploading, setUploading] = useState(false);
  const fileRef = useRef<HTMLInputElement>(null);

  const load = useCallback(async () => {
    try {
      setDocs(await api.listDocuments(conversationId));
    } catch (e) {
      setError(e instanceof Error ? e.message : "Could not load documents.");
    }
  }, [conversationId]);

  useEffect(() => {
    void load();
  }, [load]);

  // Poll while anything is still being processed.
  const processing = docs.some((d) => d.status === "processing");
  useEffect(() => {
    if (!processing) return;
    const timer = setInterval(() => void load(), 2000);
    return () => clearInterval(timer);
  }, [processing, load]);

  const onPick = async (e: React.ChangeEvent<HTMLInputElement>) => {
    const file = e.target.files?.[0];
    e.target.value = ""; // allow picking the same file again
    if (!file) return;
    if (file.size > MAX_BYTES) {
      setError("File too large (max 5 MB).");
      return;
    }
    setUploading(true);
    setError(null);
    try {
      const doc = await api.uploadDocument(conversationId, file);
      setDocs((prev) => [doc, ...prev.filter((d) => d.id !== doc.id)]);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Upload failed.");
    } finally {
      setUploading(false);
    }
  };

  const remove = async (id: string) => {
    try {
      await api.deleteDocument(conversationId, id);
      setDocs((prev) => prev.filter((d) => d.id !== id));
    } catch (err) {
      setError(
        err instanceof Error ? err.message : "Could not delete the document.",
      );
    }
  };

  return (
    <div className="border-b border-zinc-800 bg-zinc-900/60 px-4 py-3">
      <div className="mx-auto max-w-3xl space-y-2">
        <div className="flex items-center justify-between">
          <p className="text-xs text-zinc-500">
            Up to 5 files · .txt .md .pdf · 5 MB each. Answers will cite them.
          </p>
          <button
            onClick={() => fileRef.current?.click()}
            disabled={uploading}
            className="rounded-lg bg-indigo-600 px-3 py-1.5 text-sm font-medium text-white hover:bg-indigo-500 disabled:opacity-50"
          >
            {uploading ? "Uploading…" : "Upload"}
          </button>
          <input
            ref={fileRef}
            type="file"
            accept=".txt,.md,.pdf"
            className="hidden"
            onChange={(e) => void onPick(e)}
          />
        </div>

        {error && <p className="text-sm text-red-400">{error}</p>}
        {docs.length === 0 && (
          <p className="text-sm text-zinc-500">No documents yet.</p>
        )}

        <ul className="space-y-1">
          {docs.map((d) => (
            <li
              key={d.id}
              className="flex items-center justify-between gap-3 rounded-lg bg-zinc-900 px-3 py-2 text-sm"
            >
              <span className="truncate">
                {d.filename}{" "}
                <span className="text-xs text-zinc-500">
                  ({fmtSize(d.size_bytes)})
                </span>
              </span>
              <span className="flex shrink-0 items-center gap-3 text-xs">
                {d.status === "processing" && (
                  <span className="animate-pulse text-amber-400">
                    Processing…
                  </span>
                )}
                {d.status === "ready" && (
                  <span className="text-emerald-400">
                    {d.chunk_count} chunks
                  </span>
                )}
                {d.status === "failed" && (
                  <span className="text-red-400">{d.error || "Failed"}</span>
                )}
                <button
                  onClick={() => void remove(d.id)}
                  title="Remove"
                  className="text-zinc-400 hover:text-red-400"
                >
                  ✕
                </button>
              </span>
            </li>
          ))}
        </ul>
      </div>
    </div>
  );
}
