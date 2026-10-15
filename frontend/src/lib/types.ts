export interface User {
  id: number;
  email: string;
  first_name: string;
  last_name: string;
  date_joined: string;
}

export interface ModelInfo {
  slug: string;
  display_name: string;
  context_window: number;
  max_output_tokens: number;
  is_default: boolean;
}

export interface Conversation {
  id: string;
  title: string;
  model: string | null;
  system_prompt: string;
  message_count: number;
  created_at: string;
  updated_at: string;
}

export interface Message {
  id: number;
  role: "system" | "user" | "assistant";
  content: string;
  status: "complete" | "streaming" | "error" | "cancelled";
  prompt_tokens: number | null;
  completion_tokens: number | null;
  created_at: string;
  sources: SourceRef[];
}

export interface Paginated<T> {
  count: number;
  next: string | null;
  previous: string | null;
  results: T[];
}

// --- SSE payloads (match apps/chat/streaming.py) ---
export interface MetaEvent {
  user_message_id: number;
  assistant_message_id: number;
  model: string;
  title: string;
  sources?: SourceRef[];
}

export interface DoneEvent {
  assistant_message_id: number;
  finish_reason: string | null;
  usage: {
    prompt_tokens: number;
    completion_tokens: number;
    total_tokens: number;
  };
  ttft_ms: number | null;
  latency_ms: number;
}

// --- UI state ---
export interface UiMessage {
  key: string;
  role: "user" | "assistant";
  content: string;
  status: Message["status"];
  stats?: { tokens: number; ttft: number | null; latency: number };
  sources?: SourceRef[];
}

export interface UsageSummary {
  days: number;
  totals: {
    requests: number;
    prompt_tokens: number;
    completion_tokens: number;
    total_tokens: number;
    avg_latency_ms: number | null;
    avg_ttft_ms: number | null;
  };
  by_day: { date: string; requests: number; total_tokens: number }[];
  by_model: {
    model: string;
    requests: number;
    total_tokens: number;
    avg_latency_ms: number | null;
    avg_ttft_ms: number | null;
  }[];
}

export interface SourceRef {
  id: number;
  document_id: string;
  filename: string;
  chunk_index: number;
  snippet: string;
}

export interface DocumentInfo {
  id: string;
  filename: string;
  size_bytes: number;
  status: "processing" | "ready" | "failed";
  error: string;
  chunk_count: number;
  created_at: string;
}
