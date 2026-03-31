'use client'

import { useEffect, useState } from 'react'
import Link from 'next/link'
import { AlertTriangle, Clock, TrendingUp, CheckCircle, ArrowRight } from 'lucide-react'
import { ticketApi, type Ticket, type TicketStatus } from '@/lib/api'

// ── Helpers ───────────────────────────────────────────────

const STATUS_LABEL: Record<TicketStatus, string> = {
  OPEN:           '待处理',
  CLASSIFYING:    '分类中',
  PENDING_REVIEW: '待审核',
  AUTO_DRAFT:     '自动起草',
  APPROVED:       '已通过',
  RESOLVED:       '已解决',
  ESCALATED:      '已升级',
}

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

function priorityClass(p?: string | null): string {
  if (!p) return 'text-text-disabled'
  return { URGENT: 'priority-urgent', HIGH: 'priority-high', MEDIUM: 'priority-medium', LOW: 'priority-low' }[p] ?? 'text-text-muted'
}

function timeAgo(iso: string): string {
  const diff = Date.now() - new Date(iso).getTime()
  const m = Math.floor(diff / 60000)
  if (m < 1) return '刚刚'
  if (m < 60) return `${m}分钟前`
  const h = Math.floor(m / 60)
  if (h < 24) return `${h}小时前`
  return `${Math.floor(h / 24)}天前`
}

// ── Sub-components ────────────────────────────────────────

function MetricCard({
  label, value, sub, accent, icon: Icon,
}: {
  label: string
  value: string | number
  sub?: string
  accent?: 'danger' | 'warning' | 'success' | 'brand'
  icon?: React.ElementType
}) {
  const accentHsl = {
    danger:  'hsl(0 64% 52%)',
    warning: 'hsl(42 80% 52%)',
    success: 'hsl(142 48% 42%)',
    brand:   'hsl(223 72% 56%)',
  }[accent ?? 'brand']

  return (
    /* Bauhaus: top-edge coloured accent stripe instead of rounded icon bg */
    <div
      className="metric-card"
      style={{ borderTop: `3px solid ${accentHsl}` }}
    >
      <p className="metric-card-label">{label}</p>
      <p className="metric-card-value" style={{ color: accentHsl }}>{value}</p>
      {sub && <p className="metric-card-sub">{sub}</p>}
      {/* Square icon mark bottom-right — geometric decoration */}
      {Icon && (
        <div style={{
          position: 'absolute', bottom: '16px', right: '16px',
          width: '28px', height: '28px', borderRadius: '0',
          background: `${accentHsl.replace(')', ' / 0.10)')}`,
          display: 'flex', alignItems: 'center', justifyContent: 'center',
          opacity: 0.7,
        }}>
          <Icon style={{ width: '14px', height: '14px', color: accentHsl }} />
        </div>
      )}
    </div>
  )
}

function NeedsAttentionRow({ ticket }: { ticket: Ticket }) {
  return (
    <Link
      href={`/console/tickets/${ticket.id}`}
      className="flex items-center gap-3 px-4 py-2.5 hover:bg-surface-hover transition-colors group"
    >
      {/* Bauhaus: square status mark */}
      <div
        style={{
          width: '6px', height: '6px', borderRadius: '0', flexShrink: 0,
          background: ticket.status === 'ESCALATED' ? 'hsl(var(--danger))' : 'hsl(var(--warning))',
        }}
      />
      <div className="flex-1 min-w-0">
        <p className="text-sm text-text-primary truncate group-hover:text-brand transition-colors">
          {ticket.subject}
        </p>
        <p className="text-xs text-text-muted">{ticket.customer_email}</p>
      </div>
      <div className="flex items-center gap-2 flex-shrink-0">
        <span className={statusBadgeClass(ticket.status)}>{STATUS_LABEL[ticket.status]}</span>
        <span className="text-xs text-text-disabled">{timeAgo(ticket.created_at)}</span>
      </div>
      <ArrowRight className="h-3.5 w-3.5 text-text-disabled group-hover:text-brand transition-colors" />
    </Link>
  )
}

// ── Skeleton loaders ─────────────────────────────────────

function SkeletonCard() {
  return (
    <div className="metric-card flex items-start gap-3">
      <div className="skeleton w-8 h-8 rounded-lg flex-shrink-0" />
      <div className="flex-1 space-y-2">
        <div className="skeleton h-3 w-20 rounded" />
        <div className="skeleton h-7 w-12 rounded" />
        <div className="skeleton h-2.5 w-24 rounded" />
      </div>
    </div>
  )
}

function SkeletonRow() {
  return (
    <div className="flex items-center gap-3 px-4 py-2.5">
      <div className="skeleton w-1.5 h-1.5 rounded-full" />
      <div className="flex-1 space-y-1.5">
        <div className="skeleton h-3.5 w-3/4 rounded" />
        <div className="skeleton h-2.5 w-1/2 rounded" />
      </div>
      <div className="skeleton h-5 w-20 rounded" />
    </div>
  )
}

// ── Page ──────────────────────────────────────────────────

export default function DashboardPage() {
  const [tickets, setTickets] = useState<Ticket[]>([])
  const [total, setTotal] = useState(0)
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState<string | null>(null)

  useEffect(() => {
    ticketApi.list({ limit: 100 })
      .then((res) => { setTickets(res.items); setTotal(res.total) })
      .catch((e) => setError(e.message))
      .finally(() => setLoading(false))
  }, [])

  const count = (status: TicketStatus) => tickets.filter((t) => t.status === status).length
  const pendingCount   = count('PENDING_REVIEW')
  const escalatedCount = count('ESCALATED')
  const openCount      = count('OPEN')
  const resolvedCount  = count('RESOLVED')

  const hitlRate = total > 0 ? ((pendingCount / total) * 100).toFixed(0) + '%' : '—'

  // Tickets needing human attention — escalated first, then pending review
  const needsAttention = [
    ...tickets.filter((t) => t.status === 'ESCALATED'),
    ...tickets.filter((t) => t.status === 'PENDING_REVIEW'),
  ].slice(0, 8)

  // Recent resolved / approved
  const recentResolved = tickets
    .filter((t) => ['RESOLVED', 'APPROVED'].includes(t.status))
    .slice(0, 8)

  return (
    <div className="flex flex-col gap-6">

      {/* Page header */}
      <div className="flex items-center justify-between">
        <div>
          <h1 className="text-lg font-semibold text-text-primary">运营总览</h1>
          <p className="text-sm text-text-muted mt-0.5">
            {loading ? '加载中…' : `共 ${total} 条工单`}
          </p>
        </div>
        <Link href="/console/tickets" className="btn-ghost text-sm flex items-center gap-1.5">
          查看队列 <ArrowRight className="h-3.5 w-3.5" />
        </Link>
      </div>

      {/* Metric cards */}
      <div className="grid grid-cols-4 gap-4">
        {loading ? (
          <>
            <SkeletonCard /><SkeletonCard /><SkeletonCard /><SkeletonCard />
          </>
        ) : (
          <>
            <MetricCard
              icon={AlertTriangle}
              label="待审核"
              value={pendingCount}
              sub="等待运营人员处理"
              accent="warning"
            />
            <MetricCard
              icon={TrendingUp}
              label="已升级"
              value={escalatedCount}
              sub={escalatedCount > 0 ? '需立即处理' : '队列已清空'}
              accent={escalatedCount > 0 ? 'danger' : 'success'}
            />
            <MetricCard
              icon={Clock}
              label="待处理"
              value={openCount}
              sub="尚未处理"
              accent="brand"
            />
            <MetricCard
              icon={CheckCircle}
              label="已解决"
              value={resolvedCount}
              sub={`人工介入率：${hitlRate}`}
              accent="success"
            />
          </>
        )}
      </div>

      {error && (
        <div className="panel px-4 py-3 flex items-center gap-2 text-sm"
          style={{ borderColor: 'hsl(var(--danger) / 0.3)', background: 'hsl(var(--danger) / 0.06)' }}>
          <AlertTriangle className="h-4 w-4 text-danger flex-shrink-0" />
          <span className="text-danger">加载失败：{error}</span>
        </div>
      )}

      <div className="grid grid-cols-[1fr_1fr] gap-4">

        {/* Needs attention */}
        <div className="panel overflow-hidden">
          <div className="panel-header">
            <div className="flex items-center gap-2">
              <span className="panel-header-title">需处理</span>
              {!loading && needsAttention.length > 0 && (
                <span className="badge" style={{ background: 'hsl(var(--danger) / 0.12)', color: 'hsl(var(--danger))' }}>
                  {needsAttention.length}
                </span>
              )}
            </div>
            <Link href="/console/tickets?status=PENDING_REVIEW" className="text-xs text-brand hover:underline">
              查看全部 →
            </Link>
          </div>
          {loading ? (
            <div className="divide-y" style={{ borderColor: 'hsl(var(--border))' }}>
              {[0,1,2,3].map(i => <SkeletonRow key={i} />)}
            </div>
          ) : needsAttention.length === 0 ? (
            <div className="empty-state py-10">
              <div className="empty-state-icon"><CheckCircle className="h-5 w-5" /></div>
              <p className="text-sm text-text-muted">队列已清空</p>
            </div>
          ) : (
            <div className="divide-y" style={{ borderColor: 'hsl(var(--border))' }}>
              {needsAttention.map((t) => <NeedsAttentionRow key={t.id} ticket={t} />)}
            </div>
          )}
        </div>

        {/* Recent activity */}
        <div className="panel overflow-hidden">
          <div className="panel-header">
            <span className="panel-header-title">近期动态</span>
            <Link href="/console/tickets" className="text-xs text-brand hover:underline">
              全部工单 →
            </Link>
          </div>
          {loading ? (
            <div className="divide-y" style={{ borderColor: 'hsl(var(--border))' }}>
              {[0,1,2,3].map(i => <SkeletonRow key={i} />)}
            </div>
          ) : recentResolved.length === 0 ? (
            <div className="empty-state py-10">
              <p className="text-sm text-text-muted">暂无已解决工单</p>
            </div>
          ) : (
            <div className="divide-y" style={{ borderColor: 'hsl(var(--border))' }}>
              {recentResolved.map((t) => (
                <Link
                  key={t.id}
                  href={`/console/tickets/${t.id}`}
                  className="flex items-center gap-3 px-4 py-2.5 hover:bg-surface-hover transition-colors group"
                >
                  <div className="flex-1 min-w-0">
                    <p className="text-sm text-text-primary truncate group-hover:text-brand transition-colors">
                      {t.subject}
                    </p>
                    <p className="text-xs text-text-muted mt-0.5">
                      {t.category ?? '未分类'} · {timeAgo(t.created_at)}
                    </p>
                  </div>
                  <span className={statusBadgeClass(t.status)}>{STATUS_LABEL[t.status]}</span>
                </Link>
              ))}
            </div>
          )}
        </div>
      </div>

      {/* Status breakdown */}
      <div className="panel overflow-hidden">
        <div className="panel-header">
          <span className="panel-header-title">状态分布</span>
          <span className="text-xs text-text-muted">共 {total} 条</span>
        </div>
        <div className="px-4 py-3 grid grid-cols-7 gap-2">
          {(Object.entries(STATUS_LABEL) as [TicketStatus, string][]).map(([status, label]) => {
            const n = count(status)
            const pct = total > 0 ? (n / total) * 100 : 0
            return (
              <Link
                key={status}
                href={`/console/tickets?status=${status}`}
                className="flex flex-col items-center gap-1 p-2 rounded-lg transition-colors hover:bg-surface-hover text-center"
              >
                <span className={`badge badge-${status.toLowerCase().replace('_', '-')}`}>{label}</span>
                <span className="text-lg font-semibold text-text-primary" style={{ fontVariantNumeric: 'tabular-nums' }}>
                  {loading ? '—' : n}
                </span>
                <span className="text-xs text-text-disabled">{loading ? '' : pct.toFixed(0) + '%'}</span>
              </Link>
            )
          })}
        </div>
      </div>

    </div>
  )
}
