# Support Ops Agent — 产品需求文档（PRD）

**版本：** 0.1.0  
**日期：** 2026-03-29  
**状态：** MVP 草稿，待技术负责人确认  
**作者：** 产品设计阶段

---

## 一、项目定位

### 1.1 一句话定义

Support Ops Agent 是一个**面向内部支持团队的 AI 辅助工作台**。它的核心对象是 **ticket（工单）**，核心价值是将人工重复劳动（分类、查 KB、写回复）转移给 Agent，同时保留人工对最终输出的控制权和完整的操作审计。

### 1.2 它不是什么

| 错误理解           | 正确理解                                            |
| ------------------ | --------------------------------------------------- |
| 聊天机器人         | Case workflow 系统，操作对象是 ticket，不是 message |
| 文档问答工具       | KB 检索是工作流中的一个步骤，不是产品本身           |
| 全自动客服         | Human-in-the-loop 是核心设计，而非降级选项          |
| 面向终端用户的产品 | 用户是内部支持团队的操作员和管理员                  |
| 端对端自动化流水线 | 每张 ticket 都有明确的人工审批决策节点              |

### 1.3 核心价值主张

1. **减少机械劳动**：分类、KB 查询、初稿撰写由 Agent 完成，操作员聚焦判断和审批
2. **不失控**：高置信度结果也需要操作员审批才能发出，低置信度强制进入人工审核队列
3. **可追溯**：每一个状态变更、每一次编辑、每一次升级都写入 audit trail
4. **可改进**：系统自动记录 HITL 触发率、编辑率、升级率，为持续优化提供数据基础

---

## 二、为什么它适合作为第二个 Workspace

### 2.1 技术复杂度阶梯

smart-doc-agent 已经覆盖了：单轮 RAG、向量检索、FastAPI、Next.js 基础 UI、Docker 部署。

support-ops-agent 在此基础上引入了迄今尚未实践的能力层：

| 新能力                            | 说明                                                     |
| --------------------------------- | -------------------------------------------------------- |
| **有状态的 LangGraph 工作流**     | ticket 跨越多个节点和多次 API 调用持有状态，不是单次问答 |
| **Human-in-the-Loop (HITL)**      | 条件分支决定人工介入时机，不可绕过                       |
| **状态机驱动的业务对象**          | ticket 有正式状态机（7 个状态），每次转换有业务规则约束  |
| **Operator Console（非聊天 UI）** | 工作台视图：队列过滤、批量操作、审批、升级               |
| **结构化审计追踪**                | 每个事件有 actor + action + before/after state           |
| **内嵌 eval 闭环**                | 系统持续收集置信度、编辑率、升级率，支持持续改进         |

### 2.2 与 smart-doc-agent 的复用关系

- **复用：** 技术栈组合（FastAPI + LangGraph + ChromaDB + Next.js 15 + DashScope）
- **复用：** 项目架构模式（`apps/api` + `apps/agent` + `apps/console`）
- **新增：** 状态机、HITL、审计层、eval dashboard、operator 工作台 UI

---

## 三、与 smart-doc-agent 的差异化

| 维度           | smart-doc-agent | support-ops-agent                                 |
| -------------- | --------------- | ------------------------------------------------- |
| **核心对象**   | 文档 + 对话     | Ticket（工单）                                    |
| **工作流形态** | 单次 Q&A 循环   | 多阶段状态机（7 状态）                            |
| **用户角色**   | 1 类（提问者）  | 4 类（operator / reviewer / manager / admin）     |
| **人工介入**   | 无              | 核心设计，不可绕过                                |
| **前端形态**   | 聊天 UI         | 工作台 Console（队列 + 详情 + 审计 + eval）       |
| **审计层**     | 无              | 全量事件追踪，字段级别                            |
| **评测目标**   | 回答质量        | HITL 率、编辑率、升级率、置信度分布               |
| **KB 角色**    | 产品核心        | 工作流中间步骤（classify → **retrieve** → draft） |
| **数据写入**   | 对话历史        | ticket + audit_events + eval_runs（3 张独立表）   |

---

## 四、用户角色定义

### 4.1 support_operator（支持操作员）

**是谁：** 日常处理工单的一线支持人员。

**关注什么：** 快速看到待处理队列；理解 Agent 的分类和草稿；审批或修改后发出；遇到复杂情况能快速升级。

**权限：**

- 查看、筛选所有 ticket
- 审批（Approve）、编辑草稿、发出回复
- 标记升级（Escalate），填写升级原因
- 标记已解决（Resolve）
- 查看自身操作的 audit trail

**不能做：**

- 修改其他操作员的操作记录
- 访问 eval 汇总数据
- 管理 KB 内容

---

### 4.2 reviewer（复核员）

**是谁：** 高级支持成员，负责复核敏感或复杂 ticket。

**关注什么：** 只处理被升级或被标记为高优先级的 ticket；保证回复质量符合标准。

**权限：**

- 继承 support_operator 全部权限
- 可以将 ESCALATED 状态的 ticket 重新分配给 operator
- 可以查看所有操作员的操作历史

**不能做：**

- 访问 eval dashboard
- 修改系统配置

---

### 4.3 manager（团队主管）

**是谁：** 支持团队负责人，关注整体效率和质量趋势。

**关注什么：** 宏观指标（HITL 率、升级率、平均处理时间）；识别效率瓶颈；调整 Agent 阈值。

**权限：**

- 继承 reviewer 全部权限
- 访问 eval dashboard（汇总指标）
- 调整 `HITL_CONFIDENCE_THRESHOLD`（通过管理 API）
- 查看全部 audit trail

**不能做：**

- 修改用户账号和 API key（这是 admin 的职责）

---

### 4.4 admin（系统管理员）

**是谁：** 技术或 IT 负责人，维护系统运行。

**关注什么：** 系统健康度；API key 管理；KB 内容更新；数据安全。

**权限：**

- 全部权限
- 管理 API key（创建 / 吊销）
- 导入 / 删除 KB 文档
- 查看系统级 health 和 eval 原始数据
- 触发 KB 重新索引

**MVP 简化：** admin 通过 API Header `X-API-Key: <admin-key>` 标识，无独立管理 UI。

---

## 五、核心业务场景

### 场景 1：标准工单自动处理（高置信度路径）

```
触发：operator 通过 REST API 提交新工单（或未来由邮件网关触发）
流程：
  Agent 分类（category=billing, priority=MEDIUM, confidence=0.91）
  → Agent 检索 KB（billing-faq 中找到相关内容）
  → Agent 草拟回复（含 KB 引用）
  → confidence ≥ threshold → 状态变为 AUTO_DRAFT
  → Operator 在 Console 看到草稿，确认内容正确
  → Operator 点击 "Approve & Send"
  → 状态变为 APPROVED → RESOLVED
  → audit trail 记录完整链路
成功标准：Operator 0 修改直接审批，耗时 < 30 秒
```

### 场景 2：低置信度工单人工审核（HITL 路径）

```
触发：工单内容模糊，Agent confidence=0.54（< threshold）
流程：
  Agent 完成分类和草稿，但 confidence 未达标
  → 状态变为 PENDING_REVIEW（HITL 触发）
  → Operator 在队列中看到黄色 PENDING_REVIEW 标记
  → 进入详情页，查看 Agent 草稿和 KB 引用
  → 发现草稿不够准确，手动修改回复内容
  → 点击 "Approve & Send"（编辑行为被 eval_run 记录）
  → 状态变为 APPROVED
成功标准：Operator 可以在草稿基础上修改，不需要从零撰写
```

### 场景 3：工单升级（Escalate 路径）

```
触发：工单涉及合同纠纷，超出 operator 处理范围
流程：
  Agent 分类为 billing, HIGH priority
  → Operator 判断需要法务介入
  → 点击 "Escalate"，填写原因："合同条款纠纷，需法务确认"
  → 可选填写 assigned_to："legal-team"
  → 状态变为 ESCALATED
  → audit trail 记录升级原因和操作员
结果：ticket 进入受理队列，等待 reviewer 后续跟进
```

### 场景 4：Manager 查看评测指标，发现问题

```
触发：每周质量复盘会议
流程：
  Manager 打开 Console /eval
  → 看到本周 HITL 率 = 62%（目标 < 40%）
  → 深挖发现 "technical" 类别置信度普遍偏低
  → 与 admin 协商：向 KB 补充技术故障排查文档
  → admin 执行 seed_kb.py 更新 KB
  → 下周 HITL 率降至 38%
成功标准：管理者能通过数据发现具体问题，形成改进闭环
```

### 场景 5：Reviewer 复核升级工单

```
触发：ticket 状态为 ESCALATED，assigned_to="reviewer-team"
流程：
  Reviewer 在队列中筛选 status=ESCALATED
  → 打开 ticket，查看升级原因和完整 audit trail
  → 判断 Agent 草稿方向正确，只需补充一项说明
  → 修改草稿后 Approve
  → 或决定重新分配给另一 operator 处理
成功标准：Reviewer 能快速理解 ticket 完整上下文（含 Agent 操作历史）
```

### 场景 6：Operator 处理紧急工单（URGENT 优先级）

```
触发：ticket 被分类为 URGENT（如服务中断报告）
流程：
  Agent 分类后状态进入 AUTO_DRAFT（即使 confidence 达标）
  → Operator 在队列中看到 URGENT 标记，优先处理
  → 快速核实草稿内容后 Approve
  → 立即 Resolve
成功标准：URGENT 工单在队列中视觉上可被快速识别
```

### 场景 7：Admin 更新知识库

```
触发：产品发布了新功能，旧 KB 内容过时
流程：
  Admin 在 storage/kb_docs/ 中添加新 Markdown 文件
  → 执行 seed_kb.py 重新导入（现有 collection 清空再重建）
  → 后续工单检索到新内容
  → 通过 eval 指标验证 HITL 率是否改善
成功标准：KB 更新不需要重启服务，不影响已有工单
```

---

## 六、端到端用户旅程

### 6.1 Operator 完整工作流

```
1. 登录 Console（API Key 认证）
2. 进入 /tickets，默认显示 PENDING_REVIEW + AUTO_DRAFT 的工单
3. 点击一条工单，进入详情页
4. 阅读原始工单内容
5. 查看 Agent 分类结果（category / priority / confidence）
6. 查看 Agent 草拟的回复和 KB 来源
7. 决策分支：
   a. 草稿正确 → 直接点击 "Approve & Send"
   b. 草稿需要修改 → 在文本框中编辑 → "Approve & Send"
   c. 超出处理范围 → 点击 "Escalate" → 填写原因 → 确认
8. 可选：将 APPROVED 工单标记为 "Resolved"
9. 回到队列，处理下一条
```

### 6.2 Manager / Reviewer 旅程

```
1. 进入 /eval，查看本周关键指标
2. 识别异常（如某类别 HITL 率过高）
3. 进入 /tickets，筛选对应类别的 ESCALATED 工单
4. 复核处理质量，决定是否调整 KB 或阈值
5. 通知 admin 执行相应更新
```

### 6.3 ticket 状态转换全图

```
                    ┌─────────────────────┐
                    │                     │
    POST /tickets   │       系统行为        │   操作员行为
         ▼          │                     │
       OPEN ──────► CLASSIFYING           │
                        │                 │
              ┌─────────┴──────────┐      │
              ▼                    ▼      │
       PENDING_REVIEW          AUTO_DRAFT │
       (confidence < T)    (confidence ≥ T)│
              │                    │      │
              └────────┬───────────┘      │
                       │ [operator]       │
                  ┌────┴────┐             │
                  ▼         ▼             │
              APPROVED   ESCALATED        │
                  │                       │
                  ▼ [operator]            │
              RESOLVED                   │
                                          │
                    └─────────────────────┘

T = HITL_CONFIDENCE_THRESHOLD（默认 0.75，manager 可调整）
```

---

## 七、MVP 范围

### 7.1 IN（必须交付）

| 模块                 | 功能                                                                             |
| -------------------- | -------------------------------------------------------------------------------- |
| **Ticket 接入**      | REST API `POST /tickets`，支持 subject + body + customer_email                   |
| **Agent Pipeline**   | classify → retrieve → draft → hitl_gate，4 节点 LangGraph 工作流                 |
| **HITL 机制**        | confidence < threshold → PENDING_REVIEW；≥ threshold → AUTO_DRAFT                |
| **KB 检索**          | ChromaDB 向量检索，5-10 个 Markdown 种子文档，`seed_kb.py` 导入脚本              |
| **Operator Console** | 工单队列（按状态过滤，5s 轮询），工单详情（草稿审批/编辑/升级/解决），审计轨迹   |
| **HITL API**         | `POST /hitl/{id}/approve`，`POST /hitl/{id}/escalate`，`POST /hitl/{id}/resolve` |
| **Audit Trail**      | 每次状态变更、操作员动作写入 `audit_events` 表，Console 可查                     |
| **Eval Dashboard**   | HITL 率、编辑率、升级率、平均置信度，Console `/eval` 页面展示                    |
| **认证**             | API Key，两个角色：operator（常规操作）/ admin（管理操作）                       |
| **基础设施**         | Docker Compose 一键启动，Makefile 开发命令，pytest 测试套件                      |

### 7.2 OUT（明确不做，版本后延）

| 不做的功能                     | 原因                                                |
| ------------------------------ | --------------------------------------------------- |
| 邮件 / Slack / Webhook 接入    | 增加运维复杂度，REST 接入足以验证核心价值           |
| 多租户 / SSO / OAuth           | MVP 单团队即可验证产品逻辑                          |
| PostgreSQL 迁移                | SQLite 足够支撑 MVP 验证，迁移是 Day 2 工作         |
| SSE / WebSocket 实时推送       | 5 秒轮询满足 MVP 体验需求                           |
| LangSmith / OpenTelemetry 集成 | 内置 audit + eval 先行，外部追踪是叠加层            |
| KB 文档上传 UI                 | 通过文件系统 + seed_kb.py 管理，UI 是锦上添花       |
| A/B eval 框架                  | 先有基础指标，再做对比实验                          |
| ticket 批量导入 / 导出         | MVP 不需要数据迁移能力                              |
| 回复发送对接（邮件系统）       | MVP 中 "Approve" = 标记已审批，实际发送通道后续对接 |
| 细粒度角色权限管理 UI          | MVP 用 API Key 区分 operator / admin 足够           |

---

## 八、成功指标

以下指标在 MVP 交付后 2 周内可测量：

| 指标                | 定义                                                          | MVP 目标                   |
| ------------------- | ------------------------------------------------------------- | -------------------------- |
| **Pipeline 成功率** | 工单从 OPEN 到 AUTO_DRAFT 或 PENDING_REVIEW 的比率            | ≥ 95%                      |
| **平均分类置信度**  | 所有工单 confidence 均值                                      | ≥ 0.70                     |
| **HITL 触发率**     | PENDING_REVIEW 工单占比                                       | < 40%（说明 KB 质量合格）  |
| **操作员编辑率**    | 有修改草稿的审批占所有审批的比例                              | 首周可不设目标，观测基准值 |
| **升级率**          | ESCALATED 工单占所有工单的比例                                | < 15%                      |
| **审批端到端时间**  | 从 PENDING_REVIEW / AUTO_DRAFT 到 APPROVED 的时间             | 中位数 < 2 分钟            |
| **Audit 完整性**    | 每张工单 audit_events 条数 ≥ 3（created + pipeline + action） | 100%                       |

---

## 九、反模式：最容易失败的方式

### 9.1 产品层面

| 反模式                           | 为什么危险                                       |
| -------------------------------- | ------------------------------------------------ |
| **把 AUTO_DRAFT 变成全自动发送** | 失去 HITL 核心价值，出错无法追责                 |
| **把 Console 做成聊天界面**      | 产品定位混乱，操作员工作效率反而降低             |
| **在 MVP 阶段接入邮件 / Slack**  | 将稳定性压力转嫁到外部集成，掩盖核心工作流的问题 |
| **没有 audit trail 就上线**      | 出错后无法溯源，无法证明系统的可信度             |
| **把 eval 留到"下一版"**         | 没有数据就无法改进，HITL 率高但不知道为什么      |

### 9.2 技术层面

| 反模式                                     | 为什么危险                                                               |
| ------------------------------------------ | ------------------------------------------------------------------------ |
| **Agent Pipeline 同步阻塞 HTTP 请求**      | `POST /tickets` 响应时间取决于 LLM 延迟（1-10s），用户体验差，应异步执行 |
| **状态转换不经过数据库事务**               | 并发操作导致状态不一致（如同一 ticket 被两个 operator 同时审批）         |
| **ChromaDB collection 和 SQLite 分离部署** | 数据不一致风险，ticket 指向的 KB source 已被删除                         |
| **在节点内直接调用 async**                 | LangGraph 节点默认同步，混用 async/await 导致事件循环死锁                |
| **confidence threshold 硬编码**            | 无法根据 eval 数据调整，系统失去自适应能力                               |

### 9.3 过程层面

| 反模式                                 | 为什么危险                                                                  |
| -------------------------------------- | --------------------------------------------------------------------------- |
| **先做 Console UI，再做 API**          | UI 阻塞在接口未定义上，整体进度被拖慢                                       |
| **跳过 KB 种子数据直接测试 pipeline**  | retrieve 节点永远返回空，无法测试真实效果                                   |
| **在没有单元测试的情况下测试完整流程** | hitl_gate 阈值逻辑、状态机转换是高度可测试的，跳过会在 debug 上浪费大量时间 |

---

## 十、附录：术语表

| 术语                 | 定义                                                                  |
| -------------------- | --------------------------------------------------------------------- |
| **Ticket**           | 系统核心业务对象，代表一条来自客户的支持请求                          |
| **HITL**             | Human-in-the-Loop，人工介入循环，指系统在特定条件下暂停并等待人工决策 |
| **Confidence**       | Agent 对分类结果的置信度分数（0.0 - 1.0），低于 threshold 触发 HITL   |
| **Threshold**        | `HITL_CONFIDENCE_THRESHOLD`，决定是否触发人工审核的分类置信度下限     |
| **AUTO_DRAFT**       | 置信度达标，Agent 完成草稿，等待 operator 确认的状态                  |
| **PENDING_REVIEW**   | 置信度未达标或出现错误，强制进入人工队列的状态                        |
| **Audit Trail**      | 单张 ticket 的完整操作历史，包含操作者、动作、状态变更、时间戳        |
| **KB**               | Knowledge Base，知识库，存储在 ChromaDB 中的向量化参考文档            |
| **Seed KB**          | 通过 `seed_kb.py` 将 Markdown 文档批量导入 ChromaDB 的初始化操作      |
| **Eval Run**         | 每张 ticket pipeline 完成后，系统自动记录的一条评测数据记录           |
| **Operator Console** | 操作员工作台，区别于聊天 UI，是以 ticket 队列为核心的工作台界面       |
