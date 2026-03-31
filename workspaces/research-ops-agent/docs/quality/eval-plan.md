# 评估计划

## 概述

离线评估系统针对固定的测试用例集，使用 **13 个**用例感知指标对研究工作流进行评分。评估通过 Mock 连接器 + Mock LLM 路径运行，无需任何 API 密钥。评估结果与存储的每用例基线进行对比；若任一**硬失败**指标的退化超过配置阈值，CI 将以退出码 1 终止。软警告指标仅记录日志，不会阻断构建。

---

## 测试用例

`tests/fixtures/eval_cases.json` 中存储了 10 个用例：

| ID                      | 简要描述                         | 标签                                  | 是否续跑？                 |
| ----------------------- | -------------------------------- | ------------------------------------- | -------------------------- |
| `cloud_storage`         | 2024 年云存储竞争格局            | market_analysis, cloud                | 否                         |
| `llm_productivity`      | LLM 对软件开发生产力的影响       | ai, productivity                      | 否                         |
| `ev_adoption`           | 自动驾驶汽车普及的风险与收益     | transport, safety                     | 否                         |
| `renewable_storage`     | 可再生能源存储技术趋势           | energy, sustainability                | 否                         |
| `distributed_db`        | 分布式数据库可扩展性模式         | infra, databases                      | 否                         |
| `ai_safety_governance`  | LLM 部署中的 AI 安全与模型治理   | ai, safety, governance                | 否                         |
| `edge_computing_arch`   | 边缘计算与物联网架构变革         | infra, cloud, iot                     | 否                         |
| `fintech_open_banking`  | 开放银行监管对欧洲金融科技的影响 | finance, regulation, europe           | 是 — `synthesize_findings` |
| `supply_chain_risk`     | 2024 年半导体供应链风险因素      | market_analysis, supply_chain, safety | 否                         |
| `climate_policy_impact` | 气候政策变化对机构投资者的影响   | finance, sustainability, governance   | 是 — `draft_report`        |

其中两个为**续跑案例**（`fintech_open_banking`、`climate_policy_impact`）。每个案例产生一个父运行加一个续跑；续跑专属指标与标准用例聚合结果分开报告。

每个用例对象包含：

```json
{
  "id": "cloud_storage",
  "brief": "...",
  "tags": ["market_analysis", "cloud"],
  "expected_tools": ["web_search", "file_search"],
  "expected_min_evidence": 3,
  "expected_citation_coverage": 0.5,
  "expected_review_behavior": "approve",
  "expected_resume_from": "synthesize_findings",
  "thresholds": { "citation_coverage": 0.15 }
}
```

`expected_resume_from` 为可选字段；存在时，Runner 执行父运行 + 续跑，并对第二次运行进行评分。

---

## 指标

每次运行计算 13 个指标，分为两个等级：

- **硬失败（Hard-fail）** — 若任意指标退化超过阈值，CI 退出码为 1。这些指标衡量结构完整性：智能体是否生成了必要的输出产物。
- **软警告（Soft-warn）** — CI 记录警告但不失败。这些指标衡量研究产出的深度和质量，持续跟踪以分析趋势。

### 结构性指标（硬失败等级）

| 指标                      | 描述                                                                                       | 等级   |
| ------------------------- | ------------------------------------------------------------------------------------------ | ------ |
| `planning_quality`        | 已生成的 5 个研究问题中的比例。计划为空时为 0.0；问题数 ≥ 5 时上限为 1.0。                 | **硬** |
| `unsupported_claim_score` | `1 - 无支撑引用率`。无支撑引用指 `[N]` 标注中 N 超过证据条目总数。                         | **硬** |
| `evidence_count_score`    | 实际证据数是否达到 `expected_min_evidence`。`len(candidates) / expected_min`，上限为 1.0。 | **硬** |
| `resume_success_score`    | 续跑实际复用了父运行的检查点且生成了非空报告时为 1.0。非续跑案例始终为 1.0。               | **硬** |
| `rerun_improvement_score` | 对于续跑案例：报告与父运行不同为 1.0，相同为 0.5，为空为 0.0。非续跑案例始终为 1.0。       | **硬** |

### 结构性指标（软警告等级）

| 指标                       | 描述                                                                                         | 等级 |
| -------------------------- | -------------------------------------------------------------------------------------------- | ---- |
| `tool_routing_accuracy`    | 已分配工具的计划项比例。若设置了 `expected_tools`，与工具类型覆盖率取平均。                  | 软   |
| `evidence_relevance_mean`  | 所有 `evidence_candidates` 的 `score` 字段均值。无证据时为 0.0。                             | 软   |
| `citation_coverage`        | 报告中至少被引用一次的证据条目比例。无证据时为 0.0。                                         | 软   |
| `unnecessary_review_score` | `needs_review` 与 `expected_review_behavior`（`approve`/`needs_review`/`any`）匹配时为 1.0。 | 软   |

### 质量指标（研究产出深度，软警告等级）

| 指标                       | 描述                                                                                                                                        | 等级 |
| -------------------------- | ------------------------------------------------------------------------------------------------------------------------------------------- | ---- |
| `evidence_diversity_score` | 证据中唯一 `(source_type, domain)` 对的比例。1.0 = 所有来源均不同。无证据时为 1.0（不适用）。                                               | 软   |
| `citation_precision_score` | 被引用条目中得分在所有候选条目中位数以上的比例。奖励引用最优证据。无证据或无引用时为 1.0（不适用）。                                        | 软   |
| `low_score_citation_rate`  | `1 - 被引用条目中低于中位数得分的比例`。惩罚主要引用低质量证据的报告。无证据或无引用时为 1.0（不适用）。                                    | 软   |
| `review_trigger_precision` | 对于 `approve` 案例：触发被抑制为 1.0，误触发为 0.0。对于 `needs_review` 案例：触发命中为 1.0，漏触发为 0.0。`any`/缺失时为 1.0（不适用）。 | 软   |

---

## 标签聚合

计算每用例和聚合指标后，Runner 按标签对结果分组，并在每组内对指标取平均：

```
tag_aggregates = {
    "ai":          { "planning_quality": 1.0, "evidence_diversity_score": 0.83, ... },
    "cloud":       { ... },
    "infra":       { ... },
    ...
}
```

标签聚合与每用例数值一起存入基线。`packages/eval/baseline.py` 中的 `compare_by_tag()` 函数将当前标签聚合与基线标签聚合进行对比，标记每标签的退化。结果以信息性输出形式打印到 CI 日志（永远不作为硬失败）。

### 为何需要标签聚合？

标签组对应假设的模型能力轴（例如 "ai" 案例考察 LLM 领域规划，"infra" 案例考察技术证据检索）。跟踪标签级指标能够暴露模型能力差距——当模型在某些案例上提升、在另一些用例上退化时，每用例和整体聚合平均值可能会掩盖这一问题。

---

## 续跑案例指标

设置了 `expected_resume_from` 的案例会产生两次运行：一次父运行加一次续跑。续跑的指标单独保存，以避免稀释普通（非续跑）运行的聚合结果：

```
result = {
    "aggregate":        {...},   # 所有运行混合
    "standard_metrics": {...},   # 仅非续跑运行
    "resume_metrics":   {...},   # 仅续跑运行
}
```

### 三类聚合视图说明

| 视图               | 包含的运行             | 典型用途                                                                |
| ------------------ | ---------------------- | ----------------------------------------------------------------------- |
| `aggregate`        | 所有 10 个运行（混合） | 顶层健康状况概览；整体回归门控依据                                      |
| `standard_metrics` | 仅 8 个普通案例        | 检测非续跑分支的退化；**`rerun_improvement_score` 在此恒为 1.0**        |
| `resume_metrics`   | 仅 2 个续跑案例的续跑  | 隔离评估续跑质量；`rerun_improvement_score` 在此为 0.5（Mock 输出相同） |

**父运行不进入任何视图**。对于续跑案例，父运行的状态仅用于计算 `rerun_improvement_score`，其本身的指标不被记录为独立运行结果。

### 关键分离原因

在 Mock 模式下，两个续跑案例（`fintech_open_banking`、`climate_policy_impact`）的 `rerun_improvement_score` 始终为 0.5（续跑报告与父运行报告内容相同）。若将这两个案例混入聚合，会把整体 `rerun_improvement_score` 从 1.0 拉低至 0.9，使 CI 对该指标的"低分"警报难以追溯。通过 `standard_metrics` 和 `resume_metrics` 分开查看，可以清晰看到：

- **`standard_metrics["rerun_improvement_score"]` = 1.0** —— 普通案例完全健康
- **`resume_metrics["rerun_improvement_score"]` = 0.5** —— 续跑案例因 Mock 输出相同而得分偏低（可接受，已在基线中记录）

`run_eval.py` CLI 在 `standard_metrics` 和 `resume_metrics` 均非空时分别打印两张表，并在表头以 `[HARD]`/`[SOFT]` 标注每个指标的等级。

`--compare` 模式下，三类视图都会与基线对比并报告（均为信息性输出，不单独触发硬失败）：

```
=== Standard-run metrics comparison (informational) ===
  ...（标准案例与基线差异）
=== Resume-metrics comparison (informational) ===
  ...（续跑案例与基线差异）
=== Baseline comparison ===          ← 主硬失败/软警告门控
  ...（per-case + aggregate 差异）
```

`rerun_improvement_score` 和 `resume_success_score` 指标在 `resume_metrics` 部分最有参考价值。`run_eval.py` CLI 在 `resume_metrics` 非空时单独打印续跑表格。

---

## 回归门控规则

### 两级 CI 门控

```yaml
# 步骤 1 — 硬失败门控（结构完整性）
- name: 硬失败门控（结构性回归）
  run: python scripts/run_eval.py --compare --hard-fail-only --ci-annotate
  # 任意 HARD_FAIL_METRICS 指标退化超过阈值时退出码为 1。
  # 为 PR 内联审查发出 ::error:: GitHub Actions 注解。

# 步骤 2 — 软质量警告（永不阻断）
- name: 软质量警告
  run: python scripts/run_eval.py --compare --soft-warn-only --ci-annotate
  continue-on-error: true
  # 仅显示 SOFT_WARN_METRICS 回归；始终退出码为 0。
  # 发出 ::warning:: GitHub Actions 注解以提高可见性。
```

硬失败指标：`planning_quality`、`unsupported_claim_score`、`evidence_count_score`、`resume_success_score`、`rerun_improvement_score`。

其他所有指标均为软警告，不会导致 CI 失败。

每行回归输出标记为 `[HARD]` 或 `[SOFT]`，可清晰区分触发注解的等级。

### 阈值

全局回归阈值通过环境变量 `EVAL_REGRESSION_THRESHOLD` 配置（默认 `0.1`，即 10 个百分点）。每指标和每用例的阈值覆盖存储在 `tests/fixtures/eval_cases.json` 中各用例对象的 `"thresholds"` 键中。

指标回归的判定条件为：

```
current_value < baseline_value - threshold
```

#### 每指标最低可接受分数

以下为 CLI 输出 `[OK/LOW]` 列中使用的显示阈值（`scripts/run_eval.py` 中的 `_METRIC_TARGETS`）。**这些不是回归门控阈值**；门控使用存储的基线 + 配置的容差。

| 指标                       | 等级 | 最低可接受值 | 说明                                     |
| -------------------------- | ---- | ------------ | ---------------------------------------- |
| `planning_quality`         | 硬   | 0.80         | 已生成 ≥4/5 个研究问题                   |
| `unsupported_claim_score`  | 硬   | 0.95         | ≤5% 的引用索引为捏造                     |
| `evidence_count_score`     | 硬   | 0.90         | 采集到 ≥90% 的 expected_min_evidence     |
| `resume_success_score`     | 硬   | 1.00         | 100%：续跑必须复用检查点                 |
| `rerun_improvement_score`  | 硬   | 1.00         | 续跑报告必须与父运行报告不同             |
| `tool_routing_accuracy`    | 软   | 0.90         | ≥90% 的计划项已分配工具                  |
| `evidence_relevance_mean`  | 软   | 0.70         | 所有候选证据的平均得分                   |
| `citation_coverage`        | 软   | 0.90         | ≥90% 的证据条目在报告中被引用            |
| `unnecessary_review_score` | 软   | 1.00         | 审核结果符合预期行为                     |
| `evidence_diversity_score` | 软   | 0.50         | ≥50% 的 (source_type, domain) 对唯一     |
| `citation_precision_score` | 软   | 0.70         | ≥70% 的被引条目质量高于中位数            |
| `low_score_citation_rate`  | 软   | 0.70         | ≤30% 的被引条目质量低于中位数            |
| `review_trigger_precision` | 软   | 1.00         | 审核触发与 expected_review_behavior 匹配 |

#### 每用例阈值覆盖

部分用例对特定指标使用更严格或更宽松的阈值：

| 用例 ID                 | 指标                       | 覆盖阈值 | 原因                                              |
| ----------------------- | -------------------------- | -------- | ------------------------------------------------- |
| `ai_safety_governance`  | `evidence_count_score`     | 0.15     | 较高的 expected_min_evidence（4）给 Mock 造成压力 |
| `edge_computing_arch`   | `tool_routing_accuracy`    | 0.15     | 仅期望 web_search；工具列表较短                   |
| `supply_chain_risk`     | `evidence_diversity_score` | 0.15     | 多样性是该用例的关键质量信号                      |
| `supply_chain_risk`     | `citation_precision_score` | 0.15     | 该用例重点关注引用质量                            |
| `climate_policy_impact` | `rerun_improvement_score`  | 0.30     | 从 `draft_report` 续跑；预期报告有改进            |

```json
{
  "aggregate": { "metric": float, ... },
  "per_case": {
    "case_id": { "metric": float, ... },
    ...
  },
  "tag_aggregates": {
    "tag": { "metric": float, ... },
    ...
  },
  "resume_metrics": { "metric": float, ... }
}
```

该文件存储在 `settings.eval_baseline_path` 配置的路径（默认 `tests/fixtures/eval_baseline.json`）。通过以下命令更新：

```bash
python scripts/run_eval.py --update-baseline
```

---

## CLI 参数说明

```
python scripts/run_eval.py [OPTIONS]

选项：
  --compare           与基线对比；有回归时退出码为 1
  --hard-fail-only    配合 --compare：仅对 HARD_FAIL_METRICS 退出码为 1
  --soft-warn-only    配合 --compare：仅显示 SOFT_WARN_METRICS（永远退出码为 0）
  --ci-annotate       发出 ::warning:: / ::error:: GitHub Actions 注解
  --update-baseline   将当前指标保存为新基线
  --baseline PATH     覆盖基线文件路径
  --fixture PATH      覆盖评估用例 fixture 路径
  --n-runs N          每个用例的重复次数（默认：1）
  --by-tag TAG        过滤含有 TAG 的用例（可重复使用）
  --resume-only       仅显示/对比续跑案例结果
  --json              输出原始 JSON（跳过可读性表格）
```

### 使用示例

```bash
# 标准 CI 运行（显示所有指标，硬回归时失败）
python scripts/run_eval.py --compare --hard-fail-only --ci-annotate

# 带 GitHub Actions 注解的软警告回归（CI 步骤 2）
python scripts/run_eval.py --compare --soft-warn-only --ci-annotate

# 仅检查 'ai' 领域用例的软指标
python scripts/run_eval.py --by-tag ai

# 隔离检查续跑案例健康状况
python scripts/run_eval.py --resume-only --compare

# 确认改进后更新基线
python scripts/run_eval.py --update-baseline
```

## 基线更新流程

以下情况需要更新基线：

- 已作出**真实改进**并经过确认（例如新提示词版本提升了引用质量）
- 向 `eval_cases.json` 中新增了用例
- Mock LLM 输出被有意修改

切勿为掩盖回归而更新基线。基线受版本控制——`tests/fixtures/eval_baseline.json` 的差异是 PR 审查的一部分。

```bash
# 1. 对当前模型/提示词版本运行评估，查看当前指标
python scripts/run_eval.py

# 2. 审查每用例表格。确认所有变更均为有意修改。

# 3. 更新基线（覆盖 tests/fixtures/eval_baseline.json）
python scripts/run_eval.py --update-baseline

# 4. 在同一 PR 中同时提交代码变更和更新后的基线
git add tests/fixtures/eval_baseline.json
git commit -m "eval: 更新基线以反映 <描述>"
```
