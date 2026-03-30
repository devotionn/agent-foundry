"use client";

import { useCallback, useEffect, useState } from "react";
import * as api from "@/lib/api-client";
import type { ChatSession, Message } from "@/lib/types";

export function useChat(knowledgeBaseId = "default") {
  const [sessions, setSessions] = useState<ChatSession[]>([]);
  const [activeSession, setActiveSession] = useState<ChatSession | null>(null);
  const [messages, setMessages] = useState<Message[]>([]);
  const [sending, setSending] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const refreshSessions = useCallback(async () => {
    try {
      const result = await api.listSessions(knowledgeBaseId);
      setSessions(result.data);
    } catch (e) {
      setError(e instanceof Error ? e.message : "Failed to load sessions");
    }
  }, [knowledgeBaseId]);

  useEffect(() => {
    refreshSessions();
  }, [refreshSessions]);

  const selectSession = useCallback(async (sessionId: string) => {
    setError(null);
    try {
      const sess = await api.getSession(sessionId);
      setActiveSession(sess);
      setMessages(sess.messages);
    } catch (e) {
      setError(e instanceof Error ? e.message : "Failed to load session");
    }
  }, []);

  const newSession = useCallback(
    async (title?: string) => {
      setError(null);
      try {
        const sess = await api.createSession(knowledgeBaseId, title ?? "New Chat");
        setSessions((prev) => [sess, ...prev]);
        setActiveSession(sess);
        setMessages([]);
        return sess;
      } catch (e) {
        setError(e instanceof Error ? e.message : "Failed to create session");
        return null;
      }
    },
    [knowledgeBaseId]
  );

  const sendMessage = useCallback(
    async (content: string) => {
      if (!activeSession || !content.trim()) return;
      setSending(true);
      setError(null);

      // Optimistic user message
      const optimisticMsg: Message = {
        id: `opt-${Date.now()}`,
        session_id: activeSession.id,
        role: "user",
        content,
        citations: [],
        is_grounded: false,
        latency_ms: null,
        created_at: new Date().toISOString(),
      };
      setMessages((prev) => [...prev, optimisticMsg]);

      try {
        const result = await api.sendMessage(activeSession.id, content);
        // Replace optimistic with real messages
        setMessages((prev) => [
          ...prev.filter((m) => m.id !== optimisticMsg.id),
          result.user_message,
          result.assistant_message,
        ]);
      } catch (e) {
        setMessages((prev) => prev.filter((m) => m.id !== optimisticMsg.id));
        setError(e instanceof Error ? e.message : "Failed to send message");
      } finally {
        setSending(false);
      }
    },
    [activeSession]
  );

  const removeSession = useCallback(
    async (sessionId: string) => {
      try {
        await api.deleteSession(sessionId);
        setSessions((prev) => prev.filter((s) => s.id !== sessionId));
        if (activeSession?.id === sessionId) {
          setActiveSession(null);
          setMessages([]);
        }
      } catch (e) {
        setError(e instanceof Error ? e.message : "Failed to delete session");
      }
    },
    [activeSession]
  );

  return {
    sessions,
    activeSession,
    messages,
    sending,
    error,
    selectSession,
    newSession,
    sendMessage,
    removeSession,
    refreshSessions,
  };
}
