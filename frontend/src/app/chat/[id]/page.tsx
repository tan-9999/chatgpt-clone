"use client";

import { useParams } from "next/navigation";
import { ChatView } from "@/components/ChatView";

export default function ConversationPage() {
  const { id } = useParams<{ id: string }>();
  // `key` remounts ChatView per conversation, so state resets cleanly when you switch chats.
  return <ChatView key={id} conversationId={id} />;
}
