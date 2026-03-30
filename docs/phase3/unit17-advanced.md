# Phase 3 / Unit 17 — 进阶方向选择

> **编号说明**：Phase 3 单元接续 Phase 2 全局编号，使用 Unit 15（作品集）/ Unit 16（面试）/ Unit 17（进阶），与 Phase 1（1–9）和 Phase 2（10–14）完全更接，无编号重叠。
> **运行说明**：`advanced_topics.py` 调用**真实 LLM API**（Demo 2/3/4/5 调用 LLM），需要配置 `.env`。Demo 1（MCP 协议）是离线模拟，不调用 API。
> **两个脚本说明**：本单元包含两个脚本——`advanced_topics.py`（概念演示版，Demo 2 用顺序 LLM 调用）和 `advanced_topics_real.py`（真实 StateGraph 版，是 Demo 2 的工程强化版本）。建议顺序：先跑概念版理解架构思路，再跑真实版体验图编排。

## 学习目标

- 理解 MCP（Model Context Protocol）协议体系和工具标准化思路
- 掌握多 Agent 协作流水线的设计方法
- 能横向评估主流 Agent 框架，做出合理工程选型
- 实现企业级 Agent 的重试、成本追踪和降级机制
- 能独立出具技术选型报告和部署方案

---

## 1. MCP 协议（Model Context Protocol）

> ⚠️ **重要声明**：本单元的 `MCPServer` / `MCPClient` 类是**教学用简化模拟实现**，不是真正的 MCP Python SDK。  
> 目的是帮助你理解 MCP 的协议思想（工具定义 + 动态发现 + 解耦）。  
> 真实的 MCP 开发需要使用 Anthropic 官方 MCP Python SDK：`pip install mcp`  
> 官方文档：https://modelcontextprotocol.io

### 1.1 核心概念

MCP 是 Anthropic 推出的工具调用标准协议，目标是将工具的**定义**和**运行**从 LLM 解耦出来。

| 对比维度     | Function Calling | MCP                         |
| ------------ | ---------------- | --------------------------- |
| 工具定义位置 | 和 LLM 请求绑定  | 独立 MCP Server             |
| 跨模型共享   | 不支持           | 支持（任何 MCP 兼容客户端） |
| 传输方式     | HTTP JSON        | stdio / SSE                 |
| 工具热更新   | 需重启服务       | 动态发现                    |

### 1.2 协议消息格式

```python
# 客户端 → 服务端
{"method": "tools/list",  "params": {},                               "id": 1}
{"method": "tools/call",  "params": {"name": "get_weather", "arguments": {"city": "上海"}}, "id": 2}

# 服务端 → 客户端
{"result": {"tools": [{"name": "...", "description": "...", "inputSchema": {...}}]}, "id": 1}
{"result": {"content": [{"type": "text", "text": "多云 22°C"}]},                     "id": 2}
```

### 1.3 代码示意

```python
class MCPServer:
    def register(self, tool: MCPTool): ...
    def handle(self, request: dict) -> dict: ...  # 路由到 tools/list 或 tools/call

class MCPClient:
    def list_tools(self) -> List[dict]: ...   # 动态发现工具
    def call_tool(self, name: str, **kwargs) -> str: ...
```

---

## 2. 多 Agent 协作系统

### 2.1 架构模式

```
用户需求
  │
  ▼
PM Agent（需求分析）→ 功能列表 + 验收标准
  │
  ▼
架构师 Agent（技术方案）→ 选型 + 分层设计
  │
  ▼
评审 Agent（风险审查）→ 潜在问题 + 改进建议
```

### 2.2 关键设计原则

- **单一职责**：每个 Agent 只做一件事，避免万能 Agent
- **上下文传递**：后一个 Agent 的输入包含前一个 Agent 的输出
- **System Prompt 区分角色**：每个 Agent 用不同 System Message 定义人设

```python
# PM Agent
SystemMessage("你是AI产品经理，将需求拆解为功能列表和验收标准，不超过150字")

# 架构师 Agent（以 PM 输出为输入）
SystemMessage("你是AI系统架构师，根据PM输出给出关键技术选型和分层架构设计，不超过200字")

# 评审 Agent（以架构方案为输入）
SystemMessage("你是资深技术负责人，指出1-2个潜在风险点并给出改进建议，不超过150字")
```

### 2.3 演示版 vs 工程版

| 版本       | 文件                        | 多 Agent 实现方式                                          | 适合学什么                                 |
| ---------- | --------------------------- | ---------------------------------------------------------- | ------------------------------------------ |
| 概念演示版 | `advanced_topics.py` Demo 2 | 顺序 `llm.invoke()`，手动把前一步输出传入下一步 Prompt     | 理解多 Agent 的设计思想和角色分工          |
| 工程实现版 | `advanced_topics_real.py`   | `LangGraph StateGraph`，Node/Edge 显式声明，State 自动传递 | 理解图编排 vs 顺序调用的工程差异和可扩展性 |

> **为什么有两个版本？** 先用"顺序调用"理解多 Agent 的数据流和角色职责，再看 StateGraph 版，你才能真正理解"图编排解决了顺序版的什么痛点"——这比直接上 StateGraph 更容易建立直觉。

---

## 3. Agent 框架横向对比

| 框架          | 学习曲线 | 生产稳定性 | 中文资料 | 社区活跃 | 最适场景             |
| ------------- | :------: | :--------: | :------: | :------: | -------------------- |
| **LangGraph** |    中    |   ★★★★★    |   ★★★★   |  ★★★★★   | 生产级复杂工作流     |
| **AutoGen**   |    易    |    ★★★     |   ★★★    |   ★★★★   | 代码生成、多角色辩论 |
| **CrewAI**    |   极易   |    ★★★     |   ★★★    |   ★★★★   | 快速原型、内容流水线 |
| **Agno**      |    易    |    ★★★     |    ★★    |   ★★★    | 多模态、快速集成存储 |

**选型建议（LLM 生成）**：

- **求职/原型**：CrewAI — 结构清晰，易上手，能快速展示多角色协作原型
- **企业落地**：LangGraph — 显式状态管理，精准控制复杂分支，生产稳定性最高

---

## 4. 企业级健壮性设计

### 4.1 成本追踪

```python
@dataclass
class CostTracker:
    input_tokens: int = 0
    output_tokens: int = 0

    def record(self, response):
        usage = getattr(response, "usage_metadata", None)
        if usage:
            self.input_tokens += usage.get("input_tokens", 0)
            self.output_tokens += usage.get("output_tokens", 0)

    @property
    def estimated_cost_cny(self) -> float:
        return self.input_tokens / 1000 * 0.002 + self.output_tokens / 1000 * 0.006
```

### 4.2 指数退避重试

```python
def with_retry(func, max_attempts=3, base_delay=1.0):
    def wrapper(*args, **kwargs):
        for attempt in range(1, max_attempts + 1):
            try:
                return func(*args, **kwargs)
            except Exception as e:
                if attempt < max_attempts:
                    time.sleep(base_delay * (2 ** (attempt - 1)))  # 1s → 2s → 4s
                else:
                    raise
    return wrapper
```

### 4.3 降级策略

```
正常流程: 用户查询 → LLM 回答
降级流程: LLM 失败 → 关键词匹配规则引擎 → 缓存答案
```

生产中可扩展为：LLM 主模型失败 → 备用模型 → 规则引擎 → 人工排队

---

## 5. 技术选型报告（参考输出）

运行 Demo 5 后，`data/tech_selection_report.md` 包含：

> **注意**：`data/tech_selection_report.md` 是上次运行留下的快照，LLM 每次回答可能不同。重新运行 `python advanced_topics.py` 会覆盖此文件，生成基于同一 `PROJECT_BRIEF` 的新版本。

| 章节           | 内容                          |
| -------------- | ----------------------------- |
| 项目概况       | 规模、要求、约束              |
| 向量数据库选型 | Milvus / ChromaDB 及理由      |
| Agent 框架选型 | LangGraph 及理由              |
| 嵌入模型方案   | BGE-M3 本地 / 远程 API        |
| 检索策略       | chunk_size / top_k / MMR 参数 |
| 部署方案       | Docker Compose 关键服务       |
| 月度成本估算   | token 费 + 服务器费 + 余量    |

---

## 6. 代码文件

| 文件                            | 内容                                                                          |
| ------------------------------- | ----------------------------------------------------------------------------- |
| `advanced_topics.py`            | 5 个演示：MCP 协议 / 多 Agent（顺序调用版）/ 框架对比 / 健壮性 / 技术选型报告 |
| `advanced_topics_real.py`       | 真实 LangGraph StateGraph 多 Agent 流水线（Demo 2 的图编排强化版）            |
| `data/tech_selection_report.md` | Demo 5 生成的技术选型报告快照（重新运行会覆盖）                               |

---

## 7. 高频面试题

**Q1: MCP 和 Function Calling 的本质区别是什么？**

> Function Calling 将工具定义和 LLM 调用绑定在同一个 API 请求，工具变更需要修改调用代码。MCP 将工具注册在独立 Server，Client 通过 `tools/list` 动态发现，实现工具与模型的解耦——同一套工具可以被任何支持 MCP 的模型调用，且支持热更新。传输层支持 stdio（本地进程）和 SSE（远程服务）。

**Q2: 多 Agent 系统中如何防止 Agent 之间信息失真（Telephone Effect）？**

> ① 每次传递时附带上一个 Agent 的完整输出（而非摘要）；② 关键字段用结构化格式（JSON）而非自然语言传递；③ 增加"验证 Agent"专门检查前一步输出的一致性；④ 用 LangGraph StateGraph 将共享状态存在全局 State 而非消息链中。

**Q3: 企业级 Agent 上线前需要做哪些检查？**

> ① **评估基线**：用固定测试集（≥20条）跑准确率，记录基线数值；② **成本测算**：按预期日均请求量估算月度 token 费，确认在预算内；③ **超时/重试**：所有 LLM 调用加超时（3-10s）和指数退避重试（max 3次）；④ **降级方案**：LLM 不可用时有规则引擎/缓存兜底；⑤ **日志可观测**：每次调用记录 prompt / response / latency / tokens；⑥ **权限隔离**：不同用户/部门的检索范围相互隔离。

**Q4: 向量数据库生产选型 Milvus vs ChromaDB vs FAISS 如何抉择？**

> - **FAISS**：纯内存/本地文件，无服务化，适合单机离线任务或小规模原型
> - **ChromaDB**：轻量持久化，API 简单，适合中小规模（百万级以内）、快速落地
> - **Milvus**：分布式，支持 RBAC 权限、动态扩容、HNSW/IVF 混合索引，适合千万级以上生产
>
> 判断公式：**文档量 < 100 万** → ChromaDB；**需要权限隔离或超大规模** → Milvus；**纯离线批处理** → FAISS

**Q5: 如何给已有的 LangGraph Agent 加成本上限（Budget）控制？**

> 在 State 中增加 `total_tokens: int` 字段，每次工具调用或 LLM 调用后累加 token 消耗；在 Router 节点加条件判断：`if state["total_tokens"] > BUDGET_LIMIT: return "end"`，超出后直接路由到 END 节点并返回"预算限额已用完"提示。

**Q6: 什么是 Agent 的 Trace 和 Eval，生产中如何实施？**

> **Trace**（追踪）：记录每次请求的完整执行链——输入、每步工具调用、中间状态、最终输出、延迟。可用 LangSmith 或自写日志中间件实现。  
> **Eval**（评估）：对 Trace 数据进行打分，指标包括：答案正确性、检索命中率（Recall）、忠实度（Faithfulness）。建议用 RAGAS 框架自动化。  
> 生产实施建议：上线后持续采样 5% 请求做自动评估，准确率下降超 5% 时触发告警。

**Q7: CrewAI 和 LangGraph 可以结合使用吗？**

> 可以，但两者定位互补而非竞争：CrewAI 擅长快速定义多角色任务分工，LangGraph 擅长精确控制状态转移和条件分支。一种常见模式是：用 CrewAI 快速构建 PoC 验证业务逻辑，再用 LangGraph 重写核心流程上生产。若团队熟悉 LangGraph，也可以直接在 LangGraph 中手写多角色协作节点，无需引入 CrewAI 依赖。

**Q8: 如果 RAG 系统在生产中出现准确率下滑，你会从哪里排查？**

> 按层排查：
>
> 1. **数据层**：新增文档质量差（扫描件、格式混乱）→ 加预处理清洗
> 2. **分块层**：chunk_size 不匹配文档粒度 → 调小或换 SemanticChunker
> 3. **检索层**：top_k 返回不相关文档 → 加相似度阈值过滤 / 考虑 CRAG grade 节点（检索质量评估 + 查询改写重检，unit14-rag-agent 当前用关键词路由，CRAG 是生产升级路径）
> 4. **生成层**：上下文太长超出模型窗口 → 减少 top_k / 加 Reranker 精排
> 5. **评估层**：用 RAGAS `faithfulness` + `answer_relevancy` 定量监控，找出哪个维度下滑
