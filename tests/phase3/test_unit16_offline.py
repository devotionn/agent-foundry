import importlib.util
import sys
from pathlib import Path


ROOT = Path(__file__).resolve().parents[2]
PATH = ROOT / "projects" / "phase3-landing" / "unit16-interview" / "interview_prep.py"
SPEC = importlib.util.spec_from_file_location("unit16_interview_prep", PATH)
MODULE = importlib.util.module_from_spec(SPEC)
assert SPEC and SPEC.loader
sys.modules[SPEC.name] = MODULE
SPEC.loader.exec_module(MODULE)


def test_unit16_import_is_offline_and_exposes_practice_boundaries():
    assert callable(MODULE.make_live_llm)
    assert callable(MODULE.build_star_story)
    assert callable(MODULE.score_answer_evidence)
    assert MODULE.INTERVIEW_QUESTIONS


def test_star_story_makes_each_evidence_role_explicit():
    story = MODULE.build_star_story(
        situation="retrieval quality was unstable",
        task="find the first failure boundary",
        actions=["built a fixed evaluation set", "changed chunk size"],
        result="recall improved from 0.60 to 0.80 on 20 questions",
    )
    assert "S — retrieval quality was unstable" in story
    assert "A — built a fixed evaluation set; changed chunk size" in story
    assert "R — recall improved from 0.60 to 0.80 on 20 questions" in story


def test_evidence_score_is_a_limited_keyword_check():
    assert MODULE.score_answer_evidence("I measured retrieval recall", ["retrieval", "citation"]) == 0.5
    assert MODULE.score_answer_evidence("anything", []) == 0.0


def test_question_bank_can_be_rendered_without_an_api_key():
    rendered = MODULE.render_question_bank()
    assert rendered.startswith("# AI 工程师面试题库")
    assert "## LangGraph" in rendered
