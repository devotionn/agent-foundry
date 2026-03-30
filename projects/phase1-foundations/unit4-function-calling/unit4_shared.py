"""
Unit 4 shared helpers.

These helpers keep the Function Calling contract, tool implementations,
and data validation separate from the network demo scripts.
"""

from __future__ import annotations

import json
import math
import re
from datetime import datetime
from pathlib import Path
from typing import Any, Callable

THIS_DIR = Path(__file__).resolve().parent
ROOT_DIR = THIS_DIR.parents[2]
DATA_FILE = THIS_DIR / "data" / "tool_cases.json"

WEATHER_DATA = {
    "北京": {"temp": 8, "condition": "晴", "humidity": 30},
    "上海": {"temp": 15, "condition": "多云", "humidity": 60},
    "广州": {"temp": 22, "condition": "小雨", "humidity": 80},
    "杭州": {"temp": 12, "condition": "阴", "humidity": 65},
    "成都": {"temp": 16, "condition": "多云", "humidity": 70},
}

CITY_ALIAS = {
    "beijing": "北京",
    "shanghai": "上海",
    "guangzhou": "广州",
    "hangzhou": "杭州",
    "chengdu": "成都",
}

REQUIRED_CASE_KEYS = {
    "calculator_cases",
    "weather_cases",
    "tool_arg_cases",
    "demo_questions",
    "agent_demo_questions",
    "teaching_notes",
}

REQUIRED_DEMO_KEYS = {
    "lifecycle",
    "selection",
    "parallel",
    "tool_choice",
    "forced_tool_question",
    "error_math",
    "unsupported_city",
}


def load_tool_cases(path: str | Path | None = None) -> dict[str, Any]:
    """Load and validate the Unit 4 data file."""
    data_path = Path(path) if path is not None else DATA_FILE
    payload = json.loads(data_path.read_text(encoding="utf-8"))
    return validate_tool_cases(payload)


def validate_tool_cases(payload: dict[str, Any]) -> dict[str, Any]:
    """Validate the minimum data contract used by Unit 4 code and docs."""
    missing = sorted(REQUIRED_CASE_KEYS - payload.keys())
    if missing:
        raise ValueError(f"tool_cases.json missing keys: {', '.join(missing)}")

    if len(payload["calculator_cases"]) < 2:
        raise ValueError("calculator_cases should contain at least 2 cases")
    if len(payload["weather_cases"]) < 2:
        raise ValueError("weather_cases should contain at least 2 cases")
    if len(payload["tool_arg_cases"]) < 2:
        raise ValueError("tool_arg_cases should contain at least 2 cases")
    if len(payload["agent_demo_questions"]) < 3:
        raise ValueError("agent_demo_questions should contain at least 3 demo prompts")

    demo_keys = set(payload["demo_questions"].keys())
    missing_demo_keys = sorted(REQUIRED_DEMO_KEYS - demo_keys)
    if missing_demo_keys:
        raise ValueError(f"demo_questions missing keys: {', '.join(missing_demo_keys)}")

    checklist = payload["teaching_notes"].get("production_checklist", [])
    if len(checklist) < 3:
        raise ValueError("teaching_notes.production_checklist should contain at least 3 items")

    return payload


def normalize_math_expression(expression: str) -> str:
    """Normalize common symbols into a Python-friendly math expression."""
    replacements = {
        "π": "pi",
        "蟺": "pi",
        "（": "(",
        "）": ")",
        "×": "*",
        "÷": "/",
        "·": "*",
        "^": "**",
    }
    normalized = (expression or "").strip()
    for source, target in replacements.items():
        normalized = normalized.replace(source, target)
    return normalized


def safe_load_tool_args(raw_args: str) -> dict[str, Any]:
    """Parse tool arguments defensively and return an empty dict on failure."""
    text = (raw_args or "").strip()
    if not text:
        return {}

    try:
        parsed = json.loads(text)
        return parsed if isinstance(parsed, dict) else {}
    except json.JSONDecodeError:
        match = re.search(r"\{[\s\S]*\}", text)
        if not match:
            return {}
        try:
            parsed = json.loads(match.group(0))
            return parsed if isinstance(parsed, dict) else {}
        except json.JSONDecodeError:
            return {}


def normalize_weather_city(city: str) -> str:
    """Normalize city aliases so tools and tests can use Chinese or English names."""
    text = (city or "").strip()
    return CITY_ALIAS.get(text.lower(), text)


def build_weather_payload(city: str, unit: str = "celsius") -> dict[str, Any] | None:
    """Build a structured weather payload before rendering it as text."""
    normalized_city = normalize_weather_city(city)
    if normalized_city not in WEATHER_DATA:
        return None

    data = WEATHER_DATA[normalized_city]
    temp = data["temp"]
    unit_symbol = "°C"
    if unit == "fahrenheit":
        temp = round(temp * 9 / 5 + 32, 1)
        unit_symbol = "°F"

    return {
        "city": normalized_city,
        "condition": data["condition"],
        "temp": temp,
        "humidity": data["humidity"],
        "unit_symbol": unit_symbol,
    }


def format_weather_result(city: str, unit: str = "celsius") -> str:
    """Render weather information into a stable human-readable string."""
    payload = build_weather_payload(city, unit=unit)
    normalized_city = normalize_weather_city(city)
    if payload is None:
        supported = "、".join(sorted(WEATHER_DATA))
        return f"暂无 {normalized_city} 的天气数据（支持：{supported}）"

    return (
        f"{payload['city']}：{payload['condition']}，温度 {payload['temp']}{payload['unit_symbol']}，"
        f"湿度 {payload['humidity']}%"
    )


def calculator(expression: str) -> str:
    """Safely evaluate a math expression with a restricted namespace."""
    try:
        safe_names = {k: v for k, v in math.__dict__.items() if not k.startswith("__")}
        safe_names.update({"abs": abs, "pow": pow, "round": round})
        normalized = normalize_math_expression(expression)
        result = eval(normalized, {"__builtins__": {}}, safe_names)  # noqa: S307
        if isinstance(result, float) and result == int(result):
            return str(int(result))
        if isinstance(result, float):
            return f"{result:.8g}"
        return str(result)
    except Exception as error:
        return f"计算错误: {error}"


def get_weather(city: str, unit: str = "celsius") -> str:
    """Return mock weather information in text form."""
    normalized_unit = unit if unit in {"celsius", "fahrenheit"} else "celsius"
    return format_weather_result(city, unit=normalized_unit)


def get_current_time(now_fn: Callable[[], datetime] | None = None) -> str:
    """Return the current time formatted for display."""
    current = now_fn() if now_fn is not None else datetime.now()
    return current.strftime("%Y年%m月%d日 %H:%M:%S")


def text_stats_payload(text: str) -> dict[str, int]:
    """Build structured text statistics for offline checks and tool rendering."""
    content = text or ""
    return {
        "chars": len(content),
        "words": len(content.split()),
        "lines": len(content.splitlines()) if content else 0,
    }


def text_stats(text: str) -> str:
    """Return text statistics as a JSON string."""
    return json.dumps(text_stats_payload(text), ensure_ascii=False)


TOOL_SCHEMAS = [
    {
        "type": "function",
        "function": {
            "name": "calculator",
            "description": (
                "计算数学表达式。适用于幂运算、三角函数、平方根、对数等精确计算，"
                "不要凭语言模型猜结果。"
            ),
            "parameters": {
                "type": "object",
                "properties": {
                    "expression": {
                        "type": "string",
                        "description": "Python 风格数学表达式，例如 '2**10'、'sqrt(144)'、'sin(pi/6)'",
                    }
                },
                "required": ["expression"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "get_weather",
            "description": "查询指定城市的当前天气。适用于用户询问实时天气时，不要凭印象回答。",
            "parameters": {
                "type": "object",
                "properties": {
                    "city": {"type": "string", "description": "城市名，例如 '北京' 或 'beijing'"},
                    "unit": {
                        "type": "string",
                        "enum": ["celsius", "fahrenheit"],
                        "description": "温度单位，默认 celsius",
                    },
                },
                "required": ["city"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "get_current_time",
            "description": "获取当前日期和时间。适用于用户询问现在几点、今天几号。",
            "parameters": {"type": "object", "properties": {}, "required": []},
        },
    },
    {
        "type": "function",
        "function": {
            "name": "text_stats",
            "description": "统计一段文本的字符数、单词数、行数。适用于文本分析和长度说明。",
            "parameters": {
                "type": "object",
                "properties": {
                    "text": {"type": "string", "description": "要统计的文本内容"}
                },
                "required": ["text"],
            },
        },
    },
]

TOOL_MAP = {
    "calculator": calculator,
    "get_weather": get_weather,
    "get_current_time": get_current_time,
    "text_stats": text_stats,
}


def list_tool_names(tool_schemas: list[dict[str, Any]] | None = None) -> list[str]:
    """Return all tool names in a stable order."""
    schemas = tool_schemas or TOOL_SCHEMAS
    return sorted(tool["function"]["name"] for tool in schemas)


def validate_tool_registry(
    tool_schemas: list[dict[str, Any]] | None = None,
    tool_map: dict[str, Callable[..., Any]] | None = None,
) -> dict[str, Any]:
    """Validate that every schema has a matching implementation and vice versa."""
    schemas = tool_schemas or TOOL_SCHEMAS
    mapping = tool_map or TOOL_MAP
    schema_names = {tool["function"]["name"] for tool in schemas}
    map_names = set(mapping)

    missing_implementations = sorted(schema_names - map_names)
    undocumented_tools = sorted(map_names - schema_names)
    if missing_implementations or undocumented_tools:
        raise ValueError(
            "tool registry mismatch: "
            f"missing implementations={missing_implementations}, undocumented tools={undocumented_tools}"
        )

    return {
        "tool_count": len(schema_names),
        "tool_names": sorted(schema_names),
    }


def build_tool_result_message(tool_call_id: str, result: Any) -> dict[str, str]:
    """Build the role='tool' message required by the Function Calling protocol."""
    return {
        "role": "tool",
        "tool_call_id": tool_call_id,
        "content": str(result),
    }


def summarize_tool_call(name: str, args: dict[str, Any]) -> str:
    """Render a compact one-line tool trace for logs and teaching output."""
    return f"{name}({args})"


def execute_tool(name: str, args: dict[str, Any], tool_map: dict[str, Callable[..., Any]] | None = None) -> str:
    """Dispatch a tool call and convert failures into readable tool errors."""
    mapping = tool_map or TOOL_MAP
    fn = mapping.get(name)
    if fn is None:
        available = ", ".join(sorted(mapping))
        return f"[工具错误] 未知工具：{name}（可用：{available}）"

    try:
        return str(fn(**args))
    except TypeError as error:
        return f"[工具错误] 参数不匹配：{error}"
    except Exception as error:
        return f"[工具错误] 执行失败：{type(error).__name__}: {error}"
