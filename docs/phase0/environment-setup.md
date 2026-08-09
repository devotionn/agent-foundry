# Phase 0 — 环境准备与工程自检

> **阶段**：Phase 0（正式预备层）
> **目标**：先把环境、路径、命令行、依赖和报错阅读补齐，再进入 Unit 1。
> **配套脚本**：`projects/phase0-prep/environment_check.py`

---

## 目录

1. 这份文档解决什么问题
2. 学完 Phase 0 你至少要会什么
3. 仓库结构先看懂
4. 创建并激活虚拟环境
5. 依赖安装：整包安装 vs 分阶段安装
6. 先通过离线检查
7. 从哪里运行命令才不会出错
8. 用自检脚本先验证环境
9. 可选 Live Track：配置 `.env`
10. traceback 到底怎么看
11. 新手最容易踩的坑
12. 进入 Phase 1 前检查清单

---

## 1. 这份文档解决什么问题

很多"零基础学 Agent"教程真正卡人的地方，不是 Prompt，也不是 LangChain，而是下面这些更早的东西：

- `.venv-course` 不会创建，不知道为什么要激活
- `pip install` 一报错就不知道该看哪一行
- `.env` 不会配，API Key 放错地方
- 命令不是从仓库根目录运行，结果 `ModuleNotFoundError`
- 路径、工作目录、相对导入混在一起，越改越乱

如果这些没补齐，后面的每个 unit 都会被环境问题拖住。所以 `Phase 0` 不是可选阅读，而是给真正新手准备的"地基层"。

---

## 2. 学完 Phase 0 你至少要会什么

进入 Unit 1 之前，你至少要具备这 6 个能力：

1. 能创建并激活虚拟环境
2. 能看懂"当前是不是在 `.venv-course` 里"
3. 能从仓库根目录运行 Python 脚本
4. 能在没有 API Key 的情况下先跑通离线测试
5. 能看 traceback 的最后一段，定位报错文件和行号
6. 能用自检脚本判断自己卡在"环境问题"还是"代码问题"

如果这 6 条还没稳定掌握，不建议直接跳进 Unit 1。

---

## 3. 仓库结构先看懂

这套课程当前主线是：

```text
my-first-agent/
├─ README.md
├─ requirements.txt
├─ requirements/
│   ├─ base.txt
│   ├─ phase2.txt
│   └─ vectordb.txt
├─ .env.example
├─ labs/
├─ scripts/
├─ docs/
│   ├─ phase0/
│   ├─ phase1/
│   ├─ phase2/
│   └─ phase3/
├─ projects/
│   ├─ phase0-prep/
│   ├─ phase1-foundations/
│   ├─ phase2-agent-core/
│   └─ phase3-landing/
└─ tests/
    ├─ phase1/
    ├─ phase2/
    └─ phase3/
```

你后面绝大多数命令，都默认应该从仓库根目录运行，也就是这个目录：

也就是包含本文件、`README.md`、`projects/` 和 `tests/` 的目录。后文使用 `<repo-root>` 表示你自己电脑上的这个目录，不要求它位于某个固定盘符。

---

## 4. 创建并激活虚拟环境

### Windows PowerShell

```powershell
python -m venv .venv-course
.\.venv-course\Scripts\Activate.ps1
```

### Linux / macOS

```bash
python -m venv .venv-course
source .venv-course/bin/activate
```

激活后，你应该观察两件事：

- 命令行前面通常会出现 `(.venv-course)`
- `python --version` 和 `pip --version` 都来自这个虚拟环境
- 课程验证目标是 Python 3.11 或 3.12

如果 PowerShell 报执行策略问题，可以先运行：

```powershell
Set-ExecutionPolicy -Scope Process -ExecutionPolicy Bypass
```

这是临时对当前终端生效，不会改系统全局配置。

如果你一时没有成功激活 `.venv-course`，在 Windows 下还有一个稳妥兜底：直接用仓库自己的解释器运行命令：

```powershell
.\.venv-course\Scripts\python.exe projects/phase0-prep/environment_check.py
.\.venv-course\Scripts\python.exe -m pytest tests/phase1 tests/phase2 tests/phase3 -q
```

---

## 5. 依赖安装：整包安装 vs 分阶段安装

### 方式 A：整包安装

如果你只想先把仓库完整跑起来，最省事的命令是：

```bash
python -m pip install -c requirements/course-constraints.txt -r requirements.txt
```

它会把当前仓库需要的依赖一次装齐，包括：

- Phase 1 基础依赖
- Phase 2 框架依赖
- 向量库依赖

### 方式 B：按阶段安装

如果你是零基础，更建议按阶段安装，出错更容易定位：

```bash
python -m pip install -c requirements/course-constraints.txt -r requirements/base.txt
# 学到 Phase 2 / Unit 10 前再补
python -m pip install -c requirements/course-constraints.txt -r requirements/phase2.txt
# 学到 Phase 2 / Unit 13 前再补
python -m pip install -c requirements/course-constraints.txt -r requirements/vectordb.txt
```

建议你把它理解成：

- `base.txt`：先学 Phase 1 必需的基础依赖
- `phase2.txt`：开始学 LangChain / LangGraph 时再补的框架层
- `vectordb.txt`：进入向量数据库与检索工程化时再补的向量库

这样做的好处是：

- 安装失败时更容易知道是哪一层出问题
- 新手不会一开始就被不必要的依赖噪声淹没
- Phase 1 学习期更干净

---

## 6. 先通过离线检查

安装依赖后，先不要创建 `.env`，也不要填写任何密钥。先在仓库根目录运行：

```bash
python projects/phase0-prep/environment_check.py
python -m pytest labs/unit01-llm-api/tests -q -k step0
python -m pytest tests/phase1 -q
```

如果你选择了方式 A、已经安装全部课程依赖，再运行完整离线套件：

```bash
python -m pytest tests/phase1 tests/phase2 tests/phase3 -q
```

如果你选择按阶段安装，只运行当前阶段；不要为了让 Phase 1 通过而提前安装全部框架。这一步故意把“Python/依赖/路径问题”和“模型服务/API Key 问题”分开。只有离线检查通过，后续 live 请求失败时，你才能把排查范围收窄到服务配置或网络。

---

## 7. 从哪里运行命令才不会出错

后面的文档几乎都默认你在仓库根目录执行命令。

正确（Windows PowerShell 示例）：

```powershell
Set-Location 'C:\path\to\agent-foundry'
python projects/phase1-foundations/unit1-llm-api/hello_llm.py
```

错误：

```powershell
Set-Location projects/phase1-foundations/unit1-llm-api
python hello_llm.py
```

为什么第二种容易出问题？因为课程脚本可能读取仓库根目录下的配置或共享模块。最稳的习惯是先回到仓库根目录，再使用完整的仓库相对路径。

---

## 8. 用自检脚本先验证环境

```powershell
python projects/phase0-prep/environment_check.py
# 或直接使用课程虚拟环境中的解释器
.\.venv-course\Scripts\python.exe projects/phase0-prep/environment_check.py
```

它会帮你检查 Python 版本、当前工作目录、虚拟环境、配置文件是否存在，以及各阶段依赖是否已经安装。`.env` 缺失只会提示 Live Track 尚未配置，不会阻止你进入离线学习路径。

---

## 9. 可选 Live Track：配置 `.env`

只有离线检查通过、并且你准备运行明确标注为 live 的示例时，才执行本节。

先复制模板：

```powershell
Copy-Item .env.example .env
```

或者：

```bash
cp .env.example .env
```

然后编辑 `.env`。当前仓库示例默认使用：

- `BASE_URL=https://dashscope.aliyuncs.com/compatible-mode/v1`
- `DEFAULT_MODEL=qwen-plus`

你要重点理解这两个配置各自控制什么：

- `BASE_URL`：请求发到哪里
- `DEFAULT_MODEL`：默认使用哪个模型

Live Track 最常见的错误不是代码错，而是：

- `.env` 根本没创建
- API Key 写错
- `BASE_URL` 指到不兼容地址
- 模型名写成不存在的字符串

---

## 10. traceback 到底怎么看

新手最容易犯的错误，是看到一大屏英文就慌，但真正有用的信息通常只在最后几行。

例如：

```text
ModuleNotFoundError: No module named 'shared'
```

你先不要看前面几十行，先回答两个问题：

1. 最后一行报的到底是什么错误
2. traceback 里最后一个"你的文件路径 + 行号"在哪

再比如：

```text
File "projects/phase2-agent-core/unit14-rag-agent/langgraph_rag_runtime.py", line 9
```

这说明应该先去看：

- 哪个文件：`langgraph_rag_runtime.py`
- 哪一行：`line 9`
- 这行在 import 什么

你后面做 Agent 开发时 80% 的排错速度，取决于你能不能先从 traceback 里找到"真正的第一故障点"。

---

## 11. 新手最容易踩的坑

| 现象 | 真正原因 | 先做什么 |
| --- | --- | --- |
| `python` 能跑，`pip install` 失败 | 没进 `.venv-course` 或网络 / 平台依赖问题 | 先看是不是激活了虚拟环境 |
| `ModuleNotFoundError` | 依赖没装，或不在仓库根目录运行 | 先检查当前目录，再检查依赖 |
| `401 Unauthorized` | API Key 错或没读到 `.env` | 先检查 `.env` 是否存在 |
| `404 model not found` | 模型名写错或 base_url 不匹配 | 先核查 `.env` 里的模型名 |
| `ImportError: langgraph` | 你还没装 Phase 2 依赖 | 运行 `python -m pip install -c requirements/course-constraints.txt -r requirements/phase2.txt` |
| `ImportError: chromadb` | 你还没装向量库依赖 | 运行 `python -m pip install -c requirements/course-constraints.txt -r requirements/vectordb.txt` |
| 测试过不去 | 不是逻辑问题，而是环境没齐 | 先跑 `environment_check.py` |

---

## 12. 进入 Phase 1 前检查清单

在你打开 Unit 1 文档之前，请确保下面这些都已经成立：

- [ ] 我使用 Python 3.11 或 3.12，并能成功激活 `.venv-course`
- [ ] 我知道自己当前在哪个目录运行命令
- [ ] 我已经在不配置 API Key 的情况下通过离线检查
- [ ] 我已经跑过 `python projects/phase0-prep/environment_check.py`
- [ ] 我知道 traceback 最后几行比前面几十行更重要
- [ ] 如果选择 Live Track，我知道 `.env`、`BASE_URL` 和 `DEFAULT_MODEL` 各自控制什么

如果这 6 条都满足，再进入 Phase 1，你后面会顺很多。
