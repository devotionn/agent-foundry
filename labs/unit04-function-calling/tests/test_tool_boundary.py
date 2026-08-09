import importlib.util
import json
from pathlib import Path

import pytest


PATH = Path(__file__).parents[1] / "starter" / "tool_boundary.py"
SPEC = importlib.util.spec_from_file_location("unit04_starter", PATH)
MODULE = importlib.util.module_from_spec(SPEC)
assert SPEC and SPEC.loader
SPEC.loader.exec_module(MODULE)


def test_parse_arguments_accepts_object_only():
    assert MODULE.parse_arguments('{"city": "上海"}') == {"city": "上海"}
    for raw in ("[]", "null", "not-json"):
        with pytest.raises(ValueError):
            MODULE.parse_arguments(raw)


def test_unknown_tool_is_not_executed():
    result = MODULE.execute_registered_tool("delete_all", {}, {"weather": lambda city: city})
    assert result["ok"] is False
    assert result["error_type"] == "unknown_tool"


def test_tool_error_is_observable():
    def broken(**_kwargs):
        raise RuntimeError("provider timeout")

    result = MODULE.execute_registered_tool("weather", {"city": "上海"}, {"weather": broken})
    assert result["ok"] is False
    assert result["error_type"] == "tool_error"


def test_tool_message_preserves_protocol_fields():
    message = MODULE.build_tool_message("call-7", "weather", {"ok": True, "result": "晴"})
    assert message["role"] == "tool"
    assert message["tool_call_id"] == "call-7"
    assert message["name"] == "weather"
    assert json.loads(message["content"])["result"] == "晴"
