# 环境变量与密钥安全管理

> **关联单元**：[Unit 1 - LLM API 基础](../phase1/unit1-llm-api.md)  
> **前置知识**：无（入门必读）

---

## 1. 这个概念是什么

**一句话**：`.env` 文件是你把"会变的、不能公开的配置"（API Key、服务地址、密码）从代码中分离出来的标准做法。你的代码通过 `os.getenv()` 或 `python-dotenv` 库读取这些值，而 `.env` 文件永远不提交到 Git。

**核心文件关系**：

```
.env                ← 你自己建的，包含真实密钥，加入 .gitignore
.env.example        ← 提交到 Git 的模板，只有 KEY 名，值留空
your_code.py        ← 用 os.getenv("MY_KEY") 读取，不硬编码任何值
```

---

## 2. 为什么不能把 Key 写在代码里

```python
# ❌ 这样写，你一 git push，全世界都能看到你的 Key
client = OpenAI(api_key="sk-xxxxxxxxxxxxxxxx")
```

**真实后果**：

- GitHub 的机器人会在几秒内扫描到公开仓库里的 API Key
- 有人会用你的 Key 产生大量费用（你付钱，他薅羊毛）
- DashScope / OpenAI 会自动撤销曝光的 Key，你的程序随即崩溃
- 如果是数据库密码，数据可能直接被拖走

这不是"也许有风险"，是"会立刻发生"。

---

## 3. 它解决什么问题

| 场景                | 没有这个机制的痛苦               | 有了之后                                         |
| ------------------- | -------------------------------- | ------------------------------------------------ |
| 代码要上传到 GitHub | 要先手动删除密钥，上传，再加回来 | 代码从不含密钥，直接推送                         |
| 团队协作            | 要私下分享密钥文件               | 每人建自己的 `.env`，`.env.example` 提供格式参考 |
| 开发 vs 生产        | 代码里要加 if 判断环境           | 不同环境用不同 `.env`，代码无需修改              |
| 换 API Key          | 要 grep 源码中所有硬编码         | 只改 `.env` 一行，代码不动                       |

---

## 4. 在 Unit 1 中如何使用

**典型 Unit 1 `.env` 文件内容**：

```
DASHSCOPE_API_KEY=sk-xxxxxxxxxxxxxxxxxxxxxxxx
BASE_URL=https://dashscope.aliyuncs.com/compatible-mode/v1
DEFAULT_MODEL=qwen-plus
```

**代码中读取方式**：

```python
import os
from dotenv import load_dotenv

load_dotenv()  # 读取同目录（或父目录）的 .env 文件，注入到 os.environ

api_key = os.getenv("DASHSCOPE_API_KEY")
base_url = os.getenv("BASE_URL", "https://dashscope.aliyuncs.com/compatible-mode/v1")
model    = os.getenv("DEFAULT_MODEL", "qwen-plus")
```

> `os.getenv("KEY", "默认值")`：找不到时返回默认值，而不是 `None`。对"不是每台机器都配置"的非敏感配置项（如 `DEFAULT_MODEL`）可以给默认值；对 API Key 不要给默认值（应该让它为 `None` 并主动报错）。

---

## 5. Windows 下的三个陷阱

### 陷阱 1：`.env` 变成 `.env.txt`（最常见！）

**现象**：创建文件时命名为 `.env`，Windows 资源管理器悄悄把它保存成了 `.env.txt`。程序运行，load_dotenv 加载无效，始终读到 `None`。

**原因**：Windows 隐藏了已知文件扩展名。你"看到"的 `.env` 实际上完整名字是 `.env.txt`。

**解法**：永远用命令行或 VS Code 创建：

```powershell
# PowerShell — 推荐方式
New-Item -Path . -Name ".env" -ItemType File

# 验证文件名（应该显示 .env，不是 .env.txt）
Get-ChildItem -Name -Force
```

在 VS Code 中：直接在文件面板右键 → "新建文件" → 输入 `.env`（VS Code 不会添加扩展名）。

### 陷阱 2：`.env` 文件放错了位置

`load_dotenv()` 默认在**当前工作目录**找 `.env` 文件，即你**运行 Python 时所在的目录**，而不是 `.py` 文件所在的目录。

```
项目结构:
  C:\path\to\agent-foundry\
    .env                              ← .env 在根目录
    projects\phase1-foundations\unit1-llm-api\
      hello_llm.py                    ← 代码在这里

# ✅ 正确：从项目根目录运行
cd C:\path\to\agent-foundry
python projects\phase1-foundations\unit1-llm-api\hello_llm.py

# ❌ 错误：从代码目录运行，找不到 .env
cd C:\path\to\agent-foundry\projects\phase1-foundations\unit1-llm-api
python hello_llm.py
```

或者用绝对路径加载（推荐在项目代码中使用）：

```python
from pathlib import Path
from dotenv import load_dotenv

# 找到项目根目录的 .env，无论从哪里运行都有效
ROOT_DIR = Path(__file__).parent.parent.parent.parent
load_dotenv(ROOT_DIR / ".env")
```

### 陷阱 3：`python-dotenv` 没安装

```
ModuleNotFoundError: No module named 'dotenv'
```

```powershell
# 确保在虚拟环境内安装
.venv-course\Scripts\Activate.ps1
python -m pip install -c requirements/course-constraints.txt -r requirements/base.txt
```

---

## 6. `.gitignore` 配置

`python-dotenv` 能保护你的运行，但只有 `.gitignore` 能保护你推送时不泄露。

**必须在 `.gitignore` 里加上**：

```gitignore
# 环境变量文件（绝对不提交）
.env
.env.local
.env.*.local

# Python 虚拟环境
.venv-course/
venv/
```

**验证是否生效**：

```powershell
git status
# .env 应该不出现在这个列表里（被忽略了）
# 如果还出现，可能是文件已被 tracked 过，需要：
git rm --cached .env
```

**提交模板文件**：

在提交的 `.env.example` 里，只放 Key 名，不放真实值：

```
# 复制此文件为 .env 并填入你自己的值
DASHSCOPE_API_KEY=
BASE_URL=https://dashscope.aliyuncs.com/compatible-mode/v1
DEFAULT_MODEL=qwen-plus
```

---

## 7. 代码里的防御性检查

不要假定 `.env` 文件一定存在、一定填对了。API Key 是 `None` 时，OpenAI 客户端会在发请求时才报错（而且错误信息不那么直观）。

**在程序入口处主动校验**：

```python
import os, sys
from dotenv import load_dotenv

load_dotenv()

api_key = os.getenv("DASHSCOPE_API_KEY")
if not api_key:
    print("错误：未找到 DASHSCOPE_API_KEY")
    print("请检查：")
    print("  1. 项目根目录是否有 .env 文件（不是 .env.txt）")
    print("  2. .env 文件里是否有 DASHSCOPE_API_KEY=sk-...")
    print("  3. 是否从项目根目录运行（cd d:\\code\\my-first-agent）")
    sys.exit(1)

# 通过检查后再创建客户端
from openai import OpenAI
client = OpenAI(api_key=api_key, base_url=os.getenv("BASE_URL"))
```

---

## 8. 生产环境下的模式（Linux 服务器 / Docker / CI）

`.env` 文件是**本地开发专用**的便利工具。生产环境不使用 `.env` 文件！

**生产环境的三种标准做法**：

**方式1：直接设置操作系统环境变量**（最简单）

```bash
# Linux 服务器，在 ~/.bashrc 或部署脚本里
export DASHSCOPE_API_KEY="sk-xxxx"
export BASE_URL="https://dashscope.aliyuncs.com/compatible-mode/v1"
```

**方式2：Docker 容器注入**

```bash
# docker run 时注入
docker run -e DASHSCOPE_API_KEY=sk-xxxx my-agent-app

# 或 docker-compose.yml
environment:
  - DASHSCOPE_API_KEY=${DASHSCOPE_API_KEY}   # 从宿主机环境读取
```

**方式3：专用密钥管理服务**（企业级）

| 平台   | 服务                              |
| ------ | --------------------------------- |
| AWS    | Secrets Manager / Parameter Store |
| Azure  | Key Vault                         |
| 阿里云 | KMS / ACK Secret                  |
| 自托管 | HashiCorp Vault                   |

**为什么生产不用 `.env`**：

- 密钥以文件形式留在服务器磁盘上，若服务器被入侵则密钥全部泄露
- 容器化部署中 `.env` 文件很难优雅地分发
- 专用密钥管理服务提供审计日志、自动轮换、细粒度权限控制

---

## 9. 快速操作备忘

**Windows 初次配置 Unit 1**：

```powershell
# Step 1: 创建 .env 文件
cd C:\path\to\agent-foundry
New-Item -Name ".env" -ItemType File

# Step 2: 用 VS Code 打开填内容
code .env

# Step 3: 在 VS Code 里填入（保存后关闭）
# DASHSCOPE_API_KEY=sk-你的真实key
# BASE_URL=https://dashscope.aliyuncs.com/compatible-mode/v1
# DEFAULT_MODEL=qwen-plus

# Step 4: 确认文件名正确
Get-ChildItem -Name -Force  # 应出现 .env，不是 .env.txt
```

---

## 10. 与其他相关概念的关系

| 相关概念          | 关系                                                 |
| ----------------- | ---------------------------------------------------- |
| `python-dotenv`   | 实现 load_dotenv() 的第三方库                        |
| `os.environ`      | `load_dotenv()` 把 .env 内容注入到这个字典           |
| `os.getenv()`     | 从 `os.environ` 读取单个值，支持默认值               |
| 虚拟环境（.venv-course） | 不同概念：.venv-course 隔离 Python 包，.env 管理配置值      |
| Docker secrets    | 容器化环境下的更安全替代方案                         |
| CI/CD 环境变量    | GitHub Actions / GitLab CI 的 Secrets 功能，同等作用 |

---

## 11. 学完后应该记住什么

1. **API Key 永远不写进代码**，写了就是等着被薅
2. **`.env` 文件加入 `.gitignore`**，没加等于没保护
3. **Windows 下用命令行创建 `.env`**，不要用资源管理器（`.env.txt` 陷阱）
4. **load_dotenv() 找的是当前工作目录的 `.env`**，不是代码文件所在目录
5. **用 `os.getenv("KEY")` 后立刻校验 `None`**，早失败早发现
6. **生产环境用系统环境变量或密钥管理服务，不用 `.env` 文件**
7. **提交 `.env.example` 作为格式参考**，帮助其他开发者快速上手
