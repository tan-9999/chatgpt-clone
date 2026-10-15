"use client";

import { useState } from "react";
import { useRouter } from "next/navigation";
import { Composer } from "@/components/Composer";
import { useConversations } from "@/components/ConversationsProvider";
import { ModelSelect } from "@/components/ModelSelect";
import { useModels } from "@/hooks/useModels";
import { api } from "@/lib/api";
import { markOpenDocs, setPendingMessage } from "@/lib/pending";

export function NewChat() {
  const router = useRouter();
  const { add } = useConversations();
  const models = useModels();
  const [chosen, setChosen] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  const model =
    chosen ?? models.find((m) => m.is_default)?.slug ?? models[0]?.slug ?? null;

  const create = () =>
    api.createConversation({ title: "New chat", ...(model ? { model } : {}) });

  const run = async (afterCreate: (id: string) => void) => {
    setBusy(true);
    setError(null);
    try {
      const conv = await create();
      add(conv);
      afterCreate(conv.id);
      router.push(`/chat/${conv.id}`);
    } catch (e) {
      setError(
        e instanceof Error ? e.message : "Could not start the conversation.",
      );
      setBusy(false);
    }
  };

  return (
    <div className="flex h-dvh flex-col">
      <div className="flex flex-1 flex-col items-center justify-center gap-4 px-4">
        <h1 className="text-3xl font-semibold">How can I help?</h1>
        <ModelSelect value={model} onChange={setChosen} disabled={busy} />
        <button
          onClick={() => void run((id) => markOpenDocs(id))}
          disabled={busy}
          className="rounded-lg border border-zinc-700 px-3 py-2 text-sm text-zinc-200 hover:bg-zinc-800 disabled:opacity-50"
        >
          📎 Chat with your documents
        </button>
        {error && <p className="text-sm text-red-400">{error}</p>}
      </div>
      <Composer
        onSend={(t) => void run((id) => setPendingMessage(id, t))}
        disabled={busy}
      />
    </div>
  );
}
