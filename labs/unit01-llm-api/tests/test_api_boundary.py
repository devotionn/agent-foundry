import importlib.util
import os
from pathlib import Path

import pytest


IMPLEMENTATION = os.getenv("LAB_IMPLEMENTATION", "starter")
if IMPLEMENTATION not in {"starter", "reference"}:
    raise RuntimeError("LAB_IMPLEMENTATION must be 'starter' or 'reference'")

PATH = Path(__file__).parents[1] / IMPLEMENTATION / "api_boundary.py"
SPEC = importlib.util.spec_from_file_location(f"unit01_{IMPLEMENTATION}", PATH)
MODULE = importlib.util.module_from_spec(SPEC)
assert SPEC and SPEC.loader
SPEC.loader.exec_module(MODULE)


def test_step0_u01_contract_imports_without_network_or_configuration():
    """U01-S0: importing the exercise exposes three pure functions."""
    assert callable(MODULE.build_messages)
    assert callable(MODULE.extract_text)
    assert callable(MODULE.extract_usage)


def test_step1_u01_messages_preserve_roles_and_text():
    """U01-S1: message order and content are part of the API contract."""
    assert MODULE.build_messages("你是导师", "解释 API") == [
        {"role": "system", "content": "你是导师"},
        {"role": "user", "content": "解释 API"},
    ]


@pytest.mark.parametrize("system,user", [("", "hi"), ("ok", "   ")])
def test_step1_u01_messages_reject_blank_prompts(system, user):
    with pytest.raises(ValueError):
        MODULE.build_messages(system, user)


def test_step2_u01_extracts_trimmed_assistant_text():
    response = {"choices": [{"message": {"content": "  answer  "}}]}
    assert MODULE.extract_text(response) == "answer"


@pytest.mark.parametrize("response", [
    {"choices": []},
    {"choices": [{}]},
    {"choices": [{"message": {"content": None}}]},
    {"choices": [{"message": {"content": "   "}}]},
])
def test_step2_u01_missing_answer_is_a_contract_error(response):
    with pytest.raises(ValueError):
        MODULE.extract_text(response)


def test_step3_u01_normalizes_complete_usage():
    response = {
        "usage": {"prompt_tokens": 3, "completion_tokens": 2, "total_tokens": 5},
    }
    assert MODULE.extract_usage(response) == {
        "prompt_tokens": 3,
        "completion_tokens": 2,
        "total_tokens": 5,
    }


def test_step3_u01_streaming_usage_may_be_absent():
    assert MODULE.extract_usage({"choices": []}) is None


@pytest.mark.parametrize("usage", [
    {"prompt_tokens": 3, "completion_tokens": 2},
    {"prompt_tokens": -1, "completion_tokens": 2, "total_tokens": 1},
    {"prompt_tokens": True, "completion_tokens": 2, "total_tokens": 3},
])
def test_step3_u01_invalid_usage_is_a_contract_error(usage):
    with pytest.raises(ValueError):
        MODULE.extract_usage({"usage": usage})
