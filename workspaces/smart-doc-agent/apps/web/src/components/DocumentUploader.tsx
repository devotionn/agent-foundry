"use client";

import { useRef, useState } from "react";
import {
  AlertCircle,
  CheckCircle2,
  Clock3,
  File,
  FileUp,
  RefreshCw,
  Trash2,
  UploadCloud,
  XCircle,
} from "lucide-react";
import type { Document } from "@/lib/types";

interface Props {
  documents: Document[];
  loading: boolean;
  error: string | null;
  onUpload: (file: File) => void;
  onDelete: (docId: string) => void;
  onRefresh: () => void;
}

function formatBytes(bytes: number) {
  if (bytes < 1024) return `${bytes} B`;
  if (bytes < 1024 * 1024) return `${(bytes / 1024).toFixed(1)} KB`;
  return `${(bytes / (1024 * 1024)).toFixed(1)} MB`;
}

function formatDate(iso: string) {
  const date = new Date(iso);
  if (Number.isNaN(date.getTime())) return "Unknown date";
  return date.toLocaleString(undefined, {
    month: "short",
    day: "numeric",
    hour: "2-digit",
    minute: "2-digit",
  });
}

function statusBadge(status: Document["status"]) {
  const map = {
    pending: {
      label: "排队中",
      Icon: Clock3,
      className: "border-amber-200 bg-amber-50 text-amber-800",
      iconClassName: "",
    },
    processing: {
      label: "索引中",
      Icon: RefreshCw,
      className: "border-sky-200 bg-sky-50 text-sky-800",
      iconClassName: "animate-spin",
    },
    ready: {
      label: "就绪",
      Icon: CheckCircle2,
      className: "border-emerald-200 bg-emerald-50 text-emerald-800",
      iconClassName: "",
    },
    error: {
      label: "失败",
      Icon: XCircle,
      className: "border-rose-200 bg-rose-50 text-rose-800",
      iconClassName: "",
    },
  };

  const { label, Icon, className, iconClassName } = map[status] ?? map.error;

  return (
    <span
      className={`inline-flex items-center gap-1 rounded-full border px-2.5 py-1 text-xs font-semibold ${className}`}
    >
      <Icon size={12} className={iconClassName} />
      {label}
    </span>
  );
}

export function DocumentUploader({
  documents,
  loading,
  error,
  onUpload,
  onDelete,
  onRefresh,
}: Props) {
  const inputRef = useRef<HTMLInputElement>(null);
  const [dragging, setDragging] = useState(false);

  const readyCount = documents.filter((doc) => doc.status === "ready").length;
  const processingCount = documents.filter(
    (doc) => doc.status === "pending" || doc.status === "processing"
  ).length;
  const failedCount = documents.filter((doc) => doc.status === "error").length;
  const totalChunks = documents.reduce((sum, doc) => sum + doc.chunk_count, 0);

  const handleFiles = (files: FileList | null) => {
    if (!files?.length) return;
    Array.from(files).forEach(onUpload);
  };

  return (
    <div className="space-y-5">
      <div className="flex flex-col gap-4 sm:flex-row sm:items-start sm:justify-between">
        <div className="space-y-2">
          <div className="section-label">知识库</div>
          <div>
            <h2 className="text-2xl font-semibold text-[rgb(var(--text))]">文档摄取与索引</h2>
            <p className="mt-1 text-sm leading-6 text-[rgb(var(--text-muted))]">
              添加源文件，监控索引状态，在提出有依据的问题前保持证据库的健康状态。
            </p>
          </div>
        </div>

        <button
          onClick={onRefresh}
          disabled={loading}
          className="inline-flex items-center gap-2 self-start rounded-xl border border-[rgb(var(--border-strong))] bg-white px-4 py-2.5 text-sm font-medium text-[rgb(var(--text))] transition hover:border-[rgb(var(--brand))] hover:text-[rgb(var(--brand-strong))] disabled:opacity-60"
        >
          <RefreshCw size={15} className={loading ? "animate-spin" : ""} />
          刷新
        </button>
      </div>

      <div className="grid gap-3 sm:grid-cols-2 xl:grid-cols-4">
        <div className="metric-card">
          <div className="section-label">就绪</div>
          <p className="mt-3 text-3xl font-semibold text-[rgb(var(--text))]">{readyCount}</p>
          <p className="mt-1 text-sm text-[rgb(var(--text-muted))]">可立即用于问答的文档</p>
        </div>
        <div className="metric-card">
          <div className="section-label">索引中</div>
          <p className="mt-3 text-3xl font-semibold text-[rgb(var(--text))]">{processingCount}</p>
          <p className="mt-1 text-sm text-[rgb(var(--text-muted))]">排队或处理中</p>
        </div>
        <div className="metric-card">
          <div className="section-label">分块数</div>
          <p className="mt-3 text-3xl font-semibold text-[rgb(var(--text))]">{totalChunks}</p>
          <p className="mt-1 text-sm text-[rgb(var(--text-muted))]">索引中的检索单元</p>
        </div>
        <div className="metric-card">
          <div className="section-label">需要检查</div>
          <p className="mt-3 text-3xl font-semibold text-[rgb(var(--text))]">{failedCount}</p>
          <p className="mt-1 text-sm text-[rgb(var(--text-muted))]">摄取存在问题的文档</p>
        </div>
      </div>

      <div
        className={`surface-muted border-2 border-dashed p-6 transition-all sm:p-7 ${
          dragging
            ? "border-[rgb(var(--brand))] bg-[rgb(var(--brand-soft))]"
            : "border-[rgb(var(--border-strong))] hover:border-[rgb(var(--brand))]"
        }`}
        onClick={() => inputRef.current?.click()}
        onDragOver={(event) => {
          event.preventDefault();
          setDragging(true);
        }}
        onDragLeave={() => setDragging(false)}
        onDrop={(event) => {
          event.preventDefault();
          setDragging(false);
          handleFiles(event.dataTransfer.files);
        }}
      >
        <div className="flex flex-col gap-5 sm:flex-row sm:items-center sm:justify-between">
          <div className="flex gap-4">
            <div className="flex h-14 w-14 flex-shrink-0 items-center justify-center rounded-2xl bg-indigo-50 text-indigo-600 shadow-sm">
              <UploadCloud size={24} />
            </div>
            <div className="space-y-2">
              <h3 className="text-lg font-semibold text-[rgb(var(--text))]">拖放源文件以扩充知识库</h3>
              <p className="max-w-xl text-sm leading-6 text-[rgb(var(--text-muted))]">
                Smart Doc Agent 支持 PDF、TXT 和 Markdown 文件，每个最大 10 MB。上传后自动解析、分块并建立索引。
              </p>
              <div className="flex flex-wrap gap-2 text-xs font-medium text-[rgb(var(--text-muted))]">
                <span className="rounded-full bg-white px-3 py-1">PDF</span>
                <span className="rounded-full bg-white px-3 py-1">TXT</span>
                <span className="rounded-full bg-white px-3 py-1">Markdown</span>
                <span className="rounded-full bg-white px-3 py-1">自动索引</span>
              </div>
            </div>
          </div>

          <div className="flex flex-col gap-3 sm:items-end">
            <button
              type="button"
              onClick={(event) => {
                event.stopPropagation();
                inputRef.current?.click();
              }}
              className="inline-flex items-center justify-center gap-2 rounded-xl bg-[rgb(var(--brand))] px-4 py-2.5 text-sm font-medium text-white transition hover:bg-[rgb(var(--brand-strong))]"
            >
              <FileUp size={16} />
              选择文件
            </button>
            <p className="text-xs text-[rgb(var(--text-muted))]">支持一次上传多个文件。</p>
          </div>
        </div>

        <input
          ref={inputRef}
          type="file"
          accept=".pdf,.txt,.md"
          multiple
          className="hidden"
          onChange={(event) => handleFiles(event.target.files)}
        />
      </div>

      {error && (
          <div className="flex items-start gap-3 rounded-xl border border-rose-200 bg-[rgb(var(--danger-soft))] px-4 py-3 text-sm text-rose-800">
          <AlertCircle size={16} className="mt-0.5 flex-shrink-0" />
          <div>
            <p className="font-semibold">文档处理流水线错误</p>
            <p className="mt-1 text-rose-700">{error}</p>
          </div>
        </div>
      )}

      <div className="space-y-3">
        <div className="flex items-center justify-between">
          <div>
            <div className="section-label">已索引来源</div>
            <h3 className="mt-1 text-lg font-semibold text-[rgb(var(--text))]">
              {documents.length === 0 ? "暂无源文件" : `该知识库中共 ${documents.length} 个文档`}
            </h3>
          </div>
          {loading && (
            <div className="inline-flex items-center gap-2 rounded-full border border-sky-200 bg-sky-50 px-3 py-1.5 text-xs font-semibold text-sky-700">
              <RefreshCw size={12} className="animate-spin" />
              同步中
            </div>
          )}
        </div>

        {documents.length === 0 && !loading ? (
          <div className="surface-muted p-6 text-center">
            <div className="mx-auto flex h-14 w-14 items-center justify-center rounded-2xl bg-indigo-50 text-indigo-600 shadow-sm">
              <File size={24} />
            </div>
            <h4 className="mt-4 text-lg font-semibold text-[rgb(var(--text))]">暂无已索引文档</h4>
            <p className="mt-2 text-sm leading-6 text-[rgb(var(--text-muted))]">
              上传第一个文档，解锁有依据的对话、来源引用和答案验证功能。
            </p>
          </div>
        ) : (
          <ul className="space-y-3">
            {documents.map((doc) => (
              <li
                key={doc.id}
                className="rounded-xl border border-[rgb(var(--border))] bg-white p-4 shadow-sm transition hover:border-[rgb(var(--border-strong))] hover:shadow-md"
              >
                <div className="flex items-start gap-3">
                  <div className="mt-0.5 flex h-11 w-11 flex-shrink-0 items-center justify-center rounded-lg bg-indigo-50 text-indigo-600">
                    <File size={18} />
                  </div>

                  <div className="min-w-0 flex-1 space-y-3">
                    <div className="flex flex-col gap-3 sm:flex-row sm:items-start sm:justify-between">
                      <div className="min-w-0">
                        <p className="truncate text-sm font-semibold text-[rgb(var(--text))]">{doc.filename}</p>
                        <p className="mt-1 text-xs text-[rgb(var(--text-muted))]">
                          上传于 {formatDate(doc.created_at)}
                        </p>
                      </div>
                      <div className="flex items-center gap-2">{statusBadge(doc.status)}</div>
                    </div>

                    <div className="flex flex-wrap gap-2 text-xs text-[rgb(var(--text-muted))]">
                      <span className="rounded-full bg-[rgb(var(--surface-muted))] px-3 py-1">
                        大小 {formatBytes(doc.file_size)}
                      </span>
                      <span className="rounded-full bg-[rgb(var(--surface-muted))] px-3 py-1">
                        {doc.chunk_count > 0 ? `${doc.chunk_count} 个已索引分块` : "暂无分块"}
                      </span>
                      <span className="rounded-full bg-[rgb(var(--surface-muted))] px-3 py-1">
                        知识库：{doc.knowledge_base_id}
                      </span>
                    </div>

                    {doc.error_message && (
                      <div className="rounded-xl border border-rose-200 bg-[rgb(var(--danger-soft))] px-3 py-2 text-xs text-rose-800">
                        {doc.error_message}
                      </div>
                    )}
                  </div>

                  <button
                    onClick={() => onDelete(doc.id)}
                    className="flex h-10 w-10 flex-shrink-0 items-center justify-center rounded-lg border border-transparent text-[rgb(var(--text-muted))] transition hover:border-rose-200 hover:bg-rose-50 hover:text-rose-700"
                    title="删除文档"
                  >
                    <Trash2 size={16} />
                  </button>
                </div>
              </li>
            ))}
          </ul>
        )}
      </div>
    </div>
  );
}
