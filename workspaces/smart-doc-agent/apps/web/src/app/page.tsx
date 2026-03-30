"use client";

import {
  ArrowRight,
  Database,
  FileStack,
  MessageSquareQuote,
  SearchCheck,
  ShieldCheck,
  Sparkles,
  Workflow,
} from "lucide-react";
import { DocumentUploader } from "@/components/DocumentUploader";
import { ChatWindow } from "@/components/ChatWindow";
import { useDocuments } from "@/hooks/useDocuments";
import { useChat } from "@/hooks/useChat";

const KB_ID = "default";

const steps = [
  {
    title: "上传文档",
    description: "将 PDF、TXT 或 Markdown 文件添加到知识库。",
    Icon: FileStack,
  },
  {
    title: "索引知识",
    description: "后端自动解析、分块、向量化并存储每个来源，供检索使用。",
    Icon: Workflow,
  },
  {
    title: "提出有依据的问题",
    description: "创建对话会话，仅针对已索引文档的内容进行提问。",
    Icon: MessageSquareQuote,
  },
  {
    title: "验证证据",
    description: "在采信答案前，检查引用来源、相关性分数和落地性信号。",
    Icon: SearchCheck,
  },
];

export default function Home() {
  const {
    documents,
    loading: docsLoading,
    error: docsError,
    upload,
    remove,
    refresh,
  } = useDocuments(KB_ID);
  const {
    sessions,
    activeSession,
    messages,
    sending,
    error: chatError,
    selectSession,
    newSession,
    sendMessage,
  } = useChat(KB_ID);

  const readyCount = documents.filter((doc) => doc.status === "ready").length;
  const processingCount = documents.filter(
    (doc) => doc.status === "processing" || doc.status === "pending"
  ).length;
  const failedCount = documents.filter((doc) => doc.status === "error").length;
  const totalChunks = documents.reduce((sum, doc) => sum + doc.chunk_count, 0);
  const hasReadyDocuments = readyCount > 0;

  const primaryActionLabel = hasReadyDocuments ? "开始智能问答" : "刷新文档状态";
  const primaryAction = hasReadyDocuments
    ? () => {
        if (!activeSession) {
          void newSession("智能问答");
        }
      }
    : refresh;

  return (
    <div className="app-shell">
      {/* 顶部导航 */}
      <nav className="sticky top-0 z-50 border-b bg-white/95 backdrop-blur-md">
        <div className="mx-auto flex max-w-7xl items-center justify-between px-4 py-3 sm:px-6 lg:px-8">
          <div className="flex items-center gap-2.5">
            <div className="flex h-8 w-8 items-center justify-center rounded-lg bg-[rgb(var(--brand))]">
              <Sparkles size={15} className="text-white" />
            </div>
            <span className="text-[15px] font-semibold text-[rgb(var(--text))]">Smart Doc Agent</span>
          </div>
          <div className="flex items-center gap-2">
            {processingCount > 0 && (
              <span className="inline-flex items-center gap-1.5 rounded-full border border-sky-200 bg-sky-50 px-3 py-1 text-xs font-medium text-sky-700">
                <span className="h-1.5 w-1.5 animate-pulse rounded-full bg-sky-500" />
                {processingCount} 个索引中
              </span>
            )}
            {readyCount > 0 ? (
              <span className="rounded-full border border-emerald-200 bg-emerald-50 px-3 py-1 text-xs font-medium text-emerald-700">
                {readyCount} 个文档就绪
              </span>
            ) : (
              <span className="rounded-full border border-[rgb(var(--border))] bg-[rgb(var(--surface-muted))] px-3 py-1 text-xs font-medium text-[rgb(var(--text-muted))]">
                等待上传文档
              </span>
            )}
          </div>
        </div>
      </nav>

      <main className="mx-auto flex max-w-7xl flex-col gap-5 px-4 py-5 sm:px-6 lg:px-8">
        {/* Hero Banner */}
        <section className="relative overflow-hidden rounded-2xl bg-gradient-to-br from-indigo-600 via-indigo-700 to-violet-800 p-7 text-white shadow-lg sm:p-9">
          {/* 背景点阵装饰 */}
          <div className="pointer-events-none absolute inset-0">
            <svg width="100%" height="100%" xmlns="http://www.w3.org/2000/svg">
              <defs>
                <pattern id="hero-dots" x="0" y="0" width="20" height="20" patternUnits="userSpaceOnUse">
                  <circle cx="1.5" cy="1.5" r="1.5" fill="rgba(255,255,255,0.07)" />
                </pattern>
              </defs>
              <rect width="100%" height="100%" fill="url(#hero-dots)" />
            </svg>
          </div>

          <div className="relative z-10">
            <div className="mb-4 inline-flex items-center gap-2 rounded-full bg-white/15 px-3 py-1.5 text-sm font-medium text-white/90 ring-1 ring-white/20">
              <ShieldCheck size={14} />
              基于文档来源的可信问答
            </div>
            <h1 className="max-w-2xl text-3xl font-bold tracking-tight sm:text-4xl">
              上传文档，提问，获得带引用来源的精准回答
            </h1>
            <p className="mt-3 max-w-xl text-[15px] leading-7 text-indigo-100/90">
              Smart Doc Agent 采用 LangGraph + RAG 工作流，确保每条回答都基于真实文档内容，并附带可验证的引用来源。
            </p>

            {/* 统计数据 */}
            <div className="mt-7 grid grid-cols-2 gap-3 sm:grid-cols-4">
              {([
                { label: "就绪文档", value: readyCount, sub: "已索引，可问答", Icon: Database },
                { label: "索引分块", value: totalChunks, sub: "可检索片段数", Icon: Workflow },
                { label: "对话会话", value: sessions.length, sub: "活跃工作区", Icon: MessageSquareQuote },
                {
                  label: "验证状态",
                  value: failedCount > 0 ? failedCount : "✓",
                  sub: failedCount > 0 ? "个失败文档" : "引用 + 落地性检查",
                  Icon: ShieldCheck,
                },
              ] as const).map(({ label, value, sub, Icon }) => (
                <div key={label} className="rounded-xl bg-white/10 p-3.5 ring-1 ring-white/10 backdrop-blur-sm">
                  <div className="flex items-center justify-between gap-2">
                    <p className="text-xs font-medium text-indigo-200">{label}</p>
                    <Icon size={13} className="text-indigo-300" />
                  </div>
                  <p className="mt-2 text-2xl font-bold text-white">{value}</p>
                  <p className="mt-0.5 text-xs text-indigo-300/80">{sub}</p>
                </div>
              ))}
            </div>

            {/* 操作按钮 */}
            <div className="mt-6 flex flex-wrap items-center gap-3">
              <button
                onClick={primaryAction}
                disabled={!hasReadyDocuments && docsLoading}
                className="inline-flex items-center gap-2 rounded-xl bg-white px-5 py-2.5 text-sm font-semibold text-indigo-700 shadow-sm transition hover:bg-indigo-50 disabled:cursor-not-allowed disabled:opacity-60"
              >
                {primaryActionLabel}
                <ArrowRight size={15} />
              </button>
              <button
                onClick={refresh}
                className="inline-flex items-center gap-2 rounded-xl bg-white/15 px-5 py-2.5 text-sm font-medium text-white ring-1 ring-white/20 backdrop-blur-sm transition hover:bg-white/25"
              >
                刷新文档
              </button>
            </div>
          </div>
        </section>

        {/* 使用步骤 */}
        <section className="grid gap-3 sm:grid-cols-2 xl:grid-cols-4">
          {steps.map(({ title, description, Icon }, index) => (
            <div key={title} className="surface-panel p-5 transition-shadow hover:shadow-md">
              <div className="flex items-center gap-3">
                <div className="flex h-10 w-10 flex-shrink-0 items-center justify-center rounded-xl bg-indigo-50 text-indigo-600">
                  <Icon size={18} />
                </div>
                <div className="min-w-0">
                  <p className="text-[10px] font-semibold uppercase tracking-wider text-[rgb(var(--text-muted))]">步骤 {index + 1}</p>
                  <h3 className="text-sm font-semibold text-[rgb(var(--text))]">{title}</h3>
                </div>
              </div>
              <p className="mt-3 text-sm leading-6 text-[rgb(var(--text-muted))]">{description}</p>
            </div>
          ))}
        </section>

        {/* 主内容：文档管理 + 对话窗口 */}
        <section className="grid gap-5 xl:grid-cols-[380px,minmax(0,1fr)]">
          <div className="surface-panel overflow-hidden p-5 sm:p-6">
            <DocumentUploader
              documents={documents}
              loading={docsLoading}
              error={docsError}
              onUpload={upload}
              onDelete={remove}
              onRefresh={refresh}
            />
          </div>
          <div className="surface-panel h-[720px] overflow-hidden">
            <ChatWindow
              sessions={sessions}
              activeSession={activeSession}
              messages={messages}
              sending={sending}
              error={chatError}
              readyDocumentCount={readyCount}
              totalDocumentCount={documents.length}
              onNewSession={newSession}
              onSelectSession={selectSession}
              onSendMessage={sendMessage}
            />
          </div>
        </section>
      </main>
    </div>
  );
}
