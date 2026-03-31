"""
Unit tests for config and settings.
"""
import pytest
from config import Settings


def test_settings_defaults():
    s = Settings(dashscope_api_key="test-key")
    assert s.hitl_confidence_threshold == 0.75
    assert s.kb_retrieval_n_results == 6
    assert s.kb_grade_min_relevance == 0.4
    assert s.api_prefix == "/api/v1"
    assert s.log_level == "INFO"


def test_settings_log_level_normalised():
    s = Settings(dashscope_api_key="k", log_level="debug")
    assert s.log_level == "DEBUG"


def test_settings_invalid_log_level():
    with pytest.raises(Exception):
        Settings(dashscope_api_key="k", log_level="VERBOSE")


def test_settings_cors_origins_from_string():
    s = Settings(dashscope_api_key="k", cors_origins="http://a.com,http://b.com")
    assert s.cors_origins == ["http://a.com", "http://b.com"]


def test_settings_cors_origins_from_list():
    s = Settings(dashscope_api_key="k", cors_origins=["http://a.com"])
    assert s.cors_origins == ["http://a.com"]


def test_settings_hitl_threshold_bounds():
    with pytest.raises(Exception):
        Settings(dashscope_api_key="k", hitl_confidence_threshold=1.5)
    with pytest.raises(Exception):
        Settings(dashscope_api_key="k", hitl_confidence_threshold=-0.1)


# ── New fields (session 10: config unification) ───────────────────────────────

def test_worker_defaults():
    s = Settings(dashscope_api_key="k")
    assert s.worker_poll_interval == 5
    assert s.worker_lease_seconds == 120
    assert s.worker_heartbeat_interval == 30
    assert s.worker_job_types == ["AGENT_RUN", "INGEST"]


def test_worker_override():
    s = Settings(dashscope_api_key="k", worker_poll_interval=10, worker_lease_seconds=60)
    assert s.worker_poll_interval == 10
    assert s.worker_lease_seconds == 60


def test_worker_poll_interval_min():
    with pytest.raises(Exception):
        Settings(dashscope_api_key="k", worker_poll_interval=0)


def test_worker_lease_seconds_min():
    with pytest.raises(Exception):
        Settings(dashscope_api_key="k", worker_lease_seconds=9)


def test_worker_job_types_from_string():
    s = Settings(dashscope_api_key="k", worker_job_types="AGENT_RUN,INGEST,CUSTOM")
    assert s.worker_job_types == ["AGENT_RUN", "INGEST", "CUSTOM"]


def test_testing_flag_defaults_false():
    s = Settings(dashscope_api_key="k")
    assert s.testing is False


def test_testing_flag_from_string():
    s = Settings(dashscope_api_key="k", testing="1")
    assert s.testing is True
    s2 = Settings(dashscope_api_key="k", testing="false")
    assert s2.testing is False


def test_retrieval_defaults():
    s = Settings(dashscope_api_key="k")
    assert s.retrieval_rrf_k == 60
    assert s.retrieval_over_fetch == 3
    assert s.retrieval_rerank_enabled is True


def test_retrieval_rrf_k_bounds():
    with pytest.raises(Exception):
        Settings(dashscope_api_key="k", retrieval_rrf_k=0)


def test_retrieval_over_fetch_bounds():
    with pytest.raises(Exception):
        Settings(dashscope_api_key="k", retrieval_over_fetch=0)
