import importlib.util
from pathlib import Path

import pytest


PATH = Path(__file__).parents[1] / "starter" / "state_machine.py"
SPEC = importlib.util.spec_from_file_location("unit11_starter", PATH)
MODULE = importlib.util.module_from_spec(SPEC)
assert SPEC and SPEC.loader
SPEC.loader.exec_module(MODULE)


def test_route_uses_structured_tool_calls():
    state = {"messages": [], "tool_calls": [{"name": "weather"}], "round_count": 1, "error": None}
    assert MODULE.route_after_model(state) == "tools"
    state["tool_calls"] = []
    assert MODULE.route_after_model(state) == "end"


def test_error_and_max_rounds_terminate():
    assert MODULE.route_after_model({"messages": [], "tool_calls": [], "round_count": 1, "error": "bad"}) == "error"
    assert MODULE.route_after_model({"messages": [], "tool_calls": [{}], "round_count": 4, "error": None}) == "error"


def test_reducer_is_immutable():
    left = [{"role": "user", "content": "hi"}]
    right = [{"role": "assistant", "content": "hello"}]
    merged = MODULE.append_messages(left, right)
    assert len(merged) == 2
    assert left == [{"role": "user", "content": "hi"}]
    assert right == [{"role": "assistant", "content": "hello"}]


def test_state_contract_rejects_wrong_types():
    MODULE.validate_state({"messages": [], "round_count": 0, "error": None})
    with pytest.raises(ValueError):
        MODULE.validate_state({"messages": "oops", "round_count": -1, "error": None})
