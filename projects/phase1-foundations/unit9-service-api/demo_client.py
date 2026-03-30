"""
Phase 1 / Unit 9 — Demo Client（demo_client.py）
=================================================
本地演示脚本：启动服务后运行这个脚本观察 API 的完整交互流程。

使用方法：
    # 先在另一个终端启动 FastAPI：
    uvicorn app:app --host 127.0.0.1 --port 8100

    # 然后运行 demo：
    python demo_client.py

脚本会依次演示：
    1. GET /health        — 服务健康检查
    2. POST /chat ×3      — 同一 session 下的多轮对话（包含工具调用）
    3. GET /sessions/{id} — 查看 session 状态
    4. DELETE /sessions/{id} — 删除 session
    5. GET /sessions/{id} — 确认已 404
"""

from __future__ import annotations

import json
import sys

import httpx

BASE = "http://127.0.0.1:8100"
SESSION_ID = "demo-client-001"
TIMEOUT = 30.0


def _print_sep(title: str) -> None:
    print(f"\n{'─' * 60}")
    print(f"  {title}")
    print("─" * 60)


def _dump(resp: httpx.Response) -> None:
    print(f"Status : {resp.status_code}")
    try:
        data = resp.json()
        print(json.dumps(data, ensure_ascii=False, indent=2))
    except Exception:
        print(resp.text)


def step_health(client: httpx.Client) -> None:
    _print_sep("1/5  GET /health")
    resp = client.get(f"{BASE}/health", timeout=TIMEOUT)
    _dump(resp)


def step_chat(client: httpx.Client) -> None:
    messages = [
        "你好，我是测试用户。",
        "帮我计算 2 ** 10 是多少？",
        "好的，现在几点了？",
    ]
    for i, msg in enumerate(messages, 1):
        _print_sep(f"2/5  POST /chat  (第 {i} 轮)")
        print(f"User: {msg}")
        resp = client.post(
            f"{BASE}/chat",
            json={"session_id": SESSION_ID, "message": msg},
            timeout=TIMEOUT,
        )
        _dump(resp)


def step_get_session(client: httpx.Client) -> None:
    _print_sep("3/5  GET /sessions/{session_id}")
    resp = client.get(f"{BASE}/sessions/{SESSION_ID}", timeout=TIMEOUT)
    _dump(resp)


def step_delete_session(client: httpx.Client) -> None:
    _print_sep("4/5  DELETE /sessions/{session_id}")
    resp = client.delete(f"{BASE}/sessions/{SESSION_ID}", timeout=TIMEOUT)
    _dump(resp)


def step_confirm_deleted(client: httpx.Client) -> None:
    _print_sep("5/5  GET /sessions/{session_id}  (应得 404)")
    resp = client.get(f"{BASE}/sessions/{SESSION_ID}", timeout=TIMEOUT)
    _dump(resp)
    if resp.status_code == 404:
        print("\n✓ session 已成功删除，正确返回 404")
    else:
        print(f"\n✗ 意外状态码: {resp.status_code}")


def main() -> None:
    print(f"\n=== Unit 9 Demo Client ===")
    print(f"Target: {BASE}")
    print(f"Session: {SESSION_ID}")

    # 检查服务是否在线
    try:
        httpx.get(f"{BASE}/health", timeout=3.0)
    except httpx.ConnectError:
        print(f"\n[ERROR] 无法连接 {BASE}")
        print("请先运行: uvicorn app:app --host 127.0.0.1 --port 8100")
        sys.exit(1)

    with httpx.Client() as client:
        step_health(client)
        step_chat(client)
        step_get_session(client)
        step_delete_session(client)
        step_confirm_deleted(client)

    print("\n=== Demo 完成 ===\n")


if __name__ == "__main__":
    main()
