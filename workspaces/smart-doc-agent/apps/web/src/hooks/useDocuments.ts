"use client";

import { useCallback, useEffect, useState } from "react";
import * as api from "@/lib/api-client";
import type { Document } from "@/lib/types";

export function useDocuments(knowledgeBaseId = "default") {
  const [documents, setDocuments] = useState<Document[]>([]);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const refresh = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const result = await api.listDocuments(knowledgeBaseId);
      setDocuments(result.data);
    } catch (e) {
      setError(e instanceof Error ? e.message : "Failed to load documents");
    } finally {
      setLoading(false);
    }
  }, [knowledgeBaseId]);

  useEffect(() => {
    refresh();
  }, [refresh]);

  const upload = useCallback(
    async (file: File) => {
      setLoading(true);
      setError(null);
      try {
        await api.uploadDocument(file, knowledgeBaseId);
        await refresh();
      } catch (e) {
        setError(e instanceof Error ? e.message : "Upload failed");
      } finally {
        setLoading(false);
      }
    },
    [knowledgeBaseId, refresh]
  );

  const remove = useCallback(
    async (docId: string) => {
      setError(null);
      try {
        await api.deleteDocument(docId);
        setDocuments((prev) => prev.filter((d) => d.id !== docId));
      } catch (e) {
        setError(e instanceof Error ? e.message : "Delete failed");
      }
    },
    []
  );

  return { documents, loading, error, upload, remove, refresh };
}
