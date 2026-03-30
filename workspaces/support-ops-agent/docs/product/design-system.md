# Support Ops Agent — Design System

**版本：** 0.1.0  
**日期：** 2026-03-29  
**配套文档：** `ui-spec.md`（页面结构与交互规范）  
**实现方式：** Tailwind CSS v3 + CSS Custom Properties

---

## 一、设计原则

1. **数据优先（Data-first）：** 每一像素都服务于信息传递，没有纯装饰元素
2. **密度而非稀疏（Dense, not sparse）：** 操作员一屏要看到足够多的工单，不能有大面积留白
3. **功能性色彩（Purposeful color）：** 颜色仅用于传达状态、风险、分类，不用于审美
4. **一致的层级（Consistent hierarchy）：** 背景色差异 = 层级差异，禁止阴影叠加表达层级
5. **最小上下文切换（Minimal context switch）：** Inline 操作优于 Modal，侧拉抽屉优于新页面

---

## 二、颜色 Token

### 2.1 CSS Custom Properties

```css
:root {
  /* Base surfaces */
  --color-bg-base: #f8f9fa; /* 页面背景 */
  --color-surface-0: #ffffff; /* Sidebar、最高层面板 */
  --color-surface-1: #f1f3f5; /* Card、Panel */
  --color-surface-2: #e9ecef; /* Input 背景、Code block */
  --color-surface-3: #dee2e6; /* 分隔线、边框 */
  --color-surface-hover: #edf2ff; /* Table row hover */

  /* Text */
  --color-text-primary: #1a1a2e; /* 标题、正文 */
  --color-text-secondary: #495057; /* 次要文字 */
  --color-text-tertiary: #868e96; /* 占位符、元信息 */
  --color-text-disabled: #adb5bd; /* 禁用状态 */

  /* Accent */
  --color-accent-blue: #228be6;
  --color-accent-green: #2f9e44;
  --color-accent-orange: #e67700;
  --color-accent-red: #e03131;
  --color-accent-purple: #7048e8;

  /* Semantic */
  --color-success: var(--color-accent-green);
  --color-warning: var(--color-accent-orange);
  --color-danger: var(--color-accent-red);
  --color-info: var(--color-accent-blue);

  /* Focus */
  --focus-ring: 0 0 0 3px rgba(34, 139, 230, 0.35);
}

/* Dark mode (class-based: .dark on <html>) */
.dark {
  --color-bg-base: #0d1117;
  --color-surface-0: #161b22;
  --color-surface-1: #1c2128;
  --color-surface-2: #22272e;
  --color-surface-3: #2d333b;
  --color-surface-hover: #1f2937;

  --color-text-primary: #e6edf3;
  --color-text-secondary: #8b949e;
  --color-text-tertiary: #6e7681;
  --color-text-disabled: #484f58;

  --color-accent-blue: #388bfd;
  --color-accent-green: #3fb950;
  --color-accent-orange: #d29922;
  --color-accent-red: #f85149;
  --color-accent-purple: #bc8eff;
}
```

### 2.2 Tailwind 扩展配置（`tailwind.config.ts`）

```typescript
import type { Config } from "tailwindcss";

export default {
  content: ["./app/**/*.{ts,tsx}", "./components/**/*.{ts,tsx}"],
  darkMode: "class",
  theme: {
    extend: {
      colors: {
        base: "var(--color-bg-base)",
        surface: {
          0: "var(--color-surface-0)",
          1: "var(--color-surface-1)",
          2: "var(--color-surface-2)",
          3: "var(--color-surface-3)",
          hover: "var(--color-surface-hover)",
        },
        text: {
          primary: "var(--color-text-primary)",
          secondary: "var(--color-text-secondary)",
          tertiary: "var(--color-text-tertiary)",
          disabled: "var(--color-text-disabled)",
        },
        accent: {
          blue: "var(--color-accent-blue)",
          green: "var(--color-accent-green)",
          orange: "var(--color-accent-orange)",
          red: "var(--color-accent-red)",
          purple: "var(--color-accent-purple)",
        },
      },
      fontFamily: {
        sans: ["Inter", "system-ui", "sans-serif"],
        mono: ["JetBrains Mono", "Fira Code", "monospace"],
      },
      fontSize: {
        "2xs": ["11px", { lineHeight: "1.5" }],
        xs: ["12px", { lineHeight: "1.5" }],
        sm: ["13px", { lineHeight: "1.5" }],
        base: ["14px", { lineHeight: "1.6" }],
        lg: ["16px", { lineHeight: "1.4" }],
        xl: ["20px", { lineHeight: "1.3" }],
        "2xl": ["28px", { lineHeight: "1.2" }],
      },
      boxShadow: {
        card: "0 1px 3px rgba(0,0,0,0.06), 0 1px 2px rgba(0,0,0,0.04)",
        "card-hover": "0 2px 6px rgba(0,0,0,0.08)",
        focus: "var(--focus-ring)",
      },
      borderRadius: {
        sm: "4px",
        DEFAULT: "6px",
        md: "8px",
        lg: "10px",
      },
    },
  },
  plugins: [],
} satisfies Config;
```

---

## 三、字体系统

```
UI 正文：     Inter（Google Fonts 或系统 fallback）
代码/ID：     JetBrains Mono（ticket ID, JSON, prompt 内容）

Scale:
  2xs  11px  lh 1.5  → badge label, 元信息
  xs   12px  lh 1.5  → 时间戳, actor, 辅助说明
  sm   13px  lh 1.5  → 表格行, 侧栏次要内容
  base 14px  lh 1.6  → 主正文, 表单, 工单内容
  lg   16px  lh 1.4  → Section Header
  xl   20px  lh 1.3  → Page Title
  2xl  28px  lh 1.2  → Stat Card 大数字

Weight:
  400 → 正文
  500 → 按钮, badge 文字, 表格 header
  600 → Page title, Section header, 强调字段
```

---

## 四、间距系统

```
所有间距基于 4px 基准：

4px  (space-1)  → badge padding, icon 间距
8px  (space-2)  → 紧凑组件 padding, 小标签内边距
12px (space-3)  → 表格行 padding-y, 列表项间距
16px (space-4)  → Card 内 padding, 标准组件间距
20px (space-5)  → Section 内部间距
24px (space-6)  → Section 间距, 面板 padding
32px (space-8)  → 大块区域间距
40px (space-10) → Page section 间距
```

---

## 五、组件规范

### 5.1 Button

```
Variants:
  primary   → bg-accent-blue  text-white  hover:bg-[#1C7ED6]
  danger    → bg-accent-red   text-white  hover:bg-[#C92A2A]
  success   → bg-accent-green text-white  hover:bg-[#276B38]
  outline   → bg-transparent  border-surface-3  text-text-primary  hover:bg-surface-1
  ghost     → bg-transparent  text-text-secondary  hover:bg-surface-1

Sizes:
  sm   → h-7   px-3   text-xs   rounded-sm
  md   → h-8   px-4   text-sm   rounded
  lg   → h-10  px-5   text-base rounded

States:
  :hover    → darken 8% (see above)
  :focus    → box-shadow: var(--focus-ring)
  :disabled → opacity-50 cursor-not-allowed
  loading   → spinner (12px) 出现在文字左侧, 按钮禁用, 宽度保持不变

Examples:
  <Button variant="success" size="md">Approve & Send</Button>
  <Button variant="outline" size="md" loading>Saving...</Button>
  <Button variant="danger" size="sm">Confirm Escalate</Button>
```

### 5.2 Badge（Status / Category / Priority）

```css
/* 基础结构 */
.badge {
  display: inline-flex;
  align-items: center;
  padding: 2px 8px;
  border-radius: 4px;
  font-size: 11px;
  font-weight: 500;
  line-height: 1.4;
  white-space: nowrap;
}

/* Status badges */
.badge-open {
  background: #e9ecef;
  color: #495057;
}
.badge-classifying {
  background: #d0ebff;
  color: #1971c2;
  animation: pulse 2s infinite;
}
.badge-pending-review {
  background: #fff3bf;
  color: #e67700;
}
.badge-auto-draft {
  background: #e5dbff;
  color: #5f3dc4;
}
.badge-approved {
  background: #d3f9d8;
  color: #2b8a3e;
}
.badge-resolved {
  background: #b2f2bb;
  color: #1a5c27;
}
.badge-escalated {
  background: #ffe3e3;
  color: #c92a2a;
}

/* Priority badges */
.badge-urgent {
  background: #ffe3e3;
  color: #c92a2a;
}
.badge-high {
  background: #ffe8cc;
  color: #c05a00;
}
.badge-medium {
  background: #fff3bf;
  color: #e67700;
}
.badge-low {
  background: #e9ecef;
  color: #495057;
}

/* Category badges (固定颜色，靠色相区分类别) */
.badge-billing {
  background: #e3fafc;
  color: #0c7a85;
}
.badge-account {
  background: #ebf4ff;
  color: #1864ab;
}
.badge-technical {
  background: #f3f0ff;
  color: #5f3dc4;
}
.badge-shipping {
  background: #ebfbee;
  color: #1a5c27;
}
.badge-general {
  background: #f1f3f5;
  color: #495057;
}
```

### 5.3 Table

```
结构：
  <table class="w-full text-sm border-collapse">
    <thead>
      <tr class="bg-surface-1 border-b border-surface-3">
        <th class="px-4 py-3 text-left text-2xs font-medium text-text-tertiary uppercase tracking-wider">
          Column Header
        </th>
      </tr>
    </thead>
    <tbody class="divide-y divide-surface-3">
      <tr class="hover:bg-surface-hover transition-colors cursor-pointer group">
        <td class="px-4 py-3 text-text-primary">...</td>
      </tr>
    </tbody>
  </table>

Row hover 时右侧快捷操作按钮（group-hover 触发）：
  <div class="hidden group-hover:flex items-center gap-2">
    <Button variant="ghost" size="sm">Quick Approve</Button>
  </div>

Priority row indicator（行左侧 2px 竖线）：
  URGENT → border-l-2 border-accent-red
  HIGH   → border-l-2 border-accent-orange
  其余   → border-l-2 border-transparent（占位，保持对齐）
```

### 5.4 Card / Panel

```
基础 Card：
  <div class="bg-surface-1 border border-surface-3 rounded shadow-card p-4">

Evidence Card (KB chunk)：
  <div class="bg-surface-1 border border-surface-3 rounded p-3
              border-l-2 border-l-accent-blue">
    <p class="text-2xs font-mono text-accent-blue mb-1">billing-faq</p>
    <p class="text-sm text-text-secondary line-clamp-3">chunk content...</p>
    <button class="text-2xs text-text-tertiary mt-1 hover:text-text-primary">
      Expand full chunk ▾
    </button>
  </div>

Node Card (Trace viewer)：
  <div class="border border-surface-3 rounded overflow-hidden">
    <div class="flex items-center justify-between px-4 py-2.5 bg-surface-1
                border-b border-surface-3 cursor-pointer">
      <span class="text-sm font-mono font-medium text-text-primary">
        classify_node
      </span>
      <span class="text-xs text-text-tertiary">1.4s</span>
    </div>
    <div class="p-4 space-y-2 text-sm">
      <!-- node content -->
    </div>
  </div>
```

### 5.5 Input / Textarea

```css
/* 基础输入样式 */
.input-base {
  background: var(--color-surface-2);
  border: 1px solid var(--color-surface-3);
  border-radius: 6px;
  padding: 7px 12px;
  font-size: 14px;
  color: var(--color-text-primary);
  width: 100%;
  transition:
    border-color 0.15s,
    box-shadow 0.15s;
}

.input-base:focus {
  outline: none;
  border-color: var(--color-accent-blue);
  box-shadow: var(--focus-ring);
}

.input-base::placeholder {
  color: var(--color-text-tertiary);
}

/* Draft Textarea — 特殊规格 */
.draft-textarea {
  min-height: 180px;
  resize: vertical;
  font-family: var(--font-sans);
  line-height: 1.6;
}

/* 编辑中状态 */
.draft-textarea.edited {
  border-color: var(--color-accent-blue);
}
```

### 5.6 Toast 通知

```
位置：右下角，fixed，z-50
进入：从右侧 slide in（translateX 0.2s ease）
退出：fade out（opacity 0.15s ease），4 秒自动消失
堆叠：多个 toast 垂直排列，间距 8px

Types:
  success  → border-l-4 border-accent-green  bg-surface-0
  error    → border-l-4 border-accent-red    bg-surface-0
  info     → border-l-4 border-accent-blue   bg-surface-0

结构：
  <div class="flex items-start gap-3 w-72 bg-surface-0 border border-surface-3
              rounded shadow-card-hover p-3">
    <Icon size={16} />  <!-- color 随 type -->
    <div>
      <p class="text-sm font-medium text-text-primary">TK-042 approved</p>
      <p class="text-xs text-text-tertiary">Approved at 14:32</p>
    </div>
    <button class="ml-auto text-text-tertiary hover:text-text-primary">×</button>
  </div>
```

### 5.7 Audit Timeline

```
结构：
  <ol class="relative">
    {events.map(event => (
      <li class="relative pl-6 pb-4 last:pb-0">
        {/* 竖线 */}
        <div class="absolute left-2 top-3 bottom-0 w-px bg-surface-3 last:hidden" />
        {/* 圆点 */}
        <div class="absolute left-0 top-2 w-4 h-4 rounded-full border-2
                    border-surface-0 bg-surface-3 [.latest]:bg-accent-blue" />
        {/* 内容 */}
        <div class="flex flex-wrap items-baseline gap-x-2 gap-y-0.5">
          <time class="text-xs text-text-tertiary font-mono tabular-nums w-14 shrink-0">
            {time}
          </time>
          <span class={`text-xs font-medium ${actorColor}`}>{actor}</span>
          <span class="text-xs text-text-secondary">{action}</span>
          {from_status && to_status && (
            <span class="text-xs text-text-tertiary">
              {from_status} → {to_status}
            </span>
          )}
        </div>
        {detail && (
          <details class="mt-1 ml-16">
            <summary class="text-2xs text-text-tertiary cursor-pointer
                           hover:text-text-primary">+detail</summary>
            <pre class="mt-1 text-2xs font-mono bg-surface-2 rounded p-2
                       overflow-x-auto">{detail}</pre>
          </details>
        )}
      </li>
    ))}
  </ol>

Actor 颜色：
  agent       → text-accent-blue
  operator:*  → text-accent-green
  admin:*     → text-accent-purple

最新事件（列表第一条）：
  圆点 → bg-accent-blue（蓝色实心）
  时间 → text-text-primary（更深）
```

### 5.8 Sidebar Navigation

```
结构（240px 宽，可折叠至 56px）：

<nav class="w-60 h-full bg-surface-0 border-r border-surface-3
            flex flex-col py-4 shrink-0">
  {/* Logo */}
  <div class="px-4 mb-6 flex items-center gap-2">
    <div class="w-6 h-6 bg-accent-blue rounded" />  {/* logo placeholder */}
    <span class="text-base font-semibold text-text-primary">Support Ops</span>
  </div>

  {/* Nav items */}
  <div class="flex-1 px-2 space-y-0.5">
    <NavItem href="/" icon={LayoutDashboard} label="Dashboard" />
    <NavItem href="/tickets" icon={Inbox} label="Tickets" badge={13} />
    <NavItem href="/knowledge" icon={BookOpen} label="Knowledge" />
    <NavItem href="/eval" icon={BarChart2} label="Evaluation" />
    <NavItem href="/traces" icon={GitBranch} label="Traces" />
  </div>

  {/* Divider + Settings (admin only) */}
  <div class="px-2 pt-2 border-t border-surface-3">
    <NavItem href="/settings" icon={Settings} label="Settings" />
  </div>
</nav>

NavItem：
  active   → bg-surface-1 text-text-primary font-medium
           + border-r-2 border-accent-blue (右侧竖线)
  inactive → text-text-secondary hover:bg-surface-1 hover:text-text-primary
  badge    → ml-auto bg-accent-blue text-white text-2xs px-1.5 rounded-full

  padding: px-3 py-2 rounded（非 active 状态），rounded except right side（active 状态）
```

### 5.9 Confidence Indicator

```
规则：
  ≥ 0.90  → text-accent-green   "Confident"
  0.75-0.89 → text-text-secondary (neutral)
  0.50-0.74 → text-accent-orange + ⚠ icon  "Low confidence"
  < 0.50  → text-accent-red + ⚠ icon      "Very low"

Progress bar（在 Evidence Panel 中）：
  <div class="relative h-1.5 bg-surface-2 rounded-full overflow-hidden w-full">
    <div
      class={`h-full rounded-full transition-all ${fillColor}`}
      style={{ width: `${confidence * 100}%` }}
    />
  </div>

  fillColor：
    ≥ 0.75 → bg-accent-green
    0.50-0.74 → bg-accent-orange
    < 0.50 → bg-accent-red

数字展示：
  始终显示精确百分比，不用"高/中/低"文字替代
  例：54%（不是"中等置信度"）
```

### 5.10 Empty / Loading / Error States

```typescript
// Empty State 组件
function EmptyState({
  icon: Icon,
  title,
  description,
  action,
}: {
  icon: LucideIcon;
  title: string;
  description?: string;
  action?: { label: string; onClick: () => void };
}) {
  return (
    <div className="flex flex-col items-center justify-center py-16 px-8 text-center">
      <Icon size={32} className="text-text-tertiary mb-3" strokeWidth={1.5} />
      <p className="text-base font-medium text-text-secondary">{title}</p>
      {description && (
        <p className="text-sm text-text-tertiary mt-1 max-w-xs">{description}</p>
      )}
      {action && (
        <button
          onClick={action.onClick}
          className="mt-4 text-sm text-accent-blue hover:underline"
        >
          {action.label}
        </button>
      )}
    </div>
  );
}

// 使用示例
<EmptyState
  icon={Inbox}
  title="No tickets match your filters"
  description="Try changing the status filter or clearing your search."
  action={{ label: "Clear filters", onClick: clearFilters }}
/>

// Skeleton Row（Table loading）
function SkeletonRow() {
  return (
    <tr>
      {[32, 72, "flex-1", 88, 72, 64, 112, 64].map((w, i) => (
        <td key={i} className="px-4 py-3">
          <div
            className="h-4 bg-surface-2 rounded animate-pulse"
            style={{ width: typeof w === "number" ? w : "100%" }}
          />
        </td>
      ))}
    </tr>
  );
}
```

---

## 六、图标使用规范

**图标库：** `lucide-react`（一致的线条风格，与 Vercel / Linear 同款）

| 功能              | 图标                           |
| ----------------- | ------------------------------ |
| Dashboard         | `LayoutDashboard`              |
| Tickets / Inbox   | `Inbox`                        |
| Knowledge / KB    | `BookOpen`                     |
| Evaluation        | `BarChart2`                    |
| Traces / Pipeline | `GitBranch`                    |
| Settings          | `Settings`                     |
| Approve / Check   | `CheckCircle2`                 |
| Escalate          | `ArrowUpRight`                 |
| Resolve           | `CheckCheck`                   |
| Audit / History   | `History`                      |
| Warning           | `AlertTriangle`                |
| Error             | `XCircle`                      |
| Info              | `Info`                         |
| User / Actor      | `User`                         |
| Agent / Bot       | `Bot`                          |
| Search            | `Search`                       |
| Filter            | `SlidersHorizontal`            |
| Copy              | `Copy`                         |
| Expand / Collapse | `ChevronDown` / `ChevronRight` |

**规格：**

- 默认 size: 16px（行内图标），strokeWidth: 1.5
- 大图标（空态页）: 32px，strokeWidth: 1.25
- 禁止使用 emoji 作为 UI 图标
- 禁止 filled 实心风格图标（只用线条）

---

## 七、动画与过渡

```css
/* 全局过渡基准 */
--transition-fast: 0.1s ease; /* hover 颜色变化 */
--transition-base: 0.15s ease; /* border, shadow */
--transition-slow: 0.2s ease; /* slide in/out, expand */

/* 禁止长时间动画（> 300ms）在 interactive 元素上 */
/* 只允许 loading/skeleton 使用循环动画 */

/* Skeleton pulse */
@keyframes pulse {
  0%,
  100% {
    opacity: 1;
  }
  50% {
    opacity: 0.5;
  }
}

/* CLASSIFYING badge pulse */
@keyframes status-pulse {
  0%,
  100% {
    opacity: 1;
  }
  50% {
    opacity: 0.7;
  }
}

/* Toast slide in */
@keyframes slide-in-right {
  from {
    transform: translateX(100%);
    opacity: 0;
  }
  to {
    transform: translateX(0);
    opacity: 1;
  }
}
```

**原则：**

- 所有交互反馈 ≤ 150ms
- Skeleton 动画用 `animate-pulse`（Tailwind 内置）
- 页面切换无全屏过渡动画（Next.js router 默认行为即可）
- 不使用 spring/bounce 效果（不是消费者 app）

---

## 八、可访问性要求

| 要求                | 实现方式                                                                                 |
| ------------------- | ---------------------------------------------------------------------------------------- |
| Focus visible       | 所有交互元素 focus 时显示 `box-shadow: var(--focus-ring)`，不使用 `outline: none` 无替代 |
| Color contrast      | 所有文字色与背景色对比度 ≥ 4.5:1（AA 级）                                                |
| Keyboard navigation | Table 支持 `↑ ↓` 导航行，`Enter` 打开详情                                                |
| Screen reader       | Status Badge 加 `aria-label="Status: Pending Review"`                                    |
| Loading 状态        | 使用 `aria-busy="true"` + `aria-label="Loading tickets"`                                 |
| Button state        | loading 时加 `aria-disabled="true"`，不仅仅是视觉 disabled                               |
| Time                | 所有相对时间（`2h ago`）加 `title` 属性显示精确时间                                      |

---

## 九、组件文件结构（参考）

```
apps/console/
├── components/
│   ├── ui/                         ← 原子组件
│   │   ├── Button.tsx
│   │   ├── Badge.tsx               ← StatusBadge, PriorityBadge, CategoryBadge
│   │   ├── Card.tsx
│   │   ├── Input.tsx
│   │   ├── Toast.tsx               ← Toast + useToast hook
│   │   ├── EmptyState.tsx
│   │   ├── SkeletonRow.tsx
│   │   └── ConfidenceBar.tsx
│   ├── layout/
│   │   ├── Sidebar.tsx
│   │   ├── TopBar.tsx
│   │   └── NavItem.tsx
│   ├── tickets/
│   │   ├── TicketTable.tsx
│   │   ├── TicketRow.tsx
│   │   ├── StatusFilterTabs.tsx
│   │   ├── FilterBar.tsx
│   │   ├── DraftReviewPanel.tsx    ← textarea + approve/escalate actions
│   │   ├── EvidencePanel.tsx       ← KB sources + classification
│   │   ├── EscalateForm.tsx        ← inline form
│   │   └── AuditTimeline.tsx
│   └── eval/
│       ├── StatCard.tsx
│       ├── HitlByCategory.tsx      ← CSS-only bar chart
│       └── ConfidenceDistChart.tsx
├── lib/
│   ├── api.ts                      ← API client
│   └── usePolling.ts               ← 5s interval hook
└── styles/
    └── globals.css                 ← CSS variables (tokens)
```

---

## 十、禁止清单（实现时严格遵守）

```
✗ 不使用紫色作为主题色（accent-purple 仅用于 admin actor 标识）
✗ 不使用渐变背景（linear-gradient 仅用于 progress bar fill）
✗ 不使用圆角 > 10px（保持工具感，不是 consumer app）
✗ 不使用多层 box-shadow 叠加表达层级
✗ 不使用 overflow: hidden 裁剪关键信息（truncate 只在明确可 tooltip 的场景用）
✗ 不使用纯装饰性图片或插画
✗ 不在 button 文字中写 "AI" / "Smart" / "Auto"
✗ Confidence 不用文字描述（"高置信度"），只用数字
✗ 不把 draft reply 放在聊天气泡里渲染
✗ 状态变更后不强制跳转，原地更新 + toast 通知
```
