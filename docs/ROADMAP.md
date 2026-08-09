# AI Agent 学习路线图

这份路线图解决的不是“今天学什么”，而是“为什么这套课程要这样排、每个阶段解决什么断层、哪些内容不该过早塞进主线”。

## 核心判断

正式重构后，这个仓库的课程主线有三个明确结论：

1. `Phase 1` 必须扩展到 `Unit 9`，但仍保持框架无关
2. `Phase 2` 应该重构成 `Unit 10-14` 的 5 个连续单元
3. CrewAI、AutoGen、LlamaIndex 和多 Agent 对比不适合进入当前 Phase 2 主线

## 课程完成标准

路线图描述“学什么”，能力地图定义“怎样才算学会”。从课程版本 2026.08 起：

- 阅读文档和运行 `projects/` 完成示例只算准备；
- 学习者需要在 `labs/` 独立实现核心路径；
- 每个阶段同时验证代码、解释、故障诊断和陌生场景迁移；
- Mock、规则评估和本地简化必须遵守 `docs/TEACHING_BOUNDARIES.md`；
- 详细门槛与评分见 `docs/CURRICULUM_MAP.md`。

## 为什么要这样分阶段

### Phase 0：环境与工程预备

解决的问题：

- `.venv-course` 不会建
- `.env` 不会配
- `ModuleNotFoundError` 不会看
- 路径和命令行不熟

如果这些都没补齐，后面的任何 Agent 课程都会被环境问题淹没。

现在 Phase 0 已经有了正式落地入口：

- `docs/phase0/environment-setup.md`
- `projects/phase0-prep/environment_check.py`

### Phase 1：原理、工程基础与单 Agent

Phase 1 当前的职责非常明确：

- 把底层原理学透
- 把数据流讲清楚
- 把工程最小闭环搭起来

它不负责讲框架，但必须负责把进入框架之前的“桥接能力”补齐。

因此 Phase 1 扩展到 `Unit 9` 是必要的，不是为了加内容而加内容，而是为了补上这四层真实断层：

- 记忆机制
- 结构化契约
- 日志评测
- 服务封装

### Phase 2：框架抽象、工作流与检索系统

Phase 2 的职责不是“多讲几个流行框架”，而是解决三个更具体的问题：

- 框架到底替代了手写方案的哪一层
- 状态工作流如何稳定表达
- 检索系统如何从 demo 走向工程化

## Phase 1 -> Phase 2 的真实断层

学完 Phase 1 / Unit 9 之后，学习者已经具备：

- 手写 Prompt、结构化输出、工具调用
- 手写记忆和上下文裁剪
- 基础日志、Case 和离线评测
- 基础服务化封装

此时真正缺的不是“再学一个术语”，而是：

- 手写方案到框架抽象之间的映射
- 图式状态编排
- 检索系统的数据生命周期
- Agentic RAG 的路由和评测闭环

这就是 Phase 2 重新设计成 5 个单元的原因。

## 正式 Phase 2 结构

| 单元    | 主题                           | 解决的断层                            | 核心交付            |
| ------- | ------------------------------ | ------------------------------------- | ------------------- |
| Unit 10 | LangChain 抽象迁移与 LCEL      | 从手写 prompt / parser 到统一链路抽象 | `unit10-langchain/` |
| Unit 11 | LangGraph 状态工作流与工具编排 | 从 while 循环到状态图                 | `unit11-langgraph/` |
| Unit 12 | 检索基础与最小 RAG             | 从模型自答到检索增强                  | `unit12-rag/`       |
| Unit 13 | 向量数据库与检索工程化         | 从内存版检索到持久化系统              | `unit13-vectordb/`  |
| Unit 14 | Agentic RAG 综合项目           | 从固定 RAG 到会路由、会评测的系统     | `unit14-rag-agent/` |

## 每个 Unit 为什么放在这个顺序

### Unit 10：LangChain 抽象迁移与 LCEL

先学 LangChain，不是因为它“最火”，而是因为它最适合回答：

- 手写 prompt 和框架 prompt 有什么映射关系
- OutputParser 为什么存在
- Runnable 到底解决了什么重复代码

这一步不先搞清楚，后面一碰 LangGraph 和 RAG 就会把框架当黑盒。

### Unit 11：LangGraph 状态工作流与工具编排

当学习者已经理解“线性链路如何抽象”后，下一步才该讲：

- State 是什么
- Node 返回的为什么是 delta
- 为什么 thread_id 和 checkpointer 重要

如果这部分放在 LangChain 前面，新手会同时被“抽象迁移”和“图编排”两层复杂度压住。

### Unit 12：检索基础与最小 RAG

先讲最小 RAG，而不是一上来讲向量数据库。因为学习者得先理解：

- 文档为什么要切块
- 检索为什么要排序
- 检索失败和生成失败怎么区分

### Unit 13：向量数据库与检索工程化

RAG 能跑之后，才有必要讲：

- 索引怎么持久化
- metadata filter 怎么设计
- 数据变更后如何决定重建

这一步是“系统化”的起点。

### Unit 14：Agentic RAG 综合项目

最后再收束成综合项目，因为这时学习者已经拥有：

- 链路抽象
- 状态编排
- 检索基础
- 检索工程化

所以这时再讲路由、重试和评测，才不会空转。

## Phase 2 不该放什么

当前不建议放进主线的内容：

- CrewAI
- AutoGen
- LlamaIndex
- 多 Agent 横向框架对比
- 分布式部署和大规模生产实践

这些内容不是“不重要”，而是它们应该建立在主线已经稳定之后。否则学习者只会得到一堆框架名，却没有稳定的分析框架。

## 文档、代码、数据、测试的最低标准

从 Phase 2 开始，每个单元至少要满足这 4 件事：

1. 有文档：讲清楚概念、数据流、配置项、为什么这么设计
2. 有最小代码：让学习者能从空白环境跑起来
3. 有演示数据或测试数据：让改案例时不用直接改业务逻辑
4. 有离线验证：即使没有真实 API Key，也能先验证本地逻辑

## Unit 14 路由设计说明

Unit 14 的 `route_query()` 函数使用**关键词集合计数**，不是 LLM 分类。

这是刻意的教学设计：先用可预测的确定性逻辑搭清楚“路由这一步在做什么”，再按需升级到 LLM 路由。
升级示例代码见 `docs/phase2/unit14-rag-agent.md` Section 9.1。

## 配置统一原则

Phase 1 和 Phase 2 当前统一使用：

- `BASE_URL=https://dashscope.aliyuncs.com/compatible-mode/v1`
- `DEFAULT_MODEL=qwen-plus`

重构后的 Phase 2 不再默认切到另一套模型名和端点，避免新手在跨阶段时遇到无意义的 401 / 404 问题。

## 历史命名说明

现在仓库里会同时看到两套 Phase 2 路径：

- 新的官方路径：`Unit 10-14`
- 旧的历史路径：`unit6-langchain` 到 `unit10-rag-agent`

重构后的阅读原则很简单：

- 课程学习请只看新的 `Unit 10-14`
- 旧目录仅作为历史兼容和对照材料

## Phase 3：作品集、面试与进阶方向

### Phase 3 是什么

Phase 3 不是主线学习路径的延续，而是一套**应用与出口工具**。它假设你已经完成了 Phase 2 / Unit 14，并且能够：

- 手写和框架版 Agent 都跑通过
- 理解 LangChain LCEL + LangGraph + RAG + 持久化向量库
- 完成过 Unit 14 Agentic RAG 综合项目

**此时你面临的不是"还有哪个技术没学"，而是"怎么呈现我学到的东西、怎么准备面试、下一步应该深入哪里"。**

Phase 3 就是为这三个问题设计的。

### Phase 3 三个单元的定位

| 单元    | 主题       | 核心目标                                   | 适合谁用                               |
| ------- | ---------- | ------------------------------------------ | -------------------------------------- |
| Unit 15 | 作品集构建 | 把 Phase 1+2 的成果整理成可展示的项目页面  | 所有学完主线的学习者                   |
| Unit 16 | 面试准备   | Agent 方向常见面试题 + 答题框架 + 项目讲法 + 现场 vibe coding 策略 | 准备找 AI/Agent 工程师相关岗位的学习者 |
| Unit 17 | 进阶方向   | LangGraph 高阶模式、生产可观测性、评测框架 | 想深入 Agent 工程化的学习者            |

> **编号说明**：Phase 3 单元编号接续 Phase 2 全局序列，使用 Unit 15/16/17，与 Phase 1（1–9）和 Phase 2（10–14）无重叠。子目录名称对应为 `unit15-portfolio`、`unit16-interview`、`unit17-advanced`。

### Phase 3 不是什么

- **不是** Phase 2 的直接续集（Phase 3 不再新增技术栈，而是深化和应用）
- **不是** 必学内容（如果你的目标只是在小团队里跑通 RAG Agent，Phase 2 结束就够了）
- **不是** 为零基础学习者设计的（Phase 3 的内容假设你已经具备完整的 Phase 2 基础）

### Phase 3 的前置要求

进入 Phase 3 之前，请先确认：

```
✅ Phase 1 Unit 1-9 全部完成，能手写完整 Agent 循环
✅ Phase 2 Unit 10-14 全部完成，能解释 LangChain/LangGraph/RAG 的数据流
✅ 能在没有文档的情况下从零搭建 Unit 14 的 Agentic RAG 图
✅ 理解 LocalEmbeddings 和真实 Embedding 的本质区别
```

如果以上任何一项还不满足，建议先补齐，而不是提前进入 Phase 3。

### Phase 3 与就业方向的关系

如果你的目标是：

| 目标                          | Phase 3 重点                                 |
| ----------------------------- | -------------------------------------------- |
| 投递 AI 工程师岗位            | Unit 15（作品集）+ Unit 16（面试准备）       |
| 在公司内部落地 Agent 系统     | Unit 17（生产可观测、评测、高阶 LangGraph）  |
| 继续学习多 Agent / 分布式系统 | Unit 17 进阶部分 + 独立研究 CrewAI / AutoGen |
| 学术研究方向                  | 不在本课程覆盖范围内，建议直接读论文         |

---

## 推荐阅读顺序

1. 先看 `README`
2. 先跑 `projects/phase0-prep/environment_check.py`
3. 按 `Phase 1 / Unit 1 -> Unit 9` 学
4. 按 `Phase 2 / Unit 10 -> Unit 14` 学
5. 再进入 `Phase 3 / Unit 15 -> Unit 17`
6. Phase 2 完成后，可进入 `workspaces/` 开展综合实战项目
7. 如果目标包含现场生成式面试，再读 `docs/phase3/interview-live-vibe-coding.md`

---

## Workspaces — 综合实战项目区

### Workspaces 不是 Phase 3

Phase 3（Unit 15-17）是**出口工具集**：帮你整理作品集、准备面试、选择进阶方向。它的代码是"演示 + 辅助工具"，不是"可交付产品"。

`workspaces/` 是完全独立的另一个区域，它的目标是：**把你在 Phase 1-2 学到的所有工程能力，汇聚到一个真实的、完整的、可交付的系统里。**

### 两者的本质区别

|                      | Phase 3          | workspaces         |
| -------------------- | ---------------- | ------------------ |
| 定位                 | 学习出口工具     | 综合实战孵化区     |
| 代码复杂度           | 单文件到几个文件 | 多模块、多层次工程 |
| 是否有 API/前端/部署 | 无               | 有                 |
| 未来是否独立拆仓     | 不需要           | 计划中             |

### 进入 workspaces 的前置要求

```
✅ Phase 2 / Unit 14 全部完成
✅ 能解释 LangGraph StateGraph 的状态流转
✅ 能搭建有路由和评测闭环的 RAG 系统
✅ 能用 FastAPI 封装基础 Agent 服务（Unit 9 覆盖）
```

### workspaces 的目录语义

每个 workspace 子目录都自成体系：

```text
workspaces/
└── <project-name>/
    ├── README.md        ← 项目说明
    ├── src/             ← 主体代码（agent / api / retrieval / frontend）
    ├── tests/           ← 项目自己的测试（unit / integration / e2e）
    ├── docs/            ← 项目自己的文档（architecture / api / deployment）
    └── infra/           ← 部署配置（docker-compose / .env.example）
```

**关键约束**：workspace 的 docs / tests / requirements 内聚在自己目录里，不外溢到仓库顶层。顶层 `tests/` 只测课程主线代码。

### 关于拆仓

每个 workspace 从第一天就按"最终要拆出去"的标准建设。拆仓的触发条件：**它有了稳定的用户、协作者和 Release 节奏**。在那之前，同仓管理反而有利于快速迭代。

详细说明见 [workspaces/README.md](../workspaces/README.md) 和 [docs/capstone/README.md](capstone/README.md)。

## 最后再强调一次

这次 Phase 2 的重构重点不是“多补几个框架教程”，而是把学习路径从：

- 会跑脚本

推进到：

- 会解释框架为什么出现
- 会把手写方案和框架抽象对应起来
- 会解释检索系统的数据怎么流
- 会用数据、测试和评测支撑迭代
