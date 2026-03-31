/**
 * Research Ops Agent — 运营控制台
 * 单页应用逻辑，无需构建步骤。
 */
'use strict';

// ── 配置 ──────────────────────────────────────────────────────────────────────
const API_BASE = 'http://localhost:8011';
const AUTO_REFRESH_MS = 3000;

// ── 应用状态 ──────────────────────────────────────────────────────────────────
const state = {
  tasks: [],
  filteredTasks: [],
  selectedTaskId: null,
  selectedRunId: null,
  autoRefreshTimer: null,
};

// ── API 工具函数 ───────────────────────────────────────────────────────────────
function _apiKey() {
  return (document.getElementById('api-key-input')?.value || '').trim();
}
function _saveApiKey() {
  const key = _apiKey();
  try {
    key ? sessionStorage.setItem('roa_key', key) : sessionStorage.removeItem('roa_key');
  } catch (_) {}
}
function _restoreApiKey() {
  try {
    const saved = sessionStorage.getItem('roa_key');
    const input = document.getElementById('api-key-input');
    if (saved && input) input.value = saved;
  } catch (_) {}
}

async function api(method, path, body) {
  const headers = { 'Content-Type': 'application/json' };
  const key = _apiKey();
  if (key) headers['X-API-Key'] = key;
  const opts = { method, headers };
  if (body !== undefined) opts.body = JSON.stringify(body);
  const res = await fetch(`${API_BASE}${path}`, opts);
  if (!res.ok) {
    let msg = `HTTP ${res.status}`;
    try {
      const detail = (await res.json()).detail;
      msg = (typeof detail === 'string') ? detail
          : (detail?.message || detail?.error || JSON.stringify(detail) || msg);
    } catch (_) {}
    if (res.status === 401) { _setConnStatus('key'); throw new Error(`[401] ${msg}`); }
    if (res.status === 403) { _setConnStatus('forbidden'); throw new Error(`[403] ${msg}`); }
    throw new Error(msg);
  }
  if (res.status === 204) return null;
  return res.json();
}

function _setConnStatus(type) {
  const dot  = document.getElementById('conn-dot');
  const text = document.getElementById('conn-text');
  if (!dot || !text) return;
  if (type === 'ok') {
    dot.className = 'ok'; text.textContent = '已连接';
  } else if (type === 'connecting') {
    dot.className = 'pulse'; text.textContent = '连接中…';
  } else if (type === 'error') {
    dot.className = 'err'; text.textContent = '服务不可达';
  } else if (type === 'key') {
    dot.className = 'warn'; text.textContent = '需要 API Key';
  } else if (type === 'forbidden') {
    dot.className = 'err'; text.textContent = '拒绝访问 (403)';
  }
}

// ── HTML 转义（防 XSS） ────────────────────────────────────────────────────────
function _esc(str) {
  if (str == null) return '';
  return String(str)
    .replace(/&/g, '&amp;').replace(/</g, '&lt;')
    .replace(/>/g, '&gt;').replace(/"/g, '&quot;');
}

// ── 状态徽章 ──────────────────────────────────────────────────────────────────
const STATUS_ZH = {
  PENDING: '待处理', QUEUED: '排队中', RUNNING: '运行中',
  IN_PROGRESS: '进行中', SUCCEEDED: '成功', COMPLETED: '已完成',
  FAILED: '失败', NEEDS_REVIEW: '待审核',
  CANCELLED: '已取消', DRAFT: '草稿', APPROVED: '已批准', REJECTED: '已拒绝',
  SKIPPED: '已跳过',
};
const PRIO_ZH = { HIGH: '高', MEDIUM: '中', LOW: '低' };
const SRC_ZH = { web_search: '网络搜索', file_search: '文件搜索', mock: '模拟数据' };

function statusBadge(status) {
  const label = STATUS_ZH[status] || status;
  return `<span class="bst bst-${status}">${_esc(label)}</span>`;
}
function statusDotColor(status) {
  const m = { PENDING:'#64748b', QUEUED:'#64748b', RUNNING:'#3b82f6',
    IN_PROGRESS:'#3b82f6', SUCCEEDED:'#10b981', COMPLETED:'#10b981',
    FAILED:'#ef4444', NEEDS_REVIEW:'#f59e0b', CANCELLED:'#64748b' };
  return m[status] || '#94a3b8';
}

// ── Toast ──────────────────────────────────────────────────────────────────────
function toast(message, variant = 'ok') {
  const icons = { ok: 'bi-check-circle-fill', err: 'bi-exclamation-circle-fill',
    warn: 'bi-exclamation-triangle-fill', info: 'bi-info-circle-fill' };
  const el = document.createElement('div');
  el.className = `tst tst-${variant}`;
  el.innerHTML = `
    <i class="bi ${icons[variant] || icons.info} tst-ico"></i>
    <div class="tst-bd">${message}</div>
    <button class="tst-x" onclick="this.parentElement.remove()"><i class="bi bi-x"></i></button>`;
  document.getElementById('toast-container').prepend(el);
  setTimeout(() => el.remove(), 5000);
}

// ── 任务列表 ──────────────────────────────────────────────────────────────────
async function loadTasks() {
  _setConnStatus('connecting');
  try {
    const data = await api('GET', '/v1/tasks?limit=50');
    state.tasks = data.items || [];
    state.filteredTasks = [...state.tasks];
    renderTaskList();
    _setConnStatus('ok');
  } catch (e) {
    const isAuth = e.message.startsWith('[401') || e.message.startsWith('[403');
    if (!isAuth) _setConnStatus('error');
    const el = document.getElementById('task-list');
    if (isAuth) {
      el.innerHTML = `<div class="lrow" style="color:var(--warning)"><i class="bi bi-key me-2"></i>请在顶栏输入 API Key 后连接</div>`;
    } else {
      el.innerHTML = `<div class="lrow" style="color:var(--danger)"><i class="bi bi-wifi-off me-2"></i>${_esc(e.message)}</div>`;
    }
  }
}

function filterTasks() {
  const q = (document.getElementById('task-search')?.value || '').toLowerCase();
  state.filteredTasks = q
    ? state.tasks.filter(t => t.title.toLowerCase().includes(q) || (t.brief || '').toLowerCase().includes(q))
    : [...state.tasks];
  renderTaskList();
}

function renderTaskList() {
  const el = document.getElementById('task-list');
  if (!state.filteredTasks.length) {
    el.innerHTML = `<div class="erow"><i class="bi bi-inbox me-2"></i>${state.tasks.length ? '无匹配任务' : '暂无任务'}</div>`;
    return;
  }
  el.innerHTML = state.filteredTasks.map(t => {
    const prio = `<span class="tprio-${t.priority}">${PRIO_ZH[t.priority] || t.priority}</span>`;
    const dotCls = `tdot-${t.status}`;
    return `
      <div class="task-item ${t.id === state.selectedTaskId ? 'active' : ''}" onclick="selectTask('${t.id}')">
        <div class="task-dot ${dotCls}"></div>
        <div style="flex:1;min-width:0">
          <div class="task-item-title" title="${_esc(t.title)}">${_esc(t.title)}</div>
          <div class="task-item-meta">
            ${prio} &nbsp;·&nbsp; ${STATUS_ZH[t.status] || t.status}
          </div>
        </div>
      </div>`;
  }).join('');
}

// ── 任务详情 ──────────────────────────────────────────────────────────────────
async function selectTask(taskId) {
  state.selectedTaskId = taskId;
  state.selectedRunId = null;
  stopAutoRefresh();

  const task = state.tasks.find(t => t.id === taskId);
  if (!task) return;

  // Switch views
  document.getElementById('empty-state').style.display = 'none';
  const tc = document.getElementById('task-content');
  tc.style.display = 'flex';

  document.getElementById('task-title').textContent = task.title;
  document.getElementById('task-brief-preview').textContent =
    task.brief.length > 120 ? task.brief.slice(0, 117) + '…' : task.brief;

  const sBadge = document.getElementById('task-status-badge');
  sBadge.textContent = STATUS_ZH[task.status] || task.status;
  sBadge.className = `bst bst-${task.status}`;

  const pBadge = document.getElementById('task-priority-badge');
  pBadge.textContent = (PRIO_ZH[task.priority] || task.priority) + ' · ' + task.priority;
  pBadge.className = `bprio bprio-${task.priority}`;

  document.getElementById('btn-run').onclick = () => enqueueRun(taskId);
  document.getElementById('run-detail').style.display = 'none';

  renderTaskList();
  await loadRuns(taskId);
}

async function loadRuns(taskId) {
  let runs = [];
  try {
    runs = await api('GET', `/v1/tasks/${taskId}/runs`);
  } catch (e) {
    document.getElementById('run-chips').innerHTML =
      `<span style="font-size:12px;color:var(--danger)">${_esc(e.message)}</span>`;
    return;
  }

  const chipsEl = document.getElementById('run-chips');
  if (!runs.length) {
    chipsEl.innerHTML = `<span style="font-size:12px;color:var(--text-3)">暂无运行记录，点击「立即运行」开始</span>`;
    return;
  }

  chipsEl.innerHTML = runs.map(r => {
    const ago = r.finished_at ? timeAgo(r.finished_at)
      : r.started_at ? timeAgo(r.started_at) : '排队中';
    const dotColor = statusDotColor(r.status);
    return `
      <div class="run-chip ${r.id === state.selectedRunId ? 'active' : ''}" onclick="selectRun('${r.id}')">
        <div class="rchip-dot" style="background:${dotColor}"></div>
        <span>${r.id.slice(0, 8)}</span>
        <span style="color:var(--text-3);font-size:10.5px">${ago}</span>
      </div>`;
  }).join('');

  if (!state.selectedRunId && runs.length) {
    await selectRun(runs[0].id);
  }
}

// ── 立即运行 ──────────────────────────────────────────────────────────────────
async function enqueueRun(taskId) {
  try {
    const run = await api('POST', `/v1/tasks/${taskId}/runs`);
    toast(`运行已加入队列 — <strong>${run.id.slice(0, 8)}…</strong>`);
    await loadRuns(taskId);
    await selectRun(run.id);
    startAutoRefresh(run.id);
  } catch (e) {
    toast(_esc(e.message), 'err');
  }
}

// ── 运行详情 ──────────────────────────────────────────────────────────────────
async function selectRun(runId) {
  state.selectedRunId = runId;
  stopAutoRefresh();

  let run;
  try {
    run = await api('GET', `/v1/runs/${runId}`);
  } catch (e) {
    toast(_esc(e.message), 'err');
    return;
  }

  document.getElementById('run-detail').style.display = 'flex';
  document.getElementById('run-id-label').textContent = runId.slice(0, 8) + '…';

  const rBadge = document.getElementById('run-status-badge');
  rBadge.textContent = STATUS_ZH[run.status] || run.status;
  rBadge.className = `bst bst-${run.status}`;

  document.getElementById('run-finished-at').textContent =
    run.finished_at ? `完成于 ${timeAgo(run.finished_at)}` : '';

  // Wire tabs
  document.querySelectorAll('#run-tabbar .rtab').forEach(tab => {
    tab.onclick = async () => {
      document.querySelectorAll('#run-tabbar .rtab').forEach(t => t.classList.remove('active'));
      tab.classList.add('active');
      await showTab(tab.dataset.tab, runId, run);
    };
  });

  // Refresh run chips highlight
  await loadRuns(state.selectedTaskId);

  // Default tab: steps
  await showTab('steps', runId, run);

  if (['QUEUED', 'RUNNING'].includes(run.status)) {
    startAutoRefresh(runId);
  }
}

async function showTab(tab, runId, run) {
  ['steps','evidence','report','review','trace','governance'].forEach(t => {
    document.getElementById(`tab-${t}`).style.display = 'none';
  });
  document.getElementById(`tab-${tab}`).style.display = 'block';

  if (tab === 'steps')      await renderSteps(runId);
  else if (tab === 'evidence') await renderEvidence(runId);
  else if (tab === 'report')   await renderReport(runId);
  else if (tab === 'review')   renderReviewPanel(runId, run);
  else if (tab === 'trace')    await renderTrace(runId);
  else if (tab === 'governance') await renderGovernance(runId);
}

// ── 步骤 Tab ──────────────────────────────────────────────────────────────────
async function renderSteps(runId) {
  const el = document.getElementById('tab-steps');
  el.innerHTML = '<div class="lrow"><div class="spin"></div>加载步骤…</div>';
  let steps;
  try { steps = await api('GET', `/v1/runs/${runId}/steps`); }
  catch (e) { el.innerHTML = `<div class="lrow" style="color:var(--danger)"><i class="bi bi-exclamation-circle me-2"></i>${_esc(e.message)}</div>`; return; }

  if (!steps.length) { el.innerHTML = '<div class="erow">暂无步骤记录</div>'; return; }

  const STEP_ZH = {
    ingest_brief:'摄入简报', plan_research:'规划研究', route_tools:'分配工具',
    gather_web_evidence:'收集网络证据', gather_file_evidence:'收集文件证据',
    merge_evidence:'合并证据', synthesize_findings:'综合发现',
    draft_report:'起草报告', apply_human_review:'触发人工审核',
  };

  const statusIcon = s => {
    if (s === 'SUCCEEDED') return '<span class="sico sico-S"><i class="bi bi-check-lg"></i></span>';
    if (s === 'RUNNING')   return '<span class="sico sico-R"><i class="bi bi-arrow-repeat"></i></span>';
    if (s === 'FAILED')    return '<span class="sico sico-F"><i class="bi bi-x-lg"></i></span>';
    return '<span class="sico sico-K"><i class="bi bi-dash"></i></span>';
  };

  el.innerHTML = `
    <div class="ucard">
      <div class="ucard-hd"><i class="bi bi-list-check"></i>执行步骤（${steps.length} 个节点）</div>
      <table class="stbl">
        <thead><tr>
          <th>#</th><th>节点</th><th>状态</th><th>耗时</th><th>连接器错误</th><th>摘要</th>
        </tr></thead>
        <tbody>
          ${steps.map((s, i) => {
            const dur = (s.started_at && s.finished_at)
              ? `${((new Date(s.finished_at) - new Date(s.started_at)) / 1000).toFixed(1)}s`
              : '—';
            const connCell = s.connector_error_type
              ? `<span class="cerr">${_esc(s.connector_error_type)}</span>`
                + (s.connector_retry_count ? ` <span style="font-size:10px;color:var(--text-3)">×${s.connector_retry_count} 次重试</span>` : '')
              : '<span style="color:var(--text-3)">—</span>';
            const stepNameZh = STEP_ZH[s.step_name] || s.step_name;
            return `<tr>
              <td class="sidx">${i + 1}</td>
              <td class="sname" title="${_esc(s.step_name)}">
                ${statusIcon(s.status)}
                <code style="margin-left:6px">${_esc(s.step_name)}</code>
                ${stepNameZh !== s.step_name ? `<br><span style="font-size:10.5px;color:var(--text-3)">${_esc(stepNameZh)}</span>` : ''}
              </td>
              <td>${statusBadge(s.status)}</td>
              <td class="sdur">${dur}</td>
              <td>${connCell}</td>
              <td class="sdet" title="${_esc(s.output_summary || '')}">${_esc(s.output_summary || '—')}</td>
            </tr>`;
          }).join('')}
        </tbody>
      </table>
    </div>`;
}

// ── 证据 Tab ──────────────────────────────────────────────────────────────────
let _evItems = [];

async function renderEvidence(runId) {
  const el = document.getElementById('tab-evidence');
  el.innerHTML = '<div class="lrow"><div class="spin"></div>加载证据…</div>';
  try { _evItems = await api('GET', `/v1/runs/${runId}/evidence`); }
  catch (e) { el.innerHTML = `<div class="lrow" style="color:var(--danger)"><i class="bi bi-exclamation-circle me-2"></i>${_esc(e.message)}</div>`; return; }

  el.innerHTML = `
    <div class="fbar">
      <input type="text" class="fi" id="ev-filter" placeholder="按标题或域名筛选…" oninput="renderEvGrid()" />
      <select class="fs" id="ev-sort" onchange="renderEvGrid()">
        <option value="score-desc">评分 高→低</option>
        <option value="score-asc">评分 低→高</option>
        <option value="title-asc">标题 A→Z</option>
        <option value="source_type">来源类型</option>
      </select>
      <span class="f-count" id="ev-count"></span>
    </div>
    <div id="ev-grid"></div>`;
  renderEvGrid();
}

function renderEvGrid() {
  const filter = (document.getElementById('ev-filter')?.value || '').toLowerCase();
  const sort = document.getElementById('ev-sort')?.value || 'score-desc';
  let items = _evItems.filter(it =>
    !filter || (it.title||'').toLowerCase().includes(filter) || (it.domain||'').toLowerCase().includes(filter)
  );
  items = [...items].sort((a, b) => {
    if (sort === 'score-desc') return b.score - a.score;
    if (sort === 'score-asc')  return a.score - b.score;
    if (sort === 'title-asc')  return (a.title||'').localeCompare(b.title||'');
    return (a.source_type||'').localeCompare(b.source_type||'');
  });

  document.getElementById('ev-count').textContent = `${items.length} / ${_evItems.length} 条证据`;

  if (!items.length) {
    document.getElementById('ev-grid').innerHTML = '<div class="erow">没有匹配的证据</div>';
    return;
  }

  const scoreClass = s => s >= 0.8 ? 'ev-sh' : s >= 0.6 ? 'ev-sm' : 'ev-sl';
  const scoreColor = s => s >= 0.8 ? '#10b981' : s >= 0.6 ? '#f59e0b' : '#94a3b8';
  const srcIcon = t => t === 'web_search' ? '<i class="bi bi-globe"></i>'
    : t === 'file_search' ? '<i class="bi bi-file-earmark"></i>'
    : '<i class="bi bi-cpu"></i>';
  const srcCls = t => t === 'web_search' ? 'ev-web' : t === 'file_search' ? 'ev-file' : 'ev-mock';

  document.getElementById('ev-grid').innerHTML = `<div class="ev-grid">${items.map((it, i) => `
    <div class="ev-card">
      <div class="ev-hdr">
        <div class="ev-sico ${srcCls(it.source_type)}">${srcIcon(it.source_type)}</div>
        <span class="ev-domain" title="${_esc(it.domain || it.source_type)}">${_esc(it.domain || SRC_ZH[it.source_type] || it.source_type)}</span>
        <span class="${scoreClass(it.score)}">${it.score.toFixed(2)}</span>
      </div>
      <div class="ev-title">
        <a href="${_esc(it.source_uri)}" target="_blank" rel="noopener" title="${_esc(it.source_uri)}">
          [${i + 1}] ${_esc(it.title || it.source_uri)}
        </a>
      </div>
      <div class="ev-excerpt">${_esc(it.excerpt)}</div>
      <div class="ev-bar"><div class="ev-bar-fill" style="width:${Math.round(it.score*100)}%;background:${scoreColor(it.score)}"></div></div>
    </div>`).join('')}</div>`;
}

// ── 报告 Tab ──────────────────────────────────────────────────────────────────
async function renderReport(runId) {
  const el = document.getElementById('tab-report');
  el.innerHTML = '<div class="lrow"><div class="spin"></div>加载报告…</div>';
  let draft;
  try { draft = await api('GET', `/v1/runs/${runId}/report`); }
  catch (e) {
    if (e.message.includes('404') || e.message.toLowerCase().includes('not found')) {
      el.innerHTML = '<div class="erow"><i class="bi bi-file-earmark me-2"></i>报告尚未生成</div>';
    } else {
      el.innerHTML = `<div class="lrow" style="color:var(--danger)"><i class="bi bi-exclamation-circle me-2"></i>${_esc(e.message)}</div>`;
    }
    return;
  }

  const rendered = window.marked ? marked.parse(draft.content_markdown) : `<pre>${_esc(draft.content_markdown)}</pre>`;

  el.innerHTML = `
    <div id="report-tb">
      <span class="bst bst-${draft.status}">${STATUS_ZH[draft.status] || draft.status}</span>
      <span style="font-size:12px;color:var(--text-3)">版本 ${draft.version} &middot; ${timeAgo(draft.created_at)}</span>
      <button class="bico ms-auto" onclick="copyReport()">
        <i class="bi bi-clipboard"></i>复制内容
      </button>
    </div>
    <div id="report-body">${rendered}</div>`;
}

function copyReport() {
  const el = document.getElementById('report-body');
  if (!el) return;
  navigator.clipboard.writeText(el.innerText || el.textContent)
    .then(() => toast('报告内容已复制到剪贴板'))
    .catch(() => toast('复制失败，请手动复制', 'warn'));
}

// ── 审核 Tab ──────────────────────────────────────────────────────────────────
function renderReviewPanel(runId, run) {
  const el = document.getElementById('tab-review');
  const canApprove = run.status === 'NEEDS_REVIEW';
  const canRerun = ['NEEDS_REVIEW', 'FAILED'].includes(run.status);
  const canReview = canApprove || canRerun;

  el.innerHTML = `
    <div style="max-width:600px">
      ${run.status === 'NEEDS_REVIEW' ? `
        <div class="ualert ualert-warn">
          <i class="bi bi-exclamation-triangle-fill"></i>
          <div>此运行已触发人工审核条件，需要运算员介入后才能完成。</div>
        </div>` : ''}
      ${run.resume_from ? `
        <div class="ualert ualert-info">
          <i class="bi bi-arrow-clockwise"></i>
          <div>本次运行从断点恢复：<strong>${_esc(run.resume_from)}</strong></div>
        </div>` : ''}
      ${run.operator_note ? `
        <div class="ualert" style="background:#f8fafc;border:1px solid var(--border);color:var(--text-2)">
          <i class="bi bi-chat-left-text"></i>
          <div>运营备注：<em>${_esc(run.operator_note)}</em></div>
        </div>` : ''}

      <div class="ucard">
        <div class="ucard-hd"><i class="bi bi-person-check"></i>提交审核决定</div>
        <div class="ucard-bd">
          ${canReview ? `
          <div class="fld">
            <label class="flbl">审核人 <span style="color:var(--danger)">*</span></label>
            <input type="text" class="finput" id="rev-reviewer" placeholder="您的姓名" value="operator" />
          </div>
          <div class="fld">
            <label class="flbl">审核备注 <span class="fhint">（选填）</span></label>
            <textarea class="ftxt" id="rev-notes" rows="2" placeholder="添加说明或上下文信息…"></textarea>
          </div>
          <div class="fld">
            <label class="flbl">
              断点续跑位置
              <span class="fhint">（仅「申请重跑」有效）</span>
            </label>
            <select class="fsel" id="rev-resume-from">
              <option value="">— 完整重跑（默认）—</option>
              <option value="plan_research">plan_research — 重跑工具分配 + 证据 + 报告</option>
              <option value="route_tools">route_tools — 重跑证据 + 报告</option>
              <option value="draft_report">draft_report — 仅重跑报告（重新综合）</option>
              <option value="synthesize_findings">synthesize_findings — 仅重跑报告（复用父运行发现）</option>
            </select>
          </div>
          <div class="fld">
            <label class="flbl">
              运营备注
              <span class="fhint">（仅「申请重跑」有效）</span>
            </label>
            <input type="text" class="finput" id="rev-op-note" placeholder="例：请聚焦 2023 年以后的证据" />
          </div>
          <div class="rev-actions">
            ${canApprove ? `
            <button class="btn-approve" onclick="submitReview('${runId}','approve')">
              <i class="bi bi-check-lg"></i>批准通过
            </button>
            <button class="btn-reject" onclick="submitReview('${runId}','reject')">
              <i class="bi bi-x-lg"></i>拒绝驳回
            </button>` : ''}
            ${canRerun ? `
            <button class="btn-rerun" onclick="submitReview('${runId}','request_rerun')">
              <i class="bi bi-arrow-clockwise"></i>申请重跑
            </button>` : ''}
          </div>` : `
          <div class="erow" style="padding:12px 0">
            当前状态 ${statusBadge(run.status)} 下不可进行审核操作
          </div>`}
        </div>
      </div>
    </div>`;
}

async function submitReview(runId, action) {
  const reviewer = document.getElementById('rev-reviewer')?.value?.trim() || 'operator';
  const notes    = document.getElementById('rev-notes')?.value?.trim() || null;
  const resumeFrom  = document.getElementById('rev-resume-from')?.value || null;
  const operatorNote = document.getElementById('rev-op-note')?.value?.trim() || null;
  const body = { action, reviewer, notes };
  if (action === 'request_rerun') {
    if (resumeFrom)   body.resume_from = resumeFrom;
    if (operatorNote) body.operator_note = operatorNote;
  }
  try {
    const result = await api('POST', `/v1/runs/${runId}/review`, body);
    const ACTION_ZH = { approve:'批准', reject:'拒绝', request_rerun:'申请重跑' };
    toast(`审核已提交：<strong>${ACTION_ZH[action] || action}</strong>`);
    if (result.new_run_id) {
      toast(`新运行已创建：${result.new_run_id.slice(0, 8)}…`, 'info');
      await loadRuns(state.selectedTaskId);
      await selectRun(result.new_run_id);
    } else {
      await selectRun(runId);
      await loadRuns(state.selectedTaskId);
    }
  } catch (e) {
    toast(_esc(e.message), 'err');
  }
}

// ── 执行轨迹 Tab ──────────────────────────────────────────────────────────────
async function renderTrace(runId) {
  const el = document.getElementById('tab-trace');
  el.innerHTML = '<div class="lrow"><div class="spin"></div>加载轨迹…</div>';
  let trace;
  try { trace = await api('GET', `/v1/runs/${runId}/trace`); }
  catch (e) { el.innerHTML = `<div class="lrow" style="color:var(--danger)"><i class="bi bi-exclamation-circle me-2"></i>${_esc(e.message)}</div>`; return; }

  const parts = [];

  // Resume lineage
  if (trace.resume_from || trace.parent_run_id || trace.operator_note) {
    let box = `<div class="mbox"><div class="mbox-t"><i class="bi bi-arrow-clockwise" style="color:#3b82f6"></i>断点续跑溯源</div>`;
    if (trace.parent_run_id) box += `<div style="font-size:12px;margin-bottom:3px"><span style="color:var(--text-3)">父运行：</span><code>${_esc(trace.parent_run_id)}</code></div>`;
    if (trace.resume_from)   box += `<div style="font-size:12px;margin-bottom:3px"><span style="color:var(--text-3)">续跑checkpoint：</span><strong>${_esc(trace.resume_from)}</strong></div>`;
    if (trace.operator_note) box += `<div style="font-size:12px"><span style="color:var(--text-3)">运营备注：</span><em>${_esc(trace.operator_note)}</em></div>`;
    box += '</div>';
    parts.push(box);
  }

  // Review reasons
  if (trace.review_reasons?.length) {
    let box = `<div class="mbox" style="border-left:3px solid #f59e0b"><div class="mbox-t"><i class="bi bi-exclamation-triangle-fill" style="color:#f59e0b"></i>触发人工审核的原因</div>`;
    box += trace.review_reasons.map(r => `<span class="rbadge">${_esc(r)}</span>`).join('');
    box += '</div>';
    parts.push(box);
  }

  // Reused checkpoints
  if (trace.reused_checkpoints?.length) {
    let box = `<div class="mbox" style="border-left:3px solid #6366f1"><div class="mbox-t"><i class="bi bi-arrow-clockwise" style="color:#6366f1"></i>已复用的断点节点（跳过）</div>`;
    box += trace.reused_checkpoints.map(n => `<span class="pill-purple" style="margin:2px">${_esc(n)}</span>`).join('');
    box += '</div>';
    parts.push(box);
  }

  // Tool errors
  if (trace.tool_errors?.length) {
    let box = `<div class="mbox" style="border-left:3px solid #ef4444"><div class="mbox-t"><i class="bi bi-bug-fill" style="color:#ef4444"></i>工具错误（${trace.tool_errors.length} 条）</div>
      <table class="gtbl"><thead><tr><th>连接器</th><th>错误类型</th><th>重试</th><th>查询</th><th>错误信息</th></tr></thead><tbody>`;
    box += trace.tool_errors.map(err => `<tr class="gerr">
      <td><code>${_esc(err.connector||'—')}</code></td>
      <td><span class="cerr">${_esc(err.kind||'—')}</span></td>
      <td style="text-align:center">${err.retry_count??'—'}</td>
      <td style="color:var(--text-3);font-size:11px">${_esc(err.query||'—')}</td>
      <td style="color:var(--danger);font-size:11px">${_esc(err.error||'—')}</td>
    </tr>`).join('');
    box += '</tbody></table></div>';
    parts.push(box);
  }

  // Timeline
  const timeline = trace.timeline || [];
  if (!timeline.length && !parts.length) {
    el.innerHTML = '<div class="erow"><i class="bi bi-hourglass me-2"></i>暂无轨迹事件，请先启动 Worker 运行任务</div>';
    return;
  }

  const TYPE_ZH = { step:'步骤', evidence:'证据', review:'审核', llm_call:'LLM调用' };
  const dotClass = t => `td-${t||'other'}`;

  const tlHtml = timeline.map(ev => {
    const ts = ev.ts ? new Date(ev.ts).toLocaleTimeString('zh-CN') : '—';
    let det = '';
    if (ev.type === 'step') {
      det = `${statusBadge(ev.status)}`;
      if (ev.status === 'SKIPPED') det += ` <span style="color:var(--text-3);font-size:11px">（已跳过）</span>`;
      if (ev.detail) det += ` — <span style="color:var(--text-3);font-size:11px">${_esc(ev.detail)}</span>`;
      if (ev.connector_error_type) det += ` <span class="cerr">${_esc(ev.connector_error_type)}</span>`;
    } else if (ev.type === 'evidence') {
      det = `<a href="${_esc(ev.source_uri)}" target="_blank" rel="noopener" style="color:var(--primary)">${_esc(ev.title||ev.source_uri)}</a>
        <span class="pill-gray" style="margin-left:4px">${ev.score?.toFixed(2)??''}</span>`;
    } else if (ev.type === 'review') {
      const ACT_ZH = { approve:'批准', reject:'拒绝', request_rerun:'申请重跑' };
      det = `<strong>${ACT_ZH[ev.action]||_esc(ev.action)}</strong> — 由 ${_esc(ev.reviewer)}${ev.notes ? `：<em>${_esc(ev.notes)}</em>` : ''}`;
    } else if (ev.type === 'llm_call') {
      const errBadge = ev.error_type ? `<span class="cerr ms-1">${_esc(ev.error_type)}</span>` : '';
      det = `<span style="color:var(--text-2)">${_esc(ev.model_name)}</span>
        <span class="pill-blue" style="margin:0 4px">${_esc(ev.prompt_version)}</span>
        <span style="color:var(--text-3);font-size:11px">↑${ev.prompt_tokens}t ↓${ev.completion_tokens}t ${ev.duration_ms?.toFixed(0)}ms</span>${errBadge}`;
    }
    return `
      <div class="tl-item">
        <div class="tl-dot ${dotClass(ev.type)}"></div>
        <div class="tl-hdr">
          <span class="tl-name"><code>${_esc(ev.node_name || ev.step_name || TYPE_ZH[ev.type] || ev.type)}</code></span>
          <span class="tl-ts">${ts}</span>
        </div>
        <div class="tl-det">${det}</div>
      </div>`;
  }).join('');

  parts.push(`
    <div class="ucard">
      <div class="ucard-hd"><i class="bi bi-diagram-3"></i>事件时间线（${timeline.length} 条）<span class="ms-auto">${statusBadge(trace.status)}</span></div>
      <div class="ucard-bd">
        <div class="tline">${tlHtml}</div>
      </div>
    </div>`);

  el.innerHTML = parts.join('');
}

// ── LLM 治理 Tab ──────────────────────────────────────────────────────────────
async function renderGovernance(runId) {
  const el = document.getElementById('tab-governance');
  el.innerHTML = '<div class="lrow"><div class="spin"></div>加载治理记录…</div>';
  let trace;
  try { trace = await api('GET', `/v1/runs/${runId}/trace`); }
  catch (e) { el.innerHTML = `<div class="lrow" style="color:var(--danger)"><i class="bi bi-exclamation-circle me-2"></i>${_esc(e.message)}</div>`; return; }

  let calls = trace.llm_calls;
  if (!calls) calls = (trace.timeline||[]).filter(ev => ev.type === 'llm_call');

  const parts = [];

  // Context summary
  const ctx = [];
  if (trace.resume_from)   ctx.push(`<span><i class="bi bi-arrow-clockwise" style="color:#3b82f6;margin-right:4px"></i>断点: <strong>${_esc(trace.resume_from)}</strong></span>`);
  if (trace.parent_run_id) ctx.push(`<span><i class="bi bi-link-45deg" style="color:var(--text-3);margin-right:4px"></i>父运行: <code>${_esc(trace.parent_run_id.slice(0,8))}…</code></span>`);
  if (trace.operator_note) ctx.push(`<span><i class="bi bi-chat-left-text" style="color:var(--text-3);margin-right:4px"></i><em>${_esc(trace.operator_note)}</em></span>`);
  if (ctx.length) parts.push(`<div class="mbox" style="display:flex;flex-wrap:wrap;gap:12px">${ctx.join('')}</div>`);

  // Review reasons
  if (trace.review_reasons?.length) {
    parts.push(`<div class="mbox" style="border-left:3px solid #f59e0b">
      <div class="mbox-t"><i class="bi bi-exclamation-triangle-fill" style="color:#f59e0b"></i>审核触发原因</div>
      ${trace.review_reasons.map(r => `<span class="rbadge">${_esc(r)}</span>`).join('')}
    </div>`);
  }

  // Tool errors
  const errs = trace.tool_errors || [];
  if (errs.length) {
    parts.push(`<div class="mbox" style="border-left:3px solid #ef4444">
      <div class="mbox-t"><i class="bi bi-bug-fill" style="color:#ef4444"></i>工具错误（${errs.length} 条）</div>
      <table class="gtbl"><thead><tr><th>连接器</th><th>错误类型</th><th>重试次数</th><th>查询</th></tr></thead><tbody>
        ${errs.map(e => `<tr class="gerr">
          <td><code>${_esc(e.connector||'—')}</code></td>
          <td><span class="cerr">${_esc(e.kind||'—')}</span></td>
          <td style="text-align:center">${e.retry_count??'—'}</td>
          <td style="color:var(--text-3);font-size:11px;max-width:180px;overflow:hidden;text-overflow:ellipsis;white-space:nowrap" title="${_esc(e.query||'')}">${_esc(e.query||'—')}</td>
        </tr>`).join('')}
      </tbody></table>
    </div>`);
  }

  if (!calls?.length) {
    parts.push('<div class="erow"><i class="bi bi-cpu me-2"></i>暂无 LLM 调用记录，请先运行工作流</div>');
    el.innerHTML = parts.join('');
    return;
  }

  const totalPT = calls.reduce((s, c) => s + (c.prompt_tokens || 0), 0);
  const totalCT = calls.reduce((s, c) => s + (c.completion_tokens || 0), 0);
  const totalMs = calls.reduce((s, c) => s + (c.duration_ms || 0), 0);
  const errCnt  = calls.filter(c => c.error_type).length;

  parts.push(`
    <div class="gstats">
      <div class="gstat">
        <div class="gstat-ico"><i class="bi bi-cpu" style="color:#6366f1"></i></div>
        <div class="gstat-val">${calls.length}</div>
        <div class="gstat-lbl">LLM 调用次数</div>
      </div>
      <div class="gstat">
        <div class="gstat-ico"><i class="bi bi-arrow-up" style="color:#3b82f6"></i></div>
        <div class="gstat-val">${totalPT.toLocaleString()}</div>
        <div class="gstat-lbl">输入 Token</div>
      </div>
      <div class="gstat">
        <div class="gstat-ico"><i class="bi bi-arrow-down" style="color:#10b981"></i></div>
        <div class="gstat-val">${totalCT.toLocaleString()}</div>
        <div class="gstat-lbl">输出 Token</div>
      </div>
      <div class="gstat">
        <div class="gstat-ico"><i class="bi bi-clock" style="color:#f59e0b"></i></div>
        <div class="gstat-val">${(totalMs/1000).toFixed(1)}s</div>
        <div class="gstat-lbl">总耗时</div>
      </div>
      ${errCnt ? `<div class="gstat" style="border-color:#fecaca">
        <div class="gstat-ico"><i class="bi bi-bug-fill" style="color:#ef4444"></i></div>
        <div class="gstat-val" style="color:#ef4444">${errCnt}</div>
        <div class="gstat-lbl">LLM 错误</div>
      </div>` : ''}
    </div>
    <div class="ucard">
      <div class="ucard-hd"><i class="bi bi-table"></i>LLM 调用明细</div>
      <div style="overflow-x:auto">
      <table class="gtbl">
        <thead><tr>
          <th>#</th><th>节点</th><th>模型</th><th>Prompt 版本</th>
          <th style="text-align:right">输入↑</th>
          <th style="text-align:right">输出↓</th>
          <th style="text-align:right">耗时</th>
          <th>错误</th>
        </tr></thead>
        <tbody>
          ${calls.map((c, i) => `
            <tr class="${c.error_type ? 'gerr' : ''}">
              <td style="color:var(--text-3)">${i + 1}</td>
              <td><code>${_esc(c.node_name)}</code></td>
              <td style="color:var(--text-3);font-size:11.5px">${_esc(c.model_name)}</td>
              <td><span class="pill-blue">${_esc(c.prompt_version)}</span></td>
              <td style="text-align:right">${c.prompt_tokens??'—'}</td>
              <td style="text-align:right">${c.completion_tokens??'—'}</td>
              <td style="text-align:right;color:var(--text-3)">${c.duration_ms!=null?c.duration_ms.toFixed(1)+'ms':'—'}</td>
              <td>${c.error_type?`<span class="cerr">${_esc(c.error_type)}</span>`:'<span style="color:var(--text-3)">—</span>'}</td>
            </tr>`).join('')}
        </tbody>
      </table>
      </div>
    </div>`);

  el.innerHTML = parts.join('');
}

// ── 自动刷新 ──────────────────────────────────────────────────────────────────
function startAutoRefresh(runId) {
  stopAutoRefresh();
  state.autoRefreshTimer = setInterval(async () => {
    try {
      const run = await api('GET', `/v1/runs/${runId}`);
      const badge = document.getElementById('run-status-badge');
      if (badge) { badge.textContent = STATUS_ZH[run.status] || run.status; badge.className = `bst bst-${run.status}`; }
      if (!['QUEUED', 'RUNNING'].includes(run.status)) {
        stopAutoRefresh();
        await selectRun(runId);
        await loadRuns(state.selectedTaskId);
      }
    } catch (e) {
      if (e && e.message && (e.message.startsWith('[401') || e.message.startsWith('[403'))) {
        stopAutoRefresh();
        toast('自动刷新已停止：' + _esc(e.message), 'err');
      }
      // transient network errors: silently continue until next tick
    }
  }, AUTO_REFRESH_MS);
}
function stopAutoRefresh() {
  if (state.autoRefreshTimer) { clearInterval(state.autoRefreshTimer); state.autoRefreshTimer = null; }
}

// ── 模态框 ────────────────────────────────────────────────────────────────────
function openModal() {
  document.getElementById('modal-new-task').style.display = 'flex';
  document.getElementById('new-task-title').focus();
}
function closeModal() {
  document.getElementById('modal-new-task').style.display = 'none';
}

document.getElementById('btn-new-task').addEventListener('click', openModal);
document.addEventListener('keydown', e => { if (e.key === 'Escape') closeModal(); });

document.getElementById('btn-create-task').addEventListener('click', async () => {
  const title    = document.getElementById('new-task-title').value.trim();
  const brief    = document.getElementById('new-task-brief').value.trim();
  const priority = document.getElementById('new-task-priority').value;
  if (!title || !brief) { toast('标题和研究简报不能为空', 'warn'); return; }
  try {
    const task = await api('POST', '/v1/tasks', { title, brief, priority });
    toast(`任务已创建：<strong>${_esc(task.title)}</strong>`);
    closeModal();
    document.getElementById('new-task-title').value = '';
    document.getElementById('new-task-brief').value = '';
    await loadTasks();
    await selectTask(task.id);
  } catch (e) {
    toast(_esc(e.message), 'err');
  }
});

// ── 时间格式化 ────────────────────────────────────────────────────────────────
function timeAgo(iso) {
  const diff = (Date.now() - new Date(iso).getTime()) / 1000;
  if (diff < 60)    return `${Math.round(diff)} 秒前`;
  if (diff < 3600)  return `${Math.round(diff / 60)} 分钟前`;
  if (diff < 86400) return `${Math.round(diff / 3600)} 小时前`;
  return new Date(iso).toLocaleDateString('zh-CN');
}

// ── 初始化 ────────────────────────────────────────────────────────────────────
_restoreApiKey();

document.getElementById('api-key-input')?.addEventListener('change', () => {
  _saveApiKey();
  _setConnStatus('connecting');
  loadTasks();
});

loadTasks();
