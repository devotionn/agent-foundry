import importlib.util
import os
from pathlib import Path

import pytest

IMPLEMENTATION = os.getenv("LAB_IMPLEMENTATION", "starter")
if IMPLEMENTATION not in {"starter", "reference"}:
    raise RuntimeError("LAB_IMPLEMENTATION must be 'starter' or 'reference'")

PATH = Path(__file__).parents[1] / IMPLEMENTATION / "eval_contract.py"
SPEC = importlib.util.spec_from_file_location(f"unit14_{IMPLEMENTATION}", PATH)
MODULE = importlib.util.module_from_spec(SPEC)
assert SPEC and SPEC.loader
SPEC.loader.exec_module(MODULE)


def test_step0_u14_contract_imports_without_rag_services():
    """U14-S0: metric contracts remain deterministic and offline."""
    assert callable(MODULE.keyword_coverage)
    assert callable(MODULE.route_accuracy)
    assert callable(MODULE.classify_failure)


def test_step1_u14_keyword_coverage_is_normalized_and_bounded():
    assert MODULE.keyword_coverage("LangGraph uses STATE", ["langgraph", "state"]) == 1.0
    assert MODULE.keyword_coverage("only RAG", ["rag", "citation"]) == 0.5
    assert MODULE.keyword_coverage("anything", []) == 0.0
    assert MODULE.keyword_coverage("RAG", ["rag", "RAG", "  "]) == 1.0
    assert MODULE.keyword_coverage("", ["rag"]) == 0.0


def test_step2_u14_route_accuracy_handles_empty_and_mismatch():
    assert MODULE.route_accuracy([]) == 0.0
    records = [
        {"expected_route": "retrieve", "actual_route": "retrieve"},
        {"expected_route": "direct", "actual_route": "retrieve"},
    ]
    assert MODULE.route_accuracy(records) == 0.5


def test_step2_u14_route_accuracy_rejects_missing_fields():
    with pytest.raises(ValueError):
        MODULE.route_accuracy([{"expected_route": "retrieve"}])


def test_step3_u14_failure_classification_uses_pipeline_order():
    assert MODULE.classify_failure({"route_ok": False, "retrieval_ok": False, "answer_ok": False, "citations_ok": False}) == "routing"
    assert MODULE.classify_failure({"route_ok": True, "retrieval_ok": False, "answer_ok": False, "citations_ok": False}) == "retrieval"
    assert MODULE.classify_failure({"route_ok": True, "retrieval_ok": True, "answer_ok": False, "citations_ok": True}) == "generation"
    assert MODULE.classify_failure({"route_ok": True, "retrieval_ok": True, "answer_ok": True, "citations_ok": False}) == "citation"
    assert MODULE.classify_failure({"route_ok": True, "retrieval_ok": True, "answer_ok": True, "citations_ok": True}) == "none"


def test_step3_u14_failure_classification_requires_boolean_evidence():
    with pytest.raises(ValueError):
        MODULE.classify_failure({"route_ok": "yes", "retrieval_ok": True, "answer_ok": True, "citations_ok": True})
