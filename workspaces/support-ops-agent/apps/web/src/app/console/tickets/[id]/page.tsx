'use client'

import React, { useEffect, useState, useCallback, useMemo } from 'react'
import Link from 'next/link'
import {
  ticketApi, agentApi, messageApi, reviewApi, traceApi,
  type Ticket, type AgentRun, type Message, type TicketStatus,
  type TraceResponse, type ReviewTrace,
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
      <p className="section-label mb-1.5">Agent Run</p>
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
      <InfoRow label="Subject" value={<span className="font-medium">{ticket.subject}</span>} />
      <InfoRow label="Customer" value={ticket.customer_email} />
      <InfoRow label="Channel" value={ticket.source_channel} />
      <InfoRow label="Category" value={ticket.category} />
      <InfoRow label="Sub-category" value={ticket.sub_category} />
      <InfoRow
        label="Confidence"
        value={ticket.confidence != null ? <ConfidenceBar value={ticket.confidence} /> : null}
      />
      <InfoRow label="Created" value={new Date(ticket.created_at).toLocaleString()} />
      {ticket.escalation_reason && (
        <InfoRow label="Escalation reason" value={ticket.escalation_reason} />
      )}
      {ticket.escalated_to && (
        <InfoRow label="Escalated to" value={ticket.escalated_to} />
      )}

      <div className="mt-3 pt-3" style={{ borderTop: '1px solid hsl(var(--border))' }}>
        <p className="section-label mb-1.5">Original Message</p>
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
      <p className="text-sm text-text-muted">No evidence retrieved</p>
      <p className="text-xs text-text-disabled mt-1">Evidence appears after agent runs retrieval</p>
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

function TimelinePanel({ trace }: { trace: TraceResponse | null }) {
  if (!trace) return (
    <div className="empty-state py-8">
      <p className="text-sm text-text-muted">No timeline yet</p>
      <p className="text-xs text-text-disabled mt-1">Trigger an agent run to see the pipeline trace</p>
    </div>
  )

  const events = trace.timeline
  return (
    <div className="space-y-0">
      {events.map((ev, i) => {
        const isAudit = ev.type === 'audit'
        const isError = !!ev.error
        const dotColor = isError ? 'hsl(var(--danger))' : isAudit ? 'hsl(var(--warning))' : 'hsl(var(--brand))'
        return (
          <div key={i} className="flex gap-3">
            <div className="flex flex-col items-center w-4 flex-shrink-0">
              <div className="w-2 h-2 rounded-full mt-2 flex-shrink-0" style={{ background: dotColor }} />
              {i < events.length - 1 && (
                <div className="w-px flex-1 mt-0.5" style={{ background: 'hsl(var(--border))' }} />
              )}
            </div>
            <div className="pb-3 min-w-0 flex-1">
              <div className="flex items-baseline gap-2 flex-wrap">
                <span className="text-xs font-medium text-text-primary">
                  {isAudit ? (ev.action ?? '').replace(/_/g, ' ') : ev.node_name}
                </span>
                {ev.type === 'agent_step' && ev.duration_ms != null && (
                  <span className="text-2xs font-mono" style={{ color: 'hsl(var(--text-disabled))' }}>{ev.duration_ms}ms</span>
                )}
              </div>
              {ev.actor && <p className="text-xs text-text-disabled mt-0.5">{ev.actor}</p>}
              {ev.error && (
                <p className="text-xs mt-0.5" style={{ color: 'hsl(var(--danger))' }}>{ev.error}</p>
              )}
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

export default function TicketDetailPage({ params }: { params: { id: string } }) {
  const { id } = params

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
  const [reviewNote, setReviewNote] = useState(''
  )
  const [editedReply, setEditedReply] = useState(''
  )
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
      setError(e instanceof Error ? e.message : 'Failed to trigger agent')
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
        ...(reviewAction === 'reject' ? { reject_reason: reviewNote } : {}),
        ...(reviewAction === 'escalate' ? { escalate_reason: reviewNote } : {}),
      })
      setReviewAction(null)
      setReviewNote('')
      setEditedReply('')
      await refresh()
    } catch (e) {
      setReviewError(e instanceof Error ? e.message : 'Review failed')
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
        <p className="text-sm" style={{ color: 'hsl(var(--danger))' }}>{error ?? 'Ticket not found'}</p>
        <Link href="/console/tickets" className="text-sm text-brand hover:underline">← Back to queue</Link>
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
    { id: 'thread', label: 'Thread' },
    { id: 'draft', label: 'Draft' + (latestDraft ? ' ✓' : '') },
    { id: 'evidence', label: 'Evidence' },
    { id: 'timeline', label: 'Timeline' },
  ]

  return (
    <div className="flex flex-col h-full gap-4">

      {/* ── Header ─────────────────────────────────────────────────── */}
      <div className="flex items-center gap-2.5 flex-wrap">
        <Link href="/console/tickets" className="text-xs text-text-disabled hover:text-brand transition-colors">← Queue</Link>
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
                    <p className="text-sm text-text-muted">No messages yet</p>
                    <p className="text-xs text-text-disabled">Create a message or trigger the agent</p>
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
                      <p className="text-xs text-text-disabled mt-1.5">✦ Agent draft</p>
                    )}
                  </div>
                ))}
              </div>
            )}

            {/* Draft review */}
            {activeTab === 'draft' && (
              <div className="flex flex-col gap-4">
                {!latestDraft ? (
                  <p className="text-sm text-text-muted">No draft yet. Trigger the agent first.</p>
                ) : (
                  <>
                    <div className="flex items-center gap-2">
                      <span className="section-label">Draft</span>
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
                            <span className="text-xs text-text-muted">Sources:</span>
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
                        <p className="section-label mb-2">Review History</p>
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
                <p className="text-xs text-text-muted uppercase tracking-wide">Retrieved Evidence</p>
                {!latestDraft ? (
                  <p className="text-sm text-text-muted">No evidence yet.</p>
                ) : (
                  <CitationPreview citations={latestDraft.citations} />
                )}
              </div>
            )}

            {/* Timeline */}
            {activeTab === 'timeline' && (
              <div className="flex flex-col gap-2">
                <p className="text-xs text-text-muted uppercase tracking-wide mb-2">Pipeline Timeline</p>
                <TimelinePanel trace={trace} />
              </div>
            )}
          </div>
        </div>

        {/* ─ Right: actions panel ─────────────────────────────────── */}
        <div className="panel p-4 overflow-auto flex flex-col gap-4">
          <p className="text-xs text-text-muted uppercase tracking-wide">Actions</p>

          {/* Trigger agent */}
          <div>
            <button
              onClick={handleTriggerAgent}
              disabled={!canTrigger || triggering}
              className="w-full btn-primary text-sm py-2 disabled:opacity-40"
            >
              {triggering ? 'Starting…' : 'Trigger Agent'}
            </button>
            {!canTrigger && (
              <p className="text-xs text-text-muted mt-1 text-center">
                Available in OPEN or PENDING_REVIEW
              </p>
            )}
          </div>

          {/* Review actions */}
          {canReview && latestDraft && (
            <div className="border-t pt-4 flex flex-col gap-2.5" style={{ borderColor: 'hsl(var(--border))' }}>
              <p className="section-label">Review Decision</p>

              {reviewError && (
                <p className="text-xs px-2 py-1.5 rounded" style={{
                  background: 'hsl(var(--danger) / 0.1)',
                  color: 'hsl(var(--danger))'
                }}>{reviewError}</p>
              )}

              {reviewAction === 'approve' && (
                <>
                  <p className="text-xs text-text-muted">Edit reply (optional):</p>
                  <textarea
                    className="input w-full text-xs resize-none"
                    rows={5}
                    placeholder="Leave blank to use draft as-is…"
                    value={editedReply}
                    onChange={(e) => setEditedReply(e.target.value)}
                  />
                </>
              )}

              {(reviewAction === 'reject' || reviewAction === 'escalate') && (
                <textarea
                  className="input w-full text-xs resize-none"
                  rows={3}
                  placeholder={reviewAction === 'reject' ? 'Rejection reason…' : 'Escalation reason (required)…'}
                  value={reviewNote}
                  onChange={(e) => setReviewNote(e.target.value)}
                />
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
                    {submittingReview ? 'Submitting…' : `Confirm ${reviewAction}`}
                  </button>
                  <button
                    onClick={() => { setReviewAction(null); setReviewNote(''); setEditedReply('') }}
                    className="flex-1 btn-ghost text-xs py-2"
                  >
                    Cancel
                  </button>
                </div>
              ) : (
                <div className="flex flex-col gap-1.5">
                  <button
                    onClick={() => setReviewAction('approve')}
                    className="w-full btn-success text-xs py-2"
                  >
                    ✓ Approve
                  </button>
                  <button
                    onClick={() => setReviewAction('reject')}
                    className="w-full btn-warning text-xs py-2"
                  >
                    ↩ Reject &amp; Revise
                  </button>
                  <button
                    onClick={() => setReviewAction('escalate')}
                    className="w-full btn-danger text-xs py-2"
                  >
                    ⚠ Escalate
                  </button>
                </div>
              )}
            </div>
          )}

          {canReview && !latestDraft && (
            <p className="text-xs text-text-muted text-center border-t pt-4" style={{ borderColor: 'hsl(var(--border))' }}>
              Trigger agent to generate a draft before reviewing.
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
