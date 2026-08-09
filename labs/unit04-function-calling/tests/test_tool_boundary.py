import importlib.util
import json
import os
from pathlib import Path

import pytest


IMPLEMENTATION = os.getenv("LAB_IMPLEMENTATION", "starter")
if IMPLEMENTATION not in {"starter", "reference"}:
    raise RuntimeError("LAB_IMPLEMENTATION must be 'starter' or 'reference'")

PATH = Path(__file__).parents[1] / IMPLEMENTATION / "tool_boundary.py"
SPEC = importlib.util.spec_from_file_location(f"unit04_{IMPLEMENTATION}", PATH)
MODULE = importlib.util.module_from_spec(SPEC)
assert SPEC and SPEC.loader
SPEC.loader.exec_module(MODULE)


def test_step0_u04_contract_imports_without_a_model_client():
    """U04-S0: the boundary is deterministic and import-safe."""
    assert callable(MODULE.parse_arguments)
    assert callable(MODULE.execute_registered_tool)
    assert callable(MODULE.build_tool_message)


def test_step1_u04_parse_arguments_accepts_object_only():
    assert MODULE.parse_arguments('{"city": "上海"}') == {"city": "上海"}
    assert MODULE.parse_arguments("{}") == {}
    for raw in ("[]", "null", '"text"', "not-json"):
        with pytest.raises(ValueError):
            MODULE.parse_arguments(raw)


def test_step2_u04_registered_tool_success_is_observable():
    result = MODULE.execute_registered_tool(
        "weather", {"city": "上海"}, {"weather": lambda city: f"{city}: 晴"}
    )
    assert result == {"ok": True, "result": "上海: 晴"}


def test_step2_u04_unknown_tool_is_not_executed():
    called = False

    def weather(city):
        nonlocal called
        called = True
        return city

    result = MODULE.execute_registered_tool("delete_all", {}, {"weather": weather})
    assert result["ok"] is False
    assert result["error_type"] == "unknown_tool"
    assert called is False


def test_step3_u04_invalid_arguments_have_a_distinct_error_type():
    result = MODULE.execute_registered_tool(
        "weather", {}, {"weather": lambda city: city}
    )
    assert result["ok"] is False
    assert result["error_type"] == "invalid_arguments"


def test_step3_u04_tool_error_is_observable():
    def broken(**_kwargs):
        raise RuntimeError("provider timeout")

    result = MODULE.execute_registered_tool("weather", {"city": "上海"}, {"weather": broken})
    assert result["ok"] is False
    assert result["error_type"] == "tool_error"


def test_step3_u04_internal_type_error_is_not_mislabeled_as_bad_arguments():
    def buggy(city):
        raise TypeError(f"internal conversion failed for {city}")

    result = MODULE.execute_registered_tool("weather", {"city": "上海"}, {"weather": buggy})
    assert result["ok"] is False
    assert result["error_type"] == "tool_error"


def test_step4_u04_tool_message_preserves_protocol_fields():
    message = MODULE.build_tool_message("call-7", "weather", {"ok": True, "result": "晴"})
    assert message["role"] == "tool"
    assert message["tool_call_id"] == "call-7"
    assert message["name"] == "weather"
    assert json.loads(message["content"])["result"] == "晴"
