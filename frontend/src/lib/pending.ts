// Hands the first message of a brand-new conversation from /chat to /chat/[id].
const pending = new Map<string, string>();

export function setPendingMessage(conversationId: string, text: string) {
  pending.set(conversationId, text);
}

export function takePendingMessage(conversationId: string): string | undefined {
  const text = pending.get(conversationId);
  pending.delete(conversationId);
  return text;
}
