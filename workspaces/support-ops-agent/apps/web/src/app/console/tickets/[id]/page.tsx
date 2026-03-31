'use client'

import React, { useEffect, useState, useCallback, useMemo } from 'react'
import Link from 'next/link'
import {
  ticketApi, agentApi, messageApi, reviewApi, traceApi,
  type Ticket, type AgentRun, type Message, type TicketStatus,
  type TraceResponse, type ReviewTrace, type ResumeStrategy,
  type TimelineEvent,
} from '@/lib/api'

// ── Design-token badge helpers ───────────────────────────────────────────────

function statusBadgeClass(status: TicketStatus): string {
  const map: Record<TicketStatus, string> = {
    OPEN:           'badge badge-open',
    CLASSIFYING:    'badge badge-classifying',
    PENDING_REVIEW: 'badge badge-pending-review',
    AUTO_DRAFT:     'badge badge-auto-draft',
    APPROVED:       'badge badge-approved',
    RESOLVED:       'badge badge-resolved',
    ESCALATED:      'badge badge-escalated',
  }
  return map[status] ?? 'badge'
}

function priorityInlineStyle(p?: string | null): React.CSSProperties {
  const varMap: Record<string, string> = {
    URGENT: '--priority-urgent',
    HIGH:   '--priority-high',
    MEDIUM: '--priority-medium',
    LOW:    '--priority-low',
  }
  const v = varMap[p ?? '']
  if (!v) return { color: 'hsl(var(--text-disabled))' }
  return { color: `hsl(var(${v}))`, background: `hsl(var(${v}) / 0.12)` }
}

// ── Sub-components ────────────────────────────────────────────────────────────

function InfoRow({ label, value }: { label: string; value: React.ReactNode }) {
  return (
    <div className="meta-row">
      <span className="meta-label">{label}</span>
      <div className="meta-value">{value ?? <span className="text-text-disabled">—</span>}</div>
    </div>
  )
}

function ConfidenceBar({ value }: { value: number }) {
  const pct = Math.round(value * 100)
  const color = pct >= 80 ? 'hsl(var(--success))' : pct >= 60 ? 'hsl(var(--warning))' : 'hsl(var(--danger))'
  return (
    <div className="flex items-center gap-2">
      <div className="confidence-bar-track flex-1">
        <div className="confidence-bar-fill" style={{ width: `${pct}%`, background: color }} />
      </div>
      <span className="text-xs font-mono" style={{ color }}>{pct}%</span>
    </div>
  )
}

function RunStatus({ run }: { run: AgentRun }) {
  const color = run.status === 'FAILED' ? 'hsl(var(--danger))' :
                run.status === 'COMPLETED' ? 'hsl(var(--success))' : 'hsl(var(--warning))'
  return (
    <div className="mt-3">
      <p className="section-label mb-1.5">Agent 运行</p>
      <div className="space-y-1">
        <div className="flex items-center gap-1.5">
          <span className="text-xs" style={{ color }}>{run.status}</span>
          {(run.status === 'QUEUED' || run.status === 'RUNNING') && (
            <span className="animate-pulse" style={{ color }}>●</span>
          )}
        </div>
        {run.error_message && (
          <p className="text-xs" style={{ color: 'hsl(var(--danger))' }}>{run.error_message}</p>
        )}
        <p className="text-xs font-mono text-text-disabled">{run.id.slice(0, 16)}…</p>
      </div>
    </div>
  )
}

function InforRowGroup({ ticket, run }: { ticket: Ticket; run: AgentRun | null }) {
  return (
    <div className="space-y-0">
      <InfoRow label="主题" value={<span className="font-medium">{ticket.subject}</span>} />
      <InfoRow label="客户" value={ticket.customer_email} />
      <InfoRow label="渠道" value={ticket.source_channel} />
      <InfoRow label="分类" value={ticket.category} />
      <InfoRow label="子分类" value={ticket.sub_category} />
      <InfoRow
        label="置信度"
        value={ticket.confidence != null ? <ConfidenceBar value={ticket.confidence} /> : null}
      />
      <InfoRow label="创建时间" value={new Date(ticket.created_at).toLocaleString()} />
      {ticket.escalation_reason && (
        <InfoRow label="升级原因" value={ticket.escalation_reason} />
      )}
      {ticket.escalated_to && (
        <InfoRow label="升级至" value={ticket.escalated_to} />
      )}

      <div className="mt-3 pt-3" style={{ borderTop: '1px solid hsl(var(--border))' }}>
        <p className="section-label mb-1.5">原始消息</p>
        <div className="rounded-md p-2.5 text-xs text-text-primary whitespace-pre-wrap leading-relaxed max-h-48 overflow-auto"
          style={{ background: 'hsl(var(--surface-1))', border: '1px solid hsl(var(--border))' }}>
          {ticket.body}
        </div>
      </div>

      {run && <RunStatus run={run} />}
    </div>
  )
}

function CitationPreview({ citations }: { citations: string | null }) {
  const cits = useMemo(() => {
    if (!citations) return []
    try { return JSON.parse(citations) as { citation_label: string; source: string; excerpt: string }[] }
    catch { return [] }
  }, [citations])

  if (!cits.length) return (
    <div className="empty-state py-8">
      <p className="text-sm text-text-muted">暂无检索证据</p>
      <p className="text-xs text-text-disabled mt-1">触发 Agent 运行后将显示检索证据</p>
    </div>
  )

  return (
    <div className="space-y-2">
      {cits.map((c, i) => (
        <div key={i} className="rounded-lg border p-3" style={{ borderColor: 'hsl(var(--border))', background: 'hsl(var(--surface-1))' }}>
          <div className="flex items-center gap-2 mb-2">
            <span className="px-1.5 py-0.5 text-xs font-mono rounded"
              style={{ background: 'hsl(var(--brand) / 0.15)', color: 'hsl(var(--brand))' }}>
              [{c.citation_label}]
            </span>
            <span className="text-xs text-text-muted truncate flex-1">{c.source}</span>
          </div>
          <p className="text-xs text-text-secondary leading-relaxed line-clamp-4">{c.excerpt}</p>
        </div>
      ))}
    </div>
  )
}

function RiskFlags({ flags }: { flags: string[] }) {
  if (!flags.length) return null
  return (
    <div className="flex flex-wrap gap-1">
      {flags.map((flag) => (
        <span key={flag} className="badge-risk">
          ⚠ {flag.replace(/_/g, ' ')}
        </span>
      ))}
    </div>
  )
}

function ErrorTypeBadge({ errorType }: { errorType: string | null | undefined }) {
  if (!errorType) return null
  const colorMap: Record<string, string> = {
    json_parse:       'hsl(var(--warning))',
    schema_violation: 'hsl(var(--warning))',
    http:             'hsl(var(--danger))',
    api_key:          'hsl(var(--danger))',
    exception:        'hsl(var(--danger))',
    settings:         'hsl(var(--danger))',
  }
  const color = colorMap[errorType] ?? 'hsl(var(--text-disabled))'
  return (
    <span className="px-1.5 py-0.5 rounded text-2xs font-mono"
      style={{ background: `${color}22`, color, border: `1px solid ${color}44` }}>
      {errorType}
    </span>
  )
}

function StepGovernancePill({ label, value }: { label: string; value: React.ReactNode }) {
  if (value == null || value === '') return null
  return (
    <span className="inline-flex items-center gap-1 px-1.5 py-0.5 rounded text-2xs"
      style={{ background: 'hsl(var(--surface-2))', border: '1px solid hsl(var(--border))' }}>
      <span style={{ color: 'hsl(var(--text-disabled))' }}>{label}</span>
      <span className="font-mono" style={{ color: 'hsl(var(--text-secondary))' }}>{value}</span>
    </span>
  )
}

function RetrievalStepDetail({ rs }: { rs: NonNullable<TimelineEvent['retrieval_step']> }) {
  const [open, setOpen] = React.useState(false)
  return (
    <div className="mt-1.5">
      <button
        onClick={() => setOpen(v => !v)}
        className="text-2xs flex items-center gap-1"
        style={{ color: 'hsl(var(--brand))' }}
      >
        <span>{open ? '▾' : '▸'}</span>
        {rs.n_returned} 块 · {rs.is_rewrite ? '重写' : '首次'} 检索
        {rs.domain && <span className="text-text-disabled">· {rs.domain}</span>}
      </button>
      {open && (
        <div className="mt-1.5 space-y-1.5">
          <p className="text-2xs text-text-muted font-mono truncate" title={rs.query}>
            Query: &ldquo;{rs.query.slice(0, 80)}{rs.query.length > 80 ? '…' : ''}&rdquo;
          </p>
          {rs.top_chunks.map((c, i) => (
            <div key={c.chunk_id ?? i} className="rounded p-2"
              style={{ background: 'hsl(var(--surface-1))', border: '1px solid hsl(var(--border))' }}>
              <div className="flex items-center gap-1.5 flex-wrap mb-1">
                <span className="text-2xs font-mono" style={{ color: 'hsl(var(--text-muted))' }}>
                  #{i + 1}
                </span>
                <span className="text-2xs truncate flex-1" style={{ color: 'hsl(var(--text-secondary))' }}>
                  {c.source}
                </span>
                <span className="text-2xs font-mono" style={{ color: 'hsl(var(--success))' }}>
                  sim={c.similarity.toFixed(3)}
                </span>
                {c.rerank_score > 0 && (
                  <span className="text-2xs font-mono" style={{ color: 'hsl(var(--brand))' }}>
                    rk={c.rerank_score.toFixed(3)}
                  </span>
                )}
                <span className="text-2xs text-text-disabled font-mono">
                  v{c.vector_rank >= 0 ? c.vector_rank : '—'} k{c.keyword_rank >= 0 ? c.keyword_rank : '—'}
                </span>
              </div>
              <p className="text-2xs text-text-muted leading-relaxed line-clamp-2">{c.excerpt}</p>
            </div>
          ))}
        </div>
      )}
    </div>
  )
}

function FullPromptViewer({ fullPrompt }: { fullPrompt: string | null | undefined }) {
  const [open, setOpen] = React.useState(false)
  if (!fullPrompt) return null
  return (
    <div className="mt-1.5">
      <button
        onClick={() => setOpen(v => !v)}
        className="text-2xs flex items-center gap-1"
        style={{ color: 'hsl(var(--text-muted))' }}
      >
        {open ? '▾ 隐藏提示词' : '▸ 查看提示词'}
      </button>
      {open && (
        <pre className="mt-1 p-2 rounded text-2xs whitespace-pre-wrap leading-relaxed max-h-48 overflow-auto"
          style={{ background: 'hsl(var(--surface-1))', border: '1px solid hsl(var(--border))', color: 'hsl(var(--text-secondary))' }}>
          {fullPrompt}
        </pre>
      )}
    </div>
  )
}

function TimelinePanel({ trace }: { trace: TraceResponse | null }) {
  if (!trace) return (
    <div className="empty-state py-8">
      <p className="text-sm text-text-muted">暂无时间线</p>
      <p className="text-xs text-text-disabled mt-1">触发 Agent 运行以查看流水线轨迹</p>
    </div>
  )

  const events = trace.timeline
  return (
    <div className="space-y-0">
      {events.map((ev, i) => {
        const isAudit = ev.type === 'audit'
        const isError = !!ev.error
        const dotColor = isError ? 'hsl(var(--danger))' : isAudit ? 'hsl(var(--warning))' : 'hsl(var(--brand))'
        const totalTokens = (ev.prompt_tokens ?? 0) + (ev.completion_tokens ?? 0)
        return (
          <div key={i} className="flex gap-3">
            <div className="flex flex-col items-center w-4 flex-shrink-0">
              <div className="w-2 h-2 rounded-full mt-2 flex-shrink-0" style={{ background: dotColor }} />
              {i < events.length - 1 && (
                <div className="w-px flex-1 mt-0.5" style={{ background: 'hsl(var(--border))' }} />
              )}
            </div>
            <div className="pb-3 min-w-0 flex-1">
              {/* Title row */}
              <div className="flex items-baseline gap-2 flex-wrap">
                <span className="text-xs font-medium text-text-primary">
                  {isAudit ? (ev.action ?? '').replace(/_/g, ' ') : ev.node_name}
                </span>
                {ev.type === 'agent_step' && ev.duration_ms != null && (
                  <span className="text-2xs font-mono" style={{ color: 'hsl(var(--text-disabled))' }}>
                    {ev.duration_ms}ms
                  </span>
                )}
                {ev.error_type && <ErrorTypeBadge errorType={ev.error_type} />}
              </div>

              {/* Governance pills row — only for LLM steps */}
              {ev.type === 'agent_step' && (ev.llm_model || ev.prompt_version || ev.temperature != null) && (
                <div className="flex flex-wrap gap-1 mt-1">
                  <StepGovernancePill label="model" value={ev.llm_model} />
                  <StepGovernancePill label="pv" value={ev.prompt_version} />
                  <StepGovernancePill label="T" value={ev.temperature != null ? ev.temperature.toFixed(2) : null} />
                  <StepGovernancePill label="max_tok" value={ev.max_tokens} />
                  {totalTokens > 0 && (
                    <StepGovernancePill label="tokens"
                      value={`${ev.prompt_tokens ?? 0}+${ev.completion_tokens ?? 0}`} />
                  )}
                </div>
              )}

              {ev.actor && <p className="text-xs text-text-disabled mt-0.5">{ev.actor}</p>}
              {ev.error && (
                <p className="text-xs mt-0.5 leading-relaxed" style={{ color: 'hsl(var(--danger))' }}>
                  {ev.error}
                </p>
              )}

              {/* Retrieval step detail */}
              {ev.retrieval_step && <RetrievalStepDetail rs={ev.retrieval_step} />}

              {/* Full prompt viewer (only when server-side store_full_prompt is on) */}
              {ev.full_prompt && <FullPromptViewer fullPrompt={ev.full_prompt} />}

              {ev.created_at && (
                <p className="text-xs text-text-disabled mt-0.5">{new Date(ev.created_at).toLocaleTimeString()}</p>
              )}
            </div>
          </div>
        )
      })}
    </div>
  )
}

// ── Main page ─────────────────────────────────────────────────────────────────

type Tab = 'thread' | 'draft' | 'evidence' | 'timeline'

export default function TicketDetailPage({ params }: { params: Promise<{ id: string }> }) {
  const { id } = React.use(params)

  const [ticket, setTicket] = useState<Ticket | null>(null)
  const [messages, setMessages] = useState<Message[]>([])
  const [run, setRun] = useState<AgentRun | null>(null)
  const [trace, setTrace] = useState<TraceResponse | null>(null)
  const [reviewTrace, setReviewTrace] = useState<ReviewTrace | null>(null)
  const [activeTab, setActiveTab] = useState<Tab>('thread')
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState<string | null>(null)
  const [triggering, setTriggering] = useState(false)
  const [reviewAction, setReviewAction] = useState<'approve' | 'reject' | 'escalate' | null>(null)
  const [reviewNote, setReviewNote] = useState('')
  const [rejectResume, setRejectResume] = useState<ResumeStrategy>('draft_response')
  const [operatorHint, setOperatorHint] = useState('')
  const [editedReply, setEditedReply] = useState('')
  const [submittingReview, setSubmittingReview] = useState(false)
  const [reviewError, setReviewError] = useState<string | null>(null)

  const refresh = useCallback(() => {
    return Promise.all([
      ticketApi.get(id),
      messageApi.list(id),
    ]).then(([t, msgs]) => {
      setTicket(t)
      setMessages(msgs)
      // Load trace + review trace in background
      traceApi.getTrace(id).then(setTrace).catch(() => null)
      traceApi.getReviewTrace(id).then(setReviewTrace).catch(() => null)
      if (t.current_run_id) {
        agentApi.getRun(id, t.current_run_id).then(setRun).catch(() => null)
      }
    })
  }, [id])

  useEffect(() => {
    setLoading(true)
    refresh().catch((e) => setError(e.message)).finally(() => setLoading(false))
  }, [refresh])

  // Poll run while in-flight
  useEffect(() => {
    if (!run || run.status === 'COMPLETED' || run.status === 'FAILED') return
    const timer = setInterval(() => {
      agentApi.getRun(id, run.id).then((r) => {
        setRun(r)
        if (r.status === 'COMPLETED' || r.status === 'FAILED') {
          clearInterval(timer)
          refresh().catch(() => null)
        }
      })
    }, 2000)
    return () => clearInterval(timer)
  }, [run, id, refresh])

  const handleTriggerAgent = async () => {
    if (!ticket) return
    setTriggering(true)
    try {
      const newRun = await agentApi.triggerRun(id)
      setRun(newRun)
      await refresh()
    } catch (e) {
      setError(e instanceof Error ? e.message : 'Agent 运行失败')
    } finally {
      setTriggering(false)
    }
  }

  const handleReviewSubmit = async () => {
    if (!reviewAction || !ticket) return
    setSubmittingReview(true)
    setReviewError(null)
    const latestDraft = reviewTrace?.latest_draft
    try {
      await reviewApi.submit(id, {
        action: reviewAction,
        draft_id: latestDraft?.id ?? '',
        version: ticket.version,
        // On approve: send editedReply if the operator typed something; otherwise the
        // backend will auto-fill from the draft.  Pass the empty string explicitly so
        // the server can distinguish "edited" (non-empty) from "as-is" (omitted/empty).
        ...(reviewAction === 'approve' ? { final_reply: editedReply || undefined } : {}),
        ...(reviewAction === 'reject' ? {
          reject_reason:  reviewNote,
          resume_from:    rejectResume,
          operator_hint:  operatorHint || undefined,
        } : {}),
        ...(reviewAction === 'escalate' ? { escalate_reason: reviewNote } : {}),
      })
      setReviewAction(null)
      setReviewNote('')
      setRejectResume('draft_response')
      setOperatorHint('')
      setEditedReply('')
      await refresh()
    } catch (e) {
      setReviewError(e instanceof Error ? e.message : '审核失败')
    } finally {
      setSubmittingReview(false)
    }
  }

  if (loading) {
    return (
      <div className="flex flex-col gap-4 h-full">
        <div className="flex items-center gap-3">
          <div className="skeleton h-4 w-20 rounded" />
          <div className="skeleton h-6 w-48 rounded" />
          <div className="skeleton h-5 w-24 rounded-full" />
        </div>
        <div className="grid grid-cols-[260px_1fr_280px] gap-4 flex-1">
          <div className="panel p-4 space-y-2">
            {[0,1,2,3,4,5].map(i => <div key={i} className="skeleton h-8 rounded" />)}
          </div>
          <div className="panel" />
          <div className="panel" />
        </div>
      </div>
    )
  }

  if (error || !ticket) {
    return (
      <div className="flex flex-col items-center justify-center h-64 gap-3">
        <p className="text-sm" style={{ color: 'hsl(var(--danger))' }}>{error ?? '工单不存在'}</p>
        <Link href="/console/tickets" className="text-sm text-brand hover:underline">← 返回队列</Link>
      </div>
    )
  }

  const canTrigger = ['OPEN', 'PENDING_REVIEW'].includes(ticket.status)
  const canReview  = ['PENDING_REVIEW', 'AUTO_DRAFT'].includes(ticket.status)
  // Use the top-level fields returned by GET /traces/{id} (populated from AGENT_RUN_COMPLETED audit event)
  const riskFlags   = trace?.risk_flags ?? []
  const policyFlags = trace?.policy_flags ?? []
  const hitlReason  = trace?.hitl_reason ?? null

  const latestDraft = reviewTrace?.latest_draft

  const TABS: { id: Tab; label: string }[] = [
    { id: 'thread', label: '工单详情' },
    { id: 'draft', label: '草稿' + (latestDraft ? ' ✓' : '') },
    { id: 'evidence', label: '证据' },
    { id: 'timeline', label: '时间线' },
  ]

  return (
    <div className="flex flex-col h-full gap-4">

      {/* ── Header ─────────────────────────────────────────────────── */}
      <div className="flex items-center gap-2.5 flex-wrap">
        <Link href="/console/tickets" className="text-xs text-text-disabled hover:text-brand transition-colors">← 队列</Link>
        <span className="text-text-disabled text-xs">/</span>
        <h1 className="text-base font-semibold text-text-primary">
          <span className="font-mono text-text-muted text-sm">#{ticket.id.slice(0, 8)}</span>
          <span className="ml-2 text-text-primary">{ticket.subject}</span>
        </h1>
        <span className={statusBadgeClass(ticket.status)}>
          {ticket.status.replace(/_/g, ' ')}
        </span>
        {ticket.priority && (
          <span className="badge" style={priorityInlineStyle(ticket.priority)}>
            {ticket.priority}
          </span>
        )}
        {riskFlags.length > 0 && (
          <span className="flex items-center gap-1.5 flex-wrap">
            <RiskFlags flags={riskFlags} />
          </span>
        )}
        {policyFlags.length > 0 && (
          <span className="flex items-center gap-1.5 flex-wrap">
            {policyFlags.map((f) => (
              <span key={f} className="badge" style={{
                background: 'hsl(var(--danger) / 0.1)',
                color: 'hsl(var(--danger))',
                fontSize: '0.65rem',
              }}>⛔ {f.replace(/_/g, ' ')}</span>
            ))}
          </span>
        )}
        {hitlReason && (
          <span className="text-xs px-2 py-0.5 rounded" style={{
            background: 'hsl(var(--warning) / 0.12)',
            color: 'hsl(var(--warning))',
          }}>HITL: {hitlReason.replace(/_/g, ' ')}</span>
        )}
      </div>

      {/* ── Main 3-panel layout ────────────────────────────────────── */}
      <div className="grid grid-cols-[260px_1fr_280px] gap-4 flex-1 min-h-0">

        {/* ─ Left: ticket metadata ────────────────────────────────── */}
        <div className="panel overflow-auto flex flex-col">
          {/* Meta section */}
          <div className="p-4">
            <InforRowGroup ticket={ticket} run={run} />
          </div>
        </div>

        {/* ─ Centre: tabbed content ───────────────────────────────── */}
        <div className="panel flex flex-col min-h-0">
          {/* Tab bar */}
          <div className="tab-bar">
            {TABS.map((t) => (
              <button
                key={t.id}
                onClick={() => setActiveTab(t.id)}
                className={`tab-item ${activeTab === t.id ? 'tab-item-active' : ''}`}
              >
                {t.label}
              </button>
            ))}
          </div>

          <div className="flex-1 overflow-auto p-4">

            {/* Thread */}
            {activeTab === 'thread' && (
              <div className="flex flex-col gap-3">
                {messages.length === 0 && (
                  <div className="empty-state">
                    <p className="text-sm text-text-muted">暂无消息</p>
                    <p className="text-xs text-text-disabled">创建消息或触发 Agent</p>
                  </div>
                )}
                {messages.map((msg) => (
                  <div
                    key={msg.id}
                    className={`rounded-lg p-3 max-w-[85%] ${
                      msg.direction === 'inbound' ? 'self-start' : 'self-end'
                    }`}
                    style={msg.direction === 'inbound' ? {
                      background: 'hsl(var(--surface-1))',
                      border: '1px solid hsl(var(--border))',
                    } : {
                      background: 'hsl(var(--brand) / 0.1)',
                      border: '1px solid hsl(var(--brand) / 0.2)',
                    }}
                  >
                    <div className="flex items-center justify-between gap-2 mb-1.5">
                      <span className="text-xs font-medium text-text-secondary">{msg.sender}</span>
                      <span className="text-xs text-text-disabled">{new Date(msg.sent_at).toLocaleTimeString()}</span>
                    </div>
                    <p className="text-sm text-text-primary whitespace-pre-wrap leading-relaxed">{msg.body}</p>
                    {msg.draft_id && (
                      <p className="text-xs text-text-disabled mt-1.5">❆ Agent 草稿</p>
                    )}
                  </div>
                ))}
              </div>
            )}

            {/* Draft review */}
            {activeTab === 'draft' && (
              <div className="flex flex-col gap-4">
                {!latestDraft ? (
                  <p className="text-sm text-text-muted">尚无草稿。请先触发 Agent。</p>
                ) : (
                  <>
                    <div className="flex items-center gap-2">
                      <span className="section-label">草稿</span>
                      <span className="badge" style={{
                        background: 'hsl(var(--info) / 0.12)',
                        color: 'hsl(var(--info))'
                      }}>{latestDraft.draft_type}</span>
                      <span className="text-xs text-text-disabled">{latestDraft.char_count} chars</span>
                    </div>
                    <div className="bg-surface-2 rounded-lg p-4 text-sm text-text-primary whitespace-pre-wrap leading-relaxed border border-surface-3">
                      {latestDraft.content}
                    </div>

                    {/* Citation labels inline */}
                    {(() => {
                      try {
                        const cits = JSON.parse(latestDraft.citations ?? '[]')
                        return cits.length > 0 ? (
                          <div className="flex items-center gap-2 flex-wrap">
                            <span className="text-xs text-text-muted">来源：</span>
                            {cits.map((c: { citation_label: string; source: string }) => (
                              <span key={c.citation_label} className="text-xs px-2 py-0.5 bg-brand/10 text-brand rounded font-mono">
                                [{c.citation_label}] {c.source}
                              </span>
                            ))}
                          </div>
                        ) : null
                      } catch { return null }
                    })()}

                    {/* Review history */}
                    {(reviewTrace?.reviews ?? []).length > 0 && (
                      <div>
                        <p className="section-label mb-2">审核历史</p>
                        <div className="space-y-0">
                        {(reviewTrace?.reviews ?? []).map((r) => (
                          <div key={r.id} className="flex items-start gap-3 py-2.5 border-b last:border-0"
                            style={{ borderColor: 'hsl(var(--border))' }}>
                            <span className="badge flex-shrink-0" style={{
                              background: r.action === 'approve' ? 'hsl(var(--success) / 0.12)' :
                                          r.action === 'escalate' ? 'hsl(var(--danger) / 0.12)' :
                                          'hsl(var(--warning) / 0.12)',
                              color: r.action === 'approve' ? 'hsl(var(--success))' :
                                     r.action === 'escalate' ? 'hsl(var(--danger))' :
                                     'hsl(var(--warning))'
                            }}>{r.action}</span>
                            <div className="min-w-0 flex-1">
                              <p className="text-xs text-text-secondary">{r.reviewer_actor}</p>
                              {r.reject_reason && <p className="text-xs text-text-muted mt-0.5">{r.reject_reason}</p>}
                              {r.resume_from && (
                                <p className="text-xs mt-0.5" style={{ color: 'hsl(var(--brand))' }}>
                                  恢复：{r.resume_from.replace(/_/g, ' ')}
                                </p>
                              )}
                              {r.operator_hint && (
                                <p className="text-xs text-text-muted italic mt-0.5">&ldquo;{r.operator_hint}&rdquo;</p>
                              )}
                              {r.escalate_reason && <p className="text-xs text-text-muted mt-0.5">{r.escalate_reason}</p>}
                              {r.reviewed_at && <p className="text-xs text-text-disabled mt-0.5">{new Date(r.reviewed_at).toLocaleString()}</p>}
                            </div>
                          </div>
                        ))}
                        </div>
                      </div>
                    )}
                  </>
                )}
              </div>
            )}

            {/* Evidence / Citations */}
            {activeTab === 'evidence' && (
              <div className="flex flex-col gap-3">
                <p className="text-xs text-text-muted uppercase tracking-wide">检索证据</p>
                {!latestDraft ? (
                  <p className="text-sm text-text-muted">暂无证据。</p>
                ) : (
                  <CitationPreview citations={latestDraft.citations} />
                )}
              </div>
            )}

            {/* Timeline */}
            {activeTab === 'timeline' && (
              <div className="flex flex-col gap-2">
                <p className="text-xs text-text-muted uppercase tracking-wide mb-2">流水线时间轴</p>
                <TimelinePanel trace={trace} />
              </div>
            )}
          </div>
        </div>

        {/* ─ Right: actions panel ─────────────────────────────────── */}
        <div className="panel p-4 overflow-auto flex flex-col gap-4">
          <p className="text-xs text-text-muted uppercase tracking-wide">操作</p>

          {/* Trigger agent */}
          <div>
            <button
              onClick={handleTriggerAgent}
              disabled={!canTrigger || triggering}
              className="w-full btn-primary text-sm py-2 disabled:opacity-40"
            >
              {triggering ? '启动中…' : '触发 Agent'}
            </button>
            {!canTrigger && (
              <p className="text-xs text-text-muted mt-1 text-center">
                在 OPEN 或 PENDING_REVIEW 状态下可用
              </p>
            )}
          </div>

          {/* Review actions */}
          {canReview && latestDraft && (
            <div className="border-t pt-4 flex flex-col gap-2.5" style={{ borderColor: 'hsl(var(--border))' }}>
              <p className="section-label">审核决策</p>

              {reviewError && (
                <p className="text-xs px-2 py-1.5 rounded" style={{
                  background: 'hsl(var(--danger) / 0.1)',
                  color: 'hsl(var(--danger))'
                }}>{reviewError}</p>
              )}

              {reviewAction === 'approve' && (
                <>
                  <p className="text-xs text-text-muted">编辑回复（可选）：</p>
                  <textarea
                    className="input w-full text-xs resize-none"
                    rows={5}
                    placeholder="留空则使用原草稿…"
                    value={editedReply}
                    onChange={(e) => setEditedReply(e.target.value)}
                  />
                </>
              )}

              {(reviewAction === 'reject' || reviewAction === 'escalate') && (
                <>
                  <textarea
                    className="input w-full text-xs resize-none"
                    rows={3}
                    placeholder={reviewAction === 'reject' ? '拒绝原因…' : '升级原因（必填）…'}
                    value={reviewNote}
                    onChange={(e) => setReviewNote(e.target.value)}
                  />
                  {reviewAction === 'reject' && (
                    <>
                      <div>
                        <p className="text-xs text-text-muted mb-1">恢复策略：</p>
                        <select
                          className="input w-full text-xs"
                          value={rejectResume}
                          onChange={(e) => setRejectResume(e.target.value as ResumeStrategy)}
                        >
                          <option value="draft_response">仅重新起草（复用证据）</option>
                          <option value="rewrite_query_if_needed">重写查询后重新起草</option>
                          <option value="retrieve_knowledge">全新检索 + 重新起草</option>
                        </select>
                      </div>
                      <textarea
                        className="input w-full text-xs resize-none"
                        rows={2}
                        placeholder="下次运行的运营提示（可选）…"
                        value={operatorHint}
                        onChange={(e) => setOperatorHint(e.target.value)}
                      />
                    </>
                  )}
                </>
              )}

              {reviewAction ? (
                <div className="flex gap-2">
                  <button
                    onClick={handleReviewSubmit}
                    disabled={submittingReview || (reviewAction === 'escalate' && !reviewNote)}
                    className={`flex-1 text-xs py-2 rounded-md font-medium transition-colors disabled:opacity-40 capitalize ${
                      reviewAction === 'approve' ? 'btn-success' :
                      reviewAction === 'escalate' ? 'btn-danger' : 'btn-warning'
                    }`}
                  >
                    {submittingReview ? '提交中…' : `确认${reviewAction === 'approve' ? '审核' : reviewAction === 'reject' ? '驳回' : '升级'}`}
                  </button>
                  <button
                    onClick={() => { setReviewAction(null); setReviewNote(''); setEditedReply(''); setRejectResume('draft_response'); setOperatorHint('') }}
                    className="flex-1 btn-ghost text-xs py-2"
                  >
                    取消
                  </button>
                </div>
              ) : (
                <div className="flex flex-col gap-1.5">
                  <button
                    onClick={() => setReviewAction('approve')}
                    className="w-full btn-success text-xs py-2"
                  >
                    ✓ 审核通过
                  </button>
                  <button
                    onClick={() => setReviewAction('reject')}
                    className="w-full btn-warning text-xs py-2"
                  >
                    ↩ 驳回并修改
                  </button>
                  <button
                    onClick={() => setReviewAction('escalate')}
                    className="w-full btn-danger text-xs py-2"
                  >
                    ⚠ 升级
                  </button>
                </div>
              )}
            </div>
          )}

          {canReview && !latestDraft && (
            <p className="text-xs text-text-muted text-center border-t pt-4" style={{ borderColor: 'hsl(var(--border))' }}>
              请先触发 Agent 生成草稿。
            </p>
          )}

          {/* Metadata footer */}
          <div className="mt-auto border-t pt-3 text-xs text-text-disabled space-y-0.5" style={{ borderColor: 'hsl(var(--border))' }}>
            <p>v{ticket.version}</p>
            {ticket.current_run_id && (
              <p className="font-mono truncate">run:{ticket.current_run_id.slice(0, 12)}…</p>
            )}
          </div>
        </div>
      </div>
    </div>
  )
}
