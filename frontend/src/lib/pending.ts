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

// "Open the documents panel when this conversation first loads" flag.
const openDocs = new Set<string>();

export const markOpenDocs = (conversationId: string) => void openDocs.add(conversationId);
export const peekOpenDocs = (conversationId: string) => openDocs.has(conversationId);
export const clearOpenDocs = (conversationId: string) => void openDocs.delete(conversationId);