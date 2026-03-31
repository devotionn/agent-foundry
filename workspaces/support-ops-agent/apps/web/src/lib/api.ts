/**
 * API client — typed fetch wrapper for the support-ops API.
 * Phase 2: ticket CRUD, agent runs, messages, reviews.
 */

const API_BASE = process.env.NEXT_PUBLIC_API_URL ?? 'http://localhost:8000/api/v1'

/**
 * API key resolved at module load from NEXT_PUBLIC_API_KEY.
 * In production this should be a short-lived session token or injected server-side.
 * Never log or expose this value to end users.
 */
const API_KEY = process.env.NEXT_PUBLIC_API_KEY ?? ''

// ── Error types ────────────────────────────────────────────

export class ApiError extends Error {
  constructor(
    public status: number,
    public code: string,
    message: string,
  ) {
    super(message)
    this.name = 'ApiError'
  }
}

/** Thrown on HTTP 401 — caller should redirect to login or show auth error. */
export class UnauthorizedError extends ApiError {
  constructor(message = 'Authentication required') {
    super(401, 'UNAUTHORIZED', message)
    this.name = 'UnauthorizedError'
  }
}

/** Thrown on HTTP 403 — caller should show permission-denied message. */
export class ForbiddenError extends ApiError {
  constructor(message = 'You do not have permission to perform this action') {
    super(403, 'FORBIDDEN', message)
    this.name = 'ForbiddenError'
  }
}

async function apiFetch<T>(path: string, init?: RequestInit): Promise<T> {
  const authHeaders: Record<string, string> = API_KEY
    ? { 'X-API-Key': API_KEY }
    : {}

  const res = await fetch(`${API_BASE}${path}`, {
    ...init,
    headers: {
      'Content-Type': 'application/json',
      ...authHeaders,
      ...init?.headers,
    },
  })

  if (!res.ok) {
    const body = await res.json().catch(() => ({}))
    const detail = body?.detail ?? {}
    const code: string = detail?.error ?? 'UNKNOWN'
    const message: string = detail?.message ?? res.statusText

    if (res.status === 401) throw new UnauthorizedError(message)
    if (res.status === 403) throw new ForbiddenError(message)
    throw new ApiError(res.status, code, message)
  }

  return res.json() as Promise<T>
}

// ── Types (mirror Pydantic schemas) ──────────────────────────

export type TicketStatus =
  | 'OPEN' | 'CLASSIFYING' | 'PENDING_REVIEW'
  | 'AUTO_DRAFT' | 'APPROVED' | 'RESOLVED' | 'ESCALATED'

export type TicketPriority = 'LOW' | 'MEDIUM' | 'HIGH' | 'URGENT'

export interface Ticket {
  id: string
  subject: string
  body: string
  customer_email: string
  source_channel: string
  status: TicketStatus
  category: string | null
  sub_category: string | null
  confidence: number | null
  priority: TicketPriority | null
  current_run_id: string | null
  escalation_reason: string | null
  escalated_to: string | null
  version: number
  created_at: string
  updated_at: string
  resolved_at: string | null
}

export interface TicketListResponse {
  items: Ticket[]
  total: number
  offset: number
  limit: number
}

export interface AgentRun {
  id: string
  ticket_id: string
  status: 'QUEUED' | 'RUNNING' | 'COMPLETED' | 'FAILED'
  total_prompt_tokens: number
  total_completion_tokens: number
  error_message: string | null
  started_at: string
  completed_at: string | null
}

export interface Draft {
  id: string
  ticket_id: string
  run_id: string
  content: string
  citations: string | null
  char_count: number
  draft_type: string
  version: number
  created_at: string
}

export interface Message {
  id: string
  ticket_id: string
  direction: 'inbound' | 'outbound'
  body: string
  sender: string
  source: string
  draft_id: string | null
  sent_at: string
}

// ── Resource methods ─────────────────────────────────────────

export const ticketApi = {
  list: (p?: { offset?: number; limit?: number; status?: string; category?: string }) => {
    const qs = new URLSearchParams(
      Object.fromEntries(
        Object.entries(p ?? {})
          .filter(([, v]) => v != null)
          .map(([k, v]) => [k, String(v)]),
      ),
    )
    return apiFetch<TicketListResponse>(`/tickets?${qs}`)
  },
  get: (id: string) => apiFetch<Ticket>(`/tickets/${id}`),
  create: (payload: { subject: string; body: string; customer_email: string; source_channel?: string }) =>
    apiFetch<Ticket>('/tickets', { method: 'POST', body: JSON.stringify(payload) }),
}

export const agentApi = {
  triggerRun: (ticketId: string) =>
    apiFetch<AgentRun>(`/tickets/${ticketId}/agent/runs`, { method: 'POST' }),
  getRun: (ticketId: string, runId: string) =>
    apiFetch<AgentRun>(`/tickets/${ticketId}/agent/runs/${runId}`),
}

export const messageApi = {
  list: (ticketId: string) =>
    apiFetch<Message[]>(`/tickets/${ticketId}/messages`),
  add: (ticketId: string, payload: { body: string; direction: string; draft_id?: string }) =>
    apiFetch<Message>(`/tickets/${ticketId}/messages`, {
      method: 'POST',
      body: JSON.stringify(payload),
    }),
}

export type ResumeStrategy = 'draft_response' | 'rewrite_query_if_needed' | 'retrieve_knowledge'

export const reviewApi = {
  submit: (
    ticketId: string,
    payload: {
      action: 'approve' | 'reject' | 'escalate'
      draft_id: string
      version: number
      final_reply?: string
      reject_reason?: string
      /** Which pipeline node to resume from on next agent run (reject only) */
      resume_from?: ResumeStrategy
      /** Free-text instruction injected into the next rewrite/draft prompt (reject only) */
      operator_hint?: string
      escalate_to?: string
      escalate_reason?: string
    },
  ) =>
    apiFetch(`/tickets/${ticketId}/reviews`, {
      method: 'POST',
      body: JSON.stringify(payload),
    }),
}

// ── Knowledge API ──────────────────────────────────────────

export interface KnowledgeSource {
  id: string
  name: string
  domain: string
  description: string | null
  is_active: boolean
  created_at: string
}

export interface KnowledgeDocument {
  id: string
  source_id: string
  title: string
  content_hash: string
  chunk_count: number
  status: 'PENDING' | 'INDEXING' | 'INDEXED' | 'FAILED'
  error_message: string | null
  created_at: string
  indexed_at: string | null
}

export interface ChunkResult {
  id: string
  content: string
  source: string
  doc_id: string
  chunk_index: number
  similarity: number
}

export const knowledgeApi = {
  listSources: () => apiFetch<KnowledgeSource[]>('/knowledge/sources'),
  createSource: (payload: { name: string; domain: string; description?: string }) =>
    apiFetch<KnowledgeSource>('/knowledge/sources', { method: 'POST', body: JSON.stringify(payload) }),
  listDocuments: (sourceId: string) =>
    apiFetch<KnowledgeDocument[]>(`/knowledge/sources/${sourceId}/documents`),
  ingestDocument: (sourceId: string, payload: { title: string; content: string }) =>
    apiFetch<KnowledgeDocument>(`/knowledge/sources/${sourceId}/documents`, {
      method: 'POST',
      body: JSON.stringify(payload),
    }),
  search: (payload: { query: string; domain?: string; n_results?: number }) =>
    apiFetch<ChunkResult[]>('/knowledge/search', { method: 'POST', body: JSON.stringify(payload) }),
}

// ── Traces / Timeline API ─────────────────────────────────

export interface TimelineEvent {
  type: 'audit' | 'agent_step'
  created_at: string | null
  // audit fields
  action?: string
  actor?: string
  detail?: Record<string, unknown>
  // agent_step fields
  node_name?: string
  sequence_order?: number
  run_id?: string
  duration_ms?: number | null
  // LLM governance
  llm_model?: string | null
  prompt_tokens?: number | null
  completion_tokens?: number | null
  prompt_version?: string | null
  temperature?: number | null
  max_tokens?: number | null
  // Error classification
  error?: string | null
  error_type?: string | null
  // Summaries
  input_summary?: Record<string, unknown>
  output_summary?: Record<string, unknown>
  // Prompt (only populated when store_full_prompt is enabled server-side)
  full_prompt?: string | null
  // Structured retrieval info (only present for node_name === 'retrieve_knowledge')
  retrieval_step?: {
    chunks_returned: number
    top_chunks: Array<{
      chunk_id: string
      source: string
      similarity: number
      rrf_score: number
      rerank_score: number
      vector_rank: number
      keyword_rank: number
      excerpt: string
    }>
    query: string
    domain: string | null
    is_rewrite: boolean
  }
}

export interface StepGovernance {
  run_id: string
  node_name: string
  sequence_order: number
  llm_model: string | null
  prompt_version: string | null
  temperature: number | null
  max_tokens: number | null
  prompt_tokens: number | null
  completion_tokens: number | null
  duration_ms: number | null
  error_type: string | null
  has_error: boolean
}

export interface RetrievalTrace {
  run_id: string
  pass: 'first' | 'rewrite'
  query: string
  domain: string | null
  n_returned: number
  top_chunks: TimelineEvent['retrieval_step'] extends undefined ? never : NonNullable<TimelineEvent['retrieval_step']>['top_chunks']
  duration_ms: number | null
}

export interface TraceResponse {
  ticket_id: string
  ticket_status: string
  risk_level: string | null
  risk_flags: string[]
  policy_flags: string[]
  hitl_reason: string | null
  /** Structured per-pass retrieval trace for the retrieve_knowledge steps */
  retrieval_trace: RetrievalTrace[]
  /** Per-step governance summary for dashboard / quick debugging */
  steps_governance: StepGovernance[]
  /** Whether store_full_prompt is enabled on the server */
  store_full_prompt_enabled: boolean
  timeline: TimelineEvent[]
  runs: AgentRun[]
  drafts: {
    id: string
    content: string
    citations: string | null
    draft_type: string
    char_count: number
    created_at: string
  }[]
  reviews: {
    id: string
    action: string
    reviewer_actor: string
    final_reply: string | null
    reject_reason: string | null
    resume_from: ResumeStrategy | null
    operator_hint: string | null
    escalate_to: string | null
    escalate_reason: string | null
    reviewed_at: string
  }[]
}

export interface ReviewTrace {
  ticket_id: string
  ticket_status: string
  latest_draft: TraceResponse['drafts'][0] | null
  reviews: TraceResponse['reviews']
}

export const traceApi = {
  getTrace: (ticketId: string) => apiFetch<TraceResponse>(`/traces/${ticketId}`),
  getReviewTrace: (ticketId: string) => apiFetch<ReviewTrace>(`/traces/${ticketId}/review`),
}

export const healthApi = {
  check: () => apiFetch<{ status: string; version: string }>('/health'),
}

// ── Eval API ──────────────────────────────────────────────

export interface EvalMetrics {
  // Volume
  total: number
  // Pipeline quality
  hitl_rate: number
  avg_confidence: number
  avg_chunks_retrieved: number
  rewrite_rate: number
  // Distribution breakdowns
  category_distribution: Record<string, number>
  retrieval_quality_distribution: Record<string, number>
  first_hit_quality_distribution: Record<string, number>
  draft_type_distribution: Record<string, number>
  hitl_reason_distribution: Record<string, number>
  operator_action_distribution: Record<string, number>
  // Governance / prompt-management
  prompt_version_distribution: Record<string, number>
  model_distribution: Record<string, number>
  avg_total_duration_ms: number
  avg_llm_call_count: number
  schema_error_rate: number
}

export const evalApi = {
  getSummary: (p?: { from_date?: string; to_date?: string }) => {
    const qs = new URLSearchParams(
      Object.fromEntries(Object.entries(p ?? {}).filter(([, v]) => v != null).map(([k, v]) => [k, String(v)]))
    )
    return apiFetch<EvalMetrics>(`/eval/summary?${qs}`)
  },
}

// ── Audit API ─────────────────────────────────────────────

export interface AuditEvent {
  id: string
  ticket_id: string | null
  actor: string
  action: string
  detail: Record<string, unknown> | null
  created_at: string
}

export interface AuditListResponse {
  items: AuditEvent[]
  total: number
  offset: number
  limit: number
}

export const auditApi = {
  list: (p?: {
    ticket_id?: string
    actor?: string
    action?: string
    from_date?: string
    to_date?: string
    offset?: number
    limit?: number
  }) => {
    const qs = new URLSearchParams(
      Object.fromEntries(
        Object.entries(p ?? {})
          .filter(([, v]) => v != null)
          .map(([k, v]) => [k, String(v)]),
      ),
    )
    return apiFetch<AuditListResponse>(`/audit?${qs}`)
  },
}

// ── Admin API ─────────────────────────────────────────────

export interface AdminSettings {
  hitl_confidence_threshold: number
  query_rewrite_max_attempts: number
  kb_retrieval_n_results: number
  kb_grade_min_relevance: number
  llm_model: string
  debug: boolean
  store_full_prompt: boolean
  log_level: string
}

export const adminApi = {
  getSettings: () => apiFetch<AdminSettings>('/admin/settings'),
  patchSettings: (payload: Partial<AdminSettings>) =>
    apiFetch<{ updated: Partial<AdminSettings>; message: string }>('/admin/settings', {
      method: 'PATCH',
      body: JSON.stringify(payload),
    }),
}

