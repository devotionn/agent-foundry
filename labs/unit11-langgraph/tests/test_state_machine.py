import importlib.util
import os
from pathlib import Path

import pytest


IMPLEMENTATION = os.getenv("LAB_IMPLEMENTATION", "starter")
if IMPLEMENTATION not in {"starter", "reference"}:
    raise RuntimeError("LAB_IMPLEMENTATION must be 'starter' or 'reference'")

PATH = Path(__file__).parents[1] / IMPLEMENTATION / "state_machine.py"
SPEC = importlib.util.spec_from_file_location(f"unit11_{IMPLEMENTATION}", PATH)
MODULE = importlib.util.module_from_spec(SPEC)
assert SPEC and SPEC.loader
SPEC.loader.exec_module(MODULE)


def test_step0_u11_contract_imports_without_langgraph():
    """U11-S0: state reasoning can be learned as pure functions first."""
    assert callable(MODULE.validate_state)
    assert callable(MODULE.route_after_model)
    assert callable(MODULE.append_messages)


def test_step1_u11_state_contract_accepts_a_valid_state():
    MODULE.validate_state({"messages": [], "tool_calls": [], "round_count": 0, "error": None})


@pytest.mark.parametrize("state", [
    {"messages": [], "round_count": 0, "error": None},
    {"messages": [], "tool_calls": [], "round_count": 0},
    {"messages": "oops", "tool_calls": [], "round_count": 0, "error": None},
    {"messages": [], "tool_calls": [], "round_count": -1, "error": None},
    {"messages": [], "tool_calls": {}, "round_count": 0, "error": None},
    {"messages": [], "tool_calls": [], "round_count": 0, "error": 500},
])
def test_step1_u11_state_contract_rejects_wrong_types(state):
    with pytest.raises(ValueError):
        MODULE.validate_state(state)


def test_step2_u11_route_uses_structured_tool_calls():
    state = {"messages": [], "tool_calls": [{"name": "weather"}], "round_count": 1, "error": None}
    assert MODULE.route_after_model(state) == "tools"
    state["tool_calls"] = []
    assert MODULE.route_after_model(state) == "end"


def test_step2_u11_error_and_max_rounds_terminate():
    assert MODULE.route_after_model({"messages": [], "tool_calls": [], "round_count": 1, "error": "bad"}) == "error"
    assert MODULE.route_after_model({"messages": [], "tool_calls": [{}], "round_count": 4, "error": None}) == "error"


def test_step3_u11_reducer_is_immutable():
    left = [{"role": "user", "content": "hi"}]
    right = [{"role": "assistant", "content": "hello"}]
    merged = MODULE.append_messages(left, right)
    assert len(merged) == 2
    assert left == [{"role": "user", "content": "hi"}]
    assert right == [{"role": "assistant", "content": "hello"}]
    assert merged is not left
    assert merged is not right


def test_step3_u11_reducer_rejects_non_lists():
    with pytest.raises(ValueError):
        MODULE.append_messages([], {"role": "assistant"})
