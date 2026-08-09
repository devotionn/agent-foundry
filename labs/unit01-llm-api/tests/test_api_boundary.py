import importlib.util
from pathlib import Path

import pytest


PATH = Path(__file__).parents[1] / "starter" / "api_boundary.py"
SPEC = importlib.util.spec_from_file_location("unit01_starter", PATH)
MODULE = importlib.util.module_from_spec(SPEC)
assert SPEC and SPEC.loader
SPEC.loader.exec_module(MODULE)


def test_build_messages_preserves_roles_and_text():
    assert MODULE.build_messages("你是导师", "解释 API") == [
        {"role": "system", "content": "你是导师"},
        {"role": "user", "content": "解释 API"},
    ]


@pytest.mark.parametrize("system,user", [("", "hi"), ("ok", "   ")])
def test_build_messages_rejects_blank_prompts(system, user):
    with pytest.raises(ValueError):
        MODULE.build_messages(system, user)


def test_extract_text_and_usage():
    response = {
        "choices": [{"message": {"content": "  answer  "}}],
        "usage": {"prompt_tokens": 3, "completion_tokens": 2, "total_tokens": 5},
    }
    assert MODULE.extract_text(response) == "answer"
    assert MODULE.extract_usage(response) == {
        "prompt_tokens": 3,
        "completion_tokens": 2,
        "total_tokens": 5,
    }


def test_streaming_usage_may_be_absent():
    assert MODULE.extract_usage({"choices": []}) is None


def test_missing_answer_is_a_contract_error():
    with pytest.raises(ValueError):
        MODULE.extract_text({"choices": []})
