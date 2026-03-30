"use client";

import { Bot, ShieldAlert, ShieldCheck, User } from "lucide-react";
import { CitationCard } from "./CitationCard";
import type { Message } from "@/lib/types";

interface Props {
  message: Message;
}

export function MessageBubble({ message }: Props) {
  const isUser = message.role === "user";

  return (
    <div className={`flex gap-3 ${isUser ? "justify-end" : "justify-start"}`}>
      {!isUser && (
        <div className="flex h-11 w-11 flex-shrink-0 items-center justify-center rounded-xl bg-[rgb(var(--brand-strong))] text-white shadow-sm">
          <Bot size={18} />
        </div>
      )}

      <div className={`max-w-[min(100%,46rem)] space-y-3 ${isUser ? "items-end" : "items-start"} flex flex-col`}>
        <div className="flex flex-wrap items-center gap-2 text-xs font-semibold">
          <span className="text-[rgb(var(--text-muted))]">{isUser ? "你" : "助手"}</span>
          {!isUser && (
            message.is_grounded ? (
              <span className="inline-flex items-center gap-1 rounded-full border border-emerald-200 bg-emerald-50 px-2.5 py-1 text-emerald-800">
                <ShieldCheck size={12} />
                有依据的回答
              </span>
            ) : (
              <span className="inline-flex items-center gap-1 rounded-full border border-amber-200 bg-amber-50 px-2.5 py-1 text-amber-800">
                <ShieldAlert size={12} />
                未经验证
              </span>
            )
          )}
          {message.latency_ms ? (
            <span className="rounded-full border border-[rgb(var(--border))] bg-white px-2.5 py-1 text-[rgb(var(--text-muted))]">
              {message.latency_ms} ms
            </span>
          ) : null}
        </div>

        <div
          className={`rounded-2xl px-5 py-4 text-sm leading-7 shadow-sm ${
            isUser
              ? "rounded-tr bg-[rgb(var(--brand))] text-white"
              : "rounded-tl border border-[rgb(var(--border))] bg-white text-[rgb(var(--text))]"
          }`}
        >
          {message.content}
        </div>

        {!isUser && message.citations.length > 0 ? (
          <CitationCard citations={message.citations} />
        ) : null}
      </div>

      {isUser && (
        <div className="flex h-11 w-11 flex-shrink-0 items-center justify-center rounded-xl bg-[rgb(var(--accent))] text-white shadow-sm">
          <User size={18} />
        </div>
      )}
    </div>
  );
}
