import asyncio
import importlib.util
import json
import os
import tempfile
import unittest
from datetime import datetime
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[2]
FIXTURES = json.loads((Path(__file__).parent / "data" / "foundations_fixtures.json").read_text(encoding="utf-8"))

os.environ.setdefault("DASHSCOPE_API_KEY", "test-key")
os.environ.setdefault("BASE_URL", "https://dashscope.aliyuncs.com/compatible-mode/v1")
os.environ.setdefault("DEFAULT_MODEL", "qwen-plus")


def load_module(rel_path: str, module_name: str):
    path = ROOT / rel_path
    spec = importlib.util.spec_from_file_location(module_name, path)
    module = importlib.util.module_from_spec(spec)
    assert spec and spec.loader
    import sys
    sys.modules[module_name] = module   # required for @dataclass to resolve cls.__module__
    spec.loader.exec_module(module)
    return module


unit1_hello = load_module(
    "projects/phase1-foundations/unit1-llm-api/hello_llm.py",
    "unit1_hello",
)
unit1_chat = load_module(
    "projects/phase1-foundations/unit1-llm-api/chatbot.py",
    "unit1_chat",
)
unit2 = load_module(
    "projects/phase1-foundations/unit2-prompt-engineering/prompt_techniques.py",
    "unit2_prompt",
)
unit2_chat = load_module(
    "projects/phase1-foundations/unit2-prompt-engineering/structured_chatbot.py",
    "unit2_chat",
)
unit3 = load_module(
    "projects/phase1-foundations/unit3-async-python/async_basics.py",
    "unit3_async",
)
unit4 = load_module(
    "projects/phase1-foundations/unit4-function-calling/function_calling_basics.py",
    "unit4_tools",
)
unit5_shared = load_module(
    "projects/phase1-foundations/unit5-smart-assistant/unit5_shared.py",
    "unit5_shared_helpers",
)
unit5 = load_module(
    "projects/phase1-foundations/unit5-smart-assistant/tools.py",
    "unit5_tools",
)
unit6_shared = load_module(
    "projects/phase1-foundations/unit6-memory-context/unit6_shared.py",
    "unit6_shared",
)
unit7_shared = load_module(
    "projects/phase1-foundations/unit7-structured-output/unit7_shared.py",
    "unit7_shared",
)
# unit8_shared needs unit8's directory on sys.path for trace_logger import at module level
import sys as _sys
_sys.path.insert(0, str(ROOT / "projects/phase1-foundations/unit8-observability-evals"))
unit8_shared = load_module(
    "projects/phase1-foundations/unit8-observability-evals/unit8_shared.py",
    "unit8_shared",
)
_sys.path.pop(0)

# unit9_shared needs unit9's directory on sys.path for relative DATA_DIR resolution
_sys.path.insert(0, str(ROOT / "projects/phase1-foundations/unit9-service-api"))
unit9_shared = load_module(
    "projects/phase1-foundations/unit9-service-api/unit9_shared.py",
    "unit9_shared",
)
_sys.path.pop(0)


class Unit1Tests(unittest.TestCase):
    def test_build_messages(self):
        messages = unit1_hello.build_messages("你是导师", "解释什么是 API")
        self.assertEqual(messages[0]["role"], "system")
        self.assertEqual(messages[1]["role"], "user")

    def test_history_preview_and_turns(self):
        sample_history = unit1_hello.load_demo_cases()["sample_history"]
        preview = unit1_chat.build_history_preview(sample_history, preview_len=20)
        self.assertTrue(preview[0].startswith("    [0] [系统]"))
        self.assertTrue(preview[-1].endswith("..."))
        self.assertEqual(unit1_chat.count_turns(sample_history), 1)


class Unit2Tests(unittest.TestCase):
    def test_extract_json_text(self):
        cleaned = unit2.extract_json_text(FIXTURES["markdown_json"])
        payload = json.loads(cleaned)
        self.assertEqual(payload["name"], "张明")
        self.assertIn("Python", payload["skills"])

    def test_parse_json_response(self):
        payload = unit2.parse_json_response(FIXTURES["prefixed_markdown_json"])
        self.assertEqual(payload["name"], "张明")
        self.assertEqual(payload["age"], 28)

    def test_normalize_sentiment_label(self):
        self.assertEqual(unit2.normalize_sentiment_label("情感：积极"), "正面")
        self.assertEqual(unit2.normalize_sentiment_label("Negative"), "负面")
        self.assertEqual(unit2.normalize_sentiment_label("中性"), "中性")

    def test_prompt_cases_loaded(self):
        cases = unit2.load_prompt_cases()
        self.assertGreaterEqual(len(cases["sentiment_reviews"]), 3)
        self.assertGreaterEqual(len(cases["sentiment_cases"]), 3)
        self.assertIn("[总结] 一句话总结", cases["task_prompts"])
        self.assertIn("career_advisor_prompt", cases)
        self.assertIn("analysis_schema", cases)

    def test_build_analysis_prompt(self):
        prompt = unit2_chat.build_analysis_prompt(FIXTURES["unit2_analysis_history"])
        self.assertIn("current_role", prompt)
        self.assertIn("LangChain", prompt)
        self.assertIn("3 个月内转岗", prompt)

    def test_render_profile(self):
        lines = unit2_chat.render_profile(FIXTURES["unit2_expected_profile"])
        self.assertTrue(any("目标职位" in line for line in lines))
        self.assertTrue(any("AI 应用开发" in line for line in lines))


class Unit3Tests(unittest.TestCase):
    def test_compute_speedup(self):
        for case in FIXTURES["speed_cases"]:
            self.assertEqual(
                unit3.compute_speedup(case["sync"], case["async"]),
                case["expected"],
            )

    def test_async_cases_loaded(self):
        cases = unit3.load_async_cases()
        self.assertEqual(len(cases["season_prompts"]), 4)
        self.assertGreaterEqual(len(cases["summary_styles"]), 4)
        self.assertIn("demo_settings", cases)
        self.assertIn("teaching_notes", cases)
        self.assertGreater(cases["demo_settings"]["main_concurrency"], 0)

    def test_estimate_batch_rounds(self):
        for case in FIXTURES["batch_round_cases"]:
            self.assertEqual(
                unit3.estimate_batch_rounds(case["total_tasks"], case["max_concurrency"]),
                case["expected"],
            )

    def test_build_summary_messages(self):
        cases = unit3.load_async_cases()
        article = cases["summary_article"]
        style = cases["summary_styles"][0]
        messages = unit3.build_summary_messages(article, style)
        self.assertEqual(messages[0]["role"], "system")
        self.assertIn(style, messages[0]["content"])
        self.assertEqual(messages[1]["role"], "user")
        self.assertEqual(messages[1]["content"], article)

    def test_format_batch_result(self):
        case = FIXTURES["unit3_batch_status"]
        ok_line = unit3.format_batch_result(case["task"], case["ok_result"])
        warn_line = unit3.format_batch_result(case["task"], case["warn_result"])
        err_line = unit3.format_batch_result(case["task"], RuntimeError(case["error_message"]))
        self.assertTrue(ok_line.startswith("[OK]"))
        self.assertTrue(warn_line.startswith("[WARN]"))
        self.assertIn("RuntimeError", err_line)

    def test_validate_async_cases_missing_keys(self):
        with self.assertRaises(ValueError):
            unit3.validate_async_cases({"season_prompts": []})

    def test_safe_llm_call_error_paths(self):
        sem = asyncio.Semaphore(1)
        fake_client = object()

        async def ok_call(prompt, semaphore, client):
            self.assertEqual(prompt, "ping")
            self.assertIs(semaphore, sem)
            self.assertIs(client, fake_client)
            return "pong"

        async def slow_call(prompt, semaphore, client):
            await asyncio.sleep(0.01)
            return "late"

        async def failing_call(prompt, semaphore, client):
            raise RuntimeError("mock failure")

        with mock.patch.object(unit3, "async_call", new=ok_call):
            self.assertEqual(
                asyncio.run(unit3.safe_llm_call("ping", sem, fake_client, timeout=0.1)),
                "pong",
            )

        with mock.patch.object(unit3, "async_call", new=slow_call):
            timeout_text = asyncio.run(
                unit3.safe_llm_call("ping", sem, fake_client, timeout=0.001)
            )
            self.assertIn("[超时：0.001s", timeout_text)

        with mock.patch.object(unit3, "async_call", new=failing_call):
            error_text = asyncio.run(
                unit3.safe_llm_call("ping", sem, fake_client, timeout=0.1)
            )
            self.assertIn("[错误：RuntimeError", error_text)


class Unit4Tests(unittest.TestCase):
    def test_safe_load_tool_args(self):
        cases = unit4.load_tool_cases()["tool_arg_cases"]
        for case in cases:
            self.assertEqual(unit4.safe_load_tool_args(case["raw"]), case["expected"])

    def test_tool_cases(self):
        payload = unit4.load_tool_cases()
        for case in payload["calculator_cases"]:
            self.assertEqual(unit4.calculator(case["expression"]), case["expected"])
        for case in payload["weather_cases"]:
            result = unit4.get_weather(case["city"], case.get("unit", "celsius"))
            self.assertIn(case["expected_contains"], result)
        self.assertIn("未知工具", unit4.execute_tool("missing", {}))

    def test_tool_registry(self):
        info = unit4.validate_tool_registry()
        self.assertGreaterEqual(info["tool_count"], 4)
        self.assertIn("calculator", info["tool_names"])
        self.assertIn("text_stats", info["tool_names"])

    def test_build_tool_result_message(self):
        case = FIXTURES["unit4_tool_message"]
        message = unit4.build_tool_result_message(case["tool_call_id"], case["content"])
        self.assertEqual(message["role"], "tool")
        self.assertEqual(message["tool_call_id"], case["tool_call_id"])
        self.assertEqual(message["content"], case["content"])

    def test_text_stats_payload(self):
        case = FIXTURES["unit4_text_case"]
        self.assertEqual(unit4.text_stats_payload(case["text"]), case["expected"])
        rendered = unit4.text_stats(case["text"])
        self.assertIn('"lines": 2', rendered)

    def test_validate_tool_cases_missing_keys(self):
        with self.assertRaises(ValueError):
            unit4.validate_tool_cases({"calculator_cases": []})

    def test_normalize_math_expression(self):
        self.assertEqual(unit4.normalize_math_expression("（3+5）×2"), "(3+5)*2")


class Unit5Tests(unittest.TestCase):
    def test_calculator_and_converter(self):
        self.assertEqual(unit5.calculator("2^10"), "1024")
        self.assertEqual(unit5.calculator("sin(π/6) + cos(π/3)"), "1")
        case = FIXTURES["unit5_convert_case"]
        result = unit5.unit_convert(case["value"], case["from_unit"], case["to_unit"])
        self.assertIn(case["expected_contains"], result)

    def test_assistant_cases_loaded(self):
        cases = unit5_shared.load_assistant_cases()
        self.assertEqual(cases["assistant_name"], "星智")
        self.assertGreaterEqual(len(cases["cli_commands"]), 5)
        self.assertGreaterEqual(len(cases["tool_expectations"]), 5)
        self.assertIn("system_prompt", cases)

    def test_tool_buffer_and_session_payload(self):
        case = FIXTURES["unit5_tool_buffer_case"]
        buffer: dict[int, dict[str, str]] = {}
        for delta in case["deltas"]:
            unit5_shared.fold_tool_call_delta(buffer, **delta)
        tool_calls = unit5_shared.compact_tool_call_buffer(buffer)
        self.assertEqual(tool_calls[0]["function"]["name"], case["expected_name"])

        payload = unit5_shared.build_session_payload(
            FIXTURES["unit5_session_messages"],
            model="qwen-plus",
            session_start=datetime(2026, 3, 27, 10, 0, 0),
            saved_at=datetime(2026, 3, 27, 10, 1, 0),
        )
        self.assertEqual(payload["message_count"], 3)
        self.assertEqual(payload["tool_message_count"], 1)
        self.assertEqual(payload["messages"][1]["content"], "计算结果是 1024。")
        self.assertEqual(payload["messages"][-1]["content"], "帮我保存一下。")

    def test_tool_registry_and_argument_parser(self):
        unit5.validate_tool_registry()
        parsed = unit5_shared.parse_tool_arguments('{"expression": "2**10"}')
        self.assertEqual(parsed["expression"], "2**10")
        with self.assertRaises(ValueError):
            unit5_shared.parse_tool_arguments("not-json")
        listing = unit5.list_tools()
        self.assertIn("calculator(expression)", listing)
        self.assertIn("random_quote()", listing)

    def test_note_write_lifecycle(self):
        old_notes_dir = unit5.NOTES_DIR
        try:
            with tempfile.TemporaryDirectory() as tmpdir:
                unit5.NOTES_DIR = Path(tmpdir)
                unit5.NOTES_DIR.mkdir(parents=True, exist_ok=True)

                created = unit5.note_write("学习计划", "先学 Unit 4")
                updated = unit5.note_write("学习计划", "再学 Unit 5")
                content = unit5.note_read("学习计划")
                listing = unit5.note_list()
                deleted = unit5.note_delete("学习计划")

                self.assertIn("已创建", created)
                self.assertIn("已更新", updated)
                self.assertIn("再学 Unit 5", content)
                self.assertIn("学习计划", listing)
                self.assertIn("已删除", deleted)
                self.assertTrue(any(path.suffix == ".bak" for path in unit5.NOTES_DIR.iterdir()))
        finally:
            unit5.NOTES_DIR = old_notes_dir


class Unit6Tests(unittest.TestCase):
    def test_new_session_state(self):
        state = unit6_shared.new_session_state("s-001")
        self.assertEqual(state.session_id, "s-001")
        self.assertEqual(state.summary, "")
        self.assertEqual(state.recent_messages, [])
        self.assertEqual(state.total_turns, 0)

    def test_build_messages_without_summary(self):
        state = unit6_shared.new_session_state("s-001")
        state.recent_messages = [
            {"role": "user", "content": "上一句话"},
            {"role": "assistant", "content": "回复"},
        ]
        messages = unit6_shared.build_messages(state, "新问题", "你是助手", window_size=6)
        system_msgs = [m for m in messages if m["role"] == "system"]
        self.assertEqual(len(system_msgs), 1)
        self.assertEqual(messages[-1]["content"], "新问题")

    def test_build_messages_with_summary(self):
        state = unit6_shared.new_session_state("s-002")
        state.summary = "旧历史摘要"
        messages = unit6_shared.build_messages(state, "新问题", "你是助手", window_size=6)
        system_msgs = [m for m in messages if m["role"] == "system"]
        self.assertEqual(len(system_msgs), 2)
        self.assertIn("旧历史摘要", system_msgs[1]["content"])

    def test_should_compress_boundaries(self):
        recent = [{"role": "user", "content": "x"}] * 10
        self.assertFalse(unit6_shared.should_compress(recent, 10))   # == not >
        self.assertTrue(unit6_shared.should_compress(recent, 9))     # 10 > 9

    def test_split_for_compression(self):
        msgs = [{"role": "user", "content": str(i)} for i in range(12)]
        old, window = unit6_shared.split_for_compression(msgs, window_size=6)
        self.assertEqual(len(old), 6)
        self.assertEqual(len(window), 6)
        self.assertEqual(old[-1]["content"], "5")
        self.assertEqual(window[0]["content"], "6")

    def test_split_for_compression_short(self):
        old, window = unit6_shared.split_for_compression(
            [{"role": "user", "content": "x"}] * 4, window_size=6
        )
        self.assertEqual(old, [])
        self.assertEqual(len(window), 4)

    def test_fallback_summary_content(self):
        case = FIXTURES["unit6_fallback_case"]
        summary = unit6_shared.fallback_summary(
            case["existing_summary"], case["old_messages"]
        )
        self.assertIn(case["expected_contains"], summary)
        self.assertIsInstance(summary, str)
        self.assertGreater(len(summary), 0)

    def test_apply_compression(self):
        state = unit6_shared.new_session_state("s-003")
        state.recent_messages = [
            {"role": "user", "content": str(i)} for i in range(12)
        ]
        unit6_shared.apply_compression(state, "新摘要内容", window_size=6)
        self.assertEqual(state.summary, "新摘要内容")
        self.assertEqual(len(state.recent_messages), 6)
        self.assertEqual(state.recent_messages[0]["content"], "6")

    def test_build_summary_messages_structure(self):
        case = FIXTURES["unit6_fallback_case"]
        messages = unit6_shared.build_summary_messages(
            case["existing_summary"], case["old_messages"], "请总结以上内容"
        )
        self.assertEqual(messages[0]["role"], "system")
        self.assertEqual(messages[0]["content"], "请总结以上内容")
        self.assertEqual(messages[1]["role"], "system")
        self.assertIn(case["existing_summary"], messages[1]["content"])
        self.assertEqual(messages[-1]["role"], case["old_messages"][-1]["role"])

    def test_session_stats_fields(self):
        state = unit6_shared.session_state_from_dict(FIXTURES["unit6_session_state"])
        stats = unit6_shared.session_stats(state)
        self.assertIn("session_id", stats)
        self.assertIn("has_summary", stats)
        self.assertIn("recent_message_count", stats)
        self.assertIn("total_turns", stats)
        self.assertTrue(stats["has_summary"])
        self.assertEqual(stats["recent_message_count"], 4)

    def test_session_payload_roundtrip(self):
        state = unit6_shared.session_state_from_dict(FIXTURES["unit6_session_state"])
        d = unit6_shared.session_state_to_dict(state)
        state2 = unit6_shared.session_state_from_dict(d)
        self.assertEqual(state.session_id, state2.session_id)
        self.assertEqual(state.summary, state2.summary)
        self.assertEqual(state.total_turns, state2.total_turns)
        self.assertEqual(state.recent_messages, state2.recent_messages)

    def test_memory_cases_loading(self):
        cases = unit6_shared.load_memory_cases()
        self.assertIn("turns", cases)
        self.assertGreaterEqual(len(cases["turns"]), 4)
        self.assertIn("config", cases)
        self.assertIn("window_size", cases["config"])

    def test_memory_cases_missing_keys(self):
        with self.assertRaises(ValueError):
            unit6_shared.validate_memory_cases({"session_id": "x"})

    def test_store_persistence(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            store_path = Path(tmpdir) / "sessions.json"
            state = unit6_shared.new_session_state("persist-001")
            state.summary = "测试摘要"
            state.total_turns = 3
            sessions = {"persist-001": state}
            payload = unit6_shared.build_session_payload(sessions)
            store_path.write_text(
                json.dumps(payload, ensure_ascii=False), encoding="utf-8"
            )

            loaded_payload = json.loads(store_path.read_text(encoding="utf-8"))
            restored_sessions = unit6_shared.load_sessions_payload(loaded_payload)
            restored = restored_sessions["persist-001"]
            self.assertEqual(restored.session_id, "persist-001")
            self.assertEqual(restored.summary, "测试摘要")
            self.assertEqual(restored.total_turns, 3)


class Unit7Tests(unittest.TestCase):
    # ── data loading ──────────────────────────────────────────────────
    def test_planner_cases_loading(self):
        cases = unit7_shared.load_planner_cases()
        self.assertGreaterEqual(len(cases["cases"]), 4)
        self.assertIn("valid_payloads", cases)
        self.assertIn("invalid_payloads", cases)

    def test_planner_cases_missing_keys(self):
        with self.assertRaises(ValueError):
            unit7_shared.validate_planner_cases({"cases": [{"x": 1}]})

    # ── Layer 1: clean ────────────────────────────────────────────────
    def test_clean_model_output_fullwidth_quotes(self):
        # \u201c / \u201d are Chinese curly quotes
        self.assertEqual(unit7_shared.clean_model_output('  \u201chello\u201d  '), '"hello"')

    def test_clean_model_output_strips_whitespace(self):
        self.assertEqual(unit7_shared.clean_model_output("  \n  {}\n  "), "{}")

    # ── Layer 2: extract ─────────────────────────────────────────────
    def test_extract_json_from_markdown_code_block(self):
        raw = '```json\n{"a": 1}\n```'
        result = unit7_shared.extract_json_object(raw)
        self.assertIn('"a": 1', result)

    def test_extract_json_with_prefix_text(self):
        raw = 'Here is the result:\n{"a": 1}'
        result = unit7_shared.extract_json_object(raw)
        self.assertIn('"a": 1', result)

    def test_extract_json_no_braces_raises(self):
        with self.assertRaises(ValueError):
            unit7_shared.extract_json_object("no json here at all")

    # ── Layer 3: parse ────────────────────────────────────────────────
    def test_parse_json_payload_valid(self):
        payload = unit7_shared.parse_json_payload('{"intent": "tool"}')
        self.assertEqual(payload["intent"], "tool")

    def test_parse_json_payload_invalid_syntax_raises(self):
        with self.assertRaises(ValueError):
            unit7_shared.parse_json_payload("{bad json}")

    # ── Layer 4: validate ─────────────────────────────────────────────
    def test_validate_valid_payloads(self):
        cases = unit7_shared.load_planner_cases()
        for item in cases["valid_payloads"]:
            plan = unit7_shared.validate_task_plan(item["payload"])
            self.assertIsInstance(plan, unit7_shared.TaskPlan)

    def test_validate_invalid_payloads(self):
        cases = unit7_shared.load_planner_cases()
        for item in cases["invalid_payloads"]:
            with self.assertRaises(ValueError) as ctx:
                unit7_shared.validate_task_plan(item["payload"])
            self.assertIn(
                item["expected_error_contains"],
                str(ctx.exception),
                msg=f"case '{item.get('id', '?')}' 错误信息不匹配",
            )

    def test_validate_run_tool_without_tool_name_raises(self):
        with self.assertRaises(ValueError) as ctx:
            unit7_shared.validate_task_plan(FIXTURES["unit7_invalid_plan_no_tool"])
        self.assertIn("run_tool", str(ctx.exception))

    def test_validate_valid_fixture_plan(self):
        plan = unit7_shared.validate_task_plan(FIXTURES["unit7_valid_plan"])
        self.assertEqual(plan.intent, "tool")
        self.assertEqual(plan.response_mode, "run_tool")
        self.assertEqual(plan.tool_name, "get_datetime")

    # ── message building ──────────────────────────────────────────────
    def test_build_plan_messages_structure(self):
        msgs = unit7_shared.build_plan_messages("test request", "you are a planner")
        self.assertEqual(len(msgs), 2)
        self.assertEqual(msgs[0]["role"], "system")
        self.assertEqual(msgs[1]["role"], "user")
        self.assertIn("test request", msgs[1]["content"])

    def test_build_repair_messages_structure(self):
        ctx = FIXTURES["unit7_repair_context"]
        msgs = unit7_shared.build_repair_messages(
            ctx["user_request"], "prev output", ctx["error_message"], "system"
        )
        self.assertEqual(len(msgs), 4)
        self.assertEqual(msgs[2]["role"], "assistant")
        self.assertIn(ctx["error_message"], msgs[3]["content"])

    # ── rendering & roundtrip ─────────────────────────────────────────
    def test_render_task_plan_contains_key_fields(self):
        plan = unit7_shared.validate_task_plan(FIXTURES["unit7_valid_plan"])
        rendered = unit7_shared.render_task_plan(plan)
        self.assertIn("run_tool", rendered)
        self.assertIn("get_datetime", rendered)

    def test_task_plan_roundtrip(self):
        plan = unit7_shared.validate_task_plan(FIXTURES["unit7_valid_plan"])
        d = unit7_shared.task_plan_to_dict(plan)
        plan2 = unit7_shared.task_plan_from_dict(d)
        self.assertEqual(plan.intent, plan2.intent)
        self.assertEqual(plan.tool_name, plan2.tool_name)
        self.assertEqual(plan.steps, plan2.steps)
        self.assertAlmostEqual(plan.confidence, plan2.confidence, places=6)

    # ── schema consistency ────────────────────────────────────────────
    def test_schema_enum_matches_constants(self):
        schema_intents = set(unit7_shared.PLAN_SCHEMA["properties"]["intent"]["enum"])
        self.assertEqual(schema_intents, unit7_shared.VALID_INTENTS)
        schema_modes = set(unit7_shared.PLAN_SCHEMA["properties"]["response_mode"]["enum"])
        self.assertEqual(schema_modes, unit7_shared.VALID_RESPONSE_MODES)


class Unit8Tests(unittest.TestCase):
    # ── data loading ──────────────────────────────────────────────────
    def test_eval_cases_loading(self):
        data = unit8_shared.load_eval_cases()
        self.assertGreaterEqual(len(data["cases"]), 6)
        self.assertIn("judge_test_cases", data)
        self.assertIn("teaching_notes", data)

    def test_eval_cases_missing_keys_raises(self):
        with self.assertRaises(ValueError):
            unit8_shared.validate_eval_cases({"not_cases": []})

    def test_eval_cases_empty_cases_raises(self):
        with self.assertRaises(ValueError):
            unit8_shared.validate_eval_cases({"cases": []})

    def test_eval_case_roundtrip(self):
        ec = unit8_shared.eval_case_from_dict(FIXTURES["unit8_eval_case"])
        self.assertEqual(ec.case_id, "test_case")
        self.assertEqual(ec.must_include, ["hello", "world"])
        d = unit8_shared.eval_case_to_dict(ec)
        self.assertEqual(d["case_id"], "test_case")

    # ── judge_answer() ────────────────────────────────────────────────
    def test_judge_answer_pass_all_rules(self):
        ec = unit8_shared.eval_case_from_dict(FIXTURES["unit8_eval_case"])
        verdict = unit8_shared.judge_answer(ec, "hello world")
        self.assertTrue(verdict["passed"])
        self.assertEqual(verdict["reasons"], [])

    def test_judge_answer_fail_missing_keyword(self):
        ec = unit8_shared.eval_case_from_dict(FIXTURES["unit8_eval_case"])
        verdict = unit8_shared.judge_answer(ec, "hello only")
        self.assertFalse(verdict["passed"])
        self.assertTrue(any("world" in r for r in verdict["reasons"]))

    def test_judge_answer_fail_forbidden_keyword(self):
        ec = unit8_shared.eval_case_from_dict(FIXTURES["unit8_eval_case"])
        verdict = unit8_shared.judge_answer(ec, "hello world bye")
        self.assertFalse(verdict["passed"])
        self.assertTrue(any("bye" in r for r in verdict["reasons"]))

    def test_judge_answer_fail_too_long(self):
        ec = unit8_shared.eval_case_from_dict(FIXTURES["unit8_eval_case"])
        verdict = unit8_shared.judge_answer(ec, "hello world " + "x" * 60)
        self.assertFalse(verdict["passed"])
        self.assertTrue(any("max_chars" in r or "过长" in r for r in verdict["reasons"]))

    def test_judge_answer_data_driven(self):
        """用 eval_cases.json 里的 judge_test_cases 验证通过 / 失败路径。"""
        data = unit8_shared.load_eval_cases()
        for tc in data["judge_test_cases"]:
            ec = unit8_shared.eval_case_from_dict(tc["eval_case"])
            good = unit8_shared.judge_answer(ec, tc["good_answer"])
            bad = unit8_shared.judge_answer(ec, tc["bad_answer"])
            self.assertTrue(good["passed"], msg=f"{tc['case_id']} good_answer should pass")
            self.assertFalse(bad["passed"], msg=f"{tc['case_id']} bad_answer should fail")

    # ── trace event contract ──────────────────────────────────────────
    def test_validate_trace_event_ok_payload(self):
        # should not raise
        unit8_shared.validate_trace_event("request_ok", FIXTURES["unit8_trace_ok_payload"])

    def test_validate_trace_event_error_payload(self):
        unit8_shared.validate_trace_event("request_error", FIXTURES["unit8_trace_error_payload"])

    def test_validate_trace_event_unknown_type_raises(self):
        with self.assertRaises(ValueError):
            unit8_shared.validate_trace_event("unknown_event", {"request_id": "x"})

    def test_validate_trace_event_missing_field_raises(self):
        incomplete = {"request_id": "abc"}  # missing required fields for request_ok
        with self.assertRaises(ValueError):
            unit8_shared.validate_trace_event("request_ok", incomplete)

    def test_build_trace_record_has_timestamp_and_event_type(self):
        record = unit8_shared.build_trace_record("request_start", {
            "request_id": "test001",
            "prompt": "hello",
        })
        self.assertIn("timestamp", record)
        self.assertEqual(record["event_type"], "request_start")
        self.assertEqual(record["request_id"], "test001")

    def test_event_type_constants_non_empty(self):
        self.assertIn("request_ok", unit8_shared.VALID_EVENT_TYPES)
        self.assertIn("request_error", unit8_shared.VALID_EVENT_TYPES)
        self.assertIn("eval_case", unit8_shared.VALID_EVENT_TYPES)
        self.assertIn("report_written", unit8_shared.VALID_EVENT_TYPES)

    # ── run_with_retry() ──────────────────────────────────────────────
    def test_run_with_retry_success_first_attempt(self):
        def ok_fn():
            return "mock answer"

        answer, latency_ms, attempt = unit8_shared.run_with_retry(
            call_fn=ok_fn,
            request_id="r001",
            prompt="test",
            max_retries=2,
            sleep_fn=lambda t: None,
        )
        self.assertEqual(answer, "mock answer")
        self.assertEqual(attempt, 1)
        self.assertGreaterEqual(latency_ms, 0.0)

    def test_run_with_retry_success_after_one_failure(self):
        calls = []

        def flaky_fn():
            calls.append(1)
            if len(calls) == 1:
                raise RuntimeError("first call fails")
            return "recovered"

        answer, _, attempt = unit8_shared.run_with_retry(
            call_fn=flaky_fn,
            request_id="r002",
            prompt="test",
            max_retries=2,
            sleep_fn=lambda t: None,
        )
        self.assertEqual(answer, "recovered")
        self.assertEqual(attempt, 2)
        self.assertEqual(len(calls), 2)

    def test_run_with_retry_all_attempts_exhausted_raises(self):
        def always_fail():
            raise ValueError("always fails")

        with self.assertRaises(RuntimeError):
            unit8_shared.run_with_retry(
                call_fn=always_fail,
                request_id="r003",
                prompt="test",
                max_retries=2,
                sleep_fn=lambda t: None,
            )

    def test_run_with_retry_logs_events(self):
        logged: list[tuple[str, dict]] = []

        def ok_fn():
            return "done"

        unit8_shared.run_with_retry(
            call_fn=ok_fn,
            request_id="r004",
            prompt="test",
            max_retries=2,
            sleep_fn=lambda t: None,
            log_fn=lambda ev, pl: logged.append((ev, pl)),
        )
        event_types = [e for e, _ in logged]
        self.assertIn("request_ok", event_types)

    def test_run_with_retry_logs_retry_events_on_failure(self):
        calls = []
        logged: list[tuple[str, dict]] = []

        def flaky_fn():
            calls.append(1)
            if len(calls) == 1:
                raise RuntimeError("first fails")
            return "ok"

        unit8_shared.run_with_retry(
            call_fn=flaky_fn,
            request_id="r005",
            prompt="test",
            max_retries=2,
            sleep_fn=lambda t: None,
            log_fn=lambda ev, pl: logged.append((ev, pl)),
        )
        event_types = [e for e, _ in logged]
        self.assertIn("request_error", event_types)
        self.assertIn("retry_scheduled", event_types)
        self.assertIn("request_ok", event_types)

    # ── aggregation & reporting ───────────────────────────────────────
    def test_calc_avg_latency(self):
        results = [
            unit8_shared.EvalResult("a", True, 1, 200.0, "ok"),
            unit8_shared.EvalResult("b", False, 1, 400.0, "x"),
        ]
        self.assertAlmostEqual(unit8_shared.calc_avg_latency(results), 300.0, places=1)

    def test_calc_avg_latency_empty_returns_zero(self):
        self.assertEqual(unit8_shared.calc_avg_latency([]), 0.0)

    def test_calc_pass_rate(self):
        results = [
            unit8_shared.EvalResult("a", True,  1, 100.0, "ok"),
            unit8_shared.EvalResult("b", True,  1, 100.0, "ok"),
            unit8_shared.EvalResult("c", False, 1, 100.0, "fail"),
            unit8_shared.EvalResult("d", False, 1, 100.0, "fail"),
        ]
        self.assertAlmostEqual(unit8_shared.calc_pass_rate(results), 0.5, places=4)

    def test_aggregate_results_stats(self):
        raw = FIXTURES["unit8_eval_results"]
        results = [
            unit8_shared.EvalResult(**{k: r[k] for k in ("case_id", "passed", "attempt", "latency_ms", "answer", "reasons")})
            for r in raw
        ]
        stats = unit8_shared.aggregate_results(results)
        self.assertEqual(stats["total"], 4)
        self.assertEqual(stats["passed"], 2)
        self.assertEqual(stats["failed"], 2)
        self.assertEqual(stats["retried_cases"], 1)  # case_b has attempt=2
        self.assertIn("case_c", stats["failed_case_ids"])
        self.assertIn("case_d", stats["failed_case_ids"])

    def test_build_report_payload_contract_fields(self):
        results = [unit8_shared.EvalResult("x", True, 1, 300.0, "ok")]
        report = unit8_shared.build_report_payload("qwen-plus", results)
        required = {"model", "timestamp", "total", "passed", "failed",
                    "pass_rate", "avg_latency_ms", "total_attempts",
                    "retried_cases", "failed_case_ids", "results"}
        for field in required:
            self.assertIn(field, report, msg=f"report missing field: {field}")

    def test_render_report_summary_contains_key_info(self):
        results = [
            unit8_shared.EvalResult("ok_case",   True,  1, 200.0, "ok"),
            unit8_shared.EvalResult("fail_case",  False, 2, 500.0, "bad",
                                    reasons=["缺少关键词：'hello'"]),
        ]
        report = unit8_shared.build_report_payload("qwen-plus", results)
        lines = unit8_shared.render_report_summary(report)
        combined = "\n".join(lines)
        self.assertIn("qwen-plus", combined)
        self.assertIn("fail_case", combined)
        self.assertIn("50.0", combined)   # 50% pass rate

    def test_failed_case_ids_in_report(self):
        results = [
            unit8_shared.EvalResult("pass1", True,  1, 100.0, "ok"),
            unit8_shared.EvalResult("fail1", False, 1, 100.0, "bad"),
            unit8_shared.EvalResult("fail2", False, 1, 100.0, "bad"),
        ]
        report = unit8_shared.build_report_payload("qwen-plus", results)
        self.assertIn("fail1", report["failed_case_ids"])
        self.assertIn("fail2", report["failed_case_ids"])
        self.assertNotIn("pass1", report["failed_case_ids"])


class Unit9Tests(unittest.TestCase):
    """
    Unit 9 — 服务化封装与 API 化

    测试分为三类：
        1. 纯逻辑（unit9_shared）— 全部离线，直接 import
        2. HTTP 路由契约          — FastAPI TestClient + mock service，无需真实 LLM
        3. 数据文件（api_cases.json）— 验证 schema 完整、case 数量

    所有测试均不需要 API key，可在 CI 中离线运行。
    """

    # ── 工具函数 ──────────────────────────────────────────────────────

    def test_calculator_basic(self):
        self.assertEqual(unit9_shared.calculator("2 + 2"), "4")
        self.assertEqual(unit9_shared.calculator("2 ** 10"), "1024")

    def test_calculator_math_functions(self):
        import math
        result = unit9_shared.calculator("sqrt(16)")
        self.assertAlmostEqual(float(result), 4.0)

    def test_calculator_division_by_zero(self):
        result = unit9_shared.calculator("1 / 0")
        self.assertIn("失败", result)

    def test_calculator_invalid_expression(self):
        result = unit9_shared.calculator("import os")
        self.assertIn("失败", result)

    def test_get_datetime_format(self):
        dt = unit9_shared.get_datetime()
        # Format: YYYY-MM-DD HH:MM:SS
        parts = dt.split(" ")
        self.assertEqual(len(parts), 2)
        date_parts = parts[0].split("-")
        self.assertEqual(len(date_parts), 3)

    # ── SessionState + 序列化 ─────────────────────────────────────────

    def test_session_state_defaults(self):
        state = unit9_shared.SessionState(session_id="s1")
        self.assertEqual(state.summary, "")
        self.assertEqual(state.recent_messages, [])
        self.assertEqual(state.total_turns, 0)
        self.assertTrue(state.updated_at)  # non-empty timestamp

    def test_session_state_roundtrip(self):
        fix = FIXTURES["unit9_session_state"]
        state = unit9_shared.session_state_from_dict(fix)
        self.assertEqual(state.session_id, fix["session_id"])
        self.assertEqual(state.summary, fix["summary"])
        self.assertEqual(len(state.recent_messages), len(fix["recent_messages"]))
        self.assertEqual(state.total_turns, fix["total_turns"])
        d = unit9_shared.session_state_to_dict(state)
        self.assertEqual(d["session_id"], fix["session_id"])
        self.assertEqual(d["total_turns"], fix["total_turns"])

    def test_sessions_file_roundtrip(self):
        state = unit9_shared.session_state_from_dict(FIXTURES["unit9_session_state"])
        sessions = {state.session_id: state}
        loaded = unit9_shared.sessions_roundtrip_check(sessions)
        self.assertIn(state.session_id, loaded)
        loaded_state = loaded[state.session_id]
        self.assertEqual(loaded_state.total_turns, state.total_turns)
        self.assertEqual(loaded_state.summary, state.summary)

    # ── api_cases.json ────────────────────────────────────────────────

    def test_api_cases_loading(self):
        data = unit9_shared.load_api_cases()
        self.assertIn("cases", data)
        self.assertGreaterEqual(len(data["cases"]), 5)

    def test_api_cases_have_required_fields(self):
        data = unit9_shared.load_api_cases()
        for case in data["cases"]:
            self.assertIn("method", case, msg=f"missing 'method' in case: {case}")
            self.assertIn("path", case, msg=f"missing 'path' in case: {case}")

    def test_validate_api_cases_missing_cases_key_raises(self):
        with self.assertRaises(ValueError):
            unit9_shared.validate_api_cases({})

    def test_validate_api_cases_empty_list_raises(self):
        with self.assertRaises(ValueError):
            unit9_shared.validate_api_cases({"cases": []})

    def test_api_cases_covers_health_and_validation(self):
        data = unit9_shared.load_api_cases()
        methods = {c["method"] for c in data["cases"]}
        paths = {c["path"] for c in data["cases"]}
        self.assertIn("GET", methods)
        self.assertIn("POST", methods)
        self.assertIn("/health", paths)
        # At least one 422 case
        status_codes = [c.get("expected_status") for c in data["cases"]]
        self.assertIn(422, status_codes)

    # ── build_messages() ─────────────────────────────────────────────

    def test_build_messages_no_summary(self):
        state = unit9_shared.SessionState(session_id="t")
        msgs = unit9_shared.build_messages(state, "hello", "You are helpful.")
        self.assertEqual(msgs[0]["role"], "system")
        self.assertEqual(msgs[0]["content"], "You are helpful.")
        self.assertEqual(msgs[-1]["role"], "user")
        self.assertEqual(msgs[-1]["content"], "hello")
        self.assertEqual(len(msgs), 2)  # system + user

    def test_build_messages_with_summary(self):
        state = unit9_shared.SessionState(session_id="t", summary="Old conversation.")
        msgs = unit9_shared.build_messages(state, "next question", "System.")
        roles = [m["role"] for m in msgs]
        self.assertEqual(roles[0], "system")  # main prompt
        self.assertEqual(roles[1], "system")  # summary injection
        self.assertEqual(roles[-1], "user")
        self.assertIn("Old conversation.", msgs[1]["content"])

    def test_build_messages_window_trim(self):
        state = unit9_shared.SessionState(session_id="t")
        state.recent_messages = [
            {"role": "user", "content": f"msg {i}"} for i in range(10)
        ]
        msgs = unit9_shared.build_messages(state, "new", "System.", window_size=4)
        # system + 4 window msgs + user
        self.assertEqual(len(msgs), 6)
        # should have kept last 4
        window_contents = [m["content"] for m in msgs[1:-1]]
        self.assertIn("msg 6", window_contents)
        self.assertNotIn("msg 0", window_contents)

    # ── should_compress() / split_for_compression() ───────────────────

    def test_should_compress_below_trigger(self):
        msgs = [{"role": "user", "content": "x"}] * 10
        self.assertFalse(unit9_shared.should_compress(msgs, trigger=10))

    def test_should_compress_above_trigger(self):
        msgs = [{"role": "user", "content": "x"}] * 11
        self.assertTrue(unit9_shared.should_compress(msgs, trigger=10))

    def test_split_for_compression_typical(self):
        msgs = [{"role": "user", "content": str(i)} for i in range(12)]
        old, window = unit9_shared.split_for_compression(msgs, window_size=6)
        self.assertEqual(len(old), 6)
        self.assertEqual(len(window), 6)
        self.assertEqual(window[0]["content"], "6")

    def test_split_for_compression_not_enough(self):
        msgs = [{"role": "user", "content": str(i)} for i in range(4)]
        old, window = unit9_shared.split_for_compression(msgs, window_size=6)
        self.assertEqual(old, [])
        self.assertEqual(len(window), 4)

    # ── build_summary_messages() / fallback_summary() ────────────────

    def test_build_summary_messages_with_previous(self):
        old_msgs = [{"role": "user", "content": "old stuff"}]
        msgs = unit9_shared.build_summary_messages(old_msgs, "Prev summary.", "Compress:")
        self.assertEqual(msgs[0]["role"], "system")
        self.assertEqual(msgs[0]["content"], "Compress:")
        self.assertEqual(msgs[1]["role"], "system")
        self.assertIn("Prev summary.", msgs[1]["content"])

    def test_build_summary_messages_no_previous(self):
        old_msgs = [{"role": "user", "content": "stuff"}]
        msgs = unit9_shared.build_summary_messages(old_msgs, "", "Compress:")
        self.assertEqual(len(msgs), 2)  # system prompt + old message
        self.assertEqual(msgs[1]["role"], "user")

    def test_fallback_summary_keeps_previous(self):
        result = unit9_shared.fallback_summary("Old summary.", [])
        self.assertEqual(result, "Old summary.")

    def test_fallback_summary_uses_messages_when_no_previous(self):
        old = [{"role": "user", "content": "first question about Python"}]
        result = unit9_shared.fallback_summary("", old)
        self.assertIn("user", result)
        self.assertIn("first question", result)

    def test_fallback_summary_empty_inputs(self):
        result = unit9_shared.fallback_summary("", [])
        self.assertIn("失败", result)

    # ── execute_tool() ────────────────────────────────────────────────

    def test_execute_tool_calculator(self):
        result = unit9_shared.execute_tool("calculator", {"expression": "3 * 7"})
        self.assertEqual(result, "21")

    def test_execute_tool_get_datetime(self):
        result = unit9_shared.execute_tool("get_datetime", {})
        self.assertRegex(result, r"\d{4}-\d{2}-\d{2} \d{2}:\d{2}:\d{2}")

    def test_execute_tool_unknown_name(self):
        result = unit9_shared.execute_tool("nonexistent_tool", {})
        self.assertIn("未知", result)

    # ── build_request_log() / request_log_to_dict() ───────────────────

    def test_build_request_log_fields(self):
        record = unit9_shared.build_request_log(
            trace_id="abc123",
            session_id="sess1",
            user_input="hello",
            answer="hi",
            used_tools=["calculator"],
            latency_ms=123.4,
        )
        self.assertEqual(record.trace_id, "abc123")
        self.assertEqual(record.session_id, "sess1")
        self.assertEqual(record.used_tools, ["calculator"])
        self.assertAlmostEqual(record.latency_ms, 123.4, places=1)
        self.assertTrue(record.timestamp)

    def test_request_log_to_dict_has_required_fields(self):
        record = unit9_shared.build_request_log("t1", "s1", "q", "a", [])
        d = unit9_shared.request_log_to_dict(record)
        for key in unit9_shared.REQUIRED_LOG_FIELDS:
            self.assertIn(key, d, msg=f"Missing key: {key}")

    # ── build_chat_result() / build_session_view() ────────────────────

    def test_build_chat_result_all_fields(self):
        fix = FIXTURES["unit9_chat_result"]
        result = unit9_shared.build_chat_result(
            session_id=fix["session_id"],
            answer=fix["answer"],
            used_tools=fix["used_tools"],
            trace_id=fix["trace_id"],
            has_summary=fix["has_summary"],
            recent_message_count=fix["recent_message_count"],
        )
        for key in ("session_id", "answer", "used_tools", "trace_id",
                    "has_summary", "recent_message_count"):
            self.assertIn(key, result)
        self.assertEqual(result["trace_id"], fix["trace_id"])

    def test_build_session_view_has_message_count(self):
        state = unit9_shared.session_state_from_dict(FIXTURES["unit9_session_state"])
        view = unit9_shared.build_session_view(state)
        self.assertIn("message_count", view)
        self.assertEqual(view["message_count"], 4)  # fixture has 4 messages

    # ── render_session_snapshot() ─────────────────────────────────────

    def test_render_session_snapshot_contains_key_fields(self):
        state = unit9_shared.session_state_from_dict(FIXTURES["unit9_session_state"])
        lines = unit9_shared.render_session_snapshot(state)
        combined = "\n".join(lines)
        self.assertIn("test-sess-001", combined)
        self.assertIn("total_turns", combined)
        self.assertIn("has_summary", combined)

    # ── HTTP 路由契约 (FastAPI TestClient + mock service) ─────────────

    def _make_test_client(self, mock_chat_return=None):
        """创建使用 mock service 的 TestClient（无需真实 API key）。"""
        from unittest.mock import Mock
        try:
            from fastapi.testclient import TestClient
        except ImportError:
            self.skipTest("fastapi not installed")
            return None, None
        # Import app via load_module so create_app resolves service_assistant correctly
        import importlib.util, sys
        _sys.path.insert(0, str(ROOT / "projects/phase1-foundations/unit9-service-api"))
        try:
            app_mod = load_module(
                "projects/phase1-foundations/unit9-service-api/app.py",
                "unit9_app",
            )
        finally:
            _sys.path.pop(0)
        svc_mod = load_module(
            "projects/phase1-foundations/unit9-service-api/service_assistant.py",
            "unit9_svc",
        )
        mock_svc = Mock(spec=svc_mod.ApiAssistantService)
        if mock_chat_return is None:
            mock_chat_return = {
                "session_id": "test-s",
                "answer": "mock answer",
                "used_tools": [],
                "trace_id": "trace000aaa",
                "has_summary": False,
                "recent_message_count": 2,
            }
        mock_svc.chat.return_value = mock_chat_return
        test_app = app_mod.create_app(service=mock_svc)
        client = TestClient(test_app)
        return client, mock_svc

    def test_health_endpoint_200(self):
        client, _ = self._make_test_client()
        resp = client.get("/health")
        self.assertEqual(resp.status_code, 200)
        data = resp.json()
        self.assertIn("status", data)
        self.assertEqual(data["status"], "ok")
        self.assertIn("model", data)

    def test_chat_endpoint_missing_message_422(self):
        client, _ = self._make_test_client()
        resp = client.post("/chat", json={"session_id": "s1"})
        self.assertEqual(resp.status_code, 422)
        self.assertIn("detail", resp.json())

    def test_chat_endpoint_missing_session_id_422(self):
        client, _ = self._make_test_client()
        resp = client.post("/chat", json={"message": "hello"})
        self.assertEqual(resp.status_code, 422)

    def test_chat_endpoint_empty_message_422(self):
        client, _ = self._make_test_client()
        resp = client.post("/chat", json={"session_id": "s1", "message": ""})
        self.assertEqual(resp.status_code, 422)

    def test_chat_endpoint_success_schema(self):
        client, mock_svc = self._make_test_client()
        resp = client.post("/chat", json={"session_id": "s1", "message": "hello"})
        self.assertEqual(resp.status_code, 200)
        data = resp.json()
        for key in ("session_id", "answer", "used_tools", "trace_id",
                    "has_summary", "recent_message_count"):
            self.assertIn(key, data, msg=f"ChatResponse missing key: {key}")
        mock_svc.chat.assert_called_once_with(session_id="s1", user_input="hello")

    def test_get_session_404_when_missing(self):
        client, mock_svc = self._make_test_client()
        mock_svc.get_session.return_value = None
        resp = client.get("/sessions/nonexistent")
        self.assertEqual(resp.status_code, 404)
        self.assertIn("detail", resp.json())

    def test_get_session_200_when_exists(self):
        client, mock_svc = self._make_test_client()
        state = unit9_shared.session_state_from_dict(FIXTURES["unit9_session_state"])
        mock_svc.get_session.return_value = unit9_shared.session_state_to_dict(state)
        resp = client.get(f"/sessions/{state.session_id}")
        self.assertEqual(resp.status_code, 200)
        data = resp.json()
        self.assertEqual(data["session_id"], state.session_id)
        self.assertIn("recent_messages", data)

    def test_delete_session_404_when_missing(self):
        client, mock_svc = self._make_test_client()
        mock_svc.delete_session.return_value = False
        resp = client.delete("/sessions/nonexistent")
        self.assertEqual(resp.status_code, 404)

    def test_delete_session_200_when_exists(self):
        client, mock_svc = self._make_test_client()
        mock_svc.delete_session.return_value = True
        resp = client.delete("/sessions/existing-id")
        self.assertEqual(resp.status_code, 200)
        data = resp.json()
        self.assertTrue(data["deleted"])
        self.assertEqual(data["session_id"], "existing-id")


if __name__ == "__main__":
    unittest.main()
