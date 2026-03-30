/**
 * Typed API client — all calls go through Next.js rewrites to /api/*
 * so we never expose the backend URL to the browser.
 */

import type { ChatSession, Document, Message } from "./types";

const BASE = "/api/v1";

async function request<T>(
  path: string,
  init?: RequestInit
): Promise<T> {
  const res = await fetch(`${BASE}${path}`, {
    headers: { "Content-Type": "application/json", ...init?.headers },
    ...init,
  });
  const body = await res.json();
  if (!res.ok) {
    throw new Error(body?.error?.message ?? `HTTP ${res.status}`);
  }
  return body as T;
}

// ── Documents ──────────────────────────────────────────────────────────────────

export async function uploadDocument(
  file: File,
  knowledgeBaseId = "default"
): Promise<{ data: Document }> {
  const form = new FormData();
  form.append("file", file);
  const res = await fetch(
    `${BASE}/documents/upload?knowledge_base_id=${encodeURIComponent(knowledgeBaseId)}`,
    { method: "POST", body: form }
  );
  const body = await res.json();
  if (!res.ok) throw new Error(body?.error?.message ?? `HTTP ${res.status}`);
  return body;
}

export async function listDocuments(
  knowledgeBaseId = "default"
): Promise<{ data: Document[]; total: number }> {
  return request(`/documents?knowledge_base_id=${encodeURIComponent(knowledgeBaseId)}`);
}

export async function deleteDocument(docId: string): Promise<void> {
  await request(`/documents/${docId}`, { method: "DELETE" });
}

// ── Chat ───────────────────────────────────────────────────────────────────────

export async function createSession(
  knowledgeBaseId = "default",
  title = "New Chat"
): Promise<ChatSession> {
  return request("/chat/sessions", {
    method: "POST",
    body: JSON.stringify({ knowledge_base_id: knowledgeBaseId, title }),
  });
}

export async function listSessions(
  knowledgeBaseId = "default"
): Promise<{ data: ChatSession[]; total: number }> {
  return request(`/chat/sessions?knowledge_base_id=${encodeURIComponent(knowledgeBaseId)}`);
}

export async function getSession(sessionId: string): Promise<ChatSession> {
  return request(`/chat/sessions/${sessionId}`);
}

export async function deleteSession(sessionId: string): Promise<void> {
  await request(`/chat/sessions/${sessionId}`, { method: "DELETE" });
}

export async function sendMessage(
  sessionId: string,
  content: string
): Promise<{ user_message: Message; assistant_message: Message }> {
  return request(`/chat/sessions/${sessionId}/messages`, {
    method: "POST",
    body: JSON.stringify({ content }),
  });
}
