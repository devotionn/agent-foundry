'use client'

import { useEffect, useState, useCallback } from 'react'
import { evalApi, type EvalMetrics } from '@/lib/api'

function MetricCard({ label, value, sub, danger }: { label: string; value: string | number; sub?: string; danger?: boolean }) {
  return (
    <div className="metric-card">
      <p className="metric-card-label">{label}</p>
      <p className="metric-card-value" style={danger ? { color: 'hsl(var(--danger))' } : undefined}>{value}</p>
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

function SectionHeading({ children }: { children: React.ReactNode }) {
  return (
    <p className="text-xs font-semibold uppercase tracking-widest text-text-muted mt-2">
      {children}
    </p>
  )
}

function DistributionTable({
  title,
  data,
  total,
  colorKey,
}: {
  title: string
  data: Record<string, number>
  total: number
  colorKey?: Record<string, string>
}) {
  const entries = Object.entries(data).sort((a, b) => b[1] - a[1])
  if (!entries.length) return (
    <div className="panel p-4">
      <p className="text-sm font-medium text-text-primary mb-1">{title}</p>
      <p className="text-xs text-text-disabled">暂无数据</p>
    </div>
  )

  return (
    <div className="panel p-4">
      <p className="text-sm font-medium text-text-primary mb-3">{title}</p>
      <table className="w-full text-sm">
        <tbody>
          {entries.map(([key, count]) => {
            const bar = total ? (count / total) * 100 : 0
            const barColor = colorKey?.[key] ?? 'hsl(var(--brand))'
            return (
              <tr key={key} className="border-b last:border-0" style={{ borderColor: 'hsl(var(--border))' }}>
                <td className="py-1.5 text-text-secondary capitalize">{key.replace(/_/g, ' ')}</td>
                <td className="py-1.5 text-right text-text-primary w-10 tabular-nums">{count}</td>
                <td className="py-1.5 pl-3 w-28">
                  <div className="confidence-bar-track">
                    <div className="confidence-bar-fill" style={{ width: `${bar}%`, background: barColor }} />
                  </div>
                </td>
                <td className="py-1.5 pl-2 text-text-disabled text-xs w-10 text-right tabular-nums">
                  {total ? `${bar.toFixed(0)}%` : '—'}
                </td>
              </tr>
            )
          })}
        </tbody>
      </table>
    </div>
  )
}

const QUALITY_COLORS: Record<string, string> = {
  good:       'hsl(var(--success))',
  acceptable: 'hsl(var(--warning))',
  poor:       'hsl(var(--danger))',
  empty:      'hsl(var(--text-disabled))',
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
      {/* ── Header ────────────────────────────────────────────────── */}
      <div className="flex items-center justify-between">
        <div>
          <h1 className="text-2xl font-semibold text-text-primary">评测仪表盘</h1>
          <p className="text-sm text-text-muted mt-1">历史 Agent 运行的流水线质量与治理指标</p>
        </div>
        <button onClick={load} className="btn-ghost text-sm px-3 py-1.5">
          ↻ 刷新
        </button>
      </div>

      {loading && (
        <div className="grid grid-cols-2 gap-3 sm:grid-cols-4">
          {[0,1,2,3,4,5,6,7].map(i => <SkeletonMetricCard key={i} />)}
        </div>
      )}
      {error && (
        <div className="panel p-4 flex items-center gap-3">
          <span style={{ color: 'hsl(var(--danger))' }}>!</span>
          <p className="text-sm" style={{ color: 'hsl(var(--danger))' }}>{error}</p>
          <button onClick={load} className="ml-auto btn-ghost text-xs">重试</button>
        </div>
      )}

      {metrics && metrics.total === 0 && (
        <div className="empty-state py-12">
          <p className="text-sm text-text-muted">暂无 Agent 运行记录</p>
          <p className="text-xs text-text-disabled mt-1">在工单上触发 Agent 运行以开始收集指标</p>
        </div>
      )}

      {metrics && metrics.total > 0 && (
        <>
          {/* ── Pipeline quality ────────────────────────────────── */}
          <SectionHeading>流水线质量</SectionHeading>
          <div className="grid grid-cols-2 gap-3 sm:grid-cols-4">
            <MetricCard label="总运行次数" value={metrics.total} />
            <MetricCard
              label="人工介入率"
              value={`${(metrics.hitl_rate * 100).toFixed(1)}%`}
              sub="需人工审核的比率"
            />
            <MetricCard
              label="平均置信度"
              value={`${(metrics.avg_confidence * 100).toFixed(1)}%`}
              sub="分类置信度"
            />
            <MetricCard
              label="平均检索块数"
              value={metrics.avg_chunks_retrieved.toFixed(1)}
              sub="每次运行检索量"
            />
            <MetricCard
              label="查询重写率"
              value={`${(metrics.rewrite_rate * 100).toFixed(1)}%`}
              sub="含查询重写的运行"
            />
          </div>

          {/* ── Governance metrics ───────────────────────────────── */}
          <SectionHeading>治理与 LLM 使用</SectionHeading>
          <div className="grid grid-cols-2 gap-3 sm:grid-cols-4">
            <MetricCard
              label="平均延迟"
              value={`${metrics.avg_total_duration_ms.toFixed(0)} ms`}
              sub="流水线总时长"
            />
            <MetricCard
              label="平均LLM调用次数"
              value={metrics.avg_llm_call_count.toFixed(2)}
              sub="每次运行LLM调用次数"
            />
            <MetricCard
              label="模式错误率"
              value={`${(metrics.schema_error_rate * 100).toFixed(2)}%`}
              sub="节点模式违规"
              danger={metrics.schema_error_rate > 0.05}
            />
          </div>

          {/* ── Distribution tables ──────────────────────────────── */}
          <SectionHeading>分布统计</SectionHeading>
          <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-3">
            <DistributionTable
              title="分类"
              data={metrics.category_distribution}
              total={metrics.total}
            />
            <DistributionTable
              title="检索质量（最终）"
              data={metrics.retrieval_quality_distribution}
              total={metrics.total}
              colorKey={QUALITY_COLORS}
            />
            <DistributionTable
              title="首命中质量（重写前）"
              data={metrics.first_hit_quality_distribution}
              total={metrics.total}
              colorKey={QUALITY_COLORS}
            />
            <DistributionTable
              title="草稿类型"
              data={metrics.draft_type_distribution}
              total={metrics.total}
            />
            <DistributionTable
              title="人工介入原因"
              data={metrics.hitl_reason_distribution}
              total={Object.values(metrics.hitl_reason_distribution).reduce((a, b) => a + b, 0)}
            />
            <DistributionTable
              title="运营人员操作"
              data={metrics.operator_action_distribution}
              total={Object.values(metrics.operator_action_distribution).reduce((a, b) => a + b, 0)}
            />
          </div>

          {/* ── Governance distributions ─────────────────────────── */}
          <SectionHeading>提示词与模型治理</SectionHeading>
          <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-3">
            <DistributionTable
              title="提示词版本"
              data={metrics.prompt_version_distribution}
              total={metrics.total}
            />
            <DistributionTable
              title="模型"
              data={metrics.model_distribution}
              total={metrics.total}
            />
          </div>
        </>
      )}
    </div>
  )
}

