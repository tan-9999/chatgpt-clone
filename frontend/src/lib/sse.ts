import type { DoneEvent, MetaEvent } from "./types";

export type SSEEvent =
  | { event: "meta"; data: MetaEvent }
  | { event: "delta"; data: { text: string } }
  | { event: "done"; data: DoneEvent }
  | { event: "error"; data: { detail: string; partial: boolean } };

function parseBlock(block: string): SSEEvent | null {
  let event = "message";
  const dataLines: string[] = [];
  for (const line of block.split("\n")) {
    if (line.startsWith("event:")) event = line.slice(6).trim();
    else if (line.startsWith("data:"))
      dataLines.push(line.slice(5).trimStart());
  }
  if (!dataLines.length) return null;
  try {
    return { event, data: JSON.parse(dataLines.join("\n")) } as SSEEvent;
  } catch {
    return null;
  }
}

/** Reads a fetch() body and yields complete SSE events. Network chunks never align with events, so we buffer. */
export async function* readSSE(
  body: ReadableStream<Uint8Array>,
): AsyncGenerator<SSEEvent> {
  const reader = body.getReader();
  const decoder = new TextDecoder();
  let buffer = "";
  try {
    while (true) {
      const { value, done } = await reader.read();
      if (done) break;
      buffer += decoder.decode(value, { stream: true }); // stream:true keeps multi-byte chars intact across chunks
      let idx: number;
      while ((idx = buffer.indexOf("\n\n")) !== -1) {
        const ev = parseBlock(buffer.slice(0, idx));
        buffer = buffer.slice(idx + 2);
        if (ev) yield ev;
      }
    }
  } finally {
    reader.cancel().catch(() => {}); // closes the connection if we exit early
  }
}
