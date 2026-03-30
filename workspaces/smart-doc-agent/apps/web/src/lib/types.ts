/**
 * Shared TypeScript types aligned with the backend Pydantic schemas.
 */

export interface Document {
  id: string;
  filename: string;
  knowledge_base_id: string;
  status: "pending" | "processing" | "ready" | "error";
  chunk_count: number;
  file_size: number;
  error_message: string | null;
  created_at: string;
}

export interface Citation {
  doc_id: string;
  filename: string;
  excerpt: string;
  chunk_index: number;
  score: number;
}

export interface Message {
  id: string;
  session_id: string;
  role: "user" | "assistant";
  content: string;
  citations: Citation[];
  is_grounded: boolean;
  latency_ms: number | null;
  created_at: string;
}

export interface ChatSession {
  id: string;
  knowledge_base_id: string;
  title: string;
  created_at: string;
  messages: Message[];
}

export interface ApiError {
  code: string;
  message: string;
  details?: Record<string, unknown>;
}
