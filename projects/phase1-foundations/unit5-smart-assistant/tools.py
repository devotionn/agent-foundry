"""
Unit 5 tool layer.

This module keeps tool implementations, registry validation, and schema
metadata in one place so the assistant runtime can stay focused on the
message loop.
"""

from __future__ import annotations

import json
import math
import random
from datetime import datetime
from pathlib import Path
from typing import Any, Callable

try:
    from unit5_shared import preview_text
except ModuleNotFoundError:
    import sys

    sys.path.insert(0, str(Path(__file__).resolve().parent))
    from unit5_shared import preview_text

DATA_DIR = Path(__file__).resolve().parent / "data"
NOTES_DIR = DATA_DIR / "notes"
QUOTES_FILE = DATA_DIR / "quotes.json"
NOTES_DIR.mkdir(parents=True, exist_ok=True)

WEATHER_DATA = {
    "北京": {"temp": 8, "feel": 4, "condition": "晴", "humidity": 28, "wind": "北风 3 级", "aqi": 45},
    "上海": {"temp": 14, "feel": 11, "condition": "多云", "humidity": 62, "wind": "东风 2 级", "aqi": 68},
    "广州": {"temp": 23, "feel": 21, "condition": "小雨", "humidity": 82, "wind": "南风 2 级", "aqi": 35},
    "深圳": {"temp": 24, "feel": 22, "condition": "晴", "humidity": 55, "wind": "东南风 3 级", "aqi": 30},
    "杭州": {"temp": 12, "feel": 9, "condition": "阴", "humidity": 68, "wind": "东北风 2 级", "aqi": 52},
    "成都": {"temp": 16, "feel": 13, "condition": "多云", "humidity": 72, "wind": "微风", "aqi": 88},
    "西安": {"temp": 10, "feel": 6, "condition": "轻雾", "humidity": 45, "wind": "西风 2 级", "aqi": 156},
    "武汉": {"temp": 13, "feel": 10, "condition": "多云", "humidity": 65, "wind": "东风 2 级", "aqi": 75},
    "南京": {"temp": 11, "feel": 8, "condition": "晴", "humidity": 55, "wind": "北风 3 级", "aqi": 60},
    "重庆": {"temp": 17, "feel": 14, "condition": "阴", "humidity": 78, "wind": "微风", "aqi": 70},
    "天津": {"temp": 7, "feel": 3, "condition": "晴", "humidity": 30, "wind": "北风 4 级", "aqi": 55},
    "苏州": {"temp": 13, "feel": 10, "condition": "多云", "humidity": 60, "wind": "东北风 2 级", "aqi": 58},
    "郑州": {"temp": 9, "feel": 5, "condition": "多云", "humidity": 40, "wind": "西北风 3 级", "aqi": 90},
    "长沙": {"temp": 15, "feel": 12, "condition": "小雨", "humidity": 75, "wind": "东风 2 级", "aqi": 48},
    "沈阳": {"temp": 2, "feel": -3, "condition": "晴", "humidity": 25, "wind": "北风 4 级", "aqi": 42},
    "哈尔滨": {"temp": -5, "feel": -11, "condition": "多云", "humidity": 55, "wind": "西北风 4 级", "aqi": 38},
    "昆明": {"temp": 19, "feel": 17, "condition": "晴", "humidity": 42, "wind": "微风", "aqi": 20},
    "乌鲁木齐": {"temp": -8, "feel": -15, "condition": "晴", "humidity": 35, "wind": "北风 5 级", "aqi": 25},
}

CITY_ALIAS = {
    "beijing": "北京",
    "shanghai": "上海",
    "guangzhou": "广州",
    "shenzhen": "深圳",
    "hangzhou": "杭州",
    "chengdu": "成都",
    "xian": "西安",
    "xi'an": "西安",
    "wuhan": "武汉",
    "nanjing": "南京",
    "chongqing": "重庆",
    "tianjin": "天津",
    "suzhou": "苏州",
    "zhengzhou": "郑州",
    "changsha": "长沙",
    "shenyang": "沈阳",
    "harbin": "哈尔滨",
    "kunming": "昆明",
    "urumqi": "乌鲁木齐",
    "bj": "北京",
    "sh": "上海",
    "gz": "广州",
    "sz": "深圳",
    "hz": "杭州",
    "cd": "成都",
    "wh": "武汉",
    "nj": "南京",
    "cq": "重庆",
}

AQI_LABELS = [
    (50, "优"),
    (100, "良"),
    (150, "轻度污染"),
    (200, "中度污染"),
    (300, "重度污染"),
    (999, "严重污染"),
]

SEARCH_DB = {
    "python": [
        {"title": "Python 官方文档", "url": "https://docs.python.org/3/", "snippet": "Python 语言、标准库、asyncio 与 packaging 的权威资料。"},
        {"title": "PyPI", "url": "https://pypi.org", "snippet": "Python 包索引，适合查找第三方库与版本信息。"},
        {"title": "Real Python", "url": "https://realpython.com", "snippet": "大量面向实践的 Python 教程与项目示例。"},
    ],
    "langchain": [
        {"title": "LangChain Docs", "url": "https://docs.langchain.com", "snippet": "Chain、Tool、Agent、RAG 等核心能力的官方文档。"},
        {"title": "LangChain Python Tutorials", "url": "https://python.langchain.com/docs/tutorials/", "snippet": "从 quickstart 到 RAG/Agent 的分步教程。"},
    ],
    "langgraph": [
        {"title": "LangGraph Docs", "url": "https://langchain-ai.github.io/langgraph/", "snippet": "StateGraph、checkpoint、多 Agent 协作等核心概念。"},
        {"title": "LangGraph Tutorials", "url": "https://langchain-ai.github.io/langgraph/tutorials/", "snippet": "ReAct Agent、工作流与人类介入示例。"},
    ],
    "rag": [
        {"title": "RAG 原始论文", "url": "https://arxiv.org/abs/2005.11401", "snippet": "Lewis 等人在 2020 年提出的 Retrieval-Augmented Generation。"},
        {"title": "Advanced RAG Techniques", "url": "https://towardsdatascience.com/advanced-rag-techniques", "snippet": "覆盖 Hybrid Search、Re-ranking、Self-RAG 等高级技巧。"},
    ],
    "agent": [
        {"title": "LLM Agents Survey", "url": "https://arxiv.org/abs/2308.11432", "snippet": "系统综述规划、记忆、工具使用等 Agent 核心能力。"},
        {"title": "ReAct", "url": "https://arxiv.org/abs/2210.03629", "snippet": "Reasoning + Acting 的代表性 Agent 论文。"},
    ],
    "openai": [
        {"title": "OpenAI API Docs", "url": "https://platform.openai.com/docs", "snippet": "Chat Completions、Responses、Embeddings 等官方文档。"},
        {"title": "OpenAI Cookbook", "url": "https://cookbook.openai.com", "snippet": "函数调用、RAG、结构化输出等最佳实践。"},
    ],
}

UNIT_GROUPS = {
    "length": {"pm": 1e-12, "nm": 1e-9, "um": 1e-6, "μm": 1e-6, "mm": 1e-3, "cm": 1e-2, "dm": 1e-1, "m": 1.0, "km": 1e3, "in": 0.0254, "inch": 0.0254, "ft": 0.3048, "yd": 0.9144, "mile": 1609.344, "mi": 1609.344, "nmi": 1852.0},
    "weight": {"ug": 1e-6, "μg": 1e-6, "mg": 1e-3, "g": 1.0, "kg": 1e3, "t": 1e6, "oz": 28.349523125, "lb": 453.59237, "lbs": 453.59237, "斤": 500.0, "两": 50.0},
    "time": {"ns": 1e-9, "us": 1e-6, "μs": 1e-6, "ms": 1e-3, "s": 1.0, "sec": 1.0, "min": 60.0, "h": 3600.0, "hr": 3600.0, "day": 86400.0, "week": 604800.0, "month": 2629800.0, "year": 31557600.0},
    "speed": {"m/s": 1.0, "km/h": 1 / 3.6, "mph": 0.44704, "knot": 0.514444, "kn": 0.514444, "mach": 340.29},
    "data": {"bit": 0.125, "b": 0.125, "B": 1.0, "byte": 1.0, "KB": 1024.0, "MB": 1024.0**2, "GB": 1024.0**3, "TB": 1024.0**4, "PB": 1024.0**5, "KiB": 1024.0, "MiB": 1024.0**2, "GiB": 1024.0**3, "TiB": 1024.0**4},
    "area": {"mm²": 1e-6, "cm²": 1e-4, "m²": 1.0, "km²": 1e6, "ha": 1e4, "acre": 4046.8564224, "亩": 666.6667},
    "energy": {"J": 1.0, "kJ": 1e3, "cal": 4.184, "kcal": 4184.0, "Wh": 3600.0, "kWh": 3.6e6, "eV": 1.602176634e-19, "BTU": 1055.06},
}

UNIT_MAP = {alias: (group, factor) for group, units in UNIT_GROUPS.items() for alias, factor in units.items()}

TEMPERATURE_ALIASES = {"c": "C", "°c": "C", "celsius": "C", "摄氏": "C", "摄氏度": "C", "f": "F", "°f": "F", "fahrenheit": "F", "华氏": "F", "华氏度": "F", "k": "K", "kelvin": "K", "开": "K", "开尔文": "K", "开氏度": "K"}


def normalize_math_expression(expression: str) -> str:
    replacements = {"π": "pi", "（": "(", "）": ")", "×": "*", "÷": "/", "·": "*", "^": "**"}
    normalized = (expression or "").strip()
    for source, target in replacements.items():
        normalized = normalized.replace(source, target)
    return normalized


def calculator(expression: str) -> str:
    try:
        namespace = {key: value for key, value in math.__dict__.items() if not key.startswith("_")}
        namespace.update({"abs": abs, "round": round, "min": min, "max": max, "pow": pow, "sum": sum})
        result = eval(normalize_math_expression(expression), {"__builtins__": {}}, namespace)  # noqa: S307
        if isinstance(result, float) and result == int(result):
            return str(int(result))
        if isinstance(result, float):
            return f"{result:.8g}"
        return str(result)
    except ZeroDivisionError:
        return "错误：除数不能为 0"
    except Exception as exc:
        return f"计算失败：{type(exc).__name__}: {exc}"


def resolve_weather_city(city: str) -> str:
    text = (city or "").strip()
    return CITY_ALIAS.get(text.lower().replace(" ", ""), text)


def build_weather_payload(city: str, unit: str = "celsius") -> dict[str, Any] | None:
    normalized_city = resolve_weather_city(city)
    if normalized_city not in WEATHER_DATA:
        return None
    payload = dict(WEATHER_DATA[normalized_city])
    symbol = "°C"
    if unit == "fahrenheit":
        payload["temp"] = round(payload["temp"] * 9 / 5 + 32, 1)
        payload["feel"] = round(payload["feel"] * 9 / 5 + 32, 1)
        symbol = "°F"
    payload.update({"city": normalized_city, "temp_symbol": symbol, "aqi_label": next(label for threshold, label in AQI_LABELS if payload["aqi"] <= threshold)})
    return payload


def get_weather(city: str, unit: str = "celsius") -> str:
    payload = build_weather_payload(city, unit=unit)
    if payload is None:
        supported = "、".join(sorted(WEATHER_DATA))
        return f"暂无「{city}」的天气数据。支持城市：{supported}"
    return (
        f"{payload['city']} | {payload['condition']}\n"
        f"温度 {payload['temp']}{payload['temp_symbol']}（体感 {payload['feel']}{payload['temp_symbol']}）\n"
        f"湿度 {payload['humidity']}% | 风力 {payload['wind']}\n"
        f"AQI {payload['aqi']}（{payload['aqi_label']}）"
    )


def get_datetime(format_type: str = "full", now_fn: Callable[[], datetime] | None = None) -> str:
    current = now_fn() if now_fn is not None else datetime.now()
    weekday = ["星期一", "星期二", "星期三", "星期四", "星期五", "星期六", "星期日"][current.weekday()]
    date_text = current.strftime("%Y年%m月%d日")
    time_text = current.strftime("%H:%M:%S")
    if format_type == "date":
        return f"{date_text} {weekday}"
    if format_type == "time":
        return time_text
    if format_type == "unix":
        return str(int(current.timestamp()))
    return f"{date_text} {weekday}\n{time_text} CST (UTC+8)\n今年第 {current.isocalendar()[1]} 周"


def web_search(query: str, num_results: int = 3) -> str:
    lowered = (query or "").lower()
    results = None
    for key, value in SEARCH_DB.items():
        if key in lowered or lowered in key:
            results = value
            break
    if results is None:
        safe_query = (query or "未知主题").replace(" ", "+")
        results = [{"title": f"关于「{query}」的搜索建议", "url": f"https://www.google.com/search?q={safe_query}", "snippet": "未命中内置样例，建议优先查阅官方文档或权威教程。"}]
    limited = results[: max(1, min(int(num_results), 5))]
    blocks = []
    for idx, item in enumerate(limited, start=1):
        blocks.append(f"{idx}. {item['title']}")
        blocks.append(f"   {item['url']}")
        blocks.append(f"   {item['snippet']}")
    return "\n".join(blocks)


def normalize_temperature_unit(unit: str) -> str:
    return TEMPERATURE_ALIASES.get((unit or "").strip().lower(), (unit or "").strip().upper())


def convert_temperature(value: float, from_unit: str, to_unit: str) -> str:
    src = normalize_temperature_unit(from_unit)
    dst = normalize_temperature_unit(to_unit)
    if src == "C":
        celsius = value
    elif src == "F":
        celsius = (value - 32) * 5 / 9
    elif src == "K":
        celsius = value - 273.15
    else:
        return f"未知温度单位：{from_unit}"
    if dst == "C":
        result = celsius
    elif dst == "F":
        result = celsius * 9 / 5 + 32
    elif dst == "K":
        result = celsius + 273.15
    else:
        return f"未知温度单位：{to_unit}"
    return f"{value:g} {from_unit} = {round(result, 4)} {to_unit}"


def unit_convert(value: float, from_unit: str, to_unit: str) -> str:
    source = (from_unit or "").strip()
    target = (to_unit or "").strip()
    if normalize_temperature_unit(source) in {"C", "F", "K"} or normalize_temperature_unit(target) in {"C", "F", "K"}:
        return convert_temperature(value, source, target)
    source_data = UNIT_MAP.get(source) or UNIT_MAP.get(source.lower())
    target_data = UNIT_MAP.get(target) or UNIT_MAP.get(target.lower())
    if source_data is None:
        return f"未知单位：{source}"
    if target_data is None:
        return f"未知单位：{target}"
    if source_data[0] != target_data[0]:
        return f"单位类型不兼容：{source}（{source_data[0]}）无法转换为 {target}（{target_data[0]}）"
    result = value * source_data[1] / target_data[1]
    if result == 0:
        rendered = "0"
    elif abs(result) >= 1e9 or abs(result) < 1e-4:
        rendered = f"{result:.4e}"
    elif result == int(result):
        rendered = f"{int(result):,}"
    else:
        rendered = f"{result:.8g}"
    return f"{value:g} {source} = {rendered} {target}"


def _safe_filename(title: str) -> str:
    text = "".join(char for char in (title or "") if char.isalnum() or char in " _-()（）[]【】·、，。")
    text = text.strip().replace(" ", "_")
    if not text:
        text = f"note_{datetime.now().strftime('%Y%m%d_%H%M%S')}"
    return text[:80]


def _note_candidates(title: str) -> list[Path]:
    keyword = (title or "").strip().lower()
    return [path for path in sorted(NOTES_DIR.glob("*.md")) if keyword and keyword in path.stem.lower()]


def note_write(title: str, content: str) -> str:
    filename = _safe_filename(title) + ".md"
    path = NOTES_DIR / filename
    timestamp = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    if path.exists():
        original = path.read_text(encoding="utf-8")
        body = original.rstrip() + f"\n\n---\n\n> 更新于：{timestamp}\n\n{content}\n"
        action = "已更新"
    else:
        body = f"# {title}\n\n> 创建于：{timestamp}\n\n{content}\n"
        action = "已创建"
    path.write_text(body, encoding="utf-8")
    return f"笔记{action}：{filename}（路径：{path}）"


def note_read(title: str) -> str:
    exact_path = NOTES_DIR / (_safe_filename(title) + ".md")
    if exact_path.exists():
        return exact_path.read_text(encoding="utf-8")
    matches = _note_candidates(title)
    if len(matches) == 1:
        return matches[0].read_text(encoding="utf-8")
    if len(matches) > 1:
        names = "、".join(path.stem for path in matches)
        return f"找到 {len(matches)} 条匹配笔记：{names}\n请提供更精确的标题。"
    all_notes = [path.stem for path in sorted(NOTES_DIR.glob("*.md"))]
    if all_notes:
        return f"未找到笔记「{title}」。现有笔记：{'、'.join(all_notes[:8])}"
    return "当前还没有任何笔记。"


def note_list() -> str:
    notes = sorted(NOTES_DIR.glob("*.md"))
    if not notes:
        return "当前没有任何笔记。"
    lines = [f"共 {len(notes)} 条笔记："]
    for index, path in enumerate(notes, start=1):
        stat = path.stat()
        size = f"{stat.st_size}B" if stat.st_size < 1024 else f"{stat.st_size / 1024:.1f}KB"
        mtime = datetime.fromtimestamp(stat.st_mtime).strftime("%m-%d %H:%M")
        lines.append(f"{index:02d}. {path.stem} [{size}, {mtime}]")
    return "\n".join(lines)


def note_delete(title: str) -> str:
    target = NOTES_DIR / (_safe_filename(title) + ".md")
    if not target.exists():
        matches = _note_candidates(title)
        if len(matches) == 1:
            target = matches[0]
        else:
            return f"未找到笔记「{title}」，无法删除。"
    backup = NOTES_DIR / f"{target.stem}_bak_{datetime.now().strftime('%m%d_%H%M%S')}.bak"
    target.rename(backup)
    return f"已删除笔记「{target.stem}」，备份文件：{backup.name}"


def load_quotes_catalog(path: str | Path | None = None) -> dict[str, Any]:
    file_path = Path(path) if path is not None else QUOTES_FILE
    payload = json.loads(file_path.read_text(encoding="utf-8"))
    if not payload.get("quotes"):
        raise ValueError("quotes.json does not contain any quotes")
    return payload


def random_quote(category: str = "all") -> str:
    try:
        payload = load_quotes_catalog()
    except Exception as exc:
        return f"名言库读取失败：{exc}"
    quotes = payload["quotes"]
    if category != "all":
        pool = [quote for quote in quotes if quote.get("category", "").lower() == category.lower()]
        if not pool:
            categories = sorted({quote.get("category", "") for quote in quotes if quote.get("category")})
            return f"没有「{category}」分类的名言。可用分类：{', '.join(categories)}"
    else:
        pool = quotes
    picked = random.choice(pool)
    lines = [f"「{picked['text']}」", f"  —— {picked['author']}"]
    if picked.get("source"):
        lines.append(f"  （{picked['source']}）")
    if picked.get("translation") and all(ord(char) < 128 for char in picked.get("text", "")):
        lines.append(f"\n  中：{picked['translation']}")
    return "\n".join(lines)


TOOL_SCHEMAS = [
    {"type": "function", "function": {"name": "calculator", "description": "精确计算数学表达式，支持常见 math 函数。", "parameters": {"type": "object", "properties": {"expression": {"type": "string", "description": "如 '2**10'、'sqrt(2)'、'sin(pi/6)'"}}, "required": ["expression"]}}},
    {"type": "function", "function": {"name": "get_weather", "description": "查询支持城市的天气、体感、风力和 AQI。", "parameters": {"type": "object", "properties": {"city": {"type": "string", "description": "城市名，可中英混输"}, "unit": {"type": "string", "enum": ["celsius", "fahrenheit"]}}, "required": ["city"]}}},
    {"type": "function", "function": {"name": "get_datetime", "description": "获取当前日期、时间或 Unix 时间戳。", "parameters": {"type": "object", "properties": {"format_type": {"type": "string", "enum": ["full", "date", "time", "unix"]}}, "required": []}}},
    {"type": "function", "function": {"name": "web_search", "description": "检索技术资料与学习资源，返回格式化结果列表。", "parameters": {"type": "object", "properties": {"query": {"type": "string", "description": "搜索主题"}, "num_results": {"type": "integer", "description": "返回数量，1 到 5"}}, "required": ["query"]}}},
    {"type": "function", "function": {"name": "unit_convert", "description": "进行长度、重量、时间、速度、数据、面积、能量和温度换算。", "parameters": {"type": "object", "properties": {"value": {"type": "number", "description": "待转换数值"}, "from_unit": {"type": "string", "description": "源单位"}, "to_unit": {"type": "string", "description": "目标单位"}}, "required": ["value", "from_unit", "to_unit"]}}},
    {"type": "function", "function": {"name": "note_write", "description": "把内容保存为本地 Markdown 笔记。", "parameters": {"type": "object", "properties": {"title": {"type": "string", "description": "笔记标题"}, "content": {"type": "string", "description": "笔记正文"}}, "required": ["title", "content"]}}},
    {"type": "function", "function": {"name": "note_read", "description": "读取指定笔记，支持模糊匹配。", "parameters": {"type": "object", "properties": {"title": {"type": "string", "description": "标题或关键字"}}, "required": ["title"]}}},
    {"type": "function", "function": {"name": "note_list", "description": "列出当前所有笔记。", "parameters": {"type": "object", "properties": {}, "required": []}}},
    {"type": "function", "function": {"name": "note_delete", "description": "删除指定笔记，实际会保留 .bak 备份。", "parameters": {"type": "object", "properties": {"title": {"type": "string", "description": "笔记标题"}}, "required": ["title"]}}},
    {"type": "function", "function": {"name": "random_quote", "description": "随机返回一条名言，可按分类过滤。", "parameters": {"type": "object", "properties": {"category": {"type": "string", "enum": ["all", "programming", "ai", "learning", "success", "philosophy", "persistence"]}}, "required": []}}},
]

TOOL_REGISTRY: dict[str, Callable[..., str]] = {"calculator": calculator, "get_weather": get_weather, "get_datetime": get_datetime, "web_search": web_search, "unit_convert": unit_convert, "note_write": note_write, "note_read": note_read, "note_list": note_list, "note_delete": note_delete, "random_quote": random_quote}


def validate_tool_registry() -> None:
    schema_names = {item["function"]["name"] for item in TOOL_SCHEMAS}
    registry_names = set(TOOL_REGISTRY)
    if schema_names != registry_names:
        missing_in_registry = sorted(schema_names - registry_names)
        missing_in_schemas = sorted(registry_names - schema_names)
        raise ValueError(f"tool registry mismatch: missing_in_registry={missing_in_registry}, missing_in_schemas={missing_in_schemas}")


validate_tool_registry()


def execute_tool(name: str, args: dict[str, Any]) -> str:
    tool = TOOL_REGISTRY.get(name)
    if tool is None:
        available = ", ".join(sorted(TOOL_REGISTRY))
        return f"[工具错误] 未知工具：{name}。可用工具：{available}"
    try:
        return str(tool(**args))
    except TypeError as exc:
        return f"[参数错误] {name}: {exc}"
    except Exception as exc:
        return f"[执行失败] {name}: {type(exc).__name__}: {exc}"


def list_tools() -> str:
    lines = [f"可用工具（共 {len(TOOL_SCHEMAS)} 个）："]
    for item in TOOL_SCHEMAS:
        function = item["function"]
        required = function["parameters"].get("required", [])
        signature = f"{function['name']}({', '.join(required)})" if required else f"{function['name']}()"
        lines.append(f"- {signature}")
        lines.append(f"  {preview_text(function['description'], limit=48)}")
    return "\n".join(lines)
