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
