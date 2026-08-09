import importlib.util
import json
import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

ROOT = Path(__file__).resolve().parents[2]
FIXTURES = json.loads((Path(__file__).parent / "data" / "fixtures.json").read_text(encoding="utf-8"))


def load_module(name: str, relative_path: str):
    module_path = ROOT / relative_path
    sys.path.insert(0, str(module_path.parent))
    try:
        spec = importlib.util.spec_from_file_location(name, module_path)
        module = importlib.util.module_from_spec(spec)
        assert spec.loader is not None
        sys.modules[name] = module
        spec.loader.exec_module(module)
        return module
    finally:
        sys.path.pop(0)


unit6 = load_module("unit6_memory", "projects/phase1-foundations/unit6-memory-context/memory_assistant.py")
unit6_shared = load_module("unit6_shared_contract", "projects/phase1-foundations/unit6-memory-context/unit6_shared.py")
unit7 = load_module("unit7_structured", "projects/phase1-foundations/unit7-structured-output/structured_output.py")
unit8 = load_module("unit8_eval", "projects/phase1-foundations/unit8-observability-evals/eval_runner.py")
unit9 = load_module("unit9_service", "projects/phase1-foundations/unit9-service-api/service_assistant.py")
unit9_shared = load_module("unit9_shared_contract", "projects/phase1-foundations/unit9-service-api/unit9_shared.py")


class Unit6Tests(unittest.TestCase):
    def test_fallback_summary_keeps_signal(self):
        result = unit6_shared.fallback_summary(
            "已有摘要",
            [
                {"role": "user", "content": "我要做阶段1扩展"},
                {"role": "assistant", "content": "建议补记忆和评测"},
            ],
        )
        self.assertIn("已有摘要", result)
        self.assertIn("阶段1扩展", result)
        self.assertIn("记忆和评测", result)

    def test_session_store_roundtrip(self):
        with tempfile.TemporaryDirectory() as tmp_dir:
            file_path = Path(tmp_dir) / "sessions.json"
            store = unit6.SessionStore(file_path)
            state = store.get("demo")
            state.summary = "summary"
            state.recent_messages = [{"role": "user", "content": "hello"}]
            store.save()

            loaded = unit6.SessionStore(file_path)
            self.assertEqual(loaded.get("demo").summary, "summary")
            self.assertEqual(len(loaded.get("demo").recent_messages), 1)


class Unit7Tests(unittest.TestCase):
    def test_extract_json_from_markdown(self):
        raw = "```json\n{\"a\": 1}\n```"
        self.assertEqual(unit7.extract_json_object(raw), '{"a": 1}')

    def test_validate_task_plan_valid(self):
        plan = unit7.validate_task_plan(FIXTURES["task_plan_valid"])
        self.assertEqual(plan.tool_name, "get_datetime")
        self.assertEqual(plan.response_mode, "run_tool")

    def test_validate_task_plan_invalid(self):
        with self.assertRaises(ValueError):
            unit7.validate_task_plan(FIXTURES["task_plan_invalid"])


class Unit8Tests(unittest.TestCase):
    def test_judge_answer(self):
        payload = FIXTURES["judge_cases"][0]
        case = unit8.EvalCase(
            case_id=payload["case_id"],
            prompt=payload["prompt"],
            must_include=payload["must_include"],
            must_not_include=payload["must_not_include"],
            max_chars=payload["max_chars"],
        )
        good = unit8.judge_answer(case, payload["good_answer"])
        bad = unit8.judge_answer(case, payload["bad_answer"])
        self.assertTrue(good["passed"])
        self.assertFalse(bad["passed"])


class Unit9Tests(unittest.TestCase):
    def test_calculator(self):
        self.assertEqual(unit9_shared.calculator("2**10"), "1024")

    def test_datetime_shape(self):
        value = unit9_shared.get_datetime()
        self.assertRegex(value, r"^\d{4}-\d{2}-\d{2} \d{2}:\d{2}:\d{2}$")


class Unit9HttpTests(unittest.TestCase):
    """HTTP interface tests for Unit9 FastAPI endpoints (offline, no real API calls)."""

    _app_module = None  # loaded once for the whole class
    _service = None

    @classmethod
    def setUpClass(cls):
        # Ensure service_assistant is importable under its natural module name
        # so that app.py's "from service_assistant import ..." resolves correctly.
        unit9_dir = ROOT / "projects/phase1-foundations/unit9-service-api"
        if str(unit9_dir) not in sys.path:
            sys.path.insert(0, str(unit9_dir))
        if "service_assistant" not in sys.modules:
            sys.modules["service_assistant"] = unit9

        # Provide a dummy API key so OpenAI() constructor does not raise.
        os.environ.setdefault("DASHSCOPE_API_KEY", "sk-test-offline")

        app_path = unit9_dir / "app.py"
        spec = importlib.util.spec_from_file_location("unit9_app", app_path)
        module = importlib.util.module_from_spec(spec)
        sys.modules["unit9_app"] = module
        spec.loader.exec_module(module)
        cls._app_module = module
        cls._service = Mock(spec=unit9.ApiAssistantService)
        cls._service.get_session.return_value = None
        cls._service.delete_session.return_value = False

    def _client(self):
        from fastapi.testclient import TestClient
        app = self._app_module.create_app(self._service)
        return TestClient(app, raise_server_exceptions=True)

    # ── /health ──────────────────────────────────────────────────────────────

    def test_health_returns_200(self):
        resp = self._client().get("/health")
        self.assertEqual(resp.status_code, 200)

    def test_health_body_has_status_ok(self):
        body = self._client().get("/health").json()
        self.assertEqual(body["status"], "ok")

    def test_health_body_has_model(self):
        body = self._client().get("/health").json()
        self.assertIn("model", body)
        self.assertIsInstance(body["model"], str)

    # ── POST /chat ────────────────────────────────────────────────────────────

    def _mock_chat_result(self, session_id: str = "s1") -> dict:
        return {
            "session_id": session_id,
            "answer": "1024",
            "used_tools": ["calculator"],
            "trace_id": "abc123456789",
            "has_summary": False,
            "recent_message_count": 1,
        }

    def test_chat_returns_200_with_mocked_service(self):
        mock_result = self._mock_chat_result("test-session")
        with patch.object(self._service, "chat", return_value=mock_result):
            resp = self._client().post(
                "/chat",
                json={"session_id": "test-session", "message": "2**10 是多少"},
            )
        self.assertEqual(resp.status_code, 200)

    def test_chat_response_fields(self):
        mock_result = self._mock_chat_result("test-session")
        with patch.object(self._service, "chat", return_value=mock_result):
            body = self._client().post(
                "/chat",
                json={"session_id": "test-session", "message": "2**10 是多少"},
            ).json()
        self.assertEqual(body["session_id"], "test-session")
        self.assertEqual(body["answer"], "1024")
        self.assertIn("calculator", body["used_tools"])
        self.assertIn("trace_id", body)
        self.assertFalse(body["has_summary"])

    def test_chat_missing_session_id_returns_422(self):
        resp = self._client().post("/chat", json={"message": "no session"})
        self.assertEqual(resp.status_code, 422)

    def test_chat_missing_message_returns_422(self):
        resp = self._client().post("/chat", json={"session_id": "s1"})
        self.assertEqual(resp.status_code, 422)

    # ── GET /sessions/{session_id} ────────────────────────────────────────────

    def test_get_session_not_found_returns_404(self):
        self._service.get_session.return_value = None
        resp = self._client().get("/sessions/nonexistent-xyz-session")
        self.assertEqual(resp.status_code, 404)

    def test_get_session_after_chat_returns_200(self):
        mock_result = self._mock_chat_result("session-a")
        with patch.object(self._service, "chat", return_value=mock_result):
            self._client().post(
                "/chat",
                json={"session_id": "session-a", "message": "hello"},
            )
        self._service.get_session.return_value = {
            "session_id": "session-a",
            "summary": "",
            "recent_messages": [],
            "total_turns": 1,
            "updated_at": "2026-08-06T00:00:00",
        }
        resp = self._client().get("/sessions/session-a")
        self.assertEqual(resp.status_code, 200)
        body = resp.json()
        self.assertEqual(body["session_id"], "session-a")

    # ── DELETE /sessions/{session_id} ────────────────────────────────────────

    def test_delete_session_not_found_returns_404(self):
        self._service.delete_session.return_value = False
        resp = self._client().delete("/sessions/nonexistent-xyz-session")
        self.assertEqual(resp.status_code, 404)

    def test_delete_session_that_exists(self):
        self._service.delete_session.return_value = True
        resp = self._client().delete("/sessions/session-to-delete")
        self.assertEqual(resp.status_code, 200)
        body = resp.json()
        self.assertTrue(body["deleted"])
        self.assertEqual(body["session_id"], "session-to-delete")


if __name__ == "__main__":
    unittest.main(verbosity=2)
