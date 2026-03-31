"""Tests for Phase 4 config fields."""
import pytest
from apps.api.config import Settings


def test_settings_has_governance_fields():
    s = Settings()
    for field in [
        "store_full_prompts", "prompt_scrub_fields", "default_model_name",
        "default_temperature", "default_max_tokens",
        "eval_baseline_path", "eval_regression_threshold",
        "api_key_header", "admin_api_keys", "analyst_api_keys", "reviewer_api_keys",
        "connector_timeout_seconds", "connector_max_retries",
    ]:
        assert hasattr(s, field), f"Settings missing field: {field}"


def test_defaults_are_safe():
    s = Settings()
    # Auth disabled by default (empty keys)
    assert s.admin_api_keys == ""
    assert s.analyst_api_keys == ""
    assert s.reviewer_api_keys == ""
    # Governance off by default
    assert s.store_full_prompts is False
    # Reasonable defaults
    assert s.connector_timeout_seconds > 0
    assert 0 < s.eval_regression_threshold <= 1.0
