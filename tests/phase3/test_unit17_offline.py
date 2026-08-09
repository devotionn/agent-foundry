import importlib.util
from pathlib import Path
from types import SimpleNamespace

import pytest


ROOT = Path(__file__).resolve().parents[2]
PATH = ROOT / "projects" / "phase3-landing" / "unit17-advanced" / "advanced_topics.py"
SPEC = importlib.util.spec_from_file_location("unit17_advanced", PATH)
MODULE = importlib.util.module_from_spec(SPEC)
assert SPEC and SPEC.loader
import sys
sys.modules[SPEC.name] = MODULE
SPEC.loader.exec_module(MODULE)


REAL_PATH = ROOT / "projects" / "phase3-landing" / "unit17-advanced" / "advanced_topics_real.py"
REAL_SPEC = importlib.util.spec_from_file_location("unit17_advanced_real", REAL_PATH)
REAL_MODULE = importlib.util.module_from_spec(REAL_SPEC)
assert REAL_SPEC and REAL_SPEC.loader
sys.modules[REAL_SPEC.name] = REAL_MODULE
REAL_SPEC.loader.exec_module(REAL_MODULE)


def test_safe_calculator_allows_arithmetic_only():
    assert MODULE.safe_calculate("(12 + 8) / 4") == 5.0
    with pytest.raises(ValueError):
        MODULE.safe_calculate("__import__('os').getcwd()")


def test_catalog_has_allow_list_and_stable_errors():
    catalog = MODULE.TeachingToolCatalog()
    catalog.register(MODULE.ToolDefinition("calculate", "safe arithmetic", MODULE.safe_calculate))
    assert catalog.call_tool("calculate", {"expression": "2 ** 8"}) == {"ok": True, "result": 256.0}
    assert catalog.call_tool("missing", {})["error_type"] == "unknown_tool"


def test_offline_workflow_produces_reviewable_state():
    state = MODULE.run_offline_workflow("Build a cited assistant")
    assert state.requirements
    assert state.architecture
    assert state.risks


def test_adr_requires_evidence_and_compared_decision():
    good = MODULE.DecisionOption("A", ("benchmark",), ("migration",), "measure p95")
    bad = MODULE.DecisionOption("B", (), ("cost",), "measure cost")
    with pytest.raises(ValueError):
        MODULE.build_adr("choice", "context", [good, bad], "A")

    other = MODULE.DecisionOption("B", ("prototype",), ("cost",), "measure cost")
    adr = MODULE.build_adr("choice", "context", [good, other], "A")
    assert "## Decision\nA" in adr
    assert "## Revisit when" in adr


def test_optional_graph_can_be_built_and_invoked_with_an_offline_fake():
    class FakeModel:
        def invoke(self, messages):
            assert messages
            return SimpleNamespace(content="evidence-backed draft")

    graph = REAL_MODULE.build_graph(FakeModel())
    result = graph.invoke({
        "task": "Build a cited assistant",
        "requirements": "",
        "architecture": "",
        "review": "",
        "final_report": "",
        "messages": [],
    })

    assert result["requirements"] == "evidence-backed draft"
    assert result["architecture"] == "evidence-backed draft"
    assert result["review"] == "evidence-backed draft"
    assert "# Decision draft" in result["final_report"]


def test_optional_module_import_does_not_read_dotenv(monkeypatch):
    calls = []
    monkeypatch.setattr("dotenv.load_dotenv", lambda *args, **kwargs: calls.append((args, kwargs)))
    isolated_spec = importlib.util.spec_from_file_location("unit17_import_safety", REAL_PATH)
    isolated_module = importlib.util.module_from_spec(isolated_spec)
    assert isolated_spec and isolated_spec.loader
    sys.modules[isolated_spec.name] = isolated_module
    isolated_spec.loader.exec_module(isolated_module)

    assert calls == []
