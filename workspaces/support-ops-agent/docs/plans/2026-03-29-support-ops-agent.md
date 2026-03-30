# Support Ops Agent — 实施计划

> **For Claude:** REQUIRED SUB-SKILL: Use `executing-plans` to implement this plan task-by-task.

**Goal:** 构建一个面向内部支持团队的 Agent 工作台，核心对象是 ticket，支持自动分类、KB 检索、回复草拟、人工审批、升级流转、审计追踪和评测。

**Architecture:** FastAPI (apps/api) + LangGraph Agent (apps/agent) + SQLite (SQLAlchemy async) + ChromaDB + Next.js 15 Operator Console (apps/console)。Ticket 经过 classify → retrieve → draft → hitl_gate 四节点流水线，低置信度进入 PENDING_REVIEW，高置信度进入 AUTO_DRAFT，操作员在 console 中审批/编辑/升级，所有状态变更写入 audit_events 表。

**Tech Stack:** Python 3.11, FastAPI, LangGraph 0.2, SQLAlchemy 2 async, aiosqlite, ChromaDB, DashScope (qwen/text-embedding-v1), Next.js 15, TypeScript, Tailwind CSS, pytest, httpx

---

## Ticket 状态机

```
OPEN → CLASSIFYING → PENDING_REVIEW → APPROVED → RESOLVED
                  ↘ AUTO_DRAFT    → APPROVED → RESOLVED
                                           ↘ ESCALATED
```

---

## Task 1: 项目目录骨架

**Files:**

- Create: `workspaces/support-ops-agent/apps/api/` (目录)
- Create: `workspaces/support-ops-agent/apps/agent/` (目录)
- Create: `workspaces/support-ops-agent/apps/console/` (目录)
- Create: `workspaces/support-ops-agent/apps/eval/` (目录)
- Create: `workspaces/support-ops-agent/storage/kb_docs/` (目录)
- Create: `workspaces/support-ops-agent/.env.example`
- Create: `workspaces/support-ops-agent/.gitignore`

**Step 1: 创建 .env.example**

```ini
# LLM / Embedding
DASHSCOPE_API_KEY=your_key_here
BASE_URL=https://dashscope.aliyuncs.com/compatible-mode/v1
DEFAULT_MODEL=qwen-plus
EMBEDDING_MODEL=text-embedding-v1
EMBEDDING_BASE_URL=https://dashscope.aliyuncs.com/compatible-mode/v1

# API
SECRET_KEY=change-me-in-production
CORS_ORIGINS=http://localhost:3000
API_KEY_OPERATOR=op-key-change-me
API_KEY_ADMIN=admin-key-change-me

# Paths (Docker overrides these)
DATABASE_URL=sqlite+aiosqlite:///./storage/db/app.db
CHROMA_PERSIST_DIR=./storage/kb
KB_DOCS_DIR=./storage/kb_docs

# Eval
HITL_CONFIDENCE_THRESHOLD=0.75
```

**Step 2: 创建 .gitignore**

```gitignore
.env
.venv/
__pycache__/
*.pyc
storage/db/
storage/kb/
apps/console/.next/
apps/console/node_modules/
*.egg-info/
.pytest_cache/
```

**Step 3: Commit**

```
git add .
git commit -m "feat(support-ops-agent): project scaffold"
```

---

## Task 2: API — 依赖与项目配置

**Files:**

- Create: `workspaces/support-ops-agent/apps/api/requirements.txt`
- Create: `workspaces/support-ops-agent/apps/api/config.py`

**Step 1: 写 requirements.txt**

```
fastapi==0.115.0
uvicorn[standard]==0.30.0
sqlalchemy==2.0.36
aiosqlite==0.20.0
pydantic==2.9.0
pydantic-settings==2.5.0
python-dotenv==1.0.1
httpx==0.27.0
langgraph==0.2.50
langchain-core==0.3.20
langchain-openai==0.2.10
chromadb==0.5.20
openai==1.55.0
pytest==8.3.0
pytest-asyncio==0.24.0
```

**Step 2: 写 config.py**

```python
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    dashscope_api_key: str = ""
    base_url: str = "https://dashscope.aliyuncs.com/compatible-mode/v1"
    default_model: str = "qwen-plus"
    embedding_model: str = "text-embedding-v1"
    embedding_base_url: str = "https://dashscope.aliyuncs.com/compatible-mode/v1"

    secret_key: str = "change-me"
    cors_origins: str = "http://localhost:3000"
    api_key_operator: str = "op-key-change-me"
    api_key_admin: str = "admin-key-change-me"

    database_url: str = "sqlite+aiosqlite:///./storage/db/app.db"
    chroma_persist_dir: str = "./storage/kb"
    kb_docs_dir: str = "./storage/kb_docs"

    hitl_confidence_threshold: float = 0.75


settings = Settings()
```

**Step 3: Commit**

```
git commit -m "feat(api): config and requirements"
```

---

## Task 3: API — 数据库模型

**Files:**

- Create: `workspaces/support-ops-agent/apps/api/db.py`
- Create: `workspaces/support-ops-agent/apps/api/models/__init__.py`
- Create: `workspaces/support-ops-agent/apps/api/models/ticket.py`
- Create: `workspaces/support-ops-agent/apps/api/models/audit.py`
- Create: `workspaces/support-ops-agent/apps/api/models/eval_run.py`

**Step 1: 写 db.py**

```python
from sqlalchemy.ext.asyncio import create_async_engine, async_sessionmaker, AsyncSession
from sqlalchemy.orm import DeclarativeBase
from apps.api.config import settings
import os

os.makedirs(os.path.dirname(settings.database_url.replace("sqlite+aiosqlite:///", "")), exist_ok=True)

engine = create_async_engine(settings.database_url, echo=False)
AsyncSessionLocal = async_sessionmaker(engine, expire_on_commit=False)


class Base(DeclarativeBase):
    pass


async def get_db() -> AsyncSession:
    async with AsyncSessionLocal() as session:
        yield session


async def init_db():
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
```

**Step 2: 写 models/ticket.py**

```python
import enum
from datetime import datetime, timezone
from sqlalchemy import String, Text, Float, DateTime, Enum as SAEnum
from sqlalchemy.orm import Mapped, mapped_column
from apps.api.db import Base


class TicketStatus(str, enum.Enum):
    OPEN = "OPEN"
    CLASSIFYING = "CLASSIFYING"
    PENDING_REVIEW = "PENDING_REVIEW"
    AUTO_DRAFT = "AUTO_DRAFT"
    APPROVED = "APPROVED"
    RESOLVED = "RESOLVED"
    ESCALATED = "ESCALATED"


class TicketPriority(str, enum.Enum):
    LOW = "LOW"
    MEDIUM = "MEDIUM"
    HIGH = "HIGH"
    URGENT = "URGENT"


class Ticket(Base):
    __tablename__ = "tickets"

    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    subject: Mapped[str] = mapped_column(String(500))
    body: Mapped[str] = mapped_column(Text)
    customer_email: Mapped[str] = mapped_column(String(255))

    status: Mapped[TicketStatus] = mapped_column(
        SAEnum(TicketStatus), default=TicketStatus.OPEN
    )
    priority: Mapped[TicketPriority | None] = mapped_column(
        SAEnum(TicketPriority), nullable=True
    )
    category: Mapped[str | None] = mapped_column(String(100), nullable=True)
    confidence: Mapped[float | None] = mapped_column(Float, nullable=True)

    draft_reply: Mapped[str | None] = mapped_column(Text, nullable=True)
    final_reply: Mapped[str | None] = mapped_column(Text, nullable=True)
    kb_sources: Mapped[str | None] = mapped_column(Text, nullable=True)  # JSON list

    assigned_to: Mapped[str | None] = mapped_column(String(100), nullable=True)
    escalation_reason: Mapped[str | None] = mapped_column(Text, nullable=True)

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=lambda: datetime.now(timezone.utc)
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=lambda: datetime.now(timezone.utc),
        onupdate=lambda: datetime.now(timezone.utc),
    )
```

**Step 3: 写 models/audit.py**

```python
from datetime import datetime, timezone
from sqlalchemy import String, Text, DateTime, ForeignKey
from sqlalchemy.orm import Mapped, mapped_column
from apps.api.db import Base


class AuditEvent(Base):
    __tablename__ = "audit_events"

    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    ticket_id: Mapped[str] = mapped_column(String(36), ForeignKey("tickets.id"), index=True)
    actor: Mapped[str] = mapped_column(String(100))   # "agent" | "operator:{key_prefix}" | "admin"
    action: Mapped[str] = mapped_column(String(100))  # "status_change" | "edit_reply" | "escalate" etc.
    from_status: Mapped[str | None] = mapped_column(String(50), nullable=True)
    to_status: Mapped[str | None] = mapped_column(String(50), nullable=True)
    detail: Mapped[str | None] = mapped_column(Text, nullable=True)  # JSON
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=lambda: datetime.now(timezone.utc)
    )
```

**Step 4: 写 models/eval_run.py**

```python
from datetime import datetime, timezone
from sqlalchemy import String, Float, DateTime, ForeignKey, Integer
from sqlalchemy.orm import Mapped, mapped_column
from apps.api.db import Base


class EvalRun(Base):
    __tablename__ = "eval_runs"

    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    ticket_id: Mapped[str] = mapped_column(String(36), ForeignKey("tickets.id"), index=True)
    predicted_category: Mapped[str | None] = mapped_column(String(100), nullable=True)
    confidence: Mapped[float | None] = mapped_column(Float, nullable=True)
    hitl_triggered: Mapped[bool] = mapped_column(default=False)
    operator_edited: Mapped[bool] = mapped_column(default=False)
    operator_escalated: Mapped[bool] = mapped_column(default=False)
    kb_chunks_retrieved: Mapped[int] = mapped_column(Integer, default=0)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=lambda: datetime.now(timezone.utc)
    )
```

**Step 5: 写 models/**init**.py**

```python
from apps.api.models.ticket import Ticket, TicketStatus, TicketPriority
from apps.api.models.audit import AuditEvent
from apps.api.models.eval_run import EvalRun

__all__ = ["Ticket", "TicketStatus", "TicketPriority", "AuditEvent", "EvalRun"]
```

**Step 6: Commit**

```
git commit -m "feat(api): SQLAlchemy models — ticket, audit, eval_run"
```

---

## Task 4: API — Pydantic Schemas

**Files:**

- Create: `workspaces/support-ops-agent/apps/api/schemas/__init__.py`
- Create: `workspaces/support-ops-agent/apps/api/schemas/ticket.py`
- Create: `workspaces/support-ops-agent/apps/api/schemas/audit.py`
- Create: `workspaces/support-ops-agent/apps/api/schemas/hitl.py`

**Step 1: 写 schemas/ticket.py**

```python
from datetime import datetime
from pydantic import BaseModel, EmailStr
from apps.api.models.ticket import TicketStatus, TicketPriority


class TicketCreate(BaseModel):
    subject: str
    body: str
    customer_email: str  # 不用 EmailStr，避免严格验证影响测试


class TicketRead(BaseModel):
    id: str
    subject: str
    body: str
    customer_email: str
    status: TicketStatus
    priority: TicketPriority | None
    category: str | None
    confidence: float | None
    draft_reply: str | None
    final_reply: str | None
    kb_sources: str | None
    assigned_to: str | None
    escalation_reason: str | None
    created_at: datetime
    updated_at: datetime

    model_config = {"from_attributes": True}


class TicketListItem(BaseModel):
    id: str
    subject: str
    customer_email: str
    status: TicketStatus
    priority: TicketPriority | None
    category: str | None
    confidence: float | None
    created_at: datetime

    model_config = {"from_attributes": True}
```

**Step 2: 写 schemas/audit.py**

```python
from datetime import datetime
from pydantic import BaseModel


class AuditEventRead(BaseModel):
    id: str
    ticket_id: str
    actor: str
    action: str
    from_status: str | None
    to_status: str | None
    detail: str | None
    created_at: datetime

    model_config = {"from_attributes": True}
```

**Step 3: 写 schemas/hitl.py**

```python
from pydantic import BaseModel


class HITLApprove(BaseModel):
    final_reply: str  # operator 可以编辑后提交


class HITLEscalate(BaseModel):
    reason: str
    assigned_to: str | None = None
```

**Step 4: Commit**

```
git commit -m "feat(api): pydantic schemas"
```

---

## Task 5: API — 认证模块

**Files:**

- Create: `workspaces/support-ops-agent/apps/api/auth.py`

**Step 1: 写 auth.py**

```python
from enum import Enum
from fastapi import Depends, HTTPException, Security, status
from fastapi.security import APIKeyHeader
from apps.api.config import settings

api_key_header = APIKeyHeader(name="X-API-Key", auto_error=True)


class Role(str, Enum):
    OPERATOR = "operator"
    ADMIN = "admin"


def _resolve_role(api_key: str) -> Role:
    if api_key == settings.api_key_admin:
        return Role.ADMIN
    if api_key == settings.api_key_operator:
        return Role.OPERATOR
    raise HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail="Invalid API key",
    )


def require_operator(api_key: str = Security(api_key_header)) -> Role:
    role = _resolve_role(api_key)
    return role  # both operator and admin pass


def require_admin(api_key: str = Security(api_key_header)) -> Role:
    role = _resolve_role(api_key)
    if role != Role.ADMIN:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Admin only")
    return role


def get_actor_label(api_key: str = Security(api_key_header)) -> str:
    """返回可读的 actor 字符串，写入 audit_events。"""
    role = _resolve_role(api_key)
    prefix = api_key[:8]
    return f"{role.value}:{prefix}"
```

**Step 2: Commit**

```
git commit -m "feat(api): API-key auth with operator/admin roles"
```

---

## Task 6: API — Audit 工具函数

**Files:**

- Create: `workspaces/support-ops-agent/apps/api/audit.py`

**Step 1: 写 audit.py**

```python
import uuid
from sqlalchemy.ext.asyncio import AsyncSession
from apps.api.models.audit import AuditEvent
from apps.api.models.ticket import TicketStatus


async def log_event(
    db: AsyncSession,
    ticket_id: str,
    actor: str,
    action: str,
    from_status: TicketStatus | str | None = None,
    to_status: TicketStatus | str | None = None,
    detail: str | None = None,
) -> None:
    event = AuditEvent(
        id=str(uuid.uuid4()),
        ticket_id=ticket_id,
        actor=actor,
        action=action,
        from_status=from_status.value if hasattr(from_status, "value") else from_status,
        to_status=to_status.value if hasattr(to_status, "value") else to_status,
        detail=detail,
    )
    db.add(event)
    await db.commit()
```

**Step 2: Commit**

```
git commit -m "feat(api): audit log helper"
```

---

## Task 7: Agent — State 与 Tools

**Files:**

- Create: `workspaces/support-ops-agent/apps/agent/__init__.py`
- Create: `workspaces/support-ops-agent/apps/agent/state.py`
- Create: `workspaces/support-ops-agent/apps/agent/tools.py`

**Step 1: 写 state.py**

```python
from typing import TypedDict, Optional
from apps.api.models.ticket import TicketStatus, TicketPriority


class TicketState(TypedDict):
    # 输入
    ticket_id: str
    subject: str
    body: str

    # 分类结果
    category: Optional[str]
    priority: Optional[str]
    confidence: Optional[float]

    # 检索结果
    kb_chunks: list[dict]   # [{"content": str, "source": str}]
    kb_sources: list[str]

    # 草拟结果
    draft_reply: Optional[str]

    # 流程控制
    status: str             # TicketStatus value
    hitl_required: bool
    error: Optional[str]
```

**Step 2: 写 tools.py — ChromaDB 检索工具**

```python
import chromadb
from chromadb.config import Settings as ChromaSettings
from langchain_openai import OpenAIEmbeddings
from apps.api.config import settings as app_settings

_client: chromadb.ClientAPI | None = None
_collection = None


def _get_collection():
    global _client, _collection
    if _collection is None:
        _client = chromadb.PersistentClient(
            path=app_settings.chroma_persist_dir,
            settings=ChromaSettings(anonymized_telemetry=False),
        )
        _collection = _client.get_or_create_collection("kb_docs")
    return _collection


def search_kb(query: str, n_results: int = 4) -> list[dict]:
    """返回 [{"content": str, "source": str}]"""
    collection = _get_collection()
    if collection.count() == 0:
        return []
    results = collection.query(query_texts=[query], n_results=n_results)
    chunks = []
    for doc, meta in zip(results["documents"][0], results["metadatas"][0]):
        chunks.append({"content": doc, "source": meta.get("source", "unknown")})
    return chunks
```

**Step 3: Commit**

```
git commit -m "feat(agent): TicketState typing and KB search tool"
```

---

## Task 8: Agent — 四个节点

**Files:**

- Create: `workspaces/support-ops-agent/apps/agent/nodes/__init__.py`
- Create: `workspaces/support-ops-agent/apps/agent/nodes/classify.py`
- Create: `workspaces/support-ops-agent/apps/agent/nodes/retrieve.py`
- Create: `workspaces/support-ops-agent/apps/agent/nodes/draft.py`
- Create: `workspaces/support-ops-agent/apps/agent/nodes/hitl_gate.py`

**Step 1: 写 nodes/classify.py**

```python
import json
from openai import OpenAI
from apps.api.config import settings
from apps.agent.state import TicketState

CATEGORIES = ["billing", "technical", "account", "shipping", "general"]

_client = OpenAI(api_key=settings.dashscope_api_key, base_url=settings.base_url)


def classify_node(state: TicketState) -> dict:
    prompt = f"""你是一个客服工单分类器。请分析以下工单并返回 JSON。

类别选项: {CATEGORIES}
优先级选项: LOW, MEDIUM, HIGH, URGENT

工单主题: {state["subject"]}
工单内容: {state["body"]}

请返回如下格式的 JSON，不要包含任何其他内容：
{{
  "category": "<类别>",
  "priority": "<优先级>",
  "confidence": <0.0-1.0 的浮点数>
}}"""

    try:
        resp = _client.chat.completions.create(
            model=settings.default_model,
            messages=[{"role": "user", "content": prompt}],
            temperature=0,
            response_format={"type": "json_object"},
        )
        data = json.loads(resp.choices[0].message.content)
        return {
            "category": data.get("category", "general"),
            "priority": data.get("priority", "MEDIUM"),
            "confidence": float(data.get("confidence", 0.5)),
            "status": "CLASSIFYING",
            "error": None,
        }
    except Exception as e:
        return {
            "category": "general",
            "priority": "MEDIUM",
            "confidence": 0.0,
            "status": "CLASSIFYING",
            "error": str(e),
        }
```

**Step 2: 写 nodes/retrieve.py**

```python
from apps.agent.state import TicketState
from apps.agent.tools import search_kb


def retrieve_node(state: TicketState) -> dict:
    query = f"{state['subject']} {state['body'][:300]}"
    chunks = search_kb(query, n_results=4)
    sources = list({c["source"] for c in chunks})
    return {
        "kb_chunks": chunks,
        "kb_sources": sources,
    }
```

**Step 3: 写 nodes/draft.py**

```python
from openai import OpenAI
from apps.api.config import settings
from apps.agent.state import TicketState

_client = OpenAI(api_key=settings.dashscope_api_key, base_url=settings.base_url)


def draft_node(state: TicketState) -> dict:
    kb_context = "\n\n".join(
        f"[来源: {c['source']}]\n{c['content']}"
        for c in state.get("kb_chunks", [])
    ) or "（无相关知识库内容）"

    prompt = f"""你是一名专业的客服代表。请根据以下知识库内容，为客户工单草拟一份专业、简洁的回复。

知识库参考内容：
{kb_context}

客户工单：
主题：{state["subject"]}
内容：{state["body"]}

要求：
- 使用礼貌、专业的语气
- 直接解答客户问题
- 如引用知识库，在回复末尾注明来源
- 不要编造不确定的信息
- 回复长度控制在 100-300 字"""

    try:
        resp = _client.chat.completions.create(
            model=settings.default_model,
            messages=[{"role": "user", "content": prompt}],
            temperature=0.3,
        )
        return {"draft_reply": resp.choices[0].message.content.strip()}
    except Exception as e:
        return {"draft_reply": None, "error": str(e)}
```

**Step 4: 写 nodes/hitl_gate.py**

```python
from apps.api.config import settings
from apps.agent.state import TicketState


def hitl_gate_node(state: TicketState) -> dict:
    confidence = state.get("confidence") or 0.0
    threshold = settings.hitl_confidence_threshold
    hitl_required = confidence < threshold or state.get("error") is not None

    status = "PENDING_REVIEW" if hitl_required else "AUTO_DRAFT"
    return {
        "hitl_required": hitl_required,
        "status": status,
    }
```

**Step 5: Commit**

```
git commit -m "feat(agent): four pipeline nodes — classify, retrieve, draft, hitl_gate"
```

---

## Task 9: Agent — LangGraph Graph

**Files:**

- Create: `workspaces/support-ops-agent/apps/agent/graph.py`

**Step 1: 写 graph.py**

```python
from langgraph.graph import StateGraph, END
from apps.agent.state import TicketState
from apps.agent.nodes.classify import classify_node
from apps.agent.nodes.retrieve import retrieve_node
from apps.agent.nodes.draft import draft_node
from apps.agent.nodes.hitl_gate import hitl_gate_node


def build_graph() -> StateGraph:
    graph = StateGraph(TicketState)

    graph.add_node("classify", classify_node)
    graph.add_node("retrieve", retrieve_node)
    graph.add_node("draft", draft_node)
    graph.add_node("hitl_gate", hitl_gate_node)

    graph.set_entry_point("classify")
    graph.add_edge("classify", "retrieve")
    graph.add_edge("retrieve", "draft")
    graph.add_edge("draft", "hitl_gate")
    graph.add_edge("hitl_gate", END)

    return graph.compile()


# 模块级单例（API 启动时调用一次）
ticket_pipeline = build_graph()
```

**Step 2: Commit**

```
git commit -m "feat(agent): LangGraph pipeline graph"
```

---

## Task 10: API — Tickets Router

**Files:**

- Create: `workspaces/support-ops-agent/apps/api/routers/__init__.py`
- Create: `workspaces/support-ops-agent/apps/api/routers/tickets.py`

**Step 1: 写 routers/tickets.py**

```python
import uuid
import asyncio
from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, desc

from apps.api.db import get_db
from apps.api.models.ticket import Ticket, TicketStatus
from apps.api.schemas.ticket import TicketCreate, TicketRead, TicketListItem
from apps.api.auth import require_operator, get_actor_label
from apps.api.audit import log_event

router = APIRouter(prefix="/tickets", tags=["tickets"])


@router.post("/", response_model=TicketRead, status_code=201)
async def create_ticket(
    payload: TicketCreate,
    db: AsyncSession = Depends(get_db),
    actor: str = Depends(get_actor_label),
):
    ticket = Ticket(
        id=str(uuid.uuid4()),
        subject=payload.subject,
        body=payload.body,
        customer_email=payload.customer_email,
        status=TicketStatus.OPEN,
    )
    db.add(ticket)
    await db.commit()
    await db.refresh(ticket)

    await log_event(db, ticket.id, actor, "created",
                    to_status=TicketStatus.OPEN)

    # 异步触发 agent pipeline（不阻塞 HTTP 响应）
    asyncio.create_task(_run_pipeline(ticket.id))
    return ticket


async def _run_pipeline(ticket_id: str):
    """在后台运行 Agent pipeline 并更新数据库。"""
    from apps.api.db import AsyncSessionLocal
    from apps.agent.graph import ticket_pipeline

    async with AsyncSessionLocal() as db:
        ticket = await db.get(Ticket, ticket_id)
        if not ticket:
            return

        # 更新为 CLASSIFYING
        old_status = ticket.status
        ticket.status = TicketStatus.CLASSIFYING
        await db.commit()
        await log_event(db, ticket_id, "agent", "status_change",
                        from_status=old_status, to_status=TicketStatus.CLASSIFYING)

        # 运行 pipeline
        result = await asyncio.get_event_loop().run_in_executor(
            None,
            lambda: ticket_pipeline.invoke({
                "ticket_id": ticket_id,
                "subject": ticket.subject,
                "body": ticket.body,
                "kb_chunks": [],
                "kb_sources": [],
                "category": None,
                "priority": None,
                "confidence": None,
                "draft_reply": None,
                "status": "CLASSIFYING",
                "hitl_required": False,
                "error": None,
            })
        )

        # 将结果写回 ticket
        import json
        ticket = await db.get(Ticket, ticket_id)
        old_status = ticket.status
        ticket.category = result.get("category")
        ticket.priority = result.get("priority")
        ticket.confidence = result.get("confidence")
        ticket.draft_reply = result.get("draft_reply")
        ticket.kb_sources = json.dumps(result.get("kb_sources", []))
        new_status_str = result.get("status", "PENDING_REVIEW")
        ticket.status = TicketStatus(new_status_str)
        await db.commit()

        await log_event(db, ticket_id, "agent", "pipeline_complete",
                        from_status=old_status, to_status=ticket.status,
                        detail=json.dumps({"confidence": ticket.confidence,
                                           "category": ticket.category}))

        # 写 eval_run
        import uuid as _uuid
        from apps.api.models.eval_run import EvalRun
        eval_run = EvalRun(
            id=str(_uuid.uuid4()),
            ticket_id=ticket_id,
            predicted_category=ticket.category,
            confidence=ticket.confidence,
            hitl_triggered=(ticket.status == TicketStatus.PENDING_REVIEW),
            kb_chunks_retrieved=len(result.get("kb_chunks", [])),
        )
        db.add(eval_run)
        await db.commit()


@router.get("/", response_model=list[TicketListItem])
async def list_tickets(
    status: TicketStatus | None = Query(None),
    limit: int = Query(50, le=200),
    offset: int = Query(0, ge=0),
    db: AsyncSession = Depends(get_db),
    _: str = Depends(require_operator),
):
    stmt = select(Ticket).order_by(desc(Ticket.created_at)).offset(offset).limit(limit)
    if status:
        stmt = stmt.where(Ticket.status == status)
    result = await db.execute(stmt)
    return result.scalars().all()


@router.get("/{ticket_id}", response_model=TicketRead)
async def get_ticket(
    ticket_id: str,
    db: AsyncSession = Depends(get_db),
    _: str = Depends(require_operator),
):
    ticket = await db.get(Ticket, ticket_id)
    if not ticket:
        raise HTTPException(status_code=404, detail="Ticket not found")
    return ticket
```

**Step 2: Commit**

```
git commit -m "feat(api): tickets router with async pipeline trigger"
```

---

## Task 11: API — HITL Router

**Files:**

- Create: `workspaces/support-ops-agent/apps/api/routers/hitl.py`

**Step 1: 写 routers/hitl.py**

```python
from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.ext.asyncio import AsyncSession

from apps.api.db import get_db
from apps.api.models.ticket import Ticket, TicketStatus
from apps.api.models.eval_run import EvalRun
from apps.api.schemas.hitl import HITLApprove, HITLEscalate
from apps.api.auth import require_operator, get_actor_label
from apps.api.audit import log_event
from sqlalchemy import select, desc

router = APIRouter(prefix="/hitl", tags=["hitl"])

_REVIEWABLE = {TicketStatus.PENDING_REVIEW, TicketStatus.AUTO_DRAFT}


@router.post("/{ticket_id}/approve", response_model=dict)
async def approve_ticket(
    ticket_id: str,
    payload: HITLApprove,
    db: AsyncSession = Depends(get_db),
    actor: str = Depends(get_actor_label),
):
    ticket = await db.get(Ticket, ticket_id)
    _assert_reviewable(ticket, ticket_id)

    old_status = ticket.status
    edited = payload.final_reply != ticket.draft_reply
    ticket.final_reply = payload.final_reply
    ticket.status = TicketStatus.APPROVED
    await db.commit()

    await log_event(db, ticket_id, actor, "approved",
                    from_status=old_status, to_status=TicketStatus.APPROVED,
                    detail=f'{{"edited": {str(edited).lower()}}}')

    # 更新 eval_run
    await _update_eval_run(db, ticket_id, operator_edited=edited)
    return {"status": "APPROVED", "ticket_id": ticket_id}


@router.post("/{ticket_id}/escalate", response_model=dict)
async def escalate_ticket(
    ticket_id: str,
    payload: HITLEscalate,
    db: AsyncSession = Depends(get_db),
    actor: str = Depends(get_actor_label),
):
    ticket = await db.get(Ticket, ticket_id)
    _assert_reviewable(ticket, ticket_id)

    old_status = ticket.status
    ticket.status = TicketStatus.ESCALATED
    ticket.escalation_reason = payload.reason
    ticket.assigned_to = payload.assigned_to
    await db.commit()

    await log_event(db, ticket_id, actor, "escalated",
                    from_status=old_status, to_status=TicketStatus.ESCALATED,
                    detail=f'{{"reason": "{payload.reason}"}}')

    await _update_eval_run(db, ticket_id, operator_escalated=True)
    return {"status": "ESCALATED", "ticket_id": ticket_id}


@router.post("/{ticket_id}/resolve", response_model=dict)
async def resolve_ticket(
    ticket_id: str,
    db: AsyncSession = Depends(get_db),
    actor: str = Depends(get_actor_label),
):
    ticket = await db.get(Ticket, ticket_id)
    if not ticket:
        raise HTTPException(status_code=404, detail="Ticket not found")
    if ticket.status != TicketStatus.APPROVED:
        raise HTTPException(status_code=400,
                            detail=f"Ticket must be APPROVED to resolve (current: {ticket.status})")
    old_status = ticket.status
    ticket.status = TicketStatus.RESOLVED
    await db.commit()
    await log_event(db, ticket_id, actor, "resolved",
                    from_status=old_status, to_status=TicketStatus.RESOLVED)
    return {"status": "RESOLVED", "ticket_id": ticket_id}


def _assert_reviewable(ticket: Ticket | None, ticket_id: str):
    if not ticket:
        raise HTTPException(status_code=404, detail="Ticket not found")
    if ticket.status not in _REVIEWABLE:
        raise HTTPException(
            status_code=400,
            detail=f"Ticket not in reviewable state (current: {ticket.status})"
        )


async def _update_eval_run(db: AsyncSession, ticket_id: str,
                            operator_edited: bool = False,
                            operator_escalated: bool = False):
    stmt = select(EvalRun).where(EvalRun.ticket_id == ticket_id).order_by(desc(EvalRun.created_at))
    result = await db.execute(stmt)
    run = result.scalars().first()
    if run:
        if operator_edited:
            run.operator_edited = True
        if operator_escalated:
            run.operator_escalated = True
        await db.commit()
```

**Step 2: Commit**

```
git commit -m "feat(api): HITL router — approve, escalate, resolve"
```

---

## Task 12: API — Audit 与 Eval Routers

**Files:**

- Create: `workspaces/support-ops-agent/apps/api/routers/audit.py`
- Create: `workspaces/support-ops-agent/apps/api/routers/eval.py`

**Step 1: 写 routers/audit.py**

```python
from fastapi import APIRouter, Depends
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select

from apps.api.db import get_db
from apps.api.models.audit import AuditEvent
from apps.api.schemas.audit import AuditEventRead
from apps.api.auth import require_operator

router = APIRouter(prefix="/audit", tags=["audit"])


@router.get("/{ticket_id}", response_model=list[AuditEventRead])
async def get_ticket_audit(
    ticket_id: str,
    db: AsyncSession = Depends(get_db),
    _: str = Depends(require_operator),
):
    stmt = select(AuditEvent).where(AuditEvent.ticket_id == ticket_id).order_by(AuditEvent.created_at)
    result = await db.execute(stmt)
    return result.scalars().all()
```

**Step 2: 写 routers/eval.py**

```python
from fastapi import APIRouter, Depends, Query
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, func

from apps.api.db import get_db
from apps.api.models.eval_run import EvalRun
from apps.api.auth import require_operator

router = APIRouter(prefix="/eval", tags=["eval"])


@router.get("/summary")
async def eval_summary(
    db: AsyncSession = Depends(get_db),
    _: str = Depends(require_operator),
):
    total = await db.scalar(select(func.count()).select_from(EvalRun))
    hitl = await db.scalar(select(func.count()).select_from(EvalRun).where(EvalRun.hitl_triggered == True))
    edited = await db.scalar(select(func.count()).select_from(EvalRun).where(EvalRun.operator_edited == True))
    escalated = await db.scalar(select(func.count()).select_from(EvalRun).where(EvalRun.operator_escalated == True))
    avg_conf = await db.scalar(select(func.avg(EvalRun.confidence)).select_from(EvalRun))

    return {
        "total_tickets_processed": total or 0,
        "hitl_rate": round((hitl or 0) / max(total, 1), 3),
        "edit_rate": round((edited or 0) / max(total, 1), 3),
        "escalation_rate": round((escalated or 0) / max(total, 1), 3),
        "avg_confidence": round(avg_conf or 0.0, 3),
    }


@router.get("/runs")
async def list_eval_runs(
    limit: int = Query(100, le=500),
    db: AsyncSession = Depends(get_db),
    _: str = Depends(require_operator),
):
    stmt = select(EvalRun).order_by(EvalRun.created_at.desc()).limit(limit)
    result = await db.execute(stmt)
    runs = result.scalars().all()
    return [
        {
            "id": r.id,
            "ticket_id": r.ticket_id,
            "predicted_category": r.predicted_category,
            "confidence": r.confidence,
            "hitl_triggered": r.hitl_triggered,
            "operator_edited": r.operator_edited,
            "operator_escalated": r.operator_escalated,
            "kb_chunks_retrieved": r.kb_chunks_retrieved,
            "created_at": r.created_at,
        }
        for r in runs
    ]
```

**Step 3: Commit**

```
git commit -m "feat(api): audit and eval routers"
```

---

## Task 13: API — FastAPI main.py

**Files:**

- Create: `workspaces/support-ops-agent/apps/api/main.py`

**Step 1: 写 main.py**

```python
from contextlib import asynccontextmanager
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from apps.api.config import settings
from apps.api.db import init_db
from apps.api.routers import tickets, hitl, audit, eval as eval_router


@asynccontextmanager
async def lifespan(app: FastAPI):
    await init_db()
    yield


app = FastAPI(
    title="Support Ops Agent API",
    version="0.1.0",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origins.split(","),
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(tickets.router, prefix="/api/v1")
app.include_router(hitl.router, prefix="/api/v1")
app.include_router(audit.router, prefix="/api/v1")
app.include_router(eval_router.router, prefix="/api/v1")


@app.get("/api/v1/health")
async def health():
    return {"status": "ok", "version": "0.1.0"}
```

**Step 2: 让 apps/api 可以被 import（在 workspaces/support-ops-agent 下运行）**

在 `apps/api/` 和 `apps/agent/` 目录中各创建 `__init__.py`（空文件）。

**Step 3: Commit**

```
git commit -m "feat(api): FastAPI main with lifespan, CORS, all routers"
```

---

## Task 14: KB 种子数据

**Files:**

- Create: `workspaces/support-ops-agent/storage/kb_docs/billing-faq.md`
- Create: `workspaces/support-ops-agent/storage/kb_docs/account-reset.md`
- Create: `workspaces/support-ops-agent/storage/kb_docs/shipping-policy.md`
- Create: `workspaces/support-ops-agent/storage/kb_docs/technical-troubleshooting.md`
- Create: `workspaces/support-ops-agent/storage/kb_docs/refund-policy.md`
- Create: `workspaces/support-ops-agent/apps/eval/seed_kb.py`

**Step 1: 为每个文件写相关内容（billing-faq.md 示例）**

```markdown
# Billing FAQ

## How do I update my payment method?

Log in to your account, go to Settings > Billing, and click "Update Payment Method".

## Why was I charged twice?

Duplicate charges are rare. Please check your bank statement — promotional discounts sometimes appear as separate line items. Contact support with your order ID for investigation.

## How do I cancel my subscription?

Go to Settings > Subscription > Cancel. Cancellations take effect at the end of the current billing period.

## Can I get a refund?

Refunds are available within 14 days of purchase for unused services. See our refund policy for details.
```

其余 4 个文件写类似结构的内容（各 3-5 个常见问题）。

**Step 2: 写 apps/eval/seed_kb.py — 向 ChromaDB 导入 KB 文档**

```python
"""
运行方式（从 workspaces/support-ops-agent 目录）：
  python -m apps.eval.seed_kb
"""
import os
import sys
import uuid
import chromadb
from chromadb.config import Settings as ChromaSettings

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(__file__))))

from apps.api.config import settings

KB_DOCS_DIR = settings.kb_docs_dir
CHROMA_DIR = settings.chroma_persist_dir

os.makedirs(CHROMA_DIR, exist_ok=True)

client = chromadb.PersistentClient(
    path=CHROMA_DIR,
    settings=ChromaSettings(anonymized_telemetry=False),
)
collection = client.get_or_create_collection("kb_docs")


def chunk_markdown(text: str, chunk_size: int = 400) -> list[str]:
    paragraphs = [p.strip() for p in text.split("\n\n") if p.strip()]
    chunks, current = [], ""
    for p in paragraphs:
        if len(current) + len(p) > chunk_size and current:
            chunks.append(current.strip())
            current = p
        else:
            current += "\n\n" + p
    if current.strip():
        chunks.append(current.strip())
    return chunks


def seed():
    if not os.path.isdir(KB_DOCS_DIR):
        print(f"KB docs directory not found: {KB_DOCS_DIR}")
        return

    for fname in os.listdir(KB_DOCS_DIR):
        if not fname.endswith(".md"):
            continue
        path = os.path.join(KB_DOCS_DIR, fname)
        source = fname.replace(".md", "")
        with open(path, encoding="utf-8") as f:
            text = f.read()

        chunks = chunk_markdown(text)
        ids = [str(uuid.uuid4()) for _ in chunks]
        metadatas = [{"source": source} for _ in chunks]

        collection.add(documents=chunks, ids=ids, metadatas=metadatas)
        print(f"  Seeded {len(chunks)} chunks from {fname}")

    print(f"Total documents in collection: {collection.count()}")


if __name__ == "__main__":
    seed()
```

**Step 3: Commit**

```
git commit -m "feat(kb): seed KB docs and ChromaDB ingest script"
```

---

## Task 15: 测试 — Agent 节点单元测试

**Files:**

- Create: `workspaces/support-ops-agent/tests/__init__.py`
- Create: `workspaces/support-ops-agent/tests/test_agent.py`

**Step 1: 写失败测试**

```python
"""Agent 节点单元测试 — 离线（mock LLM 调用）"""
import pytest
from unittest.mock import patch, MagicMock


def make_state(**kwargs):
    base = {
        "ticket_id": "test-001",
        "subject": "Cannot login",
        "body": "I forgot my password and the reset email is not arriving.",
        "kb_chunks": [],
        "kb_sources": [],
        "category": None,
        "priority": None,
        "confidence": None,
        "draft_reply": None,
        "status": "OPEN",
        "hitl_required": False,
        "error": None,
    }
    base.update(kwargs)
    return base


class TestHitlGateNode:
    def test_low_confidence_triggers_hitl(self):
        from apps.agent.nodes.hitl_gate import hitl_gate_node
        state = make_state(confidence=0.5, error=None)
        result = hitl_gate_node(state)
        assert result["hitl_required"] is True
        assert result["status"] == "PENDING_REVIEW"

    def test_high_confidence_skips_hitl(self):
        from apps.agent.nodes.hitl_gate import hitl_gate_node
        state = make_state(confidence=0.9, error=None)
        result = hitl_gate_node(state)
        assert result["hitl_required"] is False
        assert result["status"] == "AUTO_DRAFT"

    def test_error_always_triggers_hitl(self):
        from apps.agent.nodes.hitl_gate import hitl_gate_node
        state = make_state(confidence=0.95, error="LLM timeout")
        result = hitl_gate_node(state)
        assert result["hitl_required"] is True


class TestRetrieveNode:
    def test_returns_empty_when_kb_empty(self):
        from apps.agent.nodes.retrieve import retrieve_node
        with patch("apps.agent.nodes.retrieve.search_kb", return_value=[]):
            result = retrieve_node(make_state())
        assert result["kb_chunks"] == []
        assert result["kb_sources"] == []

    def test_deduplicates_sources(self):
        from apps.agent.nodes.retrieve import retrieve_node
        chunks = [
            {"content": "text1", "source": "billing-faq"},
            {"content": "text2", "source": "billing-faq"},
        ]
        with patch("apps.agent.nodes.retrieve.search_kb", return_value=chunks):
            result = retrieve_node(make_state())
        assert result["kb_sources"] == ["billing-faq"]


class TestClassifyNode:
    def test_classify_returns_expected_fields(self):
        from apps.agent.nodes.classify import classify_node
        mock_resp = MagicMock()
        mock_resp.choices[0].message.content = (
            '{"category": "account", "priority": "MEDIUM", "confidence": 0.88}'
        )
        with patch("apps.agent.nodes.classify._client") as mock_client:
            mock_client.chat.completions.create.return_value = mock_resp
            result = classify_node(make_state())
        assert result["category"] == "account"
        assert result["priority"] == "MEDIUM"
        assert result["confidence"] == 0.88

    def test_classify_fallback_on_error(self):
        from apps.agent.nodes.classify import classify_node
        with patch("apps.agent.nodes.classify._client") as mock_client:
            mock_client.chat.completions.create.side_effect = Exception("timeout")
            result = classify_node(make_state())
        assert result["category"] == "general"
        assert result["error"] is not None
```

**Step 2: 运行测试，确认失败（模块未创建时）**

```
cd workspaces/support-ops-agent
pytest tests/test_agent.py -v
```

**Step 3: 实现后运行测试，确认通过**

```
pytest tests/test_agent.py -v
```

Expected: 全部 PASS

**Step 4: Commit**

```
git commit -m "test(agent): node unit tests — hitl_gate, retrieve, classify"
```

---

## Task 16: 测试 — API 集成测试

**Files:**

- Create: `workspaces/support-ops-agent/tests/test_api.py`

**Step 1: 写测试**

```python
"""FastAPI 集成测试 — 使用 TestClient，mock agent pipeline"""
import pytest
from unittest.mock import patch, AsyncMock
from fastapi.testclient import TestClient
import os

os.environ.setdefault("DASHSCOPE_API_KEY", "test-key")
os.environ.setdefault("DATABASE_URL", "sqlite+aiosqlite:///./storage/db/test.db")
os.environ.setdefault("API_KEY_OPERATOR", "test-op-key")
os.environ.setdefault("API_KEY_ADMIN", "test-admin-key")


@pytest.fixture
def client():
    with patch("apps.api.routers.tickets._run_pipeline", new_callable=AsyncMock):
        from apps.api.main import app
        with TestClient(app) as c:
            yield c


HEADERS = {"X-API-Key": "test-op-key"}
ADMIN_HEADERS = {"X-API-Key": "test-admin-key"}


def test_health(client):
    resp = client.get("/api/v1/health")
    assert resp.status_code == 200
    assert resp.json()["status"] == "ok"


def test_create_ticket(client):
    resp = client.post("/api/v1/tickets/", json={
        "subject": "Cannot login",
        "body": "I forgot my password.",
        "customer_email": "user@example.com",
    }, headers=HEADERS)
    assert resp.status_code == 201
    data = resp.json()
    assert data["status"] == "OPEN"
    assert "id" in data
    return data["id"]


def test_list_tickets(client):
    resp = client.get("/api/v1/tickets/", headers=HEADERS)
    assert resp.status_code == 200
    assert isinstance(resp.json(), list)


def test_unauthorized_without_key(client):
    resp = client.get("/api/v1/tickets/")
    assert resp.status_code == 403


def test_ticket_not_found(client):
    resp = client.get("/api/v1/tickets/nonexistent-id", headers=HEADERS)
    assert resp.status_code == 404


def test_hitl_approve_invalid_state(client):
    # 先创建 ticket（状态为 OPEN，无法 approve）
    create_resp = client.post("/api/v1/tickets/", json={
        "subject": "Test",
        "body": "Body",
        "customer_email": "a@b.com",
    }, headers=HEADERS)
    ticket_id = create_resp.json()["id"]

    resp = client.post(f"/api/v1/hitl/{ticket_id}/approve",
                        json={"final_reply": "Here is your answer."},
                        headers=HEADERS)
    assert resp.status_code == 400


def test_eval_summary(client):
    resp = client.get("/api/v1/eval/summary", headers=HEADERS)
    assert resp.status_code == 200
    data = resp.json()
    assert "total_tickets_processed" in data
    assert "hitl_rate" in data
```

**Step 2: 运行**

```
pytest tests/test_api.py -v
```

Expected: 全部 PASS

**Step 3: Commit**

```
git commit -m "test(api): integration tests — tickets, hitl, eval, auth"
```

---

## Task 17: Next.js Console — 初始化

**Files:**

- 在 `workspaces/support-ops-agent/apps/console/` 中创建 Next.js 15 项目

**Step 1: 初始化 Next.js 项目**

```bash
cd workspaces/support-ops-agent/apps
npx create-next-app@latest console --typescript --tailwind --app --no-src-dir --import-alias "@/*"
```

选择：

- TypeScript: Yes
- ESLint: Yes
- Tailwind CSS: Yes
- App Router: Yes
- src/ directory: No

**Step 2: 创建 API client 工具**

Create `apps/console/lib/api.ts`:

```typescript
const API_BASE = process.env.NEXT_PUBLIC_API_URL ?? "http://localhost:8000";
const API_KEY = process.env.NEXT_PUBLIC_API_KEY ?? "";

export type TicketStatus =
  | "OPEN"
  | "CLASSIFYING"
  | "PENDING_REVIEW"
  | "AUTO_DRAFT"
  | "APPROVED"
  | "RESOLVED"
  | "ESCALATED";

export interface TicketListItem {
  id: string;
  subject: string;
  customer_email: string;
  status: TicketStatus;
  priority: string | null;
  category: string | null;
  confidence: number | null;
  created_at: string;
}

export interface TicketDetail extends TicketListItem {
  body: string;
  draft_reply: string | null;
  final_reply: string | null;
  kb_sources: string | null;
  assigned_to: string | null;
  escalation_reason: string | null;
  updated_at: string;
}

export interface AuditEvent {
  id: string;
  actor: string;
  action: string;
  from_status: string | null;
  to_status: string | null;
  detail: string | null;
  created_at: string;
}

async function apiFetch<T>(path: string, init?: RequestInit): Promise<T> {
  const res = await fetch(`${API_BASE}/api/v1${path}`, {
    ...init,
    headers: {
      "Content-Type": "application/json",
      "X-API-Key": API_KEY,
      ...(init?.headers ?? {}),
    },
  });
  if (!res.ok) throw new Error(`API error ${res.status}: ${await res.text()}`);
  return res.json();
}

export const api = {
  tickets: {
    list: (status?: TicketStatus) =>
      apiFetch<TicketListItem[]>(
        `/tickets/${status ? `?status=${status}` : ""}`,
      ),
    get: (id: string) => apiFetch<TicketDetail>(`/tickets/${id}`),
  },
  hitl: {
    approve: (id: string, final_reply: string) =>
      apiFetch(`/hitl/${id}/approve`, {
        method: "POST",
        body: JSON.stringify({ final_reply }),
      }),
    escalate: (id: string, reason: string, assigned_to?: string) =>
      apiFetch(`/hitl/${id}/escalate`, {
        method: "POST",
        body: JSON.stringify({ reason, assigned_to }),
      }),
    resolve: (id: string) =>
      apiFetch(`/hitl/${id}/resolve`, { method: "POST" }),
  },
  audit: {
    get: (ticket_id: string) => apiFetch<AuditEvent[]>(`/audit/${ticket_id}`),
  },
  eval: {
    summary: () => apiFetch<Record<string, number>>("/eval/summary"),
  },
};
```

**Step 3: Commit**

```
git commit -m "feat(console): Next.js 15 scaffold and API client"
```

---

## Task 18: Next.js Console — Ticket Queue 页面

**Files:**

- Create: `workspaces/support-ops-agent/apps/console/app/page.tsx` (重定向到 /tickets)
- Create: `workspaces/support-ops-agent/apps/console/app/tickets/page.tsx`
- Create: `workspaces/support-ops-agent/apps/console/components/StatusBadge.tsx`
- Create: `workspaces/support-ops-agent/apps/console/components/PriorityBadge.tsx`

**Step 1: 写 StatusBadge.tsx**

```tsx
import { TicketStatus } from "@/lib/api";

const colors: Record<TicketStatus, string> = {
  OPEN: "bg-gray-100 text-gray-700",
  CLASSIFYING: "bg-blue-100 text-blue-700 animate-pulse",
  PENDING_REVIEW: "bg-yellow-100 text-yellow-800",
  AUTO_DRAFT: "bg-purple-100 text-purple-800",
  APPROVED: "bg-green-100 text-green-700",
  RESOLVED: "bg-green-200 text-green-900",
  ESCALATED: "bg-red-100 text-red-700",
};

export function StatusBadge({ status }: { status: TicketStatus }) {
  return (
    <span
      className={`inline-flex items-center px-2 py-0.5 rounded text-xs font-medium ${colors[status]}`}
    >
      {status.replace("_", " ")}
    </span>
  );
}
```

**Step 2: 写 tickets/page.tsx（Server Component + 轮询 via refresh）**

```tsx
"use client";
import { useEffect, useState } from "react";
import Link from "next/link";
import { api, TicketListItem, TicketStatus } from "@/lib/api";
import { StatusBadge } from "@/components/StatusBadge";

const STATUS_FILTERS: (TicketStatus | "ALL")[] = [
  "ALL",
  "PENDING_REVIEW",
  "AUTO_DRAFT",
  "OPEN",
  "APPROVED",
  "ESCALATED",
  "RESOLVED",
];

export default function TicketsPage() {
  const [tickets, setTickets] = useState<TicketListItem[]>([]);
  const [filter, setFilter] = useState<TicketStatus | "ALL">("ALL");
  const [loading, setLoading] = useState(true);

  const load = async () => {
    try {
      const data = await api.tickets.list(
        filter === "ALL" ? undefined : filter,
      );
      setTickets(data);
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    load();
  }, [filter]);
  useEffect(() => {
    const t = setInterval(load, 5000); // 5s polling
    return () => clearInterval(t);
  }, [filter]);

  return (
    <main className="p-6 max-w-6xl mx-auto">
      <div className="flex items-center justify-between mb-6">
        <h1 className="text-2xl font-semibold text-gray-900">Ticket Queue</h1>
        <Link href="/eval" className="text-sm text-blue-600 hover:underline">
          Eval Dashboard →
        </Link>
      </div>

      {/* Filter tabs */}
      <div className="flex gap-2 mb-4 flex-wrap">
        {STATUS_FILTERS.map((s) => (
          <button
            key={s}
            onClick={() => setFilter(s)}
            className={`px-3 py-1 rounded-full text-xs font-medium border transition-colors
              ${filter === s ? "bg-gray-900 text-white border-gray-900" : "bg-white text-gray-600 border-gray-300 hover:bg-gray-50"}`}
          >
            {s.replace("_", " ")}
          </button>
        ))}
      </div>

      {loading ? (
        <p className="text-gray-500 text-sm">Loading…</p>
      ) : tickets.length === 0 ? (
        <p className="text-gray-400 text-sm">No tickets found.</p>
      ) : (
        <div className="overflow-x-auto rounded-lg border border-gray-200">
          <table className="min-w-full divide-y divide-gray-200 text-sm">
            <thead className="bg-gray-50">
              <tr>
                {[
                  "Subject",
                  "Customer",
                  "Status",
                  "Priority",
                  "Category",
                  "Confidence",
                  "Created",
                ].map((h) => (
                  <th
                    key={h}
                    className="px-4 py-3 text-left text-xs font-medium text-gray-500 uppercase tracking-wider"
                  >
                    {h}
                  </th>
                ))}
              </tr>
            </thead>
            <tbody className="bg-white divide-y divide-gray-100">
              {tickets.map((t) => (
                <tr key={t.id} className="hover:bg-gray-50">
                  <td className="px-4 py-3 max-w-xs truncate">
                    <Link
                      href={`/tickets/${t.id}`}
                      className="text-blue-600 hover:underline font-medium"
                    >
                      {t.subject}
                    </Link>
                  </td>
                  <td className="px-4 py-3 text-gray-600">
                    {t.customer_email}
                  </td>
                  <td className="px-4 py-3">
                    <StatusBadge status={t.status} />
                  </td>
                  <td className="px-4 py-3 text-gray-600">
                    {t.priority ?? "—"}
                  </td>
                  <td className="px-4 py-3 text-gray-600">
                    {t.category ?? "—"}
                  </td>
                  <td className="px-4 py-3 text-gray-600">
                    {t.confidence != null
                      ? `${(t.confidence * 100).toFixed(0)}%`
                      : "—"}
                  </td>
                  <td className="px-4 py-3 text-gray-500">
                    {new Date(t.created_at).toLocaleString()}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </main>
  );
}
```

**Step 3: Commit**

```
git commit -m "feat(console): ticket queue page with status filter and polling"
```

---

## Task 19: Next.js Console — Ticket Detail 页面（HITL 操作）

**Files:**

- Create: `workspaces/support-ops-agent/apps/console/app/tickets/[id]/page.tsx`

**Step 1: 写 tickets/[id]/page.tsx**

```tsx
"use client";
import { useEffect, useState } from "react";
import { useParams, useRouter } from "next/navigation";
import { api, TicketDetail, AuditEvent } from "@/lib/api";
import { StatusBadge } from "@/components/StatusBadge";

export default function TicketDetailPage() {
  const { id } = useParams<{ id: string }>();
  const router = useRouter();
  const [ticket, setTicket] = useState<TicketDetail | null>(null);
  const [audit, setAudit] = useState<AuditEvent[]>([]);
  const [editedReply, setEditedReply] = useState("");
  const [escalateReason, setEscalateReason] = useState("");
  const [escalateAssignTo, setEscalateAssignTo] = useState("");
  const [showEscalate, setShowEscalate] = useState(false);
  const [loading, setLoading] = useState(true);
  const [actionLoading, setActionLoading] = useState(false);

  const load = async () => {
    const [t, a] = await Promise.all([api.tickets.get(id), api.audit.get(id)]);
    setTicket(t);
    setAudit(a);
    if (!editedReply) setEditedReply(t.draft_reply ?? "");
    setLoading(false);
  };

  useEffect(() => {
    load();
  }, [id]);

  if (loading) return <div className="p-8 text-gray-500">Loading…</div>;
  if (!ticket) return <div className="p-8 text-red-500">Ticket not found</div>;

  const canReview =
    ticket.status === "PENDING_REVIEW" || ticket.status === "AUTO_DRAFT";
  const canResolve = ticket.status === "APPROVED";

  const handleApprove = async () => {
    setActionLoading(true);
    try {
      await api.hitl.approve(ticket.id, editedReply);
      await load();
    } finally {
      setActionLoading(false);
    }
  };

  const handleEscalate = async () => {
    if (!escalateReason) return;
    setActionLoading(true);
    try {
      await api.hitl.escalate(
        ticket.id,
        escalateReason,
        escalateAssignTo || undefined,
      );
      await load();
      setShowEscalate(false);
    } finally {
      setActionLoading(false);
    }
  };

  const handleResolve = async () => {
    setActionLoading(true);
    try {
      await api.hitl.resolve(ticket.id);
      await load();
    } finally {
      setActionLoading(false);
    }
  };

  return (
    <main className="p-6 max-w-4xl mx-auto space-y-6">
      <button
        onClick={() => router.back()}
        className="text-sm text-gray-500 hover:text-gray-700"
      >
        ← Back
      </button>

      {/* Header */}
      <div className="bg-white border border-gray-200 rounded-lg p-5 space-y-2">
        <div className="flex items-start justify-between">
          <h1 className="text-xl font-semibold text-gray-900">
            {ticket.subject}
          </h1>
          <StatusBadge status={ticket.status} />
        </div>
        <p className="text-sm text-gray-500">From: {ticket.customer_email}</p>
        <div className="flex gap-4 text-xs text-gray-400">
          <span>Category: {ticket.category ?? "—"}</span>
          <span>Priority: {ticket.priority ?? "—"}</span>
          <span>
            Confidence:{" "}
            {ticket.confidence != null
              ? `${(ticket.confidence * 100).toFixed(0)}%`
              : "—"}
          </span>
        </div>
        <div className="mt-3 p-3 bg-gray-50 rounded text-sm text-gray-700 whitespace-pre-wrap">
          {ticket.body}
        </div>
        {ticket.kb_sources && (
          <p className="text-xs text-gray-400">
            KB sources: {JSON.parse(ticket.kb_sources).join(", ") || "none"}
          </p>
        )}
      </div>

      {/* Draft Reply */}
      {canReview && (
        <div className="bg-white border border-gray-200 rounded-lg p-5 space-y-3">
          <h2 className="font-medium text-gray-800">Draft Reply</h2>
          <textarea
            className="w-full border border-gray-300 rounded p-3 text-sm min-h-[140px] focus:outline-none focus:ring-2 focus:ring-blue-500"
            value={editedReply}
            onChange={(e) => setEditedReply(e.target.value)}
          />
          <div className="flex gap-3">
            <button
              onClick={handleApprove}
              disabled={actionLoading || !editedReply}
              className="px-4 py-2 bg-green-600 text-white rounded text-sm font-medium hover:bg-green-700 disabled:opacity-50"
            >
              Approve & Send
            </button>
            <button
              onClick={() => setShowEscalate(!showEscalate)}
              className="px-4 py-2 bg-red-50 text-red-700 border border-red-200 rounded text-sm font-medium hover:bg-red-100"
            >
              Escalate
            </button>
          </div>

          {showEscalate && (
            <div className="border border-red-200 rounded p-4 space-y-2 bg-red-50">
              <input
                placeholder="Escalation reason *"
                className="w-full border border-gray-300 rounded p-2 text-sm"
                value={escalateReason}
                onChange={(e) => setEscalateReason(e.target.value)}
              />
              <input
                placeholder="Assign to (optional)"
                className="w-full border border-gray-300 rounded p-2 text-sm"
                value={escalateAssignTo}
                onChange={(e) => setEscalateAssignTo(e.target.value)}
              />
              <button
                onClick={handleEscalate}
                disabled={actionLoading || !escalateReason}
                className="px-4 py-2 bg-red-600 text-white rounded text-sm font-medium hover:bg-red-700 disabled:opacity-50"
              >
                Confirm Escalate
              </button>
            </div>
          )}
        </div>
      )}

      {/* Final Reply / Escalation result */}
      {ticket.final_reply && (
        <div className="bg-green-50 border border-green-200 rounded-lg p-4">
          <p className="text-xs text-green-600 font-medium mb-1">
            FINAL REPLY SENT
          </p>
          <p className="text-sm whitespace-pre-wrap">{ticket.final_reply}</p>
        </div>
      )}
      {ticket.escalation_reason && (
        <div className="bg-red-50 border border-red-200 rounded-lg p-4">
          <p className="text-xs text-red-600 font-medium mb-1">ESCALATED</p>
          <p className="text-sm">Reason: {ticket.escalation_reason}</p>
          {ticket.assigned_to && (
            <p className="text-sm">Assigned to: {ticket.assigned_to}</p>
          )}
        </div>
      )}

      {canResolve && (
        <button
          onClick={handleResolve}
          disabled={actionLoading}
          className="px-4 py-2 bg-blue-600 text-white rounded text-sm font-medium hover:bg-blue-700 disabled:opacity-50"
        >
          Mark as Resolved
        </button>
      )}

      {/* Audit Log */}
      <div className="bg-white border border-gray-200 rounded-lg p-5">
        <h2 className="font-medium text-gray-800 mb-3">Audit Trail</h2>
        {audit.length === 0 ? (
          <p className="text-sm text-gray-400">No events yet.</p>
        ) : (
          <ol className="space-y-2">
            {audit.map((e) => (
              <li key={e.id} className="flex gap-3 text-sm">
                <span className="text-gray-400 w-40 shrink-0">
                  {new Date(e.created_at).toLocaleString()}
                </span>
                <span className="text-gray-500 w-32 shrink-0">{e.actor}</span>
                <span className="text-gray-700">
                  {e.action}
                  {e.from_status && e.to_status && (
                    <span className="text-gray-400">
                      {" "}
                      {e.from_status} → {e.to_status}
                    </span>
                  )}
                </span>
              </li>
            ))}
          </ol>
        )}
      </div>
    </main>
  );
}
```

**Step 2: Commit**

```
git commit -m "feat(console): ticket detail page with HITL approve/escalate/resolve"
```

---

## Task 20: Next.js Console — Eval Dashboard

**Files:**

- Create: `workspaces/support-ops-agent/apps/console/app/eval/page.tsx`

**Step 1: 写 eval/page.tsx**

```tsx
"use client";
import { useEffect, useState } from "react";
import { api } from "@/lib/api";

interface Summary {
  total_tickets_processed: number;
  hitl_rate: number;
  edit_rate: number;
  escalation_rate: number;
  avg_confidence: number;
}

export default function EvalPage() {
  const [summary, setSummary] = useState<Summary | null>(null);

  useEffect(() => {
    api.eval.summary().then(setSummary).catch(console.error);
  }, []);

  if (!summary) return <div className="p-8 text-gray-500">Loading…</div>;

  const metrics = [
    {
      label: "Total Processed",
      value: summary.total_tickets_processed,
      fmt: (v: number) => v.toString(),
    },
    {
      label: "HITL Rate",
      value: summary.hitl_rate,
      fmt: (v: number) => `${(v * 100).toFixed(1)}%`,
    },
    {
      label: "Operator Edit Rate",
      value: summary.edit_rate,
      fmt: (v: number) => `${(v * 100).toFixed(1)}%`,
    },
    {
      label: "Escalation Rate",
      value: summary.escalation_rate,
      fmt: (v: number) => `${(v * 100).toFixed(1)}%`,
    },
    {
      label: "Avg Confidence",
      value: summary.avg_confidence,
      fmt: (v: number) => `${(v * 100).toFixed(1)}%`,
    },
  ];

  return (
    <main className="p-6 max-w-4xl mx-auto">
      <h1 className="text-2xl font-semibold text-gray-900 mb-6">
        Eval Dashboard
      </h1>
      <div className="grid grid-cols-2 md:grid-cols-3 gap-4">
        {metrics.map((m) => (
          <div
            key={m.label}
            className="bg-white border border-gray-200 rounded-lg p-5"
          >
            <p className="text-xs text-gray-500 uppercase tracking-wide">
              {m.label}
            </p>
            <p className="text-3xl font-bold text-gray-900 mt-1">
              {m.fmt(m.value)}
            </p>
          </div>
        ))}
      </div>
      <p className="mt-6 text-xs text-gray-400">
        HITL Rate = tickets requiring human review / total. Edit Rate =
        operator-edited replies / total. Metrics update on page load.
      </p>
    </main>
  );
}
```

**Step 2: Commit**

```
git commit -m "feat(console): eval dashboard"
```

---

## Task 21: Docker Compose & Makefile

**Files:**

- Create: `workspaces/support-ops-agent/docker-compose.yml`
- Create: `workspaces/support-ops-agent/Makefile`
- Create: `workspaces/support-ops-agent/apps/api/Dockerfile`
- Create: `workspaces/support-ops-agent/apps/console/Dockerfile`

**Step 1: 写 apps/api/Dockerfile**

```dockerfile
FROM python:3.11-slim
WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY . .
CMD ["uvicorn", "main:app", "--host", "0.0.0.0", "--port", "8000"]
```

**Step 2: 写 apps/console/Dockerfile**

```dockerfile
FROM node:20-alpine AS builder
WORKDIR /app
COPY package*.json ./
RUN npm ci
COPY . .
RUN npm run build

FROM node:20-alpine AS runner
WORKDIR /app
ENV NODE_ENV=production
COPY --from=builder /app/.next/standalone ./
COPY --from=builder /app/.next/static ./.next/static
EXPOSE 3000
CMD ["node", "server.js"]
```

**Step 3: 写 docker-compose.yml**

```yaml
version: "3.9"

services:
  api:
    build:
      context: ./apps/api
      dockerfile: Dockerfile
    ports:
      - "8000:8000"
    env_file: .env
    environment:
      - DATABASE_URL=sqlite+aiosqlite:////data/db/app.db
      - CHROMA_PERSIST_DIR=/data/kb
      - KB_DOCS_DIR=/data/kb_docs
    volumes:
      - api_data:/data
      - ./storage/kb_docs:/data/kb_docs:ro
    healthcheck:
      test: ["CMD", "curl", "-f", "http://localhost:8000/api/v1/health"]
      interval: 30s
      timeout: 10s
      retries: 3
      start_period: 15s
    restart: unless-stopped

  console:
    build:
      context: ./apps/console
      dockerfile: Dockerfile
    ports:
      - "3000:3000"
    environment:
      - NEXT_PUBLIC_API_URL=http://api:8000
      - NEXT_PUBLIC_API_KEY=${API_KEY_OPERATOR}
    depends_on:
      api:
        condition: service_healthy
    restart: unless-stopped

volumes:
  api_data:
```

**Step 4: 写 Makefile**

```makefile
.PHONY: install dev seed test docker-up docker-down

install:
	pip install -r apps/api/requirements.txt
	cd apps/console && npm install

dev-api:
	cd apps/api && uvicorn main:app --reload --host 0.0.0.0 --port 8000

dev-console:
	cd apps/console && npm run dev

seed:
	python -m apps.eval.seed_kb

test:
	pytest tests/ -v

docker-up:
	docker compose up --build

docker-down:
	docker compose down
```

**Step 5: Commit**

```
git commit -m "feat(infra): Dockerfiles, docker-compose, Makefile"
```

---

## Task 22: README

**Files:**

- Create: `workspaces/support-ops-agent/README.md`

**Step 1: 写 README**

```markdown
# Support Ops Agent

> 内部支持团队 AI 工作台 — 自动分类、KB 检索、回复草拟、人工审批、升级流转、审计追踪、评测闭环。

## 架构
```

Ticket (REST POST)
│
▼
FastAPI (apps/api) ← REST, auth, audit middleware
│
├── LangGraph Pipeline (apps/agent)
│ classify → retrieve → draft → hitl_gate
│
├── SQLite + SQLAlchemy async ← tickets / audit_events / eval_runs
└── ChromaDB ← KB 文档向量检索

Next.js 15 (apps/console) ← Operator Console
├── /tickets Ticket 队列（分状态过滤，5s 轮询）
├── /tickets/[id] Ticket 详情（审批 / 编辑 / 升级 / 审计轨迹）
└── /eval 评测指标 Dashboard

```

## Ticket 状态机

```

OPEN → CLASSIFYING → PENDING_REVIEW → APPROVED → RESOLVED
↘ AUTO_DRAFT → APPROVED → RESOLVED
↘ ESCALATED

````

## 快速开始

### 1. 环境变量

```bash
cp .env.example .env
# 填写 DASHSCOPE_API_KEY, API_KEY_OPERATOR, API_KEY_ADMIN
````

### 2. 安装依赖

```bash
make install
```

### 3. 初始化 KB（导入种子文档到 ChromaDB）

```bash
make seed
```

### 4. 启动开发服务

```bash
# 终端 1
make dev-api

# 终端 2
make dev-console
```

- API: http://localhost:8000/docs
- Console: http://localhost:3000

### 5. Docker Compose（一键启动）

```bash
docker compose up --build
```

### 6. 运行测试

```bash
make test
```

## API 认证

所有 API 请求需要在 Header 中传入：

```
X-API-Key: <API_KEY_OPERATOR 或 API_KEY_ADMIN>
```

## 目录结构

```
support-ops-agent/
├── apps/
│   ├── api/        FastAPI 后端
│   ├── agent/      LangGraph pipeline
│   ├── console/    Next.js 15 Operator Console
│   └── eval/       离线评测脚本 + KB 导入
├── storage/
│   ├── db/         SQLite（Docker volume）
│   ├── kb/         ChromaDB（Docker volume）
│   └── kb_docs/    原始 KB Markdown 文件
└── tests/          pytest 单元 + 集成测试
```

```

**Step 2: Commit**

```

git commit -m "docs: README for support-ops-agent"

```

---

## 验收标准

全部实现完成后，以下场景应可正常运行：

1. `POST /api/v1/tickets/` — 创建 ticket，后台自动触发 pipeline
2. 30 秒内 `GET /api/v1/tickets/{id}` — 状态变为 `PENDING_REVIEW` 或 `AUTO_DRAFT`，含 `draft_reply`
3. Console `/tickets` — 能看到 ticket 列表，状态正确显示，5s 自动刷新
4. Console `/tickets/{id}` — 能看到草拟回复，能编辑并 Approve，能 Escalate，Audit Trail 显示完整事件序列
5. `GET /api/v1/eval/summary` — 返回 `hitl_rate`、`edit_rate`、`escalation_rate`、`avg_confidence`
6. `pytest tests/ -v` — 全部 PASS
```
