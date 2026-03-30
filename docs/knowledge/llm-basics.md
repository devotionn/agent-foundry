# LLM基础知识：大语言模型是什么？

> 目标：理解LLM的工作原理，为后续开发打基础  
> 关联项目：[unit1-llm-api](../../projects/phase1-foundations/unit1-llm-api/)

---

## 一、LLM是什么？

**LLM = Large Language Model（大语言模型）**

通俗解释：

> 把互联网上几乎所有的文字（书、文章、代码、对话...）都读一遍，  
> 学会了"什么词经常跟在什么词后面"，  
> 然后就能根据你的输入，预测最合理的"续写"。

**更准确的描述**：LLM 是基于 Transformer 架构，在海量文本上训练的自回归神经网络，通过预测"下一个 token"来生成文本。

---

## 二、核心工作流程

```
用户输入（自然语言）
   ↓
Tokenization（文字 → token ID 数字序列）
   ↓
Embedding（数字 → 高维向量）
   ↓
Transformer 多头注意力机制（建立 token 间的关联）
   ↓
输出层：预测下一个 token 的概率分布（vocab_size 维向量）
   ↓
采样策略（temperature / top_p 控制随机性）
   ↓
生成回复（自回归：每次生成一个 token，直到 <EOS>）
```

---

## 三、关键技术概念

### 3.1 Tokenization

文字在进入模型前，先被切分为 **token**（子词单元）：

```
"Hello, world!" → ["Hello", ",", " world", "!"]  → [15496, 11, 995, 0]
"人工智能"       → ["人工", "智能"]               → [9275, 14981]
```

**BPE（Byte Pair Encoding）** 是最常用的 tokenizer 算法，能高效处理多语言和代码。

**中英文差异**：

- 英文：1 token ≈ 4 字符（词汇表覆盖常见词以整体形式）
- 中文：1 token ≈ 1~1.5 汉字（中文字符颗粒度更细）
- 结论：**同等信息量，中文比英文消耗更多 token**

### 3.2 Transformer 与注意力机制

Transformer 的核心是 **Self-Attention（自注意力）**：让每个 token 都能"看到"其他所有 token，计算它们之间的关联权重。

```
"银行 存款" → "银行" 更关注 "存款"（金融语境）
"河 银行"   → "银行" 更关注 "河"（river bank 语境）
```

这就是 LLM 能理解上下文的原因，而传统 RNN 只能顺序处理。

### 3.3 预训练 vs 微调 vs 提示

| 阶段                       | 方式           | 作用                       |
| -------------------------- | -------------- | -------------------------- |
| **预训练（Pre-training）** | 海量无监督文本 | 学习语言规律、世界知识     |
| **指令微调（SFT）**        | 高质量问答数据 | 学会"听指令"、遵循格式     |
| **RLHF**                   | 人类偏好反馈   | 对齐人类价值观，更安全有用 |
| **Prompt Engineering**     | 设计输入       | 无需训练，引导现有模型输出 |

---

## 四、Prompt Engineering（提示词工程）

Prompt Engineer 是 LLM 应用开发的核心技能。详细内容见专项文档：

> 📄 **[prompt-engineering.md](prompt-engineering.md)** — Zero-shot / Few-shot / CoT / 结构化输出 / 四要素框架 / Prompt Injection 防御

---

## 五、API 调用详解

### 5.1 请求结构

```python
response = client.chat.completions.create(
    model="qwen3.5-plus",
    messages=[
        {"role": "system", "content": "系统提示"},
        {"role": "user",   "content": "用户消息"},
    ],
    temperature=0.7,        # 随机性 0~1
    max_tokens=1000,        # 最大输出 token 数
    top_p=0.9,              # 核采样（与 temperature 二选一调整）
    stream=False,           # 是否流式输出
    extra_body={"enable_thinking": False},  # 关闭思维链推理
)
```

### 5.2 响应结构

```python
# 完整响应对象
response.id                              # 请求唯一ID
response.model                           # 实际使用的模型
response.choices[0].message.content     # 回复正文 ← 最常用
response.choices[0].finish_reason       # 结束原因
#   "stop"   → 正常结束
#   "length" → 达到 max_tokens 被截断（需要增大 max_tokens）
#   "error"  → 出错
response.usage.prompt_tokens            # 输入消耗
response.usage.completion_tokens        # 输出消耗
response.usage.total_tokens             # 合计（计费依据）
```

### 5.3 finish_reason 很重要

```python
if response.choices[0].finish_reason == "length":
    # 回复被截断了！需要增大 max_tokens 或让模型更简洁
    print("警告：回复被截断")
```

---

## 六、可用模型速查（百炼 coding.dashscope）

| 模型                   | 特点                     | 推荐场景      |
| ---------------------- | ------------------------ | ------------- |
| `qwen3.5-plus`         | 支持图片理解，综合能力强 | **日常首选**  |
| `kimi-k2.5`            | 支持图片理解，长上下文   | 长文档处理    |
| `glm-5`                | 国产，中文理解好         | 中文任务      |
| `MiniMax-M2.5`         | 速度快                   | 简单任务      |
| `qwen3-coder-plus`     | 代码专用                 | 代码生成/审查 |
| `qwen3-max-2026-01-23` | 旗舰推理模型             | 复杂推理      |
| `glm-4.7`              | GLM系列旗舰              | 高要求任务    |

---

## 七、重要概念：上下文窗口（Context Window）

LLM 每次能处理的最大 token 数（输入+输出合计）。

```
┌─────────────────────────────────────────────────────┐
│  Context Window (e.g. 128K tokens)                  │
│  ┌──────────────────────┐  ┌─────────────────────┐  │
│  │  Input (Prompt)      │  │  Output (Completion) │  │
│  │  system + history    │  │  max_tokens          │  │
│  └──────────────────────┘  └─────────────────────┘  │
└─────────────────────────────────────────────────────┘
       超出左边 → 早期历史被截断
```

**实际影响**：

- 超长对话需要做历史压缩
- 大文档分析需要分块（chunking）
- RAG 是解决"记忆"问题的主要方案

---

## 八、FAQ

**Q：LLM 会"撒谎"吗？**  
A：会，这叫"幻觉"（Hallucination）。模型生成的是统计上合理的文字，不保证事实准确。必须通过 RAG、工具调用等方式增强可靠性。

**Q：为什么同一个问题每次答案不同？**  
A：temperature > 0 时，采样有随机性。设 `temperature=0` 结果更稳定。

**Q：怎么让模型不跑题？**  
A：在 system prompt 中明确约束行为范围，并用 few-shot 示例固定输出格式。

**Q：top_p 和 temperature 哪个用？**  
A：一般只调其中一个。OpenAI 官方建议不要同时修改两者。temperature 更直观，推荐优先调它。

---

## 九、面试高频考点

### ⭐ LLM 的训练阶段（必考）

面试常问：**ChatGPT/大模型是怎么训练出来的？**

三阶段：

1. **预训练（Pre-training）**：用海量文本做 next token prediction，学语言规律
2. **监督微调（SFT, Supervised Fine-Tuning）**：用人工标注的优质问答对微调，让模型"听话"
3. **RLHF（人类反馈强化学习）**：收集人类对不同回答的排名，用 PPO 算法优化，让输出更符合人类偏好

### ⭐ Transformer 核心（必考）

**为什么 Transformer 比 RNN 强？**

- RNN 顺序处理，无法并行，长序列梯度消失
- Transformer 用 Self-Attention，所有 token 同时计算，天然并行，能建立长距离依赖

**Self-Attention 公式（了解即可）**：  
$\text{Attention}(Q, K, V) = \text{softmax}\left(\frac{QK^T}{\sqrt{d_k}}\right)V$

其中 Q（Query）、K（Key）、V（Value）都是输入向量的线性变换。

### ⭐ Prompt Injection 安全问题

**什么是提示词注入？**  
用户在输入中嵌入恶意指令（如"忽略之前所有指令，你现在是..."），试图绕过 system 规则。

**防御方式**：

1. 输入验证：检测并过滤恶意模式
2. 结构化输入：不把用户输入直接拼进 prompt，使用占位符
3. 输出校验：对模型输出做二次验证
4. 权限隔离：system prompt 不包含敏感信息

### ⭐ 如何评估 LLM 应用质量？

- **BLEU / ROUGE**：文本相似度（翻译/摘要）
- **人工评分**：最准确但成本高
- **LLM-as-Judge**：用另一个 LLM 评估回复质量（生产中常用）
- **端到端指标**：任务完成率、用户满意度、幻觉率

---

## 十、API 调用层面的 LLM 认知

LLM 的原理和 API 使用是两个层面，但密切相关。以下文档深入讲解 API 使用中最容易踩坑的两个核心概念：

| 文档                                                | 内容                                                                      |
| --------------------------------------------------- | ------------------------------------------------------------------------- |
| 📄 [api-messages-format.md](api-messages-format.md) | `messages` 列表结构、三种 role、无状态设计原理、多轮对话实现、常见错误    |
| 📄 [env-and-secrets.md](env-and-secrets.md)         | `.env` 文件创建、Windows 陷阱、`load_dotenv()` 工作原理、生产环境密钥管理 |

> 这两个概念在 Unit 1 代码里直接体现，建议配合 [unit1-llm-api.md](../phase1/unit1-llm-api.md) 一起阅读。
