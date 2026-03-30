'use client'

import React, { useEffect, useState, useCallback } from 'react'
import Link from 'next/link'
import { auditApi, type AuditEvent, type AuditListResponse } from '@/lib/api'

function actionBadgeStyle(action: string): React.CSSProperties {
  const map: Record<string, [string, string]> = {
    TICKET_CREATED:        ['--brand',   '0.12'],
    TICKET_STATUS_CHANGED: ['--warning', '0.12'],
    AGENT_RUN_TRIGGERED:   ['--info',    '0.12'],
    AGENT_RUN_COMPLETED:   ['--success', '0.12'],
    TICKET_REVIEWED:       ['--warning', '0.15'],
  }
  const [token, alpha] = map[action] ?? ['--text-muted', '0.1']
  return {
    background: `hsl(var(${token}) / ${alpha})`,
    color: `hsl(var(${token}))`,
  }
}

export default function AuditLogPage() {
  const [data, setData] = useState<AuditListResponse | null>(null)
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState<string | null>(null)
  const [expanded, setExpanded] = useState<string | null>(null)

  // Filters
  const [ticketId, setTicketId] = useState('')
  const [actionFilter, setActionFilter] = useState('')
  const [actorFilter, setActorFilter] = useState('')
  const [offset, setOffset] = useState(0)
  const LIMIT = 50

  const load = useCallback(async () => {
    setLoading(true)
    setError(null)
    try {
      const result = await auditApi.list({
        ticket_id: ticketId || undefined,
        action: actionFilter || undefined,
        actor: actorFilter || undefined,
        offset,
        limit: LIMIT,
      })
      setData(result)
    } catch (e) {
      setError(e instanceof Error ? e.message : 'Failed to load audit log')
    } finally {
      setLoading(false)
    }
  }, [ticketId, actionFilter, actorFilter, offset])

  useEffect(() => { load() }, [load])

  const handleSearch = (e: React.FormEvent) => {
    e.preventDefault()
    setOffset(0)
    load()
  }

  return (
    <div className="flex flex-col gap-4">
      {/* Header */}
      <div className="flex items-center justify-between">
        <div>
          <h1 className="text-2xl font-semibold text-text-primary">Audit Log</h1>
          <p className="text-sm text-text-muted mt-1">Append-only record of all system actions</p>
        </div>
        <button onClick={() => { setOffset(0); load() }} className="btn-ghost text-sm px-3 py-1.5">
          ↻ Refresh
        </button>
      </div>

      {/* Filters */}
      <form onSubmit={handleSearch} className="panel p-4 flex gap-3 flex-wrap items-end">
        <div>
          <label className="text-xs text-text-muted block mb-1">Ticket ID</label>
          <input
            className="input w-40"
            value={ticketId}
            onChange={(e) => setTicketId(e.target.value)}
            placeholder="uuid prefix…"
          />
        </div>
        <div>
          <label className="text-xs text-text-muted block mb-1">Action</label>
          <select
            className="input w-48"
            value={actionFilter}
            onChange={(e) => setActionFilter(e.target.value)}
          >
            <option value="">All actions</option>
            {['TICKET_CREATED','TICKET_STATUS_CHANGED','AGENT_RUN_TRIGGERED','AGENT_RUN_COMPLETED','TICKET_REVIEWED'].map((a) => (
              <option key={a} value={a}>{a}</option>
            ))}
          </select>
        </div>
        <div>
          <label className="text-xs text-text-muted block mb-1">Actor</label>
          <input
            className="input w-32"
            value={actorFilter}
            onChange={(e) => setActorFilter(e.target.value)}
            placeholder="filter…"
          />
        </div>
        <button type="submit" className="btn-primary text-sm px-4 py-1.5">
          Search
        </button>
        <button
          type="button"
          onClick={() => { setTicketId(''); setActionFilter(''); setActorFilter(''); setOffset(0) }}
          className="btn-ghost text-sm px-3 py-1.5"
        >
          Clear
        </button>
      </form>

      {/* Table */}
      {loading && (
        <div className="panel overflow-hidden">
          <table className="data-table">
            <thead><tr><th>Action</th><th>Actor</th><th>Ticket</th><th>Time</th><th /></tr></thead>
            <tbody>
              {[0,1,2,3,4,5].map(i => (
                <tr key={i}>
                  <td><div className="skeleton h-5 w-32 rounded-full" /></td>
                  <td><div className="skeleton h-4 w-24 rounded" /></td>
                  <td><div className="skeleton h-4 w-16 rounded" /></td>
                  <td><div className="skeleton h-4 w-28 rounded" /></td>
                  <td />
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
      {error && (
        <div className="panel p-4 flex items-center gap-3">
          <p className="text-sm" style={{ color: 'hsl(var(--danger))' }}>{error}</p>
          <button onClick={load} className="ml-auto btn-ghost text-xs">Retry</button>
        </div>
      )}
      {data && (
        <>
        <div className="panel overflow-hidden">
            <table className="data-table">
              <thead>
                <tr>
                  <th>Action</th>
                  <th>Actor</th>
                  <th>Ticket</th>
                  <th>Time</th>
                  <th className="w-10" />
                </tr>
              </thead>
              <tbody>
                {data.items.length === 0 && (
                  <tr>
                    <td colSpan={5} className="px-4 py-10 text-center">
                      <div className="empty-state">
                        <p className="text-sm text-text-muted">No audit events found</p>
                        <p className="text-xs text-text-disabled mt-1">Try adjusting your filters</p>
                      </div>
                    </td>
                  </tr>
                )}
                {data.items.map((ev) => (
                  <React.Fragment key={ev.id}>
                    <tr
                      key={ev.id}
                      className="cursor-pointer"
                      onClick={() => setExpanded(expanded === ev.id ? null : ev.id)}
                    >
                      <td>
                        <span className="badge" style={actionBadgeStyle(ev.action)}>
                          {ev.action}
                        </span>
                      </td>
                      <td className="font-mono text-xs text-text-secondary">{ev.actor}</td>
                      <td>
                        {ev.ticket_id ? (
                          <Link
                            href={`/console/tickets/${ev.ticket_id}`}
                            className="text-brand hover:underline font-mono text-xs"
                            onClick={(e) => e.stopPropagation()}
                          >
                            {ev.ticket_id.slice(0, 8)}…
                          </Link>
                        ) : (
                          <span className="text-text-disabled text-xs">—</span>
                        )}
                      </td>
                      <td className="text-text-muted text-xs">
                        {new Date(ev.created_at).toLocaleString()}
                      </td>
                      <td className="text-text-disabled text-xs">
                        {expanded === ev.id ? '▲' : '▼'}
                      </td>
                    </tr>
                    {expanded === ev.id && (
                      <tr key={`${ev.id}-detail`}
                        style={{ background: 'hsl(var(--surface-1))' }}>
                        <td colSpan={5} className="px-4 py-3">
                          <pre className="text-xs text-text-secondary overflow-auto max-h-48 font-mono whitespace-pre-wrap leading-relaxed">
                            {JSON.stringify(ev.detail, null, 2)}
                          </pre>
                        </td>
                      </tr>
                    )}
                  </React.Fragment>
                ))}
              </tbody>
            </table>
          </div>

          {/* Pagination */}
          <div className="flex items-center justify-between text-sm text-text-muted">
            <span>{data.total} total events</span>
            <div className="flex gap-2">
              <button
                onClick={() => setOffset(Math.max(0, offset - LIMIT))}
                disabled={offset === 0}
                className="btn-ghost text-xs px-3 py-1 disabled:opacity-40"
              >
                ← Prev
              </button>
              <span className="py-1">{Math.floor(offset / LIMIT) + 1} / {Math.max(1, Math.ceil(data.total / LIMIT))}</span>
              <button
                onClick={() => setOffset(offset + LIMIT)}
                disabled={offset + LIMIT >= data.total}
                className="btn-ghost text-xs px-3 py-1 disabled:opacity-40"
              >
                Next →
              </button>
            </div>
          </div>
        </>
      )}
    </div>
  )
}
