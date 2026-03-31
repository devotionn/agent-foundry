"""Tests for shared scrub + telemetry utilities."""
import pytest
from packages.shared.scrub import scrub_text
from packages.shared.telemetry import LlmCallTimer, make_llm_record


class TestScrubText:
    def test_redacts_api_key_in_json(self):
        text = '{"api_key": "sk-secret123", "query": "hello"}'
        result = scrub_text(text)
        assert "sk-secret123" not in result
        assert "REDACTED" in result
        assert '"query": "hello"' in result

    def test_redacts_bearer_token(self):
        text = '"authorization": "Bearer my-token-xyz"'
        result = scrub_text(text)
        assert "my-token-xyz" not in result

    def test_passthrough_unrelated_text(self):
        text = "The capital of France is Paris."
        assert scrub_text(text) == text

    def test_extra_fields(self):
        text = '"my_custom_field": "sensitive-value"'
        result = scrub_text(text, extra_fields=["my_custom_field"])
        assert "sensitive-value" not in result
        assert "REDACTED" in result


class TestMakeLlmRecord:
    def test_returns_required_keys(self):
        rec = make_llm_record(
            node_name="plan_research",
            model_name="mock",
            prompt_version="v0",
            temperature=0.0,
            max_tokens=512,
            prompt_tokens=10,
            completion_tokens=20,
            duration_ms=42.5,
        )
        for key in ["node_name", "model_name", "prompt_version", "temperature",
                    "max_tokens", "prompt_tokens", "completion_tokens", "duration_ms"]:
            assert key in rec
        assert rec["error_type"] is None
        assert rec["node_name"] == "plan_research"
        assert rec["duration_ms"] == 42.5


class TestLlmCallTimer:
    def test_measures_duration(self):
        with LlmCallTimer() as t:
            pass
        assert t.duration_ms >= 0.0
        assert t.error_type is None

    def test_records_error_type(self):
        t = LlmCallTimer()
        try:
            with t:
                raise ValueError("oops")
        except ValueError:
            pass
        assert t.error_type == "ValueError"
