'use client'

import { useEffect, useState, useCallback } from 'react'
import { evalApi, type EvalMetrics } from '@/lib/api'

function MetricCard({ label, value, sub }: { label: string; value: string | number; sub?: string }) {
  return (
    <div className="metric-card">
      <p className="metric-card-label">{label}</p>
      <p className="metric-card-value">{value}</p>
      {sub && <p className="metric-card-sub">{sub}</p>}
    </div>
  )
}

function SkeletonMetricCard() {
  return (
    <div className="metric-card">
      <div className="skeleton h-3 w-20 rounded mb-2" />
      <div className="skeleton h-8 w-16 rounded mb-1" />
      <div className="skeleton h-2.5 w-28 rounded" />
    </div>
  )
}

function DistributionTable({
  title,
  data,
  total,
}: {
  title: string
  data: Record<string, number>
  total: number
}) {
  const entries = Object.entries(data).sort((a, b) => b[1] - a[1])
  if (!entries.length) return null

  return (
    <div className="panel p-4">
      <p className="text-sm font-medium text-text-primary mb-3">{title}</p>
      <table className="w-full text-sm">
        <tbody>
          {entries.map(([key, count]) => (
            <tr key={key} className="border-b last:border-0" style={{ borderColor: 'hsl(var(--border))' }}>
              <td className="py-1.5 text-text-secondary capitalize">{key.replace(/_/g, ' ')}</td>
              <td className="py-1.5 text-right text-text-primary w-12">{count}</td>
              <td className="py-1.5 pl-3 w-32">
                <div className="confidence-bar-track">
                  <div
                    className="confidence-bar-fill"
                    style={{
                      width: total ? `${(count / total) * 100}%` : '0%',
                      background: 'hsl(var(--brand))'
                    }}
                  />
                </div>
              </td>
              <td className="py-1.5 pl-2 text-text-disabled text-xs w-12 text-right">
                {total ? `${((count / total) * 100).toFixed(0)}%` : '0%'}
              </td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  )
}

export default function EvalDashboardPage() {
  const [metrics, setMetrics] = useState<EvalMetrics | null>(null)
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState<string | null>(null)

  const load = useCallback(async () => {
    setLoading(true)
    setError(null)
    try {
      const data = await evalApi.getSummary()
      setMetrics(data)
    } catch (e) {
      setError(e instanceof Error ? e.message : 'Failed to load eval metrics')
    } finally {
      setLoading(false)
    }
  }, [])

  useEffect(() => { load() }, [load])

  return (
    <div className="flex flex-col gap-6">
      <div className="flex items-center justify-between">
        <div>
          <h1 className="text-2xl font-semibold text-text-primary">Eval Dashboard</h1>
          <p className="text-sm text-text-muted mt-1">Pipeline quality metrics from past agent runs</p>
        </div>
        <button onClick={load} className="btn-ghost text-sm px-3 py-1.5">
          ↻ Refresh
        </button>
      </div>

      {loading && (
        <div className="grid grid-cols-2 gap-3 sm:grid-cols-4">
          {[0,1,2,3].map(i => <SkeletonMetricCard key={i} />)}
        </div>
      )}
      {error && (
        <div className="panel p-4 flex items-center gap-3">
          <span style={{ color: 'hsl(var(--danger))' }}>!</span>
          <p className="text-sm" style={{ color: 'hsl(var(--danger))' }}>{error}</p>
          <button onClick={load} className="ml-auto btn-ghost text-xs">Retry</button>
        </div>
      )}

      {metrics && (
        <>
          {/* Summary cards */}
          <div className="grid grid-cols-2 gap-3 sm:grid-cols-4">
            <MetricCard label="Total Runs" value={metrics.total} />
            <MetricCard
              label="HITL Rate"
              value={`${(metrics.hitl_rate * 100).toFixed(1)}%`}
              sub="% of runs requiring human review"
            />
            <MetricCard
              label="Avg Confidence"
              value={`${(metrics.avg_confidence * 100).toFixed(1)}%`}
              sub="classification confidence"
            />
            <MetricCard
              label="Avg Chunks"
              value={metrics.avg_chunks_retrieved.toFixed(1)}
              sub="retrieved per run"
            />
          </div>

          {/* Distribution tables */}
          <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-3">
            <DistributionTable
              title="Category Distribution"
              data={metrics.category_distribution}
              total={metrics.total}
            />
            <DistributionTable
              title="Retrieval Quality"
              data={metrics.retrieval_quality_distribution}
              total={metrics.total}
            />
            <DistributionTable
              title="Draft Type"
              data={metrics.draft_type_distribution}
              total={metrics.total}
            />
            <DistributionTable
              title="HITL Reason"
              data={metrics.hitl_reason_distribution}
              total={Object.values(metrics.hitl_reason_distribution).reduce((a, b) => a + b, 0)}
            />
            <DistributionTable
              title="Operator Action"
              data={metrics.operator_action_distribution}
              total={Object.values(metrics.operator_action_distribution).reduce((a, b) => a + b, 0)}
            />
          </div>

          {metrics.total === 0 && (
            <div className="empty-state col-span-full py-12">
              <p className="text-sm text-text-muted">No agent runs recorded yet</p>
              <p className="text-xs text-text-disabled mt-1">Trigger an agent run on a ticket to start collecting metrics</p>
            </div>
          )}
        </>
      )}
    </div>
  )
}
