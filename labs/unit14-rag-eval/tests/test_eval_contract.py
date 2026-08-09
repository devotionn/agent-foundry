import importlib.util
from pathlib import Path


PATH = Path(__file__).parents[1] / "starter" / "eval_contract.py"
SPEC = importlib.util.spec_from_file_location("unit14_starter", PATH)
MODULE = importlib.util.module_from_spec(SPEC)
assert SPEC and SPEC.loader
SPEC.loader.exec_module(MODULE)


def test_keyword_coverage_is_normalized_and_bounded():
    assert MODULE.keyword_coverage("LangGraph uses STATE", ["langgraph", "state"]) == 1.0
    assert MODULE.keyword_coverage("only RAG", ["rag", "citation"]) == 0.5
    assert MODULE.keyword_coverage("anything", []) == 0.0


def test_route_accuracy_handles_empty_and_mismatch():
    assert MODULE.route_accuracy([]) == 0.0
    records = [
        {"expected_route": "retrieve", "actual_route": "retrieve"},
        {"expected_route": "direct", "actual_route": "retrieve"},
    ]
    assert MODULE.route_accuracy(records) == 0.5


def test_failure_classification_uses_pipeline_order():
    assert MODULE.classify_failure({"route_ok": False, "retrieval_ok": False, "answer_ok": False, "citations_ok": False}) == "routing"
    assert MODULE.classify_failure({"route_ok": True, "retrieval_ok": False, "answer_ok": False, "citations_ok": False}) == "retrieval"
    assert MODULE.classify_failure({"route_ok": True, "retrieval_ok": True, "answer_ok": False, "citations_ok": True}) == "generation"
    assert MODULE.classify_failure({"route_ok": True, "retrieval_ok": True, "answer_ok": True, "citations_ok": False}) == "citation"
    assert MODULE.classify_failure({"route_ok": True, "retrieval_ok": True, "answer_ok": True, "citations_ok": True}) == "none"
