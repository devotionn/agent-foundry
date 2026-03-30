"""
Phase 1 / Unit 8 — JSONL Trace Logger。

TraceLogger 的唯一职责：把事件记录落盘。
    - 事件契约的定义在 unit8_shared.py（VALID_EVENT_TYPES / REQUIRED_EVENT_FIELDS）
    - 具体事件的业务含义由调用方（eval_runner.py）决定
    - TraceLogger 只管"校验格式 + 追加写入 JSONL"

为什么用 JSONL（每行一个 JSON 对象）而不是普通 JSON 数组？
    1. 追加写入：每次写一行，不需要读取整个文件再序列化
    2. 流式分析：可以用 grep、jq 按行过滤，不需要先 parse 整个文件
    3. 崩溃安全：即使程序中途崩溃，已写入的行仍然完整可读
    4. 简单：追加写入 + 换行，是最简单的持久化日志格式

为什么要在写入前校验事件字段（validate_trace_event）？
    如果字段名打错（requestId 而不是 request_id），数据会悄悄落盘，
    之后分析日志时字段对不上——但写入时完全没有报错，极难排查。
    "写入前校验"让这类问题立即可见。
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from unit8_shared import build_trace_record, validate_trace_event


class TraceLogger:
    """
    JSONL 事件日志记录器。

    一个 TraceLogger 实例对应一个 .jsonl 文件。
    每次调用 write() 校验 event 字段，然后追加一行。
    read_all() 可把已写入的全部事件读回来（用于分析或测试验证）。

    典型使用：
        logger = TraceLogger()
        logger.write("request_start", {"request_id": "abc123", "prompt": "..."})
        logger.write("request_ok", {"request_id": "abc123", "attempt": 1, ...})
        events = logger.read_all()  # 全部 event 列表，用于分析
    """

    def __init__(self, log_file: Path | None = None) -> None:
        default_file = Path(__file__).parent / "logs" / "trace.jsonl"
        self.log_file = log_file or default_file
        self.log_file.parent.mkdir(parents=True, exist_ok=True)

    def write(self, event_type: str, payload: dict[str, Any]) -> None:
        """
        校验事件字段，然后把 trace record 追加写入 JSONL 文件。

        record schema：
            timestamp   — ISO 8601 时间戳（由 build_trace_record 自动添加）
            event_type  — 事件类型（VALID_EVENT_TYPES 中的一个）
            + payload 里的所有字段

        校验失败会抛 ValueError，不会写入任何内容。
        这是"快速失败"原则：与其写入损坏数据，不如立即报错。
        """
        validate_trace_event(event_type, payload)
        record = build_trace_record(event_type, payload)
        with self.log_file.open("a", encoding="utf-8") as handle:
            handle.write(json.dumps(record, ensure_ascii=False) + "\n")

    def read_all(self) -> list[dict[str, Any]]:
        """
        读取并解析全部已写入的 trace event。

        用途：
            - 运行结束后分析 retry 次数、错误分布
            - 测试中验证事件记录是否符合预期
            - 离线复盘某次运行的完整事件序列

        如果日志文件不存在，返回空列表（而不是抛异常）。
        """
        if not self.log_file.exists():
            return []
        lines = self.log_file.read_text(encoding="utf-8").splitlines()
        return [json.loads(line) for line in lines if line.strip()]
