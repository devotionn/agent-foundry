'use client'

import { useEffect, useState, useCallback } from 'react'
import Link from 'next/link'
import { Search, Filter, AlertTriangle, Inbox } from 'lucide-react'
import { ticketApi, type Ticket, type TicketStatus } from '@/lib/api'

// ── Constants ─────────────────────────────────────────────

const STATUS_OPTIONS: { value: TicketStatus | ''; label: string }[] = [
  { value: '',               label: 'All' },
  { value: 'OPEN',           label: 'Open' },
  { value: 'CLASSIFYING',    label: 'Classifying' },
  { value: 'PENDING_REVIEW', label: 'Pending Review' },
  { value: 'AUTO_DRAFT',     label: 'Auto Draft' },
  { value: 'APPROVED',       label: 'Approved' },
  { value: 'ESCALATED',      label: 'Escalated' },
  { value: 'RESOLVED',       label: 'Resolved' },
]

// ── Helpers ───────────────────────────────────────────────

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

function priorityBorderClass(p?: string | null): string {
  return {
    URGENT: 'row-priority-urgent',
    HIGH:   'row-priority-high',
    MEDIUM: 'row-priority-medium',
    LOW:    'row-priority-low',
  }[p ?? ''] ?? ''
}

function priorityTextClass(p?: string | null): string {
  return {
    URGENT: 'priority-urgent',
    HIGH:   'priority-high',
    MEDIUM: 'priority-medium',
    LOW:    'priority-low',
  }[p ?? ''] ?? 'text-text-disabled'
}

function timeAgo(iso: string): string {
  const diff = Date.now() - new Date(iso).getTime()
  const m = Math.floor(diff / 60000)
  if (m < 1)  return 'just now'
  if (m < 60) return `${m}m ago`
  const h = Math.floor(m / 60)
  if (h < 24) return `${h}h ago`
  return `${Math.floor(h / 24)}d ago`
}

// ── Skeleton ──────────────────────────────────────────────

function SkeletonRows({ n }: { n: number }) {
  return (
    <>
      {Array.from({ length: n }).map((_, i) => (
        <tr key={i} className="border-b" style={{ borderColor: 'hsl(var(--border))' }}>
          <td className="px-4 py-3 w-2 pl-0.5"><div className="skeleton h-9 w-0.5" /></td>
          <td className="px-4 py-3"><div className="skeleton h-3 w-20 rounded" /></td>
          <td className="px-4 py-3"><div className="skeleton h-3 w-48 rounded" /></td>
          <td className="px-4 py-3"><div className="skeleton h-5 w-24 rounded-full" /></td>
          <td className="px-4 py-3"><div className="skeleton h-4 w-14 rounded" /></td>
          <td className="px-4 py-3"><div className="skeleton h-4 w-16 rounded" /></td>
          <td className="px-4 py-3"><div className="skeleton h-3 w-12 rounded" /></td>
        </tr>
      ))}
    </>
  )
}

// ── Page ──────────────────────────────────────────────────

export default function TicketQueuePage() {
  const [tickets, setTickets]         = useState<Ticket[]>([])
  const [total, setTotal]             = useState(0)
  const [offset, setOffset]           = useState(0)
  const [statusFilter, setStatusFilter] = useState<TicketStatus | ''>('')
  const [search, setSearch]           = useState('')
  const [loading, setLoading]         = useState(true)
  const [error, setError]             = useState<string | null>(null)
  const limit = 25

  const load = useCallback(() => {
    setLoading(true)
    setError(null)
    ticketApi
      .list({ offset, limit, ...(statusFilter ? { status: statusFilter } : {}) })
      .then((res) => { setTickets(res.items); setTotal(res.total) })
      .catch((e) => setError(e.message))
      .finally(() => setLoading(false))
  }, [offset, statusFilter])

  useEffect(() => { load() }, [load])

  const totalPages   = Math.ceil(total / limit)
  const currentPage  = Math.floor(offset / limit) + 1

  // Client-side search filter on current page
  const filtered = search.trim()
    ? tickets.filter((t) =>
        t.subject.toLowerCase().includes(search.toLowerCase()) ||
        (t.customer_email?.toLowerCase().includes(search.toLowerCase())) ||
        t.id.startsWith(search.toLowerCase())
      )
    : tickets

  return (
    <div className="flex flex-col gap-4 h-full">

      {/* Header */}
      <div className="flex items-center justify-between">
        <div>
          <h1 className="text-lg font-semibold text-text-primary">Ticket Queue</h1>
          <p className="text-sm text-text-muted mt-0.5">
            {loading ? 'Loading…' : `${total} ticket${total !== 1 ? 's' : ''}`}
            {statusFilter ? ` · filtered by ${statusFilter.replace('_', ' ')}` : ''}
          </p>
        </div>
      </div>

      {/* Filter bar */}
      <div className="flex items-center gap-3 flex-wrap">
        {/* Search */}
        <div className="relative flex-1 max-w-sm">
          <Search className="absolute left-3 top-1/2 -translate-y-1/2 h-3.5 w-3.5 text-text-muted pointer-events-none" />
          <input
            type="text"
            value={search}
            onChange={(e) => setSearch(e.target.value)}
            placeholder="Search subject, email or ID…"
            className="input w-full pl-8 py-1.5 text-sm"
          />
        </div>

        {/* Status filter pills */}
        <div className="flex items-center gap-1 flex-wrap">
          <Filter className="h-3.5 w-3.5 text-text-muted flex-shrink-0" />
          {STATUS_OPTIONS.map((opt) => (
            <button
              key={opt.value}
              onClick={() => { setStatusFilter(opt.value as TicketStatus | ''); setOffset(0) }}
              className={`px-3 py-1 text-xs rounded-full border transition-colors ${
                statusFilter === opt.value
                  ? 'text-white border-transparent'
                  : 'text-text-muted hover:text-text-primary'
              }`}
              style={statusFilter === opt.value ? {
                background: 'hsl(var(--brand))',
                borderColor: 'hsl(var(--brand))',
              } : {
                borderColor: 'hsl(var(--border))',
              }}
            >
              {opt.label}
            </button>
          ))}
        </div>
      </div>

      {/* Error */}
      {error && (
        <div className="panel px-4 py-3 flex items-center gap-2 text-sm"
          style={{ borderColor: 'hsl(var(--danger) / 0.3)', background: 'hsl(var(--danger) / 0.06)' }}>
          <AlertTriangle className="h-4 w-4 flex-shrink-0" style={{ color: 'hsl(var(--danger))' }} />
          <span style={{ color: 'hsl(var(--danger))' }}>{error}</span>
          <button onClick={load} className="ml-auto text-xs btn-ghost py-0.5">Retry</button>
        </div>
      )}

      {/* Table */}
      <div className="panel overflow-hidden flex-1 flex flex-col min-h-0">
        <div className="overflow-auto flex-1">
          <table className="data-table">
            <thead>
              <tr>
                <th className="pl-0.5 pr-2 py-2.5 w-2" />
                <th className="pl-4">ID</th>
                <th>Subject</th>
                <th>Status</th>
                <th>Priority</th>
                <th>Category</th>
                <th>Updated</th>
              </tr>
            </thead>
            <tbody>
              {loading && <SkeletonRows n={8} />}

              {!loading && !error && filtered.length === 0 && (
                <tr>
                  <td colSpan={7}>
                    <div className="empty-state py-12">
                      <div className="empty-state-icon">
                        <Inbox className="h-5 w-5" />
                      </div>
                      <p className="text-sm text-text-muted">
                        {search ? `No tickets matching "${search}"` : 'No tickets in this view'}
                      </p>
                      {statusFilter && (
                        <button onClick={() => { setStatusFilter(''); setSearch('') }}
                          className="text-xs text-brand hover:underline">
                          Clear filters
                        </button>
                      )}
                    </div>
                  </td>
                </tr>
              )}

              {!loading && filtered.map((t) => (
                <tr key={t.id} className={`cursor-pointer ${priorityBorderClass(t.priority)}`}>
                  <td className="pl-0.5 pr-0 py-0 w-2" />
                  <td className="px-4 py-2.5">
                    <span className="font-mono text-xs text-text-disabled">{t.id.slice(0, 8)}</span>
                  </td>
                  <td className="px-4 py-2.5 max-w-xs">
                    <Link
                      href={`/console/tickets/${t.id}`}
                      className="text-sm text-text-primary hover:text-brand transition-colors truncate block"
                    >
                      {t.subject}
                    </Link>
                    {t.customer_email && (
                      <p className="text-xs text-text-disabled truncate mt-0.5">{t.customer_email}</p>
                    )}
                  </td>
                  <td className="px-4 py-2.5">
                    <span className={statusBadgeClass(t.status)}>
                      {t.status.replace('_', ' ')}
                    </span>
                  </td>
                  <td className="px-4 py-2.5">
                    <span className={`text-xs font-medium ${priorityTextClass(t.priority)}`}>
                      {t.priority ?? '—'}
                    </span>
                  </td>
                  <td className="px-4 py-2.5 text-sm text-text-secondary">
                    {t.category ?? <span className="text-text-disabled">—</span>}
                  </td>
                  <td className="px-4 py-2.5 text-xs text-text-disabled whitespace-nowrap">
                    {timeAgo(t.created_at)}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>

        {/* Pagination */}
        {totalPages > 1 && (
          <div className="flex items-center justify-between gap-2 px-4 py-3 border-t text-sm flex-shrink-0"
            style={{ borderColor: 'hsl(var(--border))' }}>
            <span className="text-xs text-text-muted">
              Showing {offset + 1}–{Math.min(offset + limit, total)} of {total}
            </span>
            <div className="flex items-center gap-2">
              <button
                disabled={offset === 0}
                onClick={() => setOffset(Math.max(0, offset - limit))}
                className="btn-ghost py-1 px-2 text-xs disabled:opacity-30"
              >
                ← Prev
              </button>
              <span className="text-xs text-text-muted px-1">{currentPage} / {totalPages}</span>
              <button
                disabled={offset + limit >= total}
                onClick={() => setOffset(offset + limit)}
                className="btn-ghost py-1 px-2 text-xs disabled:opacity-30"
              >
                Next →
              </button>
            </div>
          </div>
        )}
      </div>
    </div>
  )
}
