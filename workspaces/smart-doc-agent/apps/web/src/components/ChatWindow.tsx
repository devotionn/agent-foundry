"use client";

import { useEffect, useRef, useState } from "react";
import {
  Bot,
  Loader2,
  Plus,
  SearchCheck,
  Send,
  Sparkles,
} from "lucide-react";
import { MessageBubble } from "./MessageBubble";
import type { ChatSession, Message } from "@/lib/types";

interface Props {
  sessions: ChatSession[];
  activeSession: ChatSession | null;
  messages: Message[];
  sending: boolean;
  error: string | null;
  readyDocumentCount: number;
  totalDocumentCount: number;
  onNewSession: () => void;
  onSelectSession: (id: string) => void;
  onSendMessage: (content: string) => void;
}

const suggestedPrompts = [
  "总结上传文档中的核心观点。",
  "知识库中有哪些证据支持主要建议？",
  "列出来源中提到的最重要的风险或注意事项。",
];

export function ChatWindow({
  sessions,
  activeSession,
  messages,
  sending,
  error,
  readyDocumentCount,
  totalDocumentCount,
  onNewSession,
  onSelectSession,
  onSendMessage,
}: Props) {
  const [input, setInput] = useState("");
  const messagesEndRef = useRef<HTMLDivElement>(null);
  const canChat = readyDocumentCount > 0;

  useEffect(() => {
    messagesEndRef.current?.scrollIntoView({ behavior: "smooth" });
  }, [messages]);

  const handleSubmit = (event: React.FormEvent) => {
    event.preventDefault();
    if (!input.trim() || sending || !canChat) return;
    onSendMessage(input.trim());
    setInput("");
  };

  return (
    <div className="flex h-full flex-col xl:flex-row">
      <aside className="border-b border-[rgb(var(--border))] bg-[rgb(var(--surface-muted))] xl:w-72 xl:border-b-0 xl:border-r">
        <div className="border-b border-[rgb(var(--border))] p-4">
          <div className="section-label">会话列表</div>
          <div className="mt-2 flex items-start justify-between gap-3">
            <div>
              <h2 className="text-lg font-semibold text-[rgb(var(--text))]">有依据的对话</h2>
              <p className="mt-1 text-sm leading-6 text-[rgb(var(--text-muted))]">
                知识库就绪后，创建一个专注的对话会话。
              </p>
            </div>
          </div>
          <button
            onClick={onNewSession}
            disabled={!canChat}
            className="mt-4 inline-flex w-full items-center justify-center gap-2 rounded-xl bg-[rgb(var(--brand))] px-4 py-3 text-sm font-medium text-white transition hover:bg-[rgb(var(--brand-strong))] disabled:cursor-not-allowed disabled:bg-slate-300"
          >
            <Plus size={16} />
            {canChat ? "新建对话会话" : "请先上传文档"}
          </button>
        </div>

        <div className="flex gap-3 overflow-x-auto p-4 xl:flex-col xl:overflow-y-auto">
          {sessions.length === 0 ? (
            <div className="surface-muted min-w-[220px] p-4 text-sm leading-6 text-[rgb(var(--text-muted))] xl:min-w-0">
              暂无会话。至少有一个文档就绪后，在这里创建新的有依据对话。
            </div>
          ) : (
            sessions.map((session) => {
              const isActive = activeSession?.id === session.id;
              return (
                <button
                  key={session.id}
                  onClick={() => onSelectSession(session.id)}
                  className={`min-w-[220px] rounded-xl border px-4 py-3 text-left transition xl:min-w-0 ${
                    isActive
                      ? "border-[rgb(var(--brand))] bg-[rgb(var(--brand-soft))] shadow-sm"
                      : "border-[rgb(var(--border))] bg-white hover:border-[rgb(var(--border-strong))]"
                  }`}
                >
                  <div className="flex items-start justify-between gap-3">
                    <div className="min-w-0">
                      <p className="truncate text-sm font-semibold text-[rgb(var(--text))]">{session.title}</p>
                      <p className="mt-1 text-xs text-[rgb(var(--text-muted))]">
                        {isActive ? "当前会话" : "打开会话"}
                      </p>
                    </div>
                    {isActive && (
                      <span className="rounded-full bg-white px-2 py-1 text-[11px] font-semibold text-[rgb(var(--brand-strong))]">
                        进行中
                      </span>
                    )}
                  </div>
                </button>
              );
            })
          )}
        </div>
      </aside>

      <section className="flex min-h-[620px] flex-1 flex-col">
        {!canChat ? (
          <div className="soft-grid flex flex-1 items-center justify-center p-6">
            <div className="surface-muted max-w-xl p-8 text-center">
              <div className="mx-auto flex h-16 w-16 items-center justify-center rounded-2xl bg-indigo-50 text-indigo-600 shadow-sm">
                <SearchCheck size={26} />
              </div>
              <h3 className="mt-5 text-2xl font-semibold text-[rgb(var(--text))]">索引完成后解锁有依据的对话</h3>
              <p className="mt-3 text-sm leading-7 text-[rgb(var(--text-muted))]">
                上传至少一个文档并等待其到达就绪状态。之后 Smart Doc Agent 便可带着引用来源回答，而不是像通用聊天机器人一样随意作答。
              </p>
              <div className="mt-5 grid gap-3 text-left sm:grid-cols-2">
                <div className="rounded-xl border border-[rgb(var(--border))] bg-white p-4">
                  <p className="section-label">当前状态</p>
                  <p className="mt-2 text-sm font-semibold text-[rgb(var(--text))]">
                    {totalDocumentCount === 0 ? "尚未上传文档" : `已上传 ${totalDocumentCount} 个，等待就绪`}
                  </p>
                </div>
                <div className="rounded-xl border border-[rgb(var(--border))] bg-white p-4">
                  <p className="section-label">下一步操作</p>
                  <p className="mt-2 text-sm font-semibold text-[rgb(var(--text))]">在知识库面板中添加或刷新文档</p>
                </div>
              </div>
            </div>
          </div>
        ) : !activeSession ? (
          <div className="soft-grid flex flex-1 items-center justify-center p-6">
            <div className="surface-muted max-w-xl p-8 text-center">
              <div className="mx-auto flex h-16 w-16 items-center justify-center rounded-2xl bg-indigo-50 text-indigo-600 shadow-sm">
                <Sparkles size={26} />
              </div>
              <h3 className="mt-5 text-2xl font-semibold text-[rgb(var(--text))]">创建第一个有依据的对话</h3>
              <p className="mt-3 text-sm leading-7 text-[rgb(var(--text-muted))]">
                知识库已就绪。开始对话会话，提出有证据支撑的问题，并查看每条回答背后的引用来源。
              </p>
              <button
                onClick={onNewSession}
                className="mt-6 inline-flex items-center justify-center gap-2 rounded-xl bg-[rgb(var(--brand))] px-5 py-3 text-sm font-medium text-white transition hover:bg-[rgb(var(--brand-strong))]"
              >
                <Plus size={16} />
                开始有依据的对话
              </button>
            </div>
          </div>
        ) : (
          <>
            <header className="border-b border-[rgb(var(--border))] bg-white px-5 py-4 sm:px-6">
              <div className="flex flex-col gap-4 lg:flex-row lg:items-center lg:justify-between">
                <div>
                  <div className="section-label">当前对话</div>
                  <h3 className="mt-1 text-xl font-semibold text-[rgb(var(--text))]">{activeSession.title}</h3>
                  <p className="mt-1 text-sm leading-6 text-[rgb(var(--text-muted))]">
                    本工作区的回答应基于已索引文档，并展示对应的支撑证据。
                  </p>
                </div>
                <div className="flex flex-wrap gap-2 text-xs font-semibold">
                  <span className="rounded-full border border-emerald-200 bg-emerald-50 px-3 py-1.5 text-emerald-800">
                    {readyDocumentCount} 个就绪文档
                  </span>
                  <span className="rounded-full border border-[rgb(var(--border))] bg-white px-3 py-1.5 text-[rgb(var(--text-muted))]">
                    每条有力回答均附引用
                  </span>
                </div>
              </div>
            </header>

            <div className="soft-grid flex-1 overflow-y-auto p-4 sm:p-6">
              {messages.length === 0 ? (
                <div className="mx-auto max-w-3xl space-y-5">
                  <div className="surface-muted p-6">
                    <div className="flex items-start gap-4">
                      <div className="flex h-12 w-12 items-center justify-center rounded-xl bg-indigo-50 text-indigo-600 shadow-sm">
                        <Bot size={20} />
                      </div>
                      <div className="space-y-2">
                        <h4 className="text-xl font-semibold text-[rgb(var(--text))]">提出第一个基于文档的问题</h4>
                        <p className="text-sm leading-7 text-[rgb(var(--text-muted))]">
                          最有效的提问应具体且指向已索引文件中可能存在的内容。Smart Doc Agent 将为每条回答返回引用来源和落地性信号。
                        </p>
                      </div>
                    </div>
                  </div>

                  <div className="grid gap-3">
                    {suggestedPrompts.map((prompt) => (
                      <button
                        key={prompt}
                        onClick={() => onSendMessage(prompt)}
                        className="rounded-xl border border-[rgb(var(--border))] bg-white px-4 py-4 text-left text-sm font-medium text-[rgb(var(--text))] transition hover:border-[rgb(var(--brand))] hover:bg-indigo-50"
                      >
                        {prompt}
                      </button>
                    ))}
                  </div>
                </div>
              ) : (
                <div className="mx-auto max-w-4xl space-y-4">
                  {messages.map((message) => (
                    <MessageBubble key={message.id} message={message} />
                  ))}
                  {sending && (
                    <div className="flex gap-3">
                      <div className="flex h-11 w-11 items-center justify-center rounded-xl bg-[rgb(var(--brand-strong))] text-white shadow-sm">
                        <Loader2 size={18} className="animate-spin" />
                      </div>
                      <div className="max-w-xl rounded-2xl rounded-tl border border-[rgb(var(--border))] bg-white px-4 py-3 text-sm text-[rgb(var(--text-muted))] shadow-sm">
                        正在检索相关证据并准备有依据的回答……
                      </div>
                    </div>
                  )}
                </div>
              )}
              <div ref={messagesEndRef} />
            </div>

            {error && (
              <div className="border-t border-rose-200 bg-[rgb(var(--danger-soft))] px-5 py-3 text-sm text-rose-800 sm:px-6">
                {error}
              </div>
            )}

            <form onSubmit={handleSubmit} className="border-t border-[rgb(var(--border))] bg-white px-4 py-4 sm:px-6">
              <div className="rounded-2xl border border-[rgb(var(--border-strong))] bg-white px-3 py-3 shadow-sm">
                <div className="flex flex-col gap-3 sm:flex-row sm:items-end">
                  <div className="flex-1">
                    <label className="section-label">向知识库提问</label>
                    <textarea
                      value={input}
                      onChange={(event) => setInput(event.target.value)}
                      placeholder="针对已索引文档中的事实、决策、注意事项或摘要进行提问。"
                      disabled={sending || !canChat}
                      rows={3}
                      className="mt-2 w-full resize-none border-0 bg-transparent px-1 text-sm leading-6 text-[rgb(var(--text))] outline-none placeholder:text-[rgb(var(--text-muted))] disabled:opacity-60"
                    />
                  </div>
                  <button
                    type="submit"
                    disabled={!input.trim() || sending || !canChat}
                    className="inline-flex h-12 items-center justify-center gap-2 rounded-xl bg-[rgb(var(--brand))] px-5 text-sm font-medium text-white transition hover:bg-[rgb(var(--brand-strong))] disabled:cursor-not-allowed disabled:bg-slate-300"
                  >
                    <Send size={16} />
                    发送
                  </button>
                </div>
              </div>
            </form>
          </>
        )}
      </section>
    </div>
  );
}
