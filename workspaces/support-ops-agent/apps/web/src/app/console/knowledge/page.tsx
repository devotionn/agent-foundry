'use client'

import { useEffect, useState, useCallback } from 'react'
import { knowledgeApi, type KnowledgeSource, type KnowledgeDocument } from '@/lib/api'

const DOMAIN_CLASS: Record<string, string> = {
  billing:   'badge badge-billing',
  account:   'badge badge-account',
  technical: 'badge badge-technical',
  shipping:  'badge badge-shipping',
  general:   'badge badge-general',
}

const DOC_STATUS_CLASS: Record<string, string> = {
  INDEXED:  'badge badge-approved',
  INDEXING: 'badge badge-classifying',
  PENDING:  'badge badge-open',
  FAILED:   'badge badge-escalated',
}

export default function KnowledgePage() {
  const [sources, setSources] = useState<KnowledgeSource[]>([])
  const [selected, setSelected] = useState<KnowledgeSource | null>(null)
  const [documents, setDocuments] = useState<KnowledgeDocument[]>([])
  const [loading, setLoading] = useState(true)
  const [docsLoading, setDocsLoading] = useState(false)
  const [error, setError] = useState<string | null>(null)

  // Create source form
  const [showCreateSource, setShowCreateSource] = useState(false)
  const [newSourceName, setNewSourceName] = useState('')
  const [newSourceDomain, setNewSourceDomain] = useState('general')
  const [newSourceDesc, setNewSourceDesc] = useState('')
  const [creating, setCreating] = useState(false)
  const [createError, setCreateError] = useState<string | null>(null)

  // Ingest document form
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
      setError(e instanceof Error ? e.message : 'Failed to load sources')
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
      await knowledgeApi.createSource({
        name: newSourceName.trim(),
        domain: newSourceDomain,
        description: newSourceDesc.trim() || undefined,
      })
      setShowCreateSource(false)
      setNewSourceName('')
      setNewSourceDesc('')
      await loadSources()
    } catch (e) {
      setCreateError(e instanceof Error ? e.message : 'Failed to create source')
    } finally {
      setCreating(false)
    }
  }

  const handleIngest = async () => {
    if (!selected || !docTitle.trim() || !docContent.trim()) return
    setIngesting(true)
    setIngestError(null)
    try {
      const doc = await knowledgeApi.ingestDocument(selected.id, {
        title: docTitle.trim(),
        content: docContent.trim(),
      })
      setDocuments((prev) => {
        const exists = prev.findIndex((d) => d.id === doc.id)
        return exists >= 0 ? prev.map((d) => (d.id === doc.id ? doc : d)) : [doc, ...prev]
      })
      setShowIngest(false)
      setDocTitle('')
      setDocContent('')
    } catch (e) {
      setIngestError(e instanceof Error ? e.message : 'Ingest failed')
    } finally {
      setIngesting(false)
    }
  }

  return (
    <div className="flex flex-col gap-6">
      {/* Header */}
      <div className="flex items-center justify-between">
        <div>
          <h1 className="text-2xl font-semibold text-text-primary">Knowledge Base</h1>
          <p className="text-sm text-text-muted mt-1">Manage knowledge sources and ingested documents</p>
        </div>
        <button
          onClick={() => setShowCreateSource(true)}
          className="btn-primary text-sm px-4 py-2"
        >
          + New Source
        </button>
      </div>

      {/* Create source modal */}
      {showCreateSource && (
        <div className="fixed inset-0 bg-black/40 flex items-center justify-center z-50">
          <div className="bg-surface-1 rounded-xl shadow-xl p-6 w-full max-w-md border border-surface-3">
            <h2 className="text-lg font-semibold text-text-primary mb-4">Create Knowledge Source</h2>
            {createError && (
              <p className="text-xs rounded px-2 py-1.5" style={{
                background: 'hsl(var(--danger) / 0.1)', color: 'hsl(var(--danger))'
              }}>{createError}</p>
            )}
            <div className="flex flex-col gap-3">
              <div>
                <label className="text-xs text-text-muted">Name</label>
                <input
                  className="input w-full mt-1"
                  value={newSourceName}
                  onChange={(e) => setNewSourceName(e.target.value)}
                  placeholder="e.g. Billing FAQ"
                />
              </div>
              <div>
                <label className="text-xs text-text-muted">Domain</label>
                <select
                  className="input w-full mt-1"
                  value={newSourceDomain}
                  onChange={(e) => setNewSourceDomain(e.target.value)}
                >
                  {['billing', 'account', 'technical', 'shipping', 'general'].map((d) => (
                    <option key={d} value={d}>{d}</option>
                  ))}
                </select>
              </div>
              <div>
                <label className="text-xs text-text-muted">Description (optional)</label>
                <input
                  className="input w-full mt-1"
                  value={newSourceDesc}
                  onChange={(e) => setNewSourceDesc(e.target.value)}
                  placeholder="Short description…"
                />
              </div>
              <div className="flex gap-2 mt-2">
                <button
                  onClick={handleCreateSource}
                  disabled={creating || !newSourceName.trim()}
                  className="flex-1 btn-primary text-sm py-2 disabled:opacity-40"
                >
                  {creating ? 'Creating…' : 'Create'}
                </button>
                <button
                  onClick={() => setShowCreateSource(false)}
                  className="flex-1 btn-ghost text-sm py-2"
                >
                  Cancel
                </button>
              </div>
            </div>
          </div>
        </div>
      )}

      {/* Ingest document modal */}
      {showIngest && selected && (
        <div className="fixed inset-0 bg-black/40 flex items-center justify-center z-50">
          <div className="bg-surface-1 rounded-xl shadow-xl p-6 w-full max-w-lg border border-surface-3">
            <h2 className="text-lg font-semibold text-text-primary mb-1">Ingest Document</h2>
            <p className="text-xs text-text-muted mb-4">Into: <strong>{selected.name}</strong></p>
            {ingestError && (
              <p className="text-xs rounded px-2 py-1.5" style={{
                background: 'hsl(var(--danger) / 0.1)', color: 'hsl(var(--danger))'
              }}>{ingestError}</p>
            )}
            <div className="flex flex-col gap-3">
              <div>
                <label className="text-xs text-text-muted">Title</label>
                <input
                  className="input w-full mt-1"
                  value={docTitle}
                  onChange={(e) => setDocTitle(e.target.value)}
                  placeholder="Document title…"
                />
              </div>
              <div>
                <label className="text-xs text-text-muted">Content</label>
                <textarea
                  className="input w-full mt-1 resize-none"
                  rows={8}
                  value={docContent}
                  onChange={(e) => setDocContent(e.target.value)}
                  placeholder="Paste document content here…"
                />
              </div>
              <div className="flex gap-2 mt-1">
                <button
                  onClick={handleIngest}
                  disabled={ingesting || !docTitle.trim() || !docContent.trim()}
                  className="flex-1 btn-primary text-sm py-2 disabled:opacity-40"
                >
                  {ingesting ? 'Ingesting…' : 'Ingest'}
                </button>
                <button
                  onClick={() => setShowIngest(false)}
                  className="flex-1 btn-ghost text-sm py-2"
                >
                  Cancel
                </button>
              </div>
            </div>
          </div>
        </div>
      )}

      {/* Main 2-panel layout */}
      <div className="grid grid-cols-[300px_1fr] gap-4">
        {/* Sources list */}
        <div className="panel p-3 flex flex-col gap-1">
          <p className="text-xs text-text-muted uppercase tracking-wide px-2 py-1">Sources</p>
          {loading && (
            <div className="flex flex-col gap-1">
              {[0,1,2].map(i => <div key={i} className="skeleton h-14 rounded-lg" />)}
            </div>
          )}
          {error && (
            <p className="text-xs px-2" style={{ color: 'hsl(var(--danger))' }}>{error}</p>
          )}
          {!loading && sources.length === 0 && (
            <div className="empty-state py-6">
              <p className="text-sm text-text-muted">No sources yet</p>
              <p className="text-xs text-text-disabled mt-1">Create a source to get started</p>
            </div>
          )}
          {sources.map((s) => (
            <button
              key={s.id}
              onClick={() => selectSource(s)}
              className="text-left rounded-lg px-3 py-2.5 transition-colors border"
              style={selected?.id === s.id ? {
                background: 'hsl(var(--brand) / 0.08)',
                borderColor: 'hsl(var(--brand) / 0.3)',
                color: 'hsl(var(--brand))',
              } : {
                borderColor: 'transparent',
                color: 'hsl(var(--text-primary))',
              }}
            >
              <div className="flex items-center gap-2">
                <span className="text-sm font-medium truncate flex-1">{s.name}</span>
                <span className={`flex-shrink-0 ${DOMAIN_CLASS[s.domain] ?? DOMAIN_CLASS.general}`}>
                  {s.domain}
                </span>
              </div>
              {s.description && (
                <p className="text-xs text-text-muted mt-0.5 truncate">{s.description}</p>
              )}
            </button>
          ))}
        </div>

        {/* Documents panel */}
        <div className="panel p-4 flex flex-col gap-3">
          {!selected ? (
            <div className="empty-state h-full">
              <p className="text-sm text-text-muted">Select a source</p>
              <p className="text-xs text-text-disabled mt-1">Choose from the list to view its documents</p>
            </div>
          ) : (
            <>
              <div className="flex items-center justify-between">
                <div>
                  <h2 className="text-base font-semibold text-text-primary">{selected.name}</h2>
                  <p className="text-xs text-text-muted">
                    domain: <span className={DOMAIN_CLASS[selected.domain] ?? DOMAIN_CLASS.general}>{selected.domain}</span>
                    {selected.description && ` — ${selected.description}`}
                  </p>
                </div>
                <button
                  onClick={() => setShowIngest(true)}
                  className="btn-primary text-xs px-3 py-1.5"
                >
                  + Ingest Document
                </button>
              </div>

              {docsLoading && (
                <div className="space-y-2">
                  {[0,1,2,3].map(i => <div key={i} className="skeleton h-8 rounded" />)}
                </div>
              )}
              {!docsLoading && documents.length === 0 && (
                <div className="empty-state">
                  <p className="text-sm text-text-muted">No documents yet</p>
                  <p className="text-xs text-text-disabled mt-1">Click &ldquo;Ingest Document&rdquo; to add content</p>
                </div>
              )}
              {!docsLoading && documents.length > 0 && (
                <div className="overflow-auto">
                  <table className="data-table">
                    <thead>
                      <tr>
                        <th>Title</th>
                        <th>Chunks</th>
                        <th>Status</th>
                        <th>Created</th>
                      </tr>
                    </thead>
                    <tbody>
                      {documents.map((doc) => (
                        <tr key={doc.id}>
                          <td className="font-medium max-w-[240px] truncate">{doc.title}</td>
                          <td className="text-text-secondary">{doc.chunk_count}</td>
                          <td>
                            <span className={DOC_STATUS_CLASS[doc.status] ?? 'badge'}>
                              {doc.status}
                            </span>
                          </td>
                          <td className="text-text-muted text-xs">
                            {new Date(doc.created_at).toLocaleDateString()}
                          </td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              )}
            </>
          )}
        </div>
      </div>
    </div>
  )
}
