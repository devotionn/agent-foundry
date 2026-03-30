"use client";

import { Quote, SearchCheck } from "lucide-react";
import type { Citation } from "@/lib/types";

interface Props {
  citations: Citation[];
}

export function CitationCard({ citations }: Props) {
  if (!citations.length) return null;

  return (
    <div className="w-full space-y-3">
      <div className="flex items-center gap-2 text-xs font-semibold uppercase tracking-[0.18em] text-[rgb(var(--text-muted))]">
        <SearchCheck size={14} />
        来自已索引来源的证据
      </div>

      <div className="grid gap-3">
        {citations.map((citation, index) => (
          <div
            key={`${citation.doc_id}-${citation.chunk_index}-${index}`}
            className="rounded-xl border border-[rgb(var(--border))] bg-[rgb(var(--surface-strong))] p-4 shadow-sm transition hover:border-[rgb(var(--border-strong))]"
          >
            <div className="flex flex-col gap-3 sm:flex-row sm:items-start sm:justify-between">
              <div className="min-w-0">
                <p className="truncate text-sm font-semibold text-[rgb(var(--text))]">{citation.filename}</p>
                <div className="mt-2 flex flex-wrap gap-2 text-[11px] font-semibold uppercase tracking-[0.12em] text-[rgb(var(--text-muted))]">
                  <span className="rounded-full bg-[rgb(var(--brand-soft))] px-2.5 py-1 text-[rgb(var(--brand-strong))]">
                    分块 {citation.chunk_index}
                  </span>
                  <span className="rounded-full bg-[rgb(var(--surface-muted))] px-2.5 py-1">
                    相关度 {(citation.score * 100).toFixed(0)}%
                  </span>
                </div>
              </div>
              <div className="flex h-9 w-9 items-center justify-center rounded-2xl bg-[rgb(var(--accent-soft))] text-[rgb(var(--accent))]">
                <Quote size={16} />
              </div>
            </div>

            <p className="mt-4 line-clamp-3 text-sm leading-6 text-[rgb(var(--text-muted))]">
              {citation.excerpt}
            </p>
          </div>
        ))}
      </div>
    </div>
  );
}
