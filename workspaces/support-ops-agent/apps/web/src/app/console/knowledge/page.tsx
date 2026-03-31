'use client'

import { useEffect, useState, useCallback } from 'react'
import { knowledgeApi, type KnowledgeSource, type KnowledgeDocument } from '@/lib/api'

// Domain display names + accent colors (Bauhaus triad + extended palette)
const DOMAIN_META: Record<string, { label: string; color: string; bg: string }> = {
  billing:   { label: '账单',   color: 'hsl(42 80% 52%)',  bg: 'hsl(42 80% 52% / 0.12)' },
  account:   { label: '账户',   color: 'hsl(223 72% 58%)', bg: 'hsl(223 72% 58% / 0.12)' },
  technical: { label: '技术',   color: 'hsl(200 62% 56%)', bg: 'hsl(200 62% 56% / 0.12)' },
  shipping:  { label: '物流',   color: 'hsl(142 48% 48%)', bg: 'hsl(142 48% 48% / 0.12)' },
  general:   { label: '通用',   color: 'hsl(220 10% 58%)', bg: 'hsl(220 10% 58% / 0.10)' },
}
function domainMeta(d: string) { return DOMAIN_META[d] ?? DOMAIN_META.general }

const DOC_STATUS: Record<string, { label: string; cls: string }> = {
  INDEXED:  { label: '已索引', cls: 'badge badge-approved' },
  INDEXING: { label: '索引中', cls: 'badge badge-classifying' },
  PENDING:  { label: '待处理', cls: 'badge badge-open' },
  FAILED:   { label: '失败',   cls: 'badge badge-escalated' },
}
function docStatus(s: string) { return DOC_STATUS[s] ?? { label: s, cls: 'badge' } }

// ── Modal wrapper ──────────────────────────────────────────────────────────
function Modal({ title, subtitle, onClose, children }: {
  title: string; subtitle?: string; onClose: () => void; children: React.ReactNode
}) {
  return (
    <div
      className="fixed inset-0 z-50 flex items-center justify-center"
      style={{ background: 'hsla(0 0% 0% / 0.55)' }}
      onClick={(e) => { if (e.target === e.currentTarget) onClose() }}
    >
      <div className="panel w-full max-w-md" style={{ borderRadius: '2px', boxShadow: '0 8px 40px hsl(0 0% 0% / 0.4)' }}>
        {/* Modal header — Bauhaus accent stripe */}
        <div style={{
          borderBottom: '1px solid hsl(var(--border))',
          borderTop: '3px solid hsl(var(--brand))',
          padding: '14px 20px',
          display: 'flex', alignItems: 'flex-start', justifyContent: 'space-between',
        }}>
          <div>
            <p style={{ fontSize: '0.8125rem', fontWeight: 700, color: 'hsl(var(--text-primary))', letterSpacing: '-0.01em' }}>{title}</p>
            {subtitle && <p style={{ fontSize: '0.6875rem', color: 'hsl(var(--text-muted))', marginTop: '2px' }}>{subtitle}</p>}
          </div>
          <button
            onClick={onClose}
            style={{
              background: 'transparent', border: 'none', cursor: 'pointer',
              color: 'hsl(var(--text-muted))', fontSize: '1rem', lineHeight: 1, padding: '2px 4px',
            }}
          >✕</button>
        </div>
        <div style={{ padding: '20px' }}>{children}</div>
      </div>
    </div>
  )
}

// ── Form field ─────────────────────────────────────────────────────────────
function Field({ label, children }: { label: string; children: React.ReactNode }) {
  return (
    <div style={{ display: 'flex', flexDirection: 'column', gap: '5px' }}>
      <label style={{ fontSize: '0.5625rem', fontWeight: 700, letterSpacing: '0.1em', textTransform: 'uppercase', color: 'hsl(var(--text-muted))' }}>
        {label}
      </label>
      {children}
    </div>
  )
}

// ── Stat chip ──────────────────────────────────────────────────────────────
function StatChip({ label, value, accent }: { label: string; value: number | string; accent?: string }) {
  return (
    <div style={{
      background: 'hsl(var(--surface-0))',
      border: '1px solid hsl(var(--border))',
      borderTop: `3px solid ${accent ?? 'hsl(var(--brand))'}`,
      padding: '14px 18px', minWidth: '120px',
    }}>
      <p style={{ fontSize: '0.5625rem', fontWeight: 700, letterSpacing: '0.1em', textTransform: 'uppercase', color: 'hsl(var(--text-muted))' }}>{label}</p>
      <p style={{ fontSize: '1.5rem', fontWeight: 700, fontFamily: "'IBM Plex Mono', monospace", color: 'hsl(var(--text-primary))', marginTop: '6px', letterSpacing: '-0.03em', lineHeight: 1 }}>{value}</p>
    </div>
  )
}

// ─── Page ──────────────────────────────────────────────────────────────────
export default function KnowledgePage() {
  const [sources, setSources] = useState<KnowledgeSource[]>([])
  const [selected, setSelected] = useState<KnowledgeSource | null>(null)
  const [documents, setDocuments] = useState<KnowledgeDocument[]>([])
  const [loading, setLoading] = useState(true)
  const [docsLoading, setDocsLoading] = useState(false)
  const [error, setError] = useState<string | null>(null)

  const [showCreateSource, setShowCreateSource] = useState(false)
  const [newSourceName, setNewSourceName] = useState('')
  const [newSourceDomain, setNewSourceDomain] = useState('general')
  const [newSourceDesc, setNewSourceDesc] = useState('')
  const [creating, setCreating] = useState(false)
  const [createError, setCreateError] = useState<string | null>(null)

  const [showIngest, setShowIngest] = useState(false)
  const [docTitle, setDocTitle] = useState('')
  const [docContent, setDocContent] = useState('')
  const [ingesting, setIngesting] = useState(false)
  const [ingestError, setIngestError] = useState<string | null>(null)

  const loadSources = useCallback(async () => {
    setLoading(true)
    try {
      const data = await knowledgeApi.listSources()
      setSources(data)
    } catch (e) {
      setError(e instanceof Error ? e.message : '加载来源失败')
    } finally {
      setLoading(false)
    }
  }, [])

  useEffect(() => { loadSources() }, [loadSources])

  const selectSource = useCallback(async (source: KnowledgeSource) => {
    setSelected(source)
    setDocsLoading(true)
    try {
      const docs = await knowledgeApi.listDocuments(source.id)
      setDocuments(docs)
    } catch {
      setDocuments([])
    } finally {
      setDocsLoading(false)
    }
  }, [])

  const handleCreateSource = async () => {
    if (!newSourceName.trim()) return
    setCreating(true)
    setCreateError(null)
    try {
      await knowledgeApi.createSource({ name: newSourceName.trim(), domain: newSourceDomain, description: newSourceDesc.trim() || undefined })
      setShowCreateSource(false)
      setNewSourceName('')
      setNewSourceDesc('')
      await loadSources()
    } catch (e) {
      setCreateError(e instanceof Error ? e.message : '创建来源失败')
    } finally {
      setCreating(false)
    }
  }

  const handleIngest = async () => {
    if (!selected || !docTitle.trim() || !docContent.trim()) return
    setIngesting(true)
    setIngestError(null)
    try {
      const doc = await knowledgeApi.ingestDocument(selected.id, { title: docTitle.trim(), content: docContent.trim() })
      setDocuments((prev) => {
        const exists = prev.findIndex((d) => d.id === doc.id)
        return exists >= 0 ? prev.map((d) => (d.id === doc.id ? doc : d)) : [doc, ...prev]
      })
      setShowIngest(false)
      setDocTitle('')
      setDocContent('')
    } catch (e) {
      setIngestError(e instanceof Error ? e.message : '导入失败')
    } finally {
      setIngesting(false)
    }
  }

  const totalDocs = documents.length
  const indexedDocs = documents.filter(d => d.status === 'INDEXED').length

  return (
    <div style={{ display: 'flex', flexDirection: 'column', gap: '20px' }}>

      {/* ── Page header ────────────────────────────────────────────── */}
      <div style={{ display: 'flex', alignItems: 'flex-end', justifyContent: 'space-between', gap: '16px' }}>
        <div>
          <p style={{ fontSize: '0.5625rem', fontWeight: 700, letterSpacing: '0.12em', textTransform: 'uppercase', color: 'hsl(var(--text-muted))' }}>
            知识管理
          </p>
          <h1 style={{ fontSize: '1.375rem', fontWeight: 700, color: 'hsl(var(--text-primary))', letterSpacing: '-0.02em', marginTop: '4px', lineHeight: 1.2 }}>
            知识库
          </h1>
          <p style={{ fontSize: '0.8125rem', color: 'hsl(var(--text-secondary))', marginTop: '4px' }}>
            管理知识来源与入库文档，为智能体提供检索依据
          </p>
        </div>
        <button className="btn-primary" onClick={() => setShowCreateSource(true)}>
          <span style={{ fontFamily: 'monospace', fontWeight: 900 }}>+</span> 新建来源
        </button>
      </div>

      {/* ── Stat bar ───────────────────────────────────────────────── */}
      <div style={{ display: 'flex', gap: '1px', background: 'hsl(var(--border))' }}>
        <StatChip label="知识来源" value={loading ? '—' : sources.length} accent="hsl(var(--brand))" />
        <StatChip label="当前文档" value={selected ? totalDocs : '—'} accent="hsl(200 62% 56%)" />
        <StatChip label="已索引" value={selected ? indexedDocs : '—'} accent="hsl(142 48% 48%)" />
        <div style={{ flex: 1, background: 'hsl(var(--surface-0))', borderTop: '3px solid transparent', padding: '14px 18px', display: 'flex', alignItems: 'flex-end' }}>
          {selected && (
            <p style={{ fontSize: '0.6875rem', color: 'hsl(var(--text-muted))' }}>
              当前来源：<span style={{ color: 'hsl(var(--text-primary))', fontWeight: 600 }}>{selected.name}</span>
            </p>
          )}
        </div>
      </div>

      {/* ── Main 2-column layout ───────────────────────────────────── */}
      <div style={{ display: 'grid', gridTemplateColumns: '280px 1fr', gap: '1px', background: 'hsl(var(--border))' }}>

        {/* Left: Sources column */}
        <div style={{ background: 'hsl(var(--surface-0))', display: 'flex', flexDirection: 'column' }}>
          {/* Column header */}
          <div style={{
            padding: '10px 16px',
            borderBottom: '1px solid hsl(var(--border))',
            display: 'flex', alignItems: 'center', justifyContent: 'space-between',
          }}>
            <span style={{ fontSize: '0.5625rem', fontWeight: 700, letterSpacing: '0.1em', textTransform: 'uppercase', color: 'hsl(var(--text-muted))' }}>
              来源列表
            </span>
            {!loading && (
              <span style={{ fontSize: '0.6875rem', color: 'hsl(var(--text-muted))' }}>
                {sources.length} 条
              </span>
            )}
          </div>

          {/* Source items */}
          <div style={{ flex: 1, overflowY: 'auto', padding: '8px' }}>
            {loading && [0,1,2].map(i => (
              <div key={i} className="skeleton" style={{ height: '56px', marginBottom: '4px' }} />
            ))}
            {error && (
              <p style={{ fontSize: '0.75rem', color: 'hsl(var(--danger))', padding: '8px' }}>{error}</p>
            )}
            {!loading && sources.length === 0 && (
              <div style={{ padding: '40px 16px', textAlign: 'center' }}>
                <div className="empty-state-icon" style={{ margin: '0 auto 12px' }}>
                  <svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.5">
                    <path d="M2 3h6a4 4 0 0 1 4 4v14a3 3 0 0 0-3-3H2z"/><path d="M22 3h-6a4 4 0 0 0-4 4v14a3 3 0 0 1 3-3h7z"/>
                  </svg>
                </div>
                <p style={{ fontSize: '0.8125rem', color: 'hsl(var(--text-muted))' }}>暂无来源</p>
                <p style={{ fontSize: '0.6875rem', color: 'hsl(var(--text-disabled))', marginTop: '4px' }}>点击「新建来源」开始使用</p>
              </div>
            )}
            {sources.map((s) => {
              const dm = domainMeta(s.domain)
              const isActive = selected?.id === s.id
              return (
                <button
                  key={s.id}
                  onClick={() => selectSource(s)}
                  style={{
                    width: '100%', textAlign: 'left',
                    padding: '10px 12px',
                    marginBottom: '2px',
                    background: isActive ? 'hsl(var(--brand) / 0.07)' : 'transparent',
                    border: isActive ? '1px solid hsl(var(--brand) / 0.28)' : '1px solid transparent',
                    borderLeft: `3px solid ${isActive ? 'hsl(var(--brand))' : dm.color}`,
                    cursor: 'pointer',
                    transition: 'background 0.1s',
                  }}
                >
                  <div style={{ display: 'flex', alignItems: 'center', gap: '8px' }}>
                    <span style={{
                      flex: 1, fontSize: '0.8125rem', fontWeight: 600,
                      color: isActive ? 'hsl(var(--brand))' : 'hsl(var(--text-primary))',
                      overflow: 'hidden', textOverflow: 'ellipsis', whiteSpace: 'nowrap',
                    }}>{s.name}</span>
                    <span style={{
                      fontSize: '0.5625rem', fontWeight: 700, letterSpacing: '0.06em',
                      textTransform: 'uppercase', padding: '2px 6px',
                      color: dm.color, background: dm.bg, flexShrink: 0,
                    }}>{dm.label}</span>
                  </div>
                  {s.description && (
                    <p style={{
                      fontSize: '0.6875rem', color: 'hsl(var(--text-muted))',
                      marginTop: '3px', overflow: 'hidden', textOverflow: 'ellipsis', whiteSpace: 'nowrap',
                    }}>{s.description}</p>
                  )}
                </button>
              )
            })}
          </div>
        </div>

        {/* Right: Documents panel */}
        <div style={{ background: 'hsl(var(--surface-0))', display: 'flex', flexDirection: 'column', minHeight: '480px' }}>
          {!selected ? (
            <div className="empty-state" style={{ flex: 1 }}>
              <div className="empty-state-icon">
                <svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.5">
                  <path d="M14 2H6a2 2 0 0 0-2 2v16a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2V8z"/><polyline points="14 2 14 8 20 8"/>
                  <line x1="16" y1="13" x2="8" y2="13"/><line x1="16" y1="17" x2="8" y2="17"/><polyline points="10 9 9 9 8 9"/>
                </svg>
              </div>
              <p style={{ fontSize: '0.8125rem', color: 'hsl(var(--text-muted))' }}>请选择左侧来源</p>
              <p style={{ fontSize: '0.6875rem', color: 'hsl(var(--text-disabled))' }}>选择来源后显示关联文档</p>
            </div>
          ) : (
            <>
              {/* Docs panel header */}
              <div style={{
                padding: '10px 16px',
                borderBottom: '1px solid hsl(var(--border))',
                display: 'flex', alignItems: 'center', justifyContent: 'space-between', gap: '12px',
              }}>
                <div style={{ display: 'flex', alignItems: 'center', gap: '10px', minWidth: 0 }}>
                  {/* Domain accent dot */}
                  <div style={{
                    width: '8px', height: '8px', flexShrink: 0,
                    background: domainMeta(selected.domain).color,
                  }} />
                  <div style={{ minWidth: 0 }}>
                    <p style={{ fontSize: '0.8125rem', fontWeight: 700, color: 'hsl(var(--text-primary))', overflow: 'hidden', textOverflow: 'ellipsis', whiteSpace: 'nowrap' }}>
                      {selected.name}
                    </p>
                    {selected.description && (
                      <p style={{ fontSize: '0.6875rem', color: 'hsl(var(--text-muted))', marginTop: '1px', overflow: 'hidden', textOverflow: 'ellipsis', whiteSpace: 'nowrap' }}>
                        {selected.description}
                      </p>
                    )}
                  </div>
                </div>
                <button className="btn-primary" style={{ fontSize: '0.75rem', padding: '5px 12px', flexShrink: 0 }} onClick={() => setShowIngest(true)}>
                  + 导入文档
                </button>
              </div>

              {/* Docs body */}
              <div style={{ flex: 1, overflow: 'auto' }}>
                {docsLoading && (
                  <div style={{ padding: '12px' }}>
                    {[0,1,2,3].map(i => (
                      <div key={i} className="skeleton" style={{ height: '40px', marginBottom: '4px' }} />
                    ))}
                  </div>
                )}
                {!docsLoading && documents.length === 0 && (
                  <div className="empty-state">
                    <div className="empty-state-icon">
                      <svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.5">
                        <path d="M14 2H6a2 2 0 0 0-2 2v16a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2V8z"/><polyline points="14 2 14 8 20 8"/>
                      </svg>
                    </div>
                    <p style={{ fontSize: '0.8125rem', color: 'hsl(var(--text-muted))' }}>暂无文档</p>
                    <p style={{ fontSize: '0.6875rem', color: 'hsl(var(--text-disabled))' }}>点击「导入文档」添加内容</p>
                  </div>
                )}
                {!docsLoading && documents.length > 0 && (
                  <table className="data-table">
                    <thead>
                      <tr>
                        <th>标题</th>
                        <th>分块数</th>
                        <th>状态</th>
                        <th>创建时间</th>
                      </tr>
                    </thead>
                    <tbody>
                      {documents.map((doc) => {
                        const st = docStatus(doc.status)
                        return (
                          <tr key={doc.id}>
                            <td style={{ maxWidth: '320px' }}>
                              <span style={{ fontWeight: 500, color: 'hsl(var(--text-primary))', overflow: 'hidden', textOverflow: 'ellipsis', whiteSpace: 'nowrap', display: 'block' }}>
                                {doc.title}
                              </span>
                            </td>
                            <td>
                              <span style={{ fontFamily: "'IBM Plex Mono', monospace", fontSize: '0.8125rem', color: 'hsl(var(--text-secondary))' }}>
                                {doc.chunk_count}
                              </span>
                            </td>
                            <td>
                              <span className={st.cls}>{st.label}</span>
                            </td>
                            <td style={{ color: 'hsl(var(--text-muted))', fontSize: '0.75rem', fontFamily: "'IBM Plex Mono', monospace" }}>
                              {new Date(doc.created_at).toLocaleDateString('zh-CN')}
                            </td>
                          </tr>
                        )
                      })}
                    </tbody>
                  </table>
                )}
              </div>
            </>
          )}
        </div>
      </div>

      {/* ── Create source modal ─────────────────────────────────────── */}
      {showCreateSource && (
        <Modal title="新建知识来源" onClose={() => setShowCreateSource(false)}>
          {createError && (
            <div style={{ background: 'hsl(var(--danger) / 0.1)', border: '1px solid hsl(var(--danger) / 0.25)', padding: '8px 12px', marginBottom: '14px' }}>
              <p style={{ fontSize: '0.75rem', color: 'hsl(var(--danger))' }}>{createError}</p>
            </div>
          )}
          <div style={{ display: 'flex', flexDirection: 'column', gap: '14px' }}>
            <Field label="名称">
              <input className="input" value={newSourceName} onChange={(e) => setNewSourceName(e.target.value)} placeholder="如：账单常见问题" />
            </Field>
            <Field label="所属领域">
              <select className="input" value={newSourceDomain} onChange={(e) => setNewSourceDomain(e.target.value)}>
                <option value="billing">billing — 账单</option>
                <option value="account">account — 账户</option>
                <option value="technical">technical — 技术</option>
                <option value="shipping">shipping — 物流</option>
                <option value="general">general — 通用</option>
              </select>
            </Field>
            <Field label="描述（可选）">
              <input className="input" value={newSourceDesc} onChange={(e) => setNewSourceDesc(e.target.value)} placeholder="简短描述此来源的用途…" />
            </Field>
            <div style={{ display: 'flex', gap: '8px', marginTop: '4px' }}>
              <button className="btn-primary" style={{ flex: 1 }} onClick={handleCreateSource} disabled={creating || !newSourceName.trim()}>
                {creating ? '创建中…' : '确认创建'}
              </button>
              <button className="btn-secondary" onClick={() => setShowCreateSource(false)}>取消</button>
            </div>
          </div>
        </Modal>
      )}

      {/* ── Ingest document modal ───────────────────────────────────── */}
      {showIngest && selected && (
        <Modal title="导入文档" subtitle={`目标来源：${selected.name}`} onClose={() => setShowIngest(false)}>
          {ingestError && (
            <div style={{ background: 'hsl(var(--danger) / 0.1)', border: '1px solid hsl(var(--danger) / 0.25)', padding: '8px 12px', marginBottom: '14px' }}>
              <p style={{ fontSize: '0.75rem', color: 'hsl(var(--danger))' }}>{ingestError}</p>
            </div>
          )}
          <div style={{ display: 'flex', flexDirection: 'column', gap: '14px' }}>
            <Field label="文档标题">
              <input className="input" value={docTitle} onChange={(e) => setDocTitle(e.target.value)} placeholder="文档标题…" />
            </Field>
            <Field label="文档内容">
              <textarea
                className="input"
                style={{ resize: 'none', minHeight: '180px', fontFamily: "'IBM Plex Mono', monospace", fontSize: '0.75rem', lineHeight: 1.6 }}
                value={docContent}
                onChange={(e) => setDocContent(e.target.value)}
                placeholder="粘贴文档正文内容…"
              />
            </Field>
            <div style={{ display: 'flex', gap: '8px', marginTop: '4px' }}>
              <button className="btn-primary" style={{ flex: 1 }} onClick={handleIngest} disabled={ingesting || !docTitle.trim() || !docContent.trim()}>
                {ingesting ? '导入中…' : '确认导入'}
              </button>
              <button className="btn-secondary" onClick={() => setShowIngest(false)}>取消</button>
            </div>
          </div>
        </Modal>
      )}

    </div>
  )
}
