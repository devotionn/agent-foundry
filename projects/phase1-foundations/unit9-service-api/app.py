"""
Phase 1 / Unit 9 — FastAPI 入口（app.py）
==========================================
HTTP 边界层，只做三件事：
    1. 定义 Pydantic 请求 / 响应模型（API 契约）
    2. 通过 create_app() 工厂函数把 ApiAssistantService 注入路由
    3. 把路由异常映射成标准 HTTP 状态码

设计原则：
    - 不在这里写任何业务逻辑
    - create_app(service=None) 工厂函数使测试可以注入 mock service，
      不需要真实 API key，也不会在 import 阶段触发 OpenAI client 初始化
    - 模块级的 app = create_app() 仅用于生产启动
      （uvicorn app:app 或 python -m uvicorn app:app）
"""

from __future__ import annotations

from contextlib import asynccontextmanager
from typing import Any

from fastapi import FastAPI, HTTPException
from pydantic import BaseModel, Field

from service_assistant import MODEL, ApiAssistantService

# ================================================================
# API 契约模型
# ================================================================


class ChatRequest(BaseModel):
    session_id: str = Field(..., min_length=1, max_length=80, description="业务侧会话 id")
    message: str = Field(..., min_length=1, max_length=4000, description="用户消息")


class ChatResponse(BaseModel):
    session_id: str
    answer: str
    used_tools: list[str]
    trace_id: str
    has_summary: bool
    recent_message_count: int


class SessionView(BaseModel):
    session_id: str
    summary: str
    recent_messages: list[dict]
    total_turns: int
    updated_at: str


# ================================================================
# App 工厂
# ================================================================


def create_app(service: ApiAssistantService | None = None) -> FastAPI:
    """
    创建并返回 FastAPI 实例。

    参数
    ----
    service
        外部传入的 ApiAssistantService 实例。
        - 生产：不传（None），由 lifespan 事件懒创建
        - 测试：传入 mock/stub，无需真实 API key

    返回
    ----
    FastAPI
        配置好路由的 FastAPI 应用实例
    """
    _svc: list[ApiAssistantService] = []  # 用列表包装以支持 nonlocal 赋值

    # ── 存下注入的 service（若有） ───────────────────────────────────
    if service is not None:
        _svc.append(service)

    @asynccontextmanager
    async def lifespan(app: FastAPI):  # type: ignore[override]
        if not _svc:
            _svc.append(ApiAssistantService())
        yield

    fastapp = FastAPI(
        title="Phase 1 Unit 9 Agent Service",
        version="1.0.0",
        description="把手写 Agent 能力封成一个可调用的本地 API。",
        lifespan=lifespan,
    )

    def svc() -> ApiAssistantService:
        return _svc[0]

    # ── 路由 ─────────────────────────────────────────────────────────

    @fastapp.get("/health")
    def health() -> dict[str, Any]:
        return {"status": "ok", "model": MODEL}

    @fastapp.post("/chat", response_model=ChatResponse)
    def chat(payload: ChatRequest) -> ChatResponse:
        try:
            result = svc().chat(
                session_id=payload.session_id,
                user_input=payload.message,
            )
            return ChatResponse(**result)
        except Exception as exc:
            raise HTTPException(status_code=500, detail=str(exc)) from exc

    @fastapp.get("/sessions/{session_id}", response_model=SessionView)
    def get_session(session_id: str) -> SessionView:
        result = svc().get_session(session_id)
        if result is None:
            raise HTTPException(status_code=404, detail="session not found")
        return SessionView(**result)

    @fastapp.delete("/sessions/{session_id}")
    def delete_session(session_id: str) -> dict[str, Any]:
        deleted = svc().delete_session(session_id)
        if not deleted:
            raise HTTPException(status_code=404, detail="session not found")
        return {"deleted": True, "session_id": session_id}

    return fastapp


# ================================================================
# 生产入口
# ================================================================

# 仅在生产时（或直接 python app.py）才触发 OpenAI client 初始化。
# import app 时不会实例化 ApiAssistantService —— 工厂函数里 startup 事件负责。
app = create_app()
