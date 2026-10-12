"use client";

import { useState } from "react";
import { useRouter } from "next/navigation";
import { Composer } from "@/components/Composer";
import { useConversations } from "@/components/ConversationsProvider";
import { ModelSelect } from "@/components/ModelSelect";
import { useModels } from "@/hooks/useModels";
import { api } from "@/lib/api";
import { setPendingMessage } from "@/lib/pending";

export default function NewChatPage() {
  const router = useRouter();
  const { add } = useConversations();
  const models = useModels();
  const [chosen, setChosen] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  const model =
    chosen ?? models.find((m) => m.is_default)?.slug ?? models[0]?.slug ?? null;

  const startChat = async (text: string) => {
    setBusy(true);
    setError(null);
    try {
      const conv = await api.createConversation({
        title: "New chat",
        ...(model ? { model } : {}),
      });
      add(conv);
      setPendingMessage(conv.id, text); // ChatView sends it once history has loaded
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
        {error && <p className="text-sm text-red-400">{error}</p>}
      </div>
      <Composer onSend={(t) => void startChat(t)} disabled={busy} />
    </div>
  );
}
