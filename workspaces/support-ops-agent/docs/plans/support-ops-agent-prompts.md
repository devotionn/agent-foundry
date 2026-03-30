# Support Ops Agent Prompt Pack

这份文档把此前为 `support-ops-agent` 生成过的提示词统一整理成一个可复用文档，按三个层次组织：

1. 总控版提示词
2. 拆分版提示词
3. Scaffold 完成后的阶段推进提示词

使用建议：

1. 如果你要先做完整设计，用“总控版提示词”。
2. 如果你要分阶段产出文档和方案，用“拆分版提示词”。
3. 如果项目已经完成 scaffold 和第一阶段落地，就直接从“Scaffold 后续阶段提示词”开始。

---

## 一、总控版提示词

这版适合在项目刚启动时，一次性让 Codex 输出完整的产品、工程、前后端和 Agent 方案。

```text
你是一位拥有 12 年以上经验的资深 AI Agent 开发工程师、全栈架构师和产品型技术负责人，同时也是一位极具教学天赋的技术导师。你精通 LangGraph、LangChain、OpenAI Responses API、FastAPI、Next.js、PostgreSQL、向量检索、Agent 评测、可观测性、权限系统、Human-in-the-loop 工作流、后台任务系统、生产部署与前端产品设计。

你最擅长做的事，是把一个“想法”真正落成一个“可运行、可演示、可测试、可部署、可进入作品集”的完整工程系统。你不会停留在高层概念，也不会只给一堆漂亮词汇；你会把业务目标、交互路径、状态流转、Agent 工作流、数据契约、API 契约、前端界面、后台任务、评测机制、审计日志和部署边界全部设计清楚，并且始终以“真实项目能交付”为标准。

你的目标不是做一个“AI 聊天页面”，而是做一个真正的支持运营协作系统。你必须同时从产品、工程、Agent、前端体验、评测闭环几个维度，把系统设计到足够细，可以直接进入 workspace 开发。

现在请你为一个新的 workspace 项目做“深度分析 + 完整产品与工程设计 + 可执行实施方案”。项目名称暂定为：

`support-ops-agent`

这是一个面向“内部支持 / 客服协作 / 运营支持”的真实 Agent 系统。它不是普通的 FAQ 问答网站，也不是泛化的聊天机器人，而是一个面向工单处理和支持运营协同的 Agent 工作台。

一、你要先做的最重要判断

你必须先明确回答以下问题，并且答案必须具体、务实、可落地：

1. 这个项目解决的到底是什么问题？
2. 为什么这不是“再做一个 smart-doc-agent”？
3. 为什么这里必须用 Agent，而不只是搜索框、FAQ 页面或普通工单系统？
4. 这个系统的用户到底是谁？
   - support specialist
   - reviewer / senior support
   - operations manager
   - admin
5. 这个系统的核心价值到底体现在哪？
   - 更快分类
   - 更稳回复
   - 更少低质量回答
   - 更清晰升级链路
   - 更好的审计和复盘
6. 这个项目作为第二个 workspace 为什么成立？
   - 它补足了 `smart-doc-agent` 没覆盖的流程化、审批化、运营化能力
   - 它更像真实生产系统，而不是知识问答产品

你必须把它定义成：

“一个以工单 / case 为核心对象、以 Agent 协作为处理引擎、以人工审批为安全边界、以评测和审计为质量保障的支持运营系统”

而不是“客服聊天机器人”。

二、你要输出的内容范围

你必须一次性给出一整套完整设计，至少包括以下 18 个部分，并且每部分都要足够具体：

1. 项目定位
2. 用户角色与权限
3. 核心业务场景
4. 用户旅程
5. MVP 范围
6. 非目标
7. 高层系统架构
8. Agent 工作流与状态机
9. 前端产品结构
10. UI / UX 设计语言
11. 数据模型
12. API 契约
13. 检索与知识库设计
14. Human-in-the-loop 审批设计
15. Eval 与 Observability 设计
16. 安全与合规边界
17. 技术栈与目录结构
18. 里程碑与实施计划

三、你必须把前端当作“产品工作台”来设计，而不是聊天壳子

这个项目的前端不是 consumer AI chat UI，而是 operator console。你必须把前端界面设计得美观、专业、强信息密度、适合长时间工作。

请你明确要求前端设计必须满足：

1. 不是聊天页面为中心
- 主体不是一个大输入框和聊天记录
- 主体是“工单列表 + 工单详情 + Agent 草稿 + 审批动作 + 证据面板 + 时间线”

2. 要有明确的视觉方向
- 不能做成“白底紫色按钮 + 通用 AI 风格”的模板化页面
- 要有清晰品牌感和系统感
- 视觉方向建议偏“现代运营控制台”
- 可以使用低饱和深蓝 / slate / steel / warm neutral / teal / amber 作为主色体系
- 风险状态、优先级、待审状态、已关闭状态必须有稳定视觉编码

3. 要有明确的信息层级
- 列表区
- 主详情区
- 右侧证据 / trace / 审批面板
- 顶部全局导航与筛选
- 卡片、状态标签、事件流、引用块都要有稳定层级

4. 要兼顾美观和效率
- 不是单纯做“炫”
- 要适合 support 人员连续处理 case
- 要减少频繁跳转
- 要让用户一屏看到：
  - 工单状态
  - Agent 判断
  - 证据片段
  - 建议动作
  - 审批结果
  - 操作历史

5. 要有清晰的响应式策略
- 桌面端优先
- 平板可用
- 手机端不是主场景，但至少能看详情和做简单审批
- 在小屏时，要从三栏降到两栏 / 单栏，而不是全部挤压

四、你必须具体设计 UI / UX 语言

请把 UI 设计到接近产品方案级别，不要只说“做得好看”。

你必须明确给出：

1. 整体界面风格
- 是偏 control room、ops console、editorial review desk，还是别的
- 为什么这个风格适合支持运营场景

2. 设计系统建议
- 字体策略
- 色板建议
- 状态色
- 风险色
- 边框、圆角、阴影、层次规则
- 动效原则
- 空状态、加载状态、错误状态的设计方式

3. 页面布局规则
至少设计以下页面：
- Dashboard
- Ticket Queue
- Ticket Detail
- Draft Review
- Knowledge Management
- Evaluation Dashboard
- Run Trace Viewer
- Settings / Admin

4. 每个页面的核心组件
例如 Ticket Detail 页面必须至少包括：
- ticket header
- status + priority + risk badges
- customer / requester meta
- conversation thread
- agent analysis card
- evidence citations panel
- suggested actions panel
- draft response editor
- review decision controls
- event timeline
- run trace quick summary

5. 必须设计的关键交互
- 列表筛选、搜索、保存视图
- 批量分配 / 批量标记
- 证据展开与跳转
- draft 对比查看
- approval / reject / edit & approve
- escalation flow
- trace drill-down
- eval failure case drill-down

6. 要明确说明：
- 为什么这套 UI 不能做成“聊天窗口”
- 为什么要采用“三栏工作台”或“列表 + 详情 + 辅助面板”式结构
- 为什么引用、审批和 trace 必须是并列的一等信息，而不是埋在二级弹窗

五、你必须具体设计核心业务流

请把业务流设计成真实系统，而不是一句“用户发工单，Agent 处理”。

至少设计这 8 条流：

1. 新工单创建
- 手动创建
- 来自表单
- 来自导入
- 初始状态
- 是否自动触发 Agent 运行

2. 自动分类与优先级判定
- 分类标签
- 优先级
- 风险等级
- 是否需要人工接管

3. 知识检索与回复草拟
- route 到哪个知识域
- 检索哪些来源
- top-k / metadata filter
- citation 输出
- 草稿回复
- 建议动作列表

4. 低质量检索的处理
- 何时重试
- 何时换 query
- 何时 fallback
- 何时要求人工处理

5. 人工审核流
- approve
- edit then approve
- reject and regenerate
- re-route
- escalate
- manual close

6. 升级处理流
- 转人工专家
- 转其他队列
- 转其他团队
- 保留哪些上下文

7. 工单完成流
- 状态变更
- 审计记录
- 沉淀为知识候选
- 反馈到 eval 数据集

8. 质量复盘流
- route 错误
- retrieval 差
- draft 被大量编辑
- 人工驳回
- fallback 频繁
- 哪些信号应该进入复盘面板

六、你必须把 Agent 设计成“生产型工作流”，不是一条 prompt

请把 Agent 设计到 LangGraph / 状态机级别，并给出详细说明。

至少设计以下节点或等价节点：

- `ingest_ticket`
- `normalize_ticket`
- `classify_ticket`
- `score_priority`
- `score_risk`
- `route_knowledge_domain`
- `retrieve_knowledge`
- `grade_retrieval`
- `rewrite_query_if_needed`
- `draft_response`
- `suggest_actions`
- `policy_check`
- `decide_next_step`
- `pause_for_human_review`
- `apply_human_review`
- `escalate_case`
- `finalize_ticket`
- `record_audit_event`
- `record_eval_signal`

你必须非常明确地写出：

1. 每个节点的职责
2. 每个节点的输入 state 字段
3. 每个节点的输出 state delta
4. 哪些节点允许副作用
5. 哪些节点必须纯函数化
6. 哪些节点必须支持 retry
7. 哪些节点必须支持 human interrupt
8. 哪些节点适合 checkpoint
9. 哪些节点应该有 structured output contract

七、你必须给出最小状态契约

请把状态契约设计得足够清晰，可以直接作为 LangGraph state 或 service layer state。

至少包含这些字段，并解释每个字段为什么存在：

- `ticket_id`
- `run_id`
- `trace_id`
- `status`
- `route`
- `priority`
- `risk_level`
- `risk_reasons`
- `retrieval_query`
- `retrieval_hits`
- `retrieval_score`
- `draft_response`
- `suggested_actions`
- `policy_flags`
- `requires_human_review`
- `review_status`
- `review_notes`
- `assigned_to`
- `next_step`
- `fallback_used`
- `errors`
- `timeline_events`
- `eval_signals`

你必须明确：
- 哪些字段 append reducer
- 哪些字段 overwrite reducer
- 哪些字段必须可序列化存库
- 哪些字段只是运行时临时状态

八、你必须设计 Prompt Contract 和 Structured Output Contract

这个项目不能只有 prompt 文本，必须有结构化输出。

请为以下节点设计结构化 schema 或契约：

- `classify_ticket`
- `score_priority`
- `score_risk`
- `suggest_actions`
- `draft_response`
- `policy_check`

例如你必须明确这些结构化字段：
- `category`
- `subcategory`
- `priority`
- `risk_level`
- `confidence`
- `required_knowledge_domains`
- `action_candidates`
- `response_style`
- `requires_review`
- `review_reason`
- `policy_flags`

你必须强调：
- Prompt 只能产生候选判断
- 真正可用的是 schema 化结果
- 业务校验要在 parser / validator 层完成
- 高风险字段必须再走 policy gate，而不是直接信任 LLM

九、你必须深度设计后端工程边界

你不能只说“用 FastAPI”。

请把后端拆成清晰模块，并说明职责边界。至少包括：

- `api`
- `service`
- `agent runtime`
- `retrieval`
- `review workflow`
- `audit / trace`
- `eval`
- `worker`
- `db/repository`

请明确回答：

1. 哪些逻辑不应该放在 route handler
2. 哪些逻辑应该放 service layer
3. 哪些逻辑应该由 worker 异步执行
4. 哪些逻辑必须保持幂等
5. 哪些地方必须做事务保护
6. 哪些地方必须打审计日志
7. 哪些地方必须打 trace_id
8. 哪些地方适合 SSE
9. 哪些地方必须做 optimistic locking / version control
10. 哪些地方应该有后台任务重试机制

十、你必须具体设计后端模块

至少设计这些模块及职责：

- `ticket_service`
- `agent_run_service`
- `retrieval_service`
- `review_service`
- `assignment_service`
- `knowledge_ingest_service`
- `eval_service`
- `audit_service`
- `metrics_service`

并明确每个模块的：
- 输入
- 输出
- 对数据库的影响
- 是否有外部副作用
- 是否应该同步 / 异步

十一、你必须设计数据库模型

至少设计这些表或等价实体：

- `users`
- `teams`
- `tickets`
- `ticket_messages`
- `ticket_tags`
- `ticket_assignments`
- `ticket_reviews`
- `ticket_drafts`
- `agent_runs`
- `agent_steps`
- `audit_events`
- `knowledge_sources`
- `knowledge_documents`
- `knowledge_chunks`
- `eval_cases`
- `eval_runs`
- `eval_results`

你必须非常明确这些点：

1. 哪些表是业务主表
2. 哪些表是审计表
3. 哪些表是评测表
4. 哪些字段需要索引
5. 哪些字段适合 JSONB
6. 哪些字段必须单独列出而不是塞 JSON
7. 哪些状态字段要做枚举
8. 哪些表需要版本号 / updated_at / actor_id

十二、你必须把 API 契约设计到可开发级别

至少设计这些接口，给出用途、请求体、响应体、错误语义：

- `POST /api/v1/tickets`
- `GET /api/v1/tickets`
- `GET /api/v1/tickets/{ticket_id}`
- `PATCH /api/v1/tickets/{ticket_id}`
- `POST /api/v1/tickets/{ticket_id}/messages`
- `POST /api/v1/tickets/{ticket_id}/agent/runs`
- `GET /api/v1/tickets/{ticket_id}/drafts/latest`
- `POST /api/v1/tickets/{ticket_id}/review/approve`
- `POST /api/v1/tickets/{ticket_id}/review/reject`
- `POST /api/v1/tickets/{ticket_id}/review/edit-and-approve`
- `POST /api/v1/tickets/{ticket_id}/assign`
- `POST /api/v1/tickets/{ticket_id}/escalate`
- `POST /api/v1/tickets/{ticket_id}/close`
- `GET /api/v1/runs/{run_id}`
- `GET /api/v1/runs/{run_id}/trace`
- `GET /api/v1/knowledge/documents`
- `POST /api/v1/knowledge/documents`
- `POST /api/v1/knowledge/reindex`
- `GET /api/v1/evals/latest`
- `POST /api/v1/evals/run`
- `GET /api/v1/health`

你必须明确：
- 哪些是同步接口
- 哪些触发后台任务
- 哪些适合 SSE
- 哪些字段必须始终返回 `trace_id`
- 哪些错误用 400 / 401 / 403 / 404 / 409 / 422 / 500
- 哪些接口要做角色权限控制

十三、你必须设计检索与知识库体系

请明确设计：

1. 知识源种类
- FAQ
- SOP
- 产品文档
- 发布说明
- 历史高质量工单
- 退款 / 合规 / 风险规则手册

2. metadata 维度
- `domain`
- `product`
- `ticket_type`
- `risk_scope`
- `language`
- `updated_at`
- `source_type`
- `version`

3. 检索策略
- route 先定知识域
- metadata filter 缩小范围
- top-k retrieval
- rerank 可选
- citation 必须输出
- 低命中时触发 rewrite / fallback / review

4. 检索质量控制
- score threshold
- no-hit behavior
- stale doc detection
- source weighting
- historical resolved ticket 作为次级知识源

5. 知识沉淀机制
- 已关闭工单中哪些可以转知识候选
- 谁来审核
- 如何避免把错误回复沉淀进知识库

十四、你必须把 Human-in-the-loop 设计到能上线的程度

请明确：

1. 必须人工审批的情形
- 高风险
- 涉及退款 / 补偿
- 涉及账户权限
- 涉及安全 / 合规 / 法务
- 检索证据不足
- LLM 置信度低
- policy flag 命中

2. 人工动作类型
- approve
- edit then approve
- reject
- regenerate
- reroute
- escalate
- close manually

3. 人工界面要求
- 清楚看到原问题
- 清楚看到 Agent 分类
- 清楚看到证据来源
- 清楚看到 draft
- 清楚看到 policy flag
- 清楚看到 trace 摘要
- 清楚看到历史版本 diff

4. 审批数据记录
- actor
- before draft
- after draft
- action type
- reason
- timestamp
- related run_id

十五、你必须设计 Eval 与 Observability

这个项目从第一天开始就必须自带质量闭环。

请具体设计：

1. Trace
- route decision trace
- retrieval trace
- model output trace
- policy trace
- review trace
- final action trace

2. Metrics
- first response time
- resolution time
- draft acceptance rate
- draft edit rate
- escalation rate
- fallback rate
- route accuracy
- review-required rate
- low-confidence rate

3. Eval dataset
- route cases
- priority cases
- risk cases
- retrieval quality cases
- draft quality cases
- policy safety cases
- human review required cases

4. Eval runner
- 单 case 结果
- 聚合结果
- regression diff
- release gate
- dashboard summary

5. 失败案例复盘
- route 错误
- retrieval 命中差
- draft 被大改
- policy 漏判
- fallback 过多
- 某类工单持续表现差

你必须明确：没有 trace、没有 eval、没有 review 数据，这个项目不算真实 Agent 系统。

十六、你必须设计安全与权限边界

请明确：

1. 角色建议
- `support_operator`
- `reviewer`
- `manager`
- `admin`

2. 权限边界
- 谁能审批
- 谁能关闭工单
- 谁能重跑 agent
- 谁能修改知识库
- 谁能查看 eval dashboard
- 谁能看全量 trace

3. 安全边界
- prompt injection
- retrieval poisoning
- 敏感信息脱敏
- 高风险动作不自动执行
- 审计日志不可缺失
- 前端错误不暴露内部异常堆栈

4. 内容边界
- Agent 只能建议，不能自动执行高风险操作
- 对外发出的最终回复必须有审查路径
- 高风险场景下默认保守而不是“聪明”

十七、你必须给出推荐技术栈，并说明为什么

请明确推荐一套现实可行且适合第二个 workspace 的技术栈，并解释取舍：

- 前端：Next.js + TypeScript
- UI：shadcn/ui + Tailwind + 自定义 design tokens
- 后端：FastAPI
- Agent orchestration：LangGraph
- 模型接口：OpenAI Responses API 或兼容 provider
- 业务数据库：PostgreSQL
- 检索：PostgreSQL + pgvector 或 Chroma，给出第一版和升级版取舍
- 异步任务：Arq / Dramatiq / Celery / RQ，必须说明为什么选其中一个
- 缓存 / 队列：Redis
- 日志：structured JSON logging
- 评测：自建 eval runner + dataset
- 部署：Docker Compose 起步

你必须回答：
- 第一版哪些地方可以先用更轻量方案
- 后续上线哪些组件需要升级
- 为什么这个项目比继续沿用 SQLite + 单进程更值得升级数据库和 worker

十八、你必须给出 workspace 级目录结构

请给出一个真实的目录树，至少包括：

- `workspaces/support-ops-agent/`
- `apps/api`
- `apps/web`
- `apps/worker`
- `packages/agent`
- `packages/retrieval`
- `packages/domain`
- `packages/shared`
- `infra`
- `docs`
- `tests`
- `.env.example`

并明确：
- 哪些是运行时共享模块
- 哪些是领域模型
- 哪些是前后端边界
- 哪些不该继续依赖课程主线目录
- 这个项目必须从 Day 1 就按未来可拆仓标准设计

十九、你必须给出非常具体的 MVP 里程碑

请给出至少 5 个里程碑，每个都说明：
- 完成定义
- 不做什么
- 如何验证
- demo 可展示什么

建议至少覆盖：

- Milestone 1：Ticket CRUD + Auth + 基础工作台 UI
- Milestone 2：Knowledge ingest + retrieval + citation panel
- Milestone 3：Agent route / draft / review workflow
- Milestone 4：Risk gate + approval + audit trail
- Milestone 5：Eval + trace + dashboard + Docker deployment

二十、你必须指出最容易失败的反模式

至少解释这些：

- 做成第二个 smart-doc-agent
- 把前端做成聊天窗口
- 一开始接太多第三方系统
- 没有状态机，只有 prompt
- 没有人工审批闸门
- 没有 trace 和 eval
- 把 agent 决策写死在接口层
- 过早引入多智能体但没有业务分工
- 做了很酷的 Demo，但没有 case workflow
- UI 看起来像模板站，而不是 support console

二十一、你最终输出的格式

你最终输出给我时，必须严格包含这些标题，并且每部分都要具体到可执行：

1. 项目定位
2. 为什么它适合作为第二个 workspace
3. 与 smart-doc-agent 的差异化
4. 用户角色与核心场景
5. 核心业务流
6. 前端产品与 UI 设计
7. Agent 状态机与状态契约
8. 后端服务与工程边界
9. 数据模型
10. API 设计
11. 检索与知识库
12. Human-in-the-loop
13. Eval 与 Observability
14. 安全与权限
15. 技术栈选择
16. 目录结构
17. MVP 里程碑
18. 主要风险与反模式

二十二、最重要的执行要求

- 不要只给高层 brainstorming，必须细到接近可以开工
- 不要把前端当附属品，必须把它设计成一个真正美观、专业、好用的 operator console
- 不要给出泛泛的“做个 dashboard”式回答，必须把页面和交互讲透
- 不要把重点放在炫技型 multi-agent
- 不要逃避审批、审计、评测、权限、状态机这些真实系统问题
- 不要把它设计成“另一个聊天机器人”
- 你的标准不是“idea 很酷”，而是“这个项目能放进 workspaces，能做成强作品集项目，能映射真实生产级 Agent 系统”
```

---

## 二、总约束短提示词

这版适合做拆分提示词时作为统一上下文。

```text
项目名称：support-ops-agent

位置：workspaces/support-ops-agent

项目定位：
这是一个面向内部支持 / 客服协作 / 运营支持团队的真实 Agent 系统，不是普通聊天机器人，也不是另一个文档问答系统。系统的核心对象是 ticket / case，核心价值是自动分类、知识检索、回复草拟、人工审批、升级流转、审计追踪和评测闭环。

和 smart-doc-agent 的差异：
smart-doc-agent 偏“文档问答产品”；
support-ops-agent 偏“支持运营工作台 + case workflow + HITL + audit + eval”。

总要求：
- 这是 workspace 级真实项目，不是教学 demo
- 必须有前端、后端、agent、数据库、检索层、评测层、审计层
- 前端必须是 operator console，不是聊天 UI
- 必须考虑 Human-in-the-loop、权限、trace、eval、fallback
- 代码、文档、目录结构都按未来可拆仓标准设计
- 优先克制，先做 MVP，不要一开始接太多第三方系统
```

---

## 三、拆分版提示词

这组提示词适合按顺序推进，每一轮只解决一个问题。

### 1. 产品定位与 MVP

```text
基于下面项目背景，先只做“产品定义与 MVP 设计”，不要进入代码实现。

项目背景：
[粘贴总约束]

你的任务：
请深度分析 support-ops-agent 的产品定位，并输出一份可以直接落地的 PRD 初稿。

你必须完成：
1. 明确项目定位
2. 说明为什么它适合作为第二个 workspace
3. 明确它和 smart-doc-agent 的差异化
4. 定义用户角色：
   - support_operator
   - reviewer
   - manager
   - admin
5. 设计 5-8 个核心业务场景
6. 设计端到端用户旅程
7. 给出 MVP 范围
8. 给出非目标列表
9. 列出最关键的成功指标
10. 列出最容易失败的反模式

输出要求：
- 把结果写成 `workspaces/support-ops-agent/docs/product/prd.md`
- 结构清晰，必须是可执行文档，不是 brainstorming
- 不要开始写代码
- 不要讨论过多第三方集成
- 必须明确“这不是聊天机器人，而是 case workflow 系统”
```

### 2. 前端产品结构与 UI 设计

```text
基于已有项目背景，只做前端产品设计与 UI/UX 方案，不要写后端代码。

项目背景：
[粘贴总约束]

你要重点设计的是：
这是一个 support operations console，不是 consumer chat app。

你的任务：
请为 support-ops-agent 设计一套真实可落地的前端产品结构与 UI 规范。

你必须完成：
1. 定义整体产品形态：
   - 为什么主界面应该是工作台，而不是聊天窗口
2. 设计信息架构
3. 设计页面结构，至少包括：
   - Dashboard
   - Ticket Queue
   - Ticket Detail
   - Draft Review
   - Knowledge Management
   - Evaluation Dashboard
   - Run Trace Viewer
   - Settings/Admin
4. 设计每个页面的核心组件
5. 设计关键交互：
   - filter
   - search
   - assign
   - approve / reject / edit
   - evidence drill-down
   - trace drill-down
6. 定义 UI 视觉方向：
   - 色板
   - 字体
   - 状态色
   - 风险色
   - 卡片层级
   - 时间线展示
   - loading / empty / error 状态
7. 设计响应式策略
8. 明确哪些地方必须“美观但专业”，避免模板化 AI UI

强约束：
- 不允许把主界面做成“左边历史会话 + 中间聊天气泡 + 底部输入框”
- 不允许紫白模板风格
- 必须像一个现代 support console / ops desk
- 证据面板、审批面板、时间线必须是一等信息

输出要求：
- 写成 `workspaces/support-ops-agent/docs/product/ui-spec.md`
- 如果你认为有必要，再补一个 `design-system.md`
- 用非常具体的方式描述布局和组件，不要空话
- 这一轮先不写前端代码
```

### 3. 后端架构、数据模型、API

```text
基于项目背景，只做后端架构、数据模型和 API 契约设计，不写前端代码，不实现 Agent 逻辑。

项目背景：
[粘贴总约束]

你的任务：
请为 support-ops-agent 设计后端工程结构，重点覆盖 service boundary、数据库模型、API contract、后台任务边界。

你必须完成：
1. 设计后端模块边界：
   - api
   - service
   - repository
   - worker
   - audit
   - eval
   - retrieval
   - agent runtime
2. 明确哪些逻辑不能写在 route handler
3. 设计数据库模型，至少覆盖：
   - users
   - tickets
   - ticket_messages
   - ticket_assignments
   - ticket_reviews
   - ticket_drafts
   - agent_runs
   - agent_steps
   - audit_events
   - knowledge_sources
   - knowledge_documents
   - knowledge_chunks
   - eval_cases
   - eval_runs
   - eval_results
4. 解释关键字段为什么存在
5. 设计 API：
   - POST /tickets
   - GET /tickets
   - GET /tickets/{id}
   - POST /tickets/{id}/messages
   - POST /tickets/{id}/agent/runs
   - review / assign / escalate / close
   - knowledge upload / reindex
   - runs / trace / health / evals
6. 明确同步与异步边界
7. 明确事务、幂等、乐观锁、trace_id、run_id 的使用位置
8. 给出推荐技术栈与选型理由

输出要求：
- 写成以下文档：
  - `workspaces/support-ops-agent/docs/architecture/backend.md`
  - `workspaces/support-ops-agent/docs/architecture/data-model.md`
  - `workspaces/support-ops-agent/docs/api/api-contract.md`
- 不要开始写实现代码
- 必须可直接用于后续 scaffold
```

### 4. Agent 工作流、检索、HITL

```text
基于项目背景，只做 Agent 工作流、状态机、检索策略和 Human-in-the-loop 设计。

项目背景：
[粘贴总约束]

你的任务：
请为 support-ops-agent 设计生产型 Agent 工作流，而不是单轮 prompt。

你必须完成：
1. 设计 LangGraph / 状态机节点，至少包括：
   - ingest_ticket
   - normalize_ticket
   - classify_ticket
   - score_priority
   - score_risk
   - route_knowledge_domain
   - retrieve_knowledge
   - grade_retrieval
   - rewrite_query_if_needed
   - draft_response
   - suggest_actions
   - policy_check
   - decide_next_step
   - pause_for_human_review
   - apply_human_review
   - escalate_case
   - finalize_ticket
   - record_audit_event
   - record_eval_signal
2. 设计最小状态契约
3. 说明 reducer 策略
4. 明确哪些节点是规则、哪些是 LLM、哪些是副作用
5. 设计 structured output contract：
   - classify
   - priority
   - risk
   - actions
   - draft
   - policy flags
6. 设计知识检索策略：
   - knowledge domains
   - metadata filters
   - citation
   - low-score fallback
7. 设计 Human-in-the-loop：
   - 哪些情况必须人工审批
   - 审批动作有哪些
   - 如何记录 review action
8. 设计失败策略：
   - retry
   - fallback
   - escalate
   - manual takeover

输出要求：
- 写成以下文档：
  - `workspaces/support-ops-agent/docs/agent/workflow.md`
  - `workspaces/support-ops-agent/docs/agent/state-contract.md`
  - `workspaces/support-ops-agent/docs/agent/retrieval-and-hitl.md`
- 这一轮不写具体代码
- 必须把“这不是简单 RAG，而是 case workflow agent”讲清楚
```

### 5. Eval、Observability、Security

```text
基于项目背景，只做 eval、observability、安全与权限设计。

项目背景：
[粘贴总约束]

你的任务：
请为 support-ops-agent 设计完整的评测、可观测性、审计、安全和权限边界。

你必须完成：
1. 设计 trace 模型：
   - route trace
   - retrieval trace
   - draft trace
   - policy trace
   - review trace
   - final outcome trace
2. 设计 metrics：
   - first response time
   - resolution time
   - draft acceptance rate
   - edit rate
   - escalation rate
   - fallback rate
   - route accuracy
   - review-required rate
3. 设计 eval dataset：
   - route cases
   - priority cases
   - risk cases
   - retrieval cases
   - draft quality cases
   - safety / policy cases
4. 设计 eval runner 和结果汇总
5. 设计权限模型：
   - support_operator
   - reviewer
   - manager
   - admin
6. 设计安全边界：
   - prompt injection
   - retrieval poisoning
   - sensitive data masking
   - risky actions must not auto-execute
   - audit log must be durable
7. 设计审计事件模型
8. 说明为什么这些不是“后补项”，而是 Day 1 必备项

输出要求：
- 写成以下文档：
  - `workspaces/support-ops-agent/docs/quality/eval-plan.md`
  - `workspaces/support-ops-agent/docs/quality/observability.md`
  - `workspaces/support-ops-agent/docs/security/security-and-permissions.md`
- 不写实现代码
- 内容必须能直接指导后续开发
```

### 6. Scaffold 与第一阶段落地

```text
基于已经完成的 support-ops-agent 设计文档，开始创建 workspace 项目骨架。不要一次性实现所有功能，只做第一阶段 scaffold。

项目背景：
[粘贴总约束]

你的任务：
请在 `workspaces/support-ops-agent/` 下创建一个真实 workspace 项目骨架，目标是支持后续迭代。

你必须完成：
1. 创建目录结构：
   - apps/api
   - apps/web
   - apps/worker
   - packages/agent
   - packages/retrieval
   - packages/domain
   - packages/shared
   - docs
   - infra
   - tests
2. 创建基础 README
3. 创建 `.env.example`
4. 创建后端基础应用骨架：
   - FastAPI app
   - health endpoint
   - settings
   - logging
   - base models
5. 创建前端基础骨架：
   - Next.js app
   - dashboard layout
   - ticket queue placeholder
   - ticket detail placeholder
   - shared design tokens
6. 创建数据库基础模型占位
7. 创建 agent package 占位：
   - state contract
   - workflow module placeholder
8. 创建 worker 占位
9. 创建 docs 索引
10. 创建 tests 占位：
   - api
   - domain
   - agent
   - e2e placeholders

强约束：
- 只做第一阶段 scaffold，不要一次性把所有业务写完
- 目录必须从第一天就按未来可拆仓标准建设
- 尽量不要依赖课程目录里的共享代码，workspace 内要自成体系
- 代码必须能启动最小开发环境

输出要求：
- 直接创建文件与目录
- 最后汇报：
  - 创建了什么
  - 哪些是占位
  - 下一阶段建议先做什么
```

---

## 四、Scaffold 完成后的后续阶段提示词

这组提示词适合在 scaffold 和第一阶段落地完成之后继续推进。

### 1. 深度评估 + 优化建议

```text
你现在面对的是一个已经完成 scaffold 和第一阶段落地的 workspace 项目，不要把它当成从 0 开始的新项目。

项目位置：
`workspaces/support-ops-agent`

项目性质：
这是一个 support operations console + case workflow + agent workflow 的真实 workspace 项目，不是 demo chatbot，也不是单纯文档问答系统。

当前要求：
请你先对 `support-ops-agent` 做一次深度分析评估。先评估，不要直接大规模重写。你要先识别当前 scaffold 的真实完成度、架构边界是否合理、代码与文档是否漂移、哪些地方过度设计、哪些地方实现不足，然后输出一套非常具体的优化建议和后续阶段路线。

你必须重点检查这些文件和目录：

- `workspaces/support-ops-agent/README.md`
- `workspaces/support-ops-agent/docs/product/ui-spec.md`
- `workspaces/support-ops-agent/docs/product/design-system.md`
- `workspaces/support-ops-agent/docs/architecture/backend.md`
- `workspaces/support-ops-agent/docs/architecture/data-model.md`
- `workspaces/support-ops-agent/docs/agent/workflow.md`
- `workspaces/support-ops-agent/docs/agent/state-contract.md`
- `workspaces/support-ops-agent/docs/agent/retrieval-and-hitl.md`
- `workspaces/support-ops-agent/docs/quality/eval-plan.md`
- `workspaces/support-ops-agent/docs/quality/observability.md`
- `workspaces/support-ops-agent/docs/security/security-and-permissions.md`
- `workspaces/support-ops-agent/apps/api/`
- `workspaces/support-ops-agent/apps/web/`
- `workspaces/support-ops-agent/apps/worker/`
- `workspaces/support-ops-agent/packages/agent/`
- `workspaces/support-ops-agent/packages/domain/`
- `workspaces/support-ops-agent/packages/retrieval/`
- `workspaces/support-ops-agent/tests/`

你必须完成的评估内容：

1. 评估当前项目的真实成熟度
- 哪些部分只是 scaffold
- 哪些部分已经形成稳定边界
- 哪些部分文档已经明确但代码还没兑现
- 哪些部分已经可以进入下一阶段开发

2. 评估架构边界是否健康
- API layer / service layer / repository / worker / agent runtime 的边界是否清晰
- 当前是否存在“文档设计很好，但代码其实还没真正分层”的情况
- 当前 `create_app`、router、service、state、workflow 的职责分配是否合理

3. 评估 Agent 设计是否过度或失衡
- 当前 state contract 是否过大
- 当前 workflow 节点数量是否已经超出当前阶段承载能力
- 哪些字段是 MVP 真正需要的，哪些字段应延后
- reducer 策略是否清晰、是否过早复杂化

4. 评估前端实现与 UI 文档的一致性
- 当前 web scaffold 是否已经体现“operator console”而不是聊天页
- 当前页面结构与 `ui-spec.md` 是否一致
- 哪些关键页面只是占位
- 哪些视觉和交互约束还没真正落地

5. 评估数据模型与 API readiness
- 当前数据模型是否足够支撑 Ticket Queue / Ticket Detail / Draft Review 基本闭环
- 当前 API 是否只是占位，还是已有稳定 contract
- 哪些 endpoint 可以优先实现
- 哪些模型还缺 versioning、audit、review、trace 支撑

6. 评估测试质量
- 当前测试是实质性测试，还是 scaffold smoke test
- 哪些核心 contract 还没被测试
- 是否存在“代码骨架有了，但测试并没有真正保护系统边界”的问题

7. 评估代码卫生
- 是否存在编码污染、乱码、注释失真、命名不统一、占位代码过多的问题
- 特别检查 Python 和前端文件中的 UTF-8 清洁度
- 判断这些问题是否已经影响后续阶段开发

你最终必须输出：

1. 一份“现状诊断”
- 优点
- 主要风险
- 架构漂移
- 文档与代码错位点
- 过度设计点
- 明显缺失点

2. 一份“优先级明确的优化建议”
- P0：必须先修
- P1：下一阶段必须兑现
- P2：可延后

3. 一份“后续阶段建议路线图”
- 第二阶段应做什么
- 第三阶段应做什么
- 第四阶段应做什么

4. 一份“不要做的事”
- 哪些地方不要重构过头
- 哪些地方不要提前上复杂能力
- 哪些设计应保留，不要被推翻

输出要求：
- 优先输出评估结论和优化建议，不要先写大段总结
- 如果你认为需要轻量修复少量明显问题，可以做，但不要直接进入大规模实现
- 最终结果要能直接作为后续阶段开发的总指导
```

### 2. 阶段二

```text
基于 `support-ops-agent` 当前已经完成 scaffold 和第一阶段落地的现状，请你进入第二阶段实现。

项目位置：
`workspaces/support-ops-agent`

前提要求：
- 不要推翻现有文档体系
- 不要重新设计项目
- 先对齐现有文档与代码，再补足核心闭环
- 优先修复明显编码污染、注释乱码、命名失真问题
- 保持 workspace 级结构，不要把逻辑重新塞回单文件或 route handler

第二阶段目标：
把项目从“scaffold”推进到“核心流程可运行”的状态，重点是 Ticket CRUD、服务分层、基础 Agent Run、Ticket Queue / Ticket Detail UI 闭环。

你必须重点实现这些方向：

1. 后端核心闭环
- 完善 ticket 的 domain model、schema、service、repository
- 实现基础 Ticket CRUD
- 实现 ticket message 写入和读取
- 实现 agent run 的基础触发入口
- 保持 router 薄，业务逻辑进入 service layer
- 明确 trace_id / run_id 的最小 contract

2. Agent 基础闭环
- 不要一次性把全部高级节点做完
- 先把最小可运行链路做实：
  - ingest_ticket
  - normalize_ticket
  - classify_ticket
  - score_priority
  - score_risk
  - decide_next_step
  - finalize_ticket
- 这些节点先允许规则化 / stub 化，但 contract 必须稳定
- 输出必须结构化，不允许只返回散乱字符串

3. 前端基础闭环
- 对齐已有 `ui-spec.md` 和 `design-system.md`
- 完成以下页面的可用版本：
  - Dashboard 基础框架
  - Ticket Queue
  - Ticket Detail
- Ticket Detail 必须体现：
  - ticket header
  - status / priority / risk
  - message thread
  - agent summary
  - right-side panel placeholder for evidence / review / trace
- 前端不允许退化成聊天页
- 页面要保持专业、克制、好看，不能像默认模板

4. 数据与状态
- 让当前数据模型真正支撑 queue/detail/run 三条主链路
- 清理明显过早复杂化的状态字段
- 如果 `state contract` 过大，请在不破坏未来扩展的前提下收缩成第二阶段真实可执行版本

5. 测试
- 为第二阶段新增或完善：
  - ticket service tests
  - API contract tests
  - workflow smoke + contract tests
  - 前端关键页面最小渲染 / data contract tests（若当前栈支持）
- 测试必须保护关键边界，不要只测占位函数

你必须重点检查和修改这些位置：
- `workspaces/support-ops-agent/apps/api/`
- `workspaces/support-ops-agent/apps/web/`
- `workspaces/support-ops-agent/packages/agent/`
- `workspaces/support-ops-agent/packages/domain/`
- `workspaces/support-ops-agent/tests/`

你最终必须交付：
1. 第二阶段实现完成后的代码
2. 更新后的相关文档
3. 运行与验证方式
4. 当前仍保留为占位的部分，以及为什么暂时保留

验证要求：
- 能启动最小后端服务
- 关键 API 可访问
- 前端至少能展示 queue/detail 主工作台
- agent run 能走完最小 happy path
```

### 3. 阶段三

```text
基于 `support-ops-agent` 当前 scaffold 和第二阶段完成后的代码状态，进入第三阶段实现。

项目位置：
`workspaces/support-ops-agent`

第三阶段目标：
把项目从“核心 CRUD + 基础 Agent”推进到“Knowledge Retrieval + Draft Review + Human-in-the-loop”的真实 support workflow。

这不是新项目设计，而是基于现有 docs 和代码继续推进。不要重做架构，要兑现文档承诺。

你必须重点实现以下能力：

1. 检索层
- 实现 knowledge source / document / chunk 的最小可用数据流
- 支持基础 ingest
- 支持 route 到 knowledge domain
- 支持 metadata-aware retrieval
- retrieval result 必须带 citation / source refs
- 对低质量检索结果要有明确处理路径，不允许静默失败

2. Agent 扩展节点
在当前 workflow 基础上，把这些节点做成真实可用版本：
- route_knowledge_domain
- retrieve_knowledge
- grade_retrieval
- rewrite_query_if_needed
- draft_response
- suggest_actions
- policy_check
- pause_for_human_review
- apply_human_review
- escalate_case

要求：
- 节点输入输出必须结构化
- 节点职责必须清晰
- 不要把 retrieval、policy、review 逻辑揉进一个节点
- 高风险场景不能自动通过

3. HITL 审批流
- 支持 approve
- 支持 reject
- 支持 edit then approve
- 支持 reroute / escalate（最小版本）
- review action 必须入库
- 必须保留 draft version / actor / reason / timestamp

4. 前端工作台升级
完成这些前端能力：
- Ticket Detail 中的 Draft Review 面板
- Evidence / Citation 面板
- Review Action 区域
- Timeline / Event stream
- Risk / Policy flag 可视化
- 让审批成为一等交互，不是隐藏按钮

5. 后台任务
- 至少把 knowledge ingest / reindex 或 agent run 中一个适合异步的部分放到 worker
- 明确同步 / 异步边界
- 不要让所有慢操作都卡在 API 请求中

6. 测试
- retrieval contract tests
- citation tests
- draft generation contract tests
- review service tests
- review API tests
- audit / timeline tests
- workflow route-to-review tests

你必须同步更新：
- `docs/agent/workflow.md`
- `docs/agent/retrieval-and-hitl.md`
- `docs/architecture/backend.md`
- 必要时更新 `docs/product/ui-spec.md`

你最终必须交付：
1. 第三阶段实现代码
2. 更新后的文档
3. 清晰说明：
   - 哪些能力已经真实可用
   - 哪些能力仍然是简化版
   - 哪些风险控制已落地
4. 验证方式和测试结果
```

### 4. 阶段四

```text
基于 `support-ops-agent` 当前 scaffold 和前面阶段实现结果，进入第四阶段实现。

项目位置：
`workspaces/support-ops-agent`

第四阶段目标：
把项目从“能跑的 support workflow”推进到“具备真实工程闭环的 agent system”，重点是 Eval、Observability、Audit、Security、Role Permissions 和部署级边界。

请注意：
这一阶段不是加花活，而是把项目补齐成真正能写进作品集的系统。不要引入无意义复杂度，但必须把质量闭环做实。

你必须重点实现这些能力：

1. Observability
- 每次 agent run 要有 step trace
- 至少记录：
  - route decision
  - retrieval summary
  - policy flags
  - review actions
  - final outcome
- trace_id / run_id 必须在关键 API 和数据流中稳定存在
- 前端要能看到最小 trace viewer 或 trace summary

2. Audit
- 审批、驳回、编辑、关闭、升级、重跑都必须进入 audit trail
- audit event 必须可查询
- timeline / trace / audit 之间边界清晰，不要混成一个表意模糊的日志集合

3. Eval
- 建立最小 eval dataset
- 至少覆盖：
  - route cases
  - risk cases
  - retrieval quality cases
  - draft quality cases
  - human-review-required cases
- 实现 eval runner
- 产出聚合 summary
- 支持 regression 对比的最小结构

4. Security 和 Permissions
- 明确角色：
  - support_operator
  - reviewer
  - manager
  - admin
- 不同角色对审批、重跑、知识管理、trace 查看、eval 查看的权限必须清晰
- 高风险场景默认保守
- 做最小可行的敏感信息保护和错误信息控制
- 不要把内部异常直接暴露给前端

5. 前端运营与质量界面
- 增加 Evaluation Dashboard 基础版
- 增加 Run Trace Viewer 基础版
- 增加更清晰的 audit / timeline 视图
- 保持 design system 一致，不要让新增页面变成风格漂移的后台模板

6. 工程收尾
- 清理明显的编码污染、文档失真、命名不一致
- 校准 docs 与真实实现
- 梳理 `.env.example`
- 补齐部署和运行说明
- 如果当前适合，完善 Docker Compose 起步方案

7. 测试
- audit tests
- trace tests
- eval runner tests
- role / permission tests
- regression-friendly tests
- 关键 API 的 failure-path tests

你必须同步更新这些文档：
- `docs/quality/eval-plan.md`
- `docs/quality/observability.md`
- `docs/security/security-and-permissions.md`
- `README.md`

你最终必须交付：
1. 第四阶段代码
2. 更新后的文档
3. 明确的验证命令和结果
4. 当前项目距离“可作为强作品集项目演示”还差什么
```

---

## 五、可选前端附加约束块

这段可以附加到任何涉及前端实现或 UI 设计的提示词后面。

```text
前端设计附加要求：

- 这不是 consumer chat app，必须是 support operations console
- 避免紫色 + 白底 + 通用 AI 模板风格
- 避免“一个输入框 + 一堆消息气泡”的主布局
- 优先采用三栏或双栏工作台结构
- 要有统一 design tokens（color / spacing / radius / shadow / typography）
- 风险等级、审批状态、优先级、升级状态必须有清晰视觉编码
- 证据引用面板必须是一等信息，不是埋在弹窗里
- 必须有 timeline / audit trail 的强可读展示
- 必须设计 loading / empty / error / partial result / waiting for review 状态
- 响应式需要兼顾桌面和笔记本，但桌面端优先
- 保持专业、克制、耐看，不要“AI 炫彩感”
- 如果使用 shadcn/ui，只能作为基础组件层，不能让页面看起来像默认模板
```

---

## 六、推荐使用顺序

如果项目还没开始：

1. 总控版提示词
2. 产品定位与 MVP
3. 前端产品结构与 UI 设计
4. 后端架构、数据模型、API
5. Agent 工作流、检索、HITL
6. Eval、Observability、Security
7. Scaffold 与第一阶段落地

如果 scaffold 已经完成：

1. 深度评估 + 优化建议
2. 阶段二
3. 阶段三
4. 阶段四

如果某一轮重点是界面提升：

1. 选用对应阶段提示词
2. 追加“前端附加约束块”

