# Support Ops Agent — 前端 UI/UX 规范

**版本：** 0.1.0  
**日期：** 2026-03-29  
**配套文档：** `design-system.md`（色板、字体、组件原子规范）

---

## 一、产品形态：为什么是工作台而不是聊天窗口

### 1.1 核心论点

聊天窗口的设计假设是：**用户要表达意图，系统要回应**。这适合文档问答、代码助手。

Support Ops Console 的设计假设是：**系统已产出结论，用户要审阅决策**。操作员每天处理 20-100 张工单，面对的是队列、优先级、分类、草稿、证据——而不是一个等待输入的光标。

| 维度     | 聊天窗口               | 工作台 Console             |
| -------- | ---------------------- | -------------------------- |
| 信息呈现 | 时序对话气泡           | 结构化列表 + 详情面板      |
| 操作模式 | 输入 → 等待 → 阅读     | 扫描 → 选择 → 决策         |
| 核心动作 | 发送消息               | 审批 / 编辑 / 升级 / 解决  |
| 信息密度 | 低（气泡浪费垂直空间） | 高（队列可见 15+ 条）      |
| 并行处理 | 不支持（单线程对话）   | 支持（筛选 + 跳转 + 对比） |
| 操作主体 | 用户发起               | 系统主动，用户响应         |

### 1.2 标杆参考

产品形态对标：**Linear、Zendesk（工作台视图）、Linear + PagerDuty 的混合体**。  
视觉语言对标：**Vercel Dashboard、Retool、Supabase**（深色底、精密排版、数据密集）。

明确排除：任何带"左侧历史会话列表 + 中间气泡 + 底部输入框"的布局。

---

## 二、信息架构

```
Support Ops Console
├── Dashboard                   /                    全局概览，关键指标 + 待办摘要
├── Tickets                     /tickets
│   ├── Queue                   /tickets             工单队列（主工作区）
│   └── Detail                  /tickets/[id]        单张工单详情 + 操作
├── Knowledge                   /knowledge           KB 文档管理
├── Evaluation                  /eval                评测指标 Dashboard
│   └── Run Detail              /eval/runs/[id]      单次 eval run 详情
├── Traces                      /traces              Agent 执行追踪
│   └── Trace Detail            /traces/[ticket_id]  单张工单的完整 trace
└── Settings                    /settings            系统配置（admin only）
    ├── API Keys                 /settings/keys
    ├── Thresholds               /settings/thresholds
    └── Team                     /settings/team
```

**一级导航：** 左侧垂直 sidebar，图标 + 文字标签，宽 240px，可折叠至 56px（仅图标）。  
**二级导航：** 在页面内部通过 Tab 或 Section Header 区分，不增加嵌套 sidebar 层级。

---

## 三、全局布局

```
┌─────────────────────────────────────────────────────────┐
│ [Logo]  Support Ops          [Search]    [Bell] [Avatar] │  ← Top Bar  48px
├──────────┬──────────────────────────────────────────────┤
│          │                                               │
│  Sidebar │              Main Content Area               │
│  240px   │              (flex-1, overflow-y: auto)       │
│          │                                               │
│  ● Dashboard              Content depends on route      │
│  ● Tickets   [12]                                        │
│  ● Knowledge                                             │
│  ● Evaluation                                            │
│  ● Traces                                                │
│  ──────────                                              │
│  ● Settings               (admin only)                  │
│          │                                               │
└──────────┴──────────────────────────────────────────────┘
```

- **Top Bar（48px）：** Logo 左，全局搜索居中，通知铃 + 用户头像右。背景色 `surface-1`。
- **Sidebar（240px）：** 导航项 + badge（待处理数量）。底部固定 Settings 入口。`surface-0` 背景。
- **Main Content：** `bg-base`，内边距 `px-6 py-5`，最大宽度 `max-w-screen-xl`，超宽屏居中。

---

## 四、页面设计

---

### 4.1 Dashboard `/`

**目标：** 操作员打开系统后 3 秒内了解"今天需要做什么"。

#### 布局

```
┌─────────────────────────────────────────────────────────┐
│  Good morning, Alex ·  Today is Monday, Mar 29          │
│                                                         │
│  ┌──────────┐ ┌──────────┐ ┌──────────┐ ┌──────────┐  │
│  │ PENDING  │ │  AUTO    │ │ESCALATED │ │ RESOLVED │  │
│  │ REVIEW   │ │  DRAFT   │ │          │ │  TODAY   │  │
│  │   8      │ │   5      │ │    2     │ │   23     │  │
│  │ ↑3 vs 昨天│ │          │ │ ↑1       │ │          │  │
│  └──────────┘ └──────────┘ └──────────┘ └──────────┘  │
│                                                         │
│  ┌─────────────────────────┐ ┌──────────────────────┐  │
│  │  Needs Attention        │ │  Eval Snapshot       │  │
│  │  (PENDING + ESCALATED)  │ │                      │  │
│  │  ─────────────────────  │ │  HITL Rate    38%    │  │
│  │  [TK-042] Cannot login  │ │  Avg Conf     0.81   │  │
│  │  billing · HIGH · 2h ago│ │  Edit Rate    22%    │  │
│  │  [TK-039] Refund issue  │ │  Escalate     8%     │  │
│  │  account · URGENT · 4h  │ │                      │  │
│  │  [TK-035] Contract disp │ │  [View Full Dashboard]│  │
│  │  [View all →]           │ │                      │  │
│  └─────────────────────────┘ └──────────────────────┘  │
│                                                         │
│  ┌─────────────────────────────────────────────────┐   │
│  │  Recent Activity (last 2h)                      │   │
│  │  14:23  You approved TK-041 · billing           │   │
│  │  14:18  Agent completed TK-042 → PENDING_REVIEW │   │
│  │  13:55  Sarah escalated TK-039 → legal-team     │   │
│  └─────────────────────────────────────────────────┘   │
└─────────────────────────────────────────────────────────┘
```

#### 组件清单

- **Stat Card（×4）：** 大数字 + label + delta badge（绿/红箭头 + 相比昨天的变化量）。点击直接跳转到对应状态筛选的队列。
- **Needs Attention Panel：** 最多显示 5 条 PENDING_REVIEW + ESCALATED，按创建时间倒序。每行显示：ticket ID、subject（截断）、category badge、priority badge、相对时间。
- **Eval Snapshot：** 4 个核心指标只读展示。有"View Full Dashboard"链接。
- **Recent Activity：** 最近 10 条 audit events，actor + action + ticket ref，时间戳左对齐。

---

### 4.2 Ticket Queue `/tickets`

**目标：** 主工作区。操作员在这里完成 80% 的日常操作。信息密度第一。

#### 布局

```
┌─────────────────────────────────────────────────────────┐
│  Tickets                              [+ New Ticket]    │
│                                                         │
│  [All] [Pending Review 8] [Auto Draft 5] [Escalated 2]  │
│  [Open] [Approved] [Resolved]                           │
│                                                         │
│  Search: [________________________]  Priority: [All ▾]  │
│          Category: [All ▾]           Sort: [Newest ▾]   │
│                                                         │
│  ┌─────────────────────────────────────────────────┐   │
│  │ □  ID      Subject            Cat    Pri  Conf  Status      Age   │
│  ├─────────────────────────────────────────────────┤   │
│  │ □  TK-042  Cannot login       account HIGH 54% [PENDING]  2h    │
│  │ □  TK-041  Refund not issued  billing HIGH 91% [AUTO]     3h    │
│  │ □  TK-039  Contract dispute   billing URGENT —  [ESCALATED] 4h  │
│  │ □  TK-038  Password reset     account MED  88% [AUTO]     5h    │
│  │ □  TK-037  Shipping delay     shipping LOW 76% [AUTO]     6h    │
│  │    …                                                      │
│  └─────────────────────────────────────────────────┘   │
│                                                         │
│  Showing 1–25 of 47        [← Prev]  [1] [2]  [Next →]  │
└─────────────────────────────────────────────────────────┘
```

#### 组件详细规范

**Status Tab Bar：**

- 每个 Tab 显示 label + 实时数量 badge
- 活跃 Tab：`border-bottom: 2px solid accent-blue`，文字 `text-primary`
- 非活跃：`text-tertiary`
- Tabs：`All` / `Pending Review` / `Auto Draft` / `Escalated` / `Open` / `Approved` / `Resolved`

**Search + Filter Bar：**

- 搜索框占满，`placeholder="Search by subject, email, ID…"`，300ms debounce
- Priority 下拉：`All / URGENT / HIGH / MEDIUM / LOW`
- Category 下拉：`All / billing / account / technical / shipping / general`
- Sort 下拉：`Newest / Oldest / Priority ↓ / Confidence ↑`
- 所有筛选状态写入 URL query params，支持分享 + 刷新保持状态

**Table：**

| 列         | 宽度   | 内容                                                               |
| ---------- | ------ | ------------------------------------------------------------------ |
| Checkbox   | 32px   | 批量选择（MVP 可无操作，结构预留）                                 |
| ID         | 72px   | `TK-042`，等宽字体，灰色，点击跳转                                 |
| Subject    | flex-1 | 截断，最多显示 60 字符，hover 显示 tooltip 全文                    |
| Category   | 88px   | Pill badge，各类别有固定底色                                       |
| Priority   | 72px   | Pill badge，URGENT=红，HIGH=橙，MEDIUM=黄，LOW=灰                  |
| Confidence | 64px   | 百分比，`< 75%` 显示为橙色，`≥ 75%` 显示为绿色，ESCALATED 显示 `—` |
| Status     | 112px  | Status Badge（见 design-system.md）                                |
| Age        | 64px   | 相对时间（`2h`、`1d`），hover 显示精确时间                         |

**行交互：**

- Hover：行背景 `surface-hover`，右侧出现快捷操作按钮（仅 PENDING/AUTO 状态显示 `Quick Approve`）
- Click：跳转到 `/tickets/[id]`
- 行左侧 2px 竖条：URGENT=红，HIGH=橙，其余隐藏

**批量操作栏（选中时出现，浮动在底部）：**

```
[2 tickets selected]  [Assign to…]  [Mark Resolved]  [Clear]
```

---

### 4.3 Ticket Detail `/tickets/[id]`

**目标：** 这是系统最重要的页面。操作员在此完成审阅、编辑、审批、升级全过程。

#### 布局（三栏）

```
┌─────────────────────────────────────────────────────────────────────────┐
│  ← Tickets  /  TK-042                                                   │
│  Cannot login to account                          [PENDING REVIEW] HIGH  │
├─────────────────────┬──────────────────────────┬────────────────────────┤
│                     │                          │                        │
│   LEFT PANEL        │   CENTER PANEL           │   RIGHT PANEL          │
│   (280px)           │   (flex-1)               │   (320px)              │
│                     │                          │                        │
│   Ticket Info       │   Draft Review           │   Evidence             │
│   ───────────       │   ──────────────         │   ────────             │
│   From:             │                          │   KB Sources (3)       │
│   user@example.com  │   [Draft Reply Text]     │   ┌──────────────┐    │
│                     │   (editable textarea)    │   │billing-faq   │    │
│   Category          │                          │   │ "Refund pol…"│    │
│   billing           │                          │   └──────────────┘    │
│                     │                          │   ┌──────────────┐    │
│   Priority          │   Char count: 245        │   │account-reset │    │
│   HIGH              │                          │   │ "Password r…"│    │
│                     │   [Approve & Send]       │   └──────────────┘    │
│   Confidence        │   [Escalate ▾]           │                        │
│   54%  ⚠            │                          │   Classification       │
│                     │                          │   ────────────         │
│   Created           │                          │   category  billing    │
│   2h ago            │                          │   priority  HIGH       │
│                     │                          │   confidence 54% ⚠     │
│   Assigned to       │                          │                        │
│   —                 │   ─────────────────────  │   Audit Trail          │
│                     │                          │   ────────────         │
│   Customer Body     │   Audit Trail            │   (short version,      │
│   ─────────────     │   (timeline)             │    last 3 events)      │
│   [Full ticket      │                          │   [View full →]        │
│    content here,    │                          │                        │
│    scrollable]      │                          │                        │
│                     │                          │                        │
└─────────────────────┴──────────────────────────┴────────────────────────┘
```

#### 三栏详细规范

**左栏 — Ticket Metadata（静态信息）**

- 顶部：客户邮箱（可点击，未来打开客户历史）
- Classification block：Category badge + Priority badge + Confidence 数字（`< 75%` 加橙色警告图标）
- Timestamp：`Created 2h ago (Mar 29, 14:23)`
- Assigned to：`—` 或操作员名字
- Separator line
- **Customer Message block**（重要）：完整工单原文，深色底浅色字，`font-mono text-sm`，`rounded-lg p-4`，最大高度 320px，可滚动
- 底部：`Customer email: user@example.com` 小字灰色

**中栏 — Draft Review（核心操作区）**

- **Section Header：** `Draft Reply` + 右侧 `Generated by Agent · qwen-plus · 2.3s`（小字灰色）
- **Textarea：**
  - 背景 `surface-2`，`border-1` 默认，focus 时 `border-accent-blue ring-2`
  - `min-height: 180px`，自动扩展
  - `font-size: 14px`，`line-height: 1.6`
  - 右下角字数计数 `245 / 500`
  - 顶部右侧 `Reset to original` 小链接（修改后出现）
- **Action Bar（textarea 下方）：**
  - `[Approve & Send]`：绿色主按钮，`bg-green-600`，点击后 loading spinner，完成后 status 变 APPROVED
  - `[Escalate ▾]`：outlined 红色，点击展开 dropdown 或 inline 表单
  - 两个按钮之间的空间用 `flex-1` 分隔
- **Escalate Inline Form（展开态）：**
  ```
  ┌──────────────────────────────────────────────┐
  │ Escalate Ticket                          [×] │
  │                                              │
  │ Reason *                                     │
  │ [_________________________________________]  │
  │                                              │
  │ Assign to (optional)                         │
  │ [_________________________________________]  │
  │                                              │
  │              [Cancel]  [Confirm Escalate]    │
  └──────────────────────────────────────────────┘
  ```
  表单出现在 action bar 正下方，不新开 modal（减少上下文切换）。
- **Separator**
- **Audit Timeline（见第五节）**

**右栏 — Evidence Panel（一等信息，不是装饰）**

- **KB Sources block：**
  - Header：`Knowledge Base Sources (3)`
  - 每个来源是一张 Evidence Card：
    ```
    ┌────────────────────────────────┐
    │ ● billing-faq                  │
    │ "Refund requests must be sub…" │
    │ [Expand full chunk ▾]          │
    └────────────────────────────────┘
    ```
  - 点击 `Expand` 展开完整 chunk 内容，背景 `surface-1`，`border-l-2 border-accent-blue`
  - 来源文件名用等宽字体，文字颜色 `text-accent-blue`，可点击（未来打开 KB 管理页）
  - 如果没有检索到 KB：显示 `No knowledge base sources matched` 灰色提示
- **Classification block：** 复读左栏数据，但这里加可视化
  - Confidence 用 progress bar：`0%───[54%]──────100%`，< 75% 用橙色 fill
- **Audit Trail（摘要）：** 最后 3 条事件，`[View full →]` 链接到 Traces 页

---

### 4.4 Knowledge Management `/knowledge`

**目标：** Admin 管理 KB 文档，普通 operator 只读。

#### 布局

```
┌─────────────────────────────────────────────────────────┐
│  Knowledge Base                         [+ Import Doc]  │
│                                                         │
│  5 documents · Last indexed: 2h ago · [Re-index All]    │
│                                                         │
│  Search: [__________________________]                   │
│                                                         │
│  ┌──────────────────────────────────────────────────┐  │
│  │  Name               Chunks  Last Updated  Source │  │
│  ├──────────────────────────────────────────────────┤  │
│  │  billing-faq        12      2 days ago    file   │  │
│  │  account-reset      8       3 days ago    file   │  │
│  │  shipping-policy    6       3 days ago    file   │  │
│  │  technical-ts       10      3 days ago    file   │  │
│  │  refund-policy      5       3 days ago    file   │  │
│  └──────────────────────────────────────────────────┘  │
│                                                         │
│  ──────────────────────────────────────────────────     │
│  Preview: billing-faq                    [×]           │
│                                                         │
│  [Chunk 1 of 12]  ← →                                   │
│  "Refund requests must be submitted within 14 days..."  │
└─────────────────────────────────────────────────────────┘
```

#### 组件

- **Doc Table：** 文件名、chunk 数量（灰色小字）、最后更新时间、来源标签（`file` / `api`）
- **Preview Panel（右侧滑出抽屉）：** 显示所有 chunks，可逐个翻阅
- **Import Doc（admin only）：** 上传 `.md` / `.txt` 文件，服务端调用 `seed_kb` 逻辑，显示进度
- **Re-index All 按钮：** 仅 admin 可见，点击后加 confirm dialog

---

### 4.5 Evaluation Dashboard `/eval`

**目标：** Manager 用来判断系统是否健康、是否需要调整 KB 或阈值。

#### 布局

```
┌─────────────────────────────────────────────────────────┐
│  Evaluation Dashboard        Time range: [Last 7 days ▾]│
│                                                         │
│  ┌──────────┐ ┌──────────┐ ┌──────────┐ ┌──────────┐  │
│  │ HITL Rate│ │Avg Conf  │ │Edit Rate │ │Escalation│  │
│  │  38%     │ │  0.81    │ │  22%     │ │  8%      │  │
│  │ ↓4% vs   │ │ ↑0.03    │ │          │ │          │  │
│  │ last week│ │          │ │          │ │          │  │
│  └──────────┘ └──────────┘ └──────────┘ └──────────┘  │
│                                                         │
│  ┌────────────────────────────┐ ┌──────────────────┐   │
│  │  HITL Rate by Category     │ │  Confidence Dist │   │
│  │                            │ │                  │   │
│  │  billing      28%  ████    │ │  0.0-0.5  ██ 12% │   │
│  │  account      45%  ████████│ │  0.5-0.75 ████   │   │
│  │  technical    61%  ████████│ │  0.75-1.0 ██████ │   │
│  │  shipping     22%  ███     │ │                  │   │
│  │  general      55%  ████████│ │                  │   │
│  └────────────────────────────┘ └──────────────────┘   │
│                                                         │
│  Recent Eval Runs                    [Export CSV]       │
│  ┌──────────────────────────────────────────────────┐  │
│  │  Ticket ID  Category  Confidence  HITL  Edited   │  │
│  │  TK-042     account   0.54        ✓     ✓        │  │
│  │  TK-041     billing   0.91        ✗     ✗        │  │
│  └──────────────────────────────────────────────────┘  │
└─────────────────────────────────────────────────────────┘
```

#### 组件

- **4 Stat Cards：** 同 Dashboard，但有 delta 和 sparkline（7 天折线，极简版）
- **HITL Rate by Category：** 水平 bar chart，bars 用 CSS 实现（不引入 chart library），长度 = 百分比，颜色：`> 50%` 橙色，`≤ 50%` 蓝色
- **Confidence Distribution：** 3 个区间的 bar，直观展示分布
- **Eval Runs Table：** 最近 100 条记录，列：ticket_id、category、confidence、hitl_triggered（✓/✗）、operator_edited（✓/✗）、operator_escalated（✓/✗）、created_at

---

### 4.6 Run Trace Viewer `/traces/[ticket_id]`

**目标：** 展示单张工单的 Agent 执行链路。面向 Manager / Admin 调试和审计。

#### 布局

```
┌─────────────────────────────────────────────────────────┐
│  ← Traces  /  TK-042  Execution Trace                   │
│                                                         │
│  Pipeline: classify → retrieve → draft → hitl_gate      │
│  Total duration: 3.2s  ·  LLM calls: 2  ·  Completed   │
│                                                         │
│  ┌─────────────────────────────────────────────────┐   │
│  │  ● classify_node                         1.4s   │   │
│  │    Input:  subject="Cannot login"               │   │
│  │            body="I forgot my password…"         │   │
│  │    Output: category=account  priority=HIGH      │   │
│  │            confidence=0.54                      │   │
│  │    LLM: qwen-plus · prompt_tokens=312           │   │
│  │         completion_tokens=28                    │   │
│  ├─────────────────────────────────────────────────┤   │
│  │  ● retrieve_node                         0.3s   │   │
│  │    Query: "Cannot login forgot password…"       │   │
│  │    Results: 3 chunks retrieved                  │   │
│  │    Sources: account-reset, billing-faq          │   │
│  ├─────────────────────────────────────────────────┤   │
│  │  ● draft_node                            1.3s   │   │
│  │    KB context: 3 chunks used                    │   │
│  │    Output: [Draft text preview…] [Expand ▾]     │   │
│  │    LLM: qwen-plus · prompt_tokens=892           │   │
│  │         completion_tokens=156                   │   │
│  ├─────────────────────────────────────────────────┤   │
│  │  ● hitl_gate_node                        0.0s   │   │
│  │    confidence=0.54 < threshold=0.75             │   │
│  │    Decision: PENDING_REVIEW (HITL triggered)    │   │
│  └─────────────────────────────────────────────────┘   │
└─────────────────────────────────────────────────────────┘
```

#### 组件

- **Pipeline Header：** 节点链路（`→` 连接），总耗时，LLM 调用次数，最终状态
- **Node Cards（可展开/收起）：**
  - 左侧竖线 `border-l-2 border-accent-blue`
  - 顶部：节点名（等宽字体）+ 右侧耗时（灰色）
  - 默认展开 Input + Output 关键字段
  - 可选展开：完整 prompt + completion（折叠态节省空间）
  - LLM 节点额外显示：model name、token 消耗
- **HITL gate 节点：** decision 字段用 PENDING_REVIEW / AUTO_DRAFT badge 强调

---

### 4.7 Settings `/settings`

**目标：** Admin 管理系统配置。非 admin 用户进入此页面显示 403。

#### 子页面

**API Keys `/settings/keys`**

```
┌─────────────────────────────────────────────────────────┐
│  API Keys                               [+ New Key]     │
│                                                         │
│  ┌──────────────────────────────────────────────────┐  │
│  │  Name           Role      Created     Action     │  │
│  │  ops-team-key   operator  3 days ago  [Revoke]   │  │
│  │  admin-key      admin     10 days ago [Revoke]   │  │
│  └──────────────────────────────────────────────────┘  │
│                                                         │
│  Keys are shown once at creation. Store them securely.  │
└─────────────────────────────────────────────────────────┘
```

**Thresholds `/settings/thresholds`**

```
┌─────────────────────────────────────────────────────────┐
│  Agent Thresholds                                       │
│                                                         │
│  HITL Confidence Threshold                              │
│  Tickets below this confidence score require human      │
│  review before sending.                                 │
│                                                         │
│  Current: 0.75    [──────────●──────────] (0.0 → 1.0)  │
│  New value: [0.75 ]                     [Save]         │
│                                                         │
│  ⚠ Lowering this value will reduce HITL rate but may    │
│    increase draft errors. Check eval data first.        │
└─────────────────────────────────────────────────────────┘
```

---

## 五、关键交互设计

### 5.1 Filter & Search

- **URL-based state：** 所有 filter 参数写入 URL query string（`?status=PENDING_REVIEW&priority=HIGH&category=billing`）
- **搜索即时反馈：** 300ms debounce，搜索过程中 spinner 出现在搜索框右端
- **Clear All Filters 按钮：** 只在有活跃 filter 时出现（出现在 filter bar 最右侧）
- **空搜索结果：** 展示 Empty State（见第六节），不是一张空白页

### 5.2 Approve / Edit / Reject 流程

```
Approve（无修改）：
  点击 [Approve & Send]
  → Button 进入 loading 态（spinner，disabled）
  → API 成功 → Status Badge 原地变为 APPROVED（不跳转）
  → toast: "TK-042 approved ✓"
  → [Approve & Send] 按钮消失，显示 "Approved at 14:32"

Approve（有修改）：
  修改 textarea 内容
  → textarea border 变为 accent-blue（提示已编辑）
  → 右上角出现 "Unsaved changes" 提示
  → 点击 [Approve & Send]
  → 同上流程，eval_run 记录 operator_edited=true

Escalate：
  点击 [Escalate ▾]
  → Inline 表单展开（不是 modal），见 4.3
  → 填写 reason（必填）、assigned_to（选填）
  → [Confirm Escalate] → loading → Status → ESCALATED
  → toast: "TK-042 escalated"
```

**Optimistic UI 策略：** Approve 操作先更新前端 status badge，再等 API 确认；如 API 失败则回滚 + 错误 toast。

### 5.3 Evidence Drill-down

- 右栏每个 KB Source Card 有 `[Expand]` 按钮
- 展开后显示完整 chunk 文本，背景略深于周围，左侧 2px 蓝线
- 可点击来源标题，跳转到 `/knowledge?highlight=billing-faq`
- 每个 chunk 有 similarity score 显示（`Relevance: 0.82`），颜色同 confidence 规则

### 5.4 Trace Drill-down

- 从 Ticket Detail 右栏 `[View full trace →]` 跳转到 `/traces/[ticket_id]`
- Trace 页面每个 Node Card 默认折叠 prompt 全文
- 点击 `[Expand full prompt]` 展开，背景 `surface-0`，`font-mono text-xs`，可滚动
- 展开的 prompt 支持 `[Copy]` 按钮

### 5.5 Assign

- Ticket Detail 左栏的 `Assigned to` 字段点击后变为 inline select
- 下拉选项来自团队成员列表（MVP：静态配置，从 settings 读取）
- 选中后立即保存，audit event 记录 `action: assigned`

### 5.6 时间线 Audit Trail

时间线是全系统的核心叙事组件，规格如下：

```
┌──────────────────────────────────────────────────────┐
│  Audit Trail                                         │
│                                                      │
│  ○  14:23  agent         pipeline_complete           │
│  │         CLASSIFYING → AUTO_DRAFT                  │
│  │         confidence: 0.91 · category: billing      │
│  │                                                   │
│  ○  14:20  agent         status_change               │
│  │         OPEN → CLASSIFYING                        │
│  │                                                   │
│  ●  14:18  operator:a3b4 created                     │
│            — → OPEN                                  │
└──────────────────────────────────────────────────────┘
```

- 最新事件在**顶部**（倒序）
- 每个事件：圆点（`●` 最新，`○` 历史）+ 时间 + actor + action + 状态变化 + detail（可展开）
- 连接线：`border-l-1 border-surface-3`，从圆点向下
- Actor 颜色：`agent` = 蓝色，`operator:*` = 绿色，`admin:*` = 紫色
- detail JSON 字段：点击 `[+detail]` 展开，等宽字体小字

---

## 六、UI 视觉规范（概要）

> 完整 token 定义见 `design-system.md`

### 6.1 视觉方向

**关键词：** Dense · Professional · Low-ceremony · Data-first

- **不做：** 大圆角卡片、渐变背景、插画空态、紫白配色、Glassmorphism
- **要做：** 紧凑行高、精确边框、清晰层次、功能性色彩

参考：Vercel Dashboard（暗色精密）、Linear（信息密度）、Retool（工具感）。

### 6.2 色彩系统（浅色模式为主，支持暗色切换）

| Token            | 浅色值    | 用途                       |
| ---------------- | --------- | -------------------------- |
| `bg-base`        | `#F8F9FA` | 页面背景                   |
| `surface-0`      | `#FFFFFF` | Sidebar 背景               |
| `surface-1`      | `#F1F3F5` | Card、Panel 背景           |
| `surface-2`      | `#E9ECEF` | Input 背景、Code block     |
| `surface-3`      | `#DEE2E6` | 分隔线、边框               |
| `text-primary`   | `#1A1A2E` | 正文、标题                 |
| `text-secondary` | `#495057` | 次要文字                   |
| `text-tertiary`  | `#868E96` | 占位符、元信息             |
| `accent-blue`    | `#228BE6` | 主操作、链接、focus ring   |
| `accent-green`   | `#2F9E44` | Approve、RESOLVED、成功态  |
| `accent-orange`  | `#E67700` | Warning、低置信度、PENDING |
| `accent-red`     | `#E03131` | ESCALATED、错误、高风险    |
| `accent-purple`  | `#7048E8` | admin actor                |

### 6.3 状态色（Status Badge）

| 状态           | 背景             | 文字      |
| -------------- | ---------------- | --------- |
| OPEN           | `#E9ECEF`        | `#495057` |
| CLASSIFYING    | `#D0EBFF` + 动画 | `#1971C2` |
| PENDING_REVIEW | `#FFF3BF`        | `#E67700` |
| AUTO_DRAFT     | `#E5DBFF`        | `#5F3DC4` |
| APPROVED       | `#D3F9D8`        | `#2B8A3E` |
| RESOLVED       | `#B2F2BB`        | `#1A5C27` |
| ESCALATED      | `#FFE3E3`        | `#C92A2A` |

### 6.4 字体

```css
--font-sans: "Inter", system-ui, sans-serif; /* UI 正文 */
--font-mono: "JetBrains Mono", "Fira Code", monospace; /* ID、代码、JSON */

/* Scale */
--text-xs: 11px / 1.5 /* 元信息、badge */ --text-sm: 13px / 1.5
  /* 表格行、次要内容 */ --text-base: 14px / 1.6 /* 正文、表单 */
  --text-lg: 16px / 1.4 /* Section header */ --text-xl: 20px / 1.3
  /* Page title */ --text-2xl: 28px / 1.2 /* Stat card 大数字 */;
```

### 6.5 卡片层级

```
bg-base (页面背景)
  └── surface-1 (card/panel)
        ├── border: 1px solid surface-3
        ├── border-radius: 6px
        ├── shadow: 0 1px 3px rgba(0,0,0,0.06)
        └── surface-2 (code block / 内嵌内容 / textarea)
              ├── border-radius: 4px
              └── border: 1px solid surface-3
```

不使用多层阴影叠加，层级靠背景色区分。

### 6.6 间距系统

```
4px  → 紧凑元素内部 padding
8px  → badge 内 padding、小组件间距
12px → 列表行 padding-y
16px → card 内 padding
20px / 24px → section 间距
32px / 40px → page 区块间距
```

### 6.7 Loading / Empty / Error 状态

**Loading：**

- Table：Skeleton rows（灰色 block 动画，非 spinner）
- Stat cards：Skeleton placeholder
- 按钮 loading：原地出现 spinner，按钮文字不变，disabled

**Empty State：**

- 居中，图标（线条风，非插画）+ 标题 + 描述 + 可选 CTA
- 例：`No tickets match your filters. [Clear filters]`
- 不使用大型插画，不使用"🎉"类 emoji

**Error State：**

- API 错误：页面顶部 `error-banner`（红色细条），文字 `Unable to load tickets. [Retry]`
- 操作失败：Toast（右下角滑入，4 秒自动消失）
- Toast 类型：`success`（绿）/ `error`（红）/ `info`（蓝）

---

## 七、响应式策略

MVP 优先支持**桌面宽屏**（≥ 1280px），这是 Ops Console 的主要使用环境。

| 断点                | 策略                                                          |
| ------------------- | ------------------------------------------------------------- |
| `≥ 1280px`（xl）    | 三栏 Ticket Detail，完整 Sidebar                              |
| `1024-1279px`（lg） | Ticket Detail 改为两栏（去掉右栏，fold 到 Tab）；Sidebar 保持 |
| `768-1023px`（md）  | Sidebar 折叠为图标栏（56px）；Ticket Detail 单栏（垂直堆叠）  |
| `< 768px`（sm）     | 不强制优化（Ops Console 不是移动端产品）；展示友好提示        |

**`< 768px` 降级提示：**

```
┌─────────────────────────────────┐
│  This console is optimized for  │
│  desktop browsers (≥ 768px).    │
│  Functionality may be limited   │
│  on smaller screens.            │
└─────────────────────────────────┘
```

功能仍可用（不 block），仅提示。

---

## 八、专业感关键点：避免"模板化 AI UI"

以下是容易 slip 进去的陷阱，明确禁止：

| 禁止                                             | 替代                                                          |
| ------------------------------------------------ | ------------------------------------------------------------- |
| 左侧历史会话列表                                 | 左侧是导航 Sidebar（功能跳转，不是会话历史）                  |
| 聊天气泡展示工单内容                             | 工单原文用 `<pre>` / `<blockquote>` 块展示，不是气泡          |
| "AI is thinking…" 动画 loader                    | Pipeline status 用 `CLASSIFYING` badge + 具体进度（哪个节点） |
| 渐变紫色 hero banner                             | 无 hero，直接是 dashboard 数据                                |
| "Powered by GPT/Claude" 徽章                     | 模型信息只在 Trace viewer 中显示（技术人员可见）              |
| 大型空态插画                                     | 简洁文字 + 线条图标                                           |
| "Ask me anything" 输入框                         | 无全局聊天入口                                                |
| 回复以 "Of course! I'd be happy to help..." 开头 | Draft textarea 是纯文本，操作员自行决定是否保留               |
| Confidence score 用"高/中/低"文字                | 始终显示精确数字（`0.54`），让操作员自己判断                  |
| "Smart" / "AI-powered" 标签到处贴                | 功能标签用行为动词（`Draft generated`、`Auto-classified`）    |

**最重要的一点：**  
Evidence Panel 和 Draft Reply 是**平级的**，不是"AI 建议"和"人工操作区"的从属关系。操作员的审批是工作流程的一部分，而不是对 AI 输出的"采纳"。界面语言要体现这一点。

---

## PHASE 3 UI CHANGES (v0.3.0)

### Ticket Detail Page - Tab Layout

The ticket detail page now has a 3-panel layout:
  Left (260px)   - Ticket metadata + agent run status + risk flags
  Centre (flex)  - Tabbed: Thread | Draft | Evidence | Timeline
  Right (280px)  - Actions: Trigger Agent + Review (Approve/Reject/Escalate)

### Tab: Thread
  - Message bubbles: inbound (left, surface-2) vs outbound (right, brand/10)
  - Sender label + timestamp
  - Draft-origin marker: small (agent draft) label for AI-generated messages

### Tab: Draft
  - Full draft content (whitespace-pre-wrap)
  - Draft type badge (template / llm / fallback)
  - Inline citation label pills: [A] source-name
  - Review history table: action / reviewer / reason / timestamp

### Tab: Evidence (Citation Panel)
  - List of retrieved chunks from latest_draft.citations (parsed JSON)
  - Each card shows: [A] label + source name (truncated) + excerpt (4-line clamp)
  - Similarity score displayed as badge
  - Empty state: No evidence yet

### Tab: Timeline
  - Vertical timeline with dot-connector layout
  - Audit events (dot: brand color) vs agent_step events (dot: surface-3)
  - Shows: node_name or action label + duration_ms + actor + error
  - Source: GET /traces/{id} -> timeline array

### Left Panel - Risk Flags
  - LEGAL_THREAT: red pill with warning icon
  - PII_DETECTED: orange pill
  - URGENT_PRIORITY: yellow pill
  - Source: trace.timeline audit events detail.risk_flags

### Right Panel - Review Actions
  - Available only when status is PENDING_REVIEW or AUTO_DRAFT AND latestDraft exists
  - Approve: shows optional textarea for edited reply
  - Reject: requires rejection reason textarea
  - Escalate: requires escalation reason textarea (server validates 422 if empty)
  - Confirmation step: action selected -> confirm/cancel buttons before submit

### Knowledge Base Page (/console/knowledge)
  - 2-panel layout: Sources list (300px) + Documents panel (flex)
  - Sources: domain badge (billing=blue, account=purple, technical=cyan, shipping=yellow)
  - Documents table: title / chunk_count / status badge / created_at
  - Create Source modal: name + domain select + description
  - Ingest Document modal: title + content textarea -> POST /knowledge/sources/{id}/documents
  - Status badges: INDEXED=green / INDEXING=yellow / PENDING=gray / FAILED=red