import importlib.util
import json
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]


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


unit10 = load_module(
    "phase2_unit10_lcel",
    "projects/phase2-agent-core/unit10-langchain/lcel_migration.py",
)
unit10_structured = load_module(
    "phase2_unit10_structured",
    "projects/phase2-agent-core/unit10-langchain/structured_chain_lab.py",
)
unit10_shared = load_module(
    "phase2_unit10_shared",
    "projects/phase2-agent-core/unit10-langchain/unit10_shared.py",
)
unit10_real_demo = load_module(
    "phase2_unit10_real_demo",
    "projects/phase2-agent-core/unit10-langchain/lcel_real_demo.py",
)
unit10_runtime = load_module(
    "phase2_unit10_runtime",
    "projects/phase2-agent-core/unit10-langchain/langchain_runtime_demo.py",
)
unit11 = load_module(
    "phase2_unit11_graph",
    "projects/phase2-agent-core/unit11-langgraph/state_graph_lab.py",
)
unit11_tools = load_module(
    "phase2_unit11_tools",
    "projects/phase2-agent-core/unit11-langgraph/tool_workflow_agent.py",
)
unit11_shared = load_module(
    "phase2_unit11_shared",
    "projects/phase2-agent-core/unit11-langgraph/unit11_shared.py",
)
unit11_real_demo = load_module(
    "phase2_unit11_real_demo",
    "projects/phase2-agent-core/unit11-langgraph/react_agent_real.py",
)
unit12 = load_module(
    "phase2_unit12_retrieval",
    "projects/phase2-agent-core/unit12-rag/retrieval_basics.py",
)
unit12_qa = load_module(
    "phase2_unit12_qa",
    "projects/phase2-agent-core/unit12-rag/local_rag_qa.py",
)
unit12_shared = load_module(
    "phase2_unit12_shared",
    "projects/phase2-agent-core/unit12-rag/unit12_shared.py",
)
local_embeddings = load_module(
    "phase2_local_embeddings",
    "projects/phase2-agent-core/shared/local_embeddings.py",
)
unit13 = load_module(
    "phase2_unit13_vectordb",
    "projects/phase2-agent-core/unit13-vectordb/vectordb_basics_new.py",
)
unit13_persist = load_module(
    "phase2_unit13_persist",
    "projects/phase2-agent-core/unit13-vectordb/persistent_rag.py",
)
unit13_shared = load_module(
    "phase2_unit13_shared",
    "projects/phase2-agent-core/unit13-vectordb/unit13_shared.py",
)
unit14 = load_module(
    "phase2_unit14_graph",
    "projects/phase2-agent-core/unit14-rag-agent/rag_agent_graph.py",
)
unit14_eval = load_module(
    "phase2_unit14_eval",
    "projects/phase2-agent-core/unit14-rag-agent/eval_runner.py",
)
unit14_shared = load_module(
    "phase2_unit14_shared",
    "projects/phase2-agent-core/unit14-rag-agent/unit14_shared.py",
)
unit14_runtime = load_module(
    "phase2_unit14_runtime",
    "projects/phase2-agent-core/unit14-rag-agent/langgraph_rag_runtime.py",
)


class Unit10Tests(unittest.TestCase):
    # ---- §1 import safety (no API calls at import time) ----

    def test_unit10_shared_import_safe(self):
        """unit10_shared 必须能在没有 API Key 的情况下 import，不产生副作用。"""
        self.assertTrue(hasattr(unit10_shared, "STUDY_CARD_REQUIRED_KEYS"))

    def test_unit10_real_demo_import_safe(self):
        """lcel_real_demo 必须能在没有 API Key 的情况下 import。"""
        self.assertTrue(hasattr(unit10_real_demo, "build_simple_chain"))

    def test_unit10_runtime_import_safe(self):
        """langchain_runtime_demo 必须能在没有 API Key 的情况下 import。"""
        self.assertTrue(hasattr(unit10_runtime, "run_demo"))

    # ---- §2 constants ----

    def test_study_card_required_keys(self):
        keys = unit10_shared.STUDY_CARD_REQUIRED_KEYS
        for k in ("concept", "why_it_exists", "phase1_handwritten_version",
                  "langchain_version", "pitfall"):
            self.assertIn(k, keys)

    def test_lcel_stage_names(self):
        stages = unit10_shared.LCEL_STAGE_NAMES
        self.assertIn("PromptTemplate", stages)
        self.assertIn("OutputParser", stages)

    # ---- §3 data loading ----

    def test_load_prompt_cases_schema(self):
        cases = unit10_shared.load_prompt_cases()
        self.assertGreaterEqual(len(cases), 2)
        for c in cases:
            for k in unit10_shared.REQUIRED_PROMPT_CASE_KEYS:
                self.assertIn(k, c, f"prompt case missing key: {k}")

    def test_load_parser_cases_schema(self):
        cases = unit10_shared.load_parser_cases()
        self.assertGreaterEqual(len(cases), 2)
        for c in cases:
            for k in unit10_shared.REQUIRED_PARSER_CASE_KEYS:
                self.assertIn(k, c, f"parser case missing key: {k}")

    def test_load_runtime_cases_schema(self):
        cases = unit10_shared.load_runtime_cases()
        self.assertGreaterEqual(len(cases), 1)
        for c in cases:
            self.assertIn("case_id", c)
            self.assertIn("topic", c)

    def test_validate_prompt_cases_missing_field_raises(self):
        bad = [{"topic": "X"}]  # missing audience, style, goal
        with self.assertRaises(ValueError):
            unit10_shared.validate_prompt_cases(bad)

    def test_validate_parser_cases_empty_raises(self):
        with self.assertRaises(ValueError):
            unit10_shared.validate_parser_cases([])

    def test_validate_parser_cases_missing_raw_output_raises(self):
        with self.assertRaises(ValueError):
            unit10_shared.validate_parser_cases([{"case_id": "x"}])

    # ---- §4 prompt rendering ----

    def test_render_handwritten_prompt_contains_topic_and_audience(self):
        case = unit10_shared.load_prompt_cases()[0]
        rendered = unit10_shared.render_handwritten_prompt(case)
        self.assertIn(case["topic"], rendered)
        self.assertIn(case["audience"], rendered)

    def test_render_lcel_prompt_equivalent_is_string(self):
        case = unit10_shared.load_prompt_cases()[0]
        result = unit10_shared.render_lcel_prompt_equivalent(case)
        self.assertIsInstance(result, str)
        self.assertIn("ChatPromptTemplate", result)

    # ---- §5 LCEL mapping table ----

    def test_lcel_mapping_table_has_required_keys(self):
        table = unit10_shared.lcel_mapping_table()
        self.assertGreaterEqual(len(table), 3)
        for row in table:
            self.assertIn("phase1", row)
            self.assertIn("framework", row)
            self.assertIn("why_matters", row)

    def test_validate_mapping_table_missing_key_raises(self):
        bad_table = [{"phase1": "x", "framework": "y"}]  # missing why_matters
        with self.assertRaises(ValueError):
            unit10_shared.validate_mapping_table(bad_table)

    def test_render_mapping_table_returns_list_of_str(self):
        lines = unit10_shared.render_mapping_table()
        self.assertIsInstance(lines, list)
        self.assertTrue(all(isinstance(ln, str) for ln in lines))
        self.assertGreater(len(lines), 0)

    # ---- §6 debug view ----

    def test_build_chain_debug_view(self):
        case = unit10_shared.load_prompt_cases()[0]
        view = unit10_shared.build_chain_debug_view(case)
        self.assertIn("PromptTemplate", view["stages"])
        self.assertIn(case["topic"], view["prompt"])
        self.assertIn("input", view)
        self.assertIn("why_now", view)

    def test_render_debug_snapshot_is_list_of_str(self):
        case = unit10_shared.load_prompt_cases()[0]
        view = unit10_shared.build_chain_debug_view(case)
        snapshot = unit10_shared.render_debug_snapshot(view)
        self.assertIsInstance(snapshot, list)
        self.assertTrue(all(isinstance(ln, str) for ln in snapshot))

    # ---- §7 extract_json_object / parse_json_payload ----

    def test_extract_json_object_with_markdown_fence(self):
        raw = '```json\n{"a": 1}\n```'
        extracted = unit10_shared.extract_json_object(raw)
        self.assertEqual(extracted.strip(), '{"a": 1}')

    def test_extract_json_object_without_fence(self):
        raw = 'Here is the result: {"a": 1}'
        extracted = unit10_shared.extract_json_object(raw)
        self.assertIn('"a"', extracted)

    def test_extract_json_object_no_boundary_raises(self):
        raw = "This text has no JSON object at all."
        with self.assertRaises(ValueError):
            unit10_shared.extract_json_object(raw)

    def test_parse_json_payload_valid(self):
        result = unit10_shared.parse_json_payload('{"key": "value"}')
        self.assertEqual(result["key"], "value")

    def test_parse_json_payload_invalid_json_raises(self):
        with self.assertRaises(ValueError):
            unit10_shared.parse_json_payload('{"key": invalid}')

    def test_parse_json_payload_non_dict_raises(self):
        with self.assertRaises(ValueError):
            unit10_shared.parse_json_payload('["a", "b"]')

    # ---- §8 validate_study_card / study_card_from_dict ----

    def test_validate_study_card_valid_case(self):
        cases = unit10_shared.load_parser_cases()
        valid_case = next(c for c in cases if c.get("expect_valid", True) and "study_card_valid" in c["case_id"])
        raw = unit10_shared.extract_json_object(valid_case["raw_output"])
        payload = unit10_shared.parse_json_payload(raw)
        validated = unit10_shared.validate_study_card(payload)
        self.assertEqual(validated["concept"], "LCEL")

    def test_validate_study_card_missing_fields_raises(self):
        with self.assertRaises(ValueError):
            unit10_shared.validate_study_card({"concept": "LCEL", "why_it_exists": "test"})

    def test_validate_study_card_empty_string_raises(self):
        with self.assertRaises(ValueError):
            unit10_shared.validate_study_card({
                "concept": "",
                "why_it_exists": "ok",
                "phase1_handwritten_version": "ok",
                "langchain_version": "ok",
                "pitfall": "ok",
            })

    def test_study_card_from_dict(self):
        card = unit10_shared.study_card_from_dict({
            "concept": "LCEL",
            "why_it_exists": "composable pipe",
            "phase1_handwritten_version": "f-string",
            "langchain_version": "pipe symbol",
            "pitfall": "mixing invoke and stream",
        })
        self.assertEqual(card.concept, "LCEL")
    def test_build_contract_prompt_contains_required_fields(self):
        prompt = unit10_shared.build_contract_prompt()
        for k in unit10_shared.STUDY_CARD_REQUIRED_KEYS:
            self.assertIn(k, prompt)

    # ---- §9 fake model + chain result ----

    def test_build_fake_model_output_has_all_keys(self):
        output = unit10_shared.build_fake_model_output("LCEL", as_json_string=False)
        for k in unit10_shared.STUDY_CARD_REQUIRED_KEYS:
            self.assertIn(k, output)

    def test_build_chain_result_valid_payload(self):
        payload = unit10_shared.build_fake_model_output("LCEL", as_json_string=False)
        result = unit10_shared.build_chain_result("test_01", "LCEL", payload)
        self.assertTrue(result.is_valid)
        self.assertEqual(result.error_message, "")  # empty string when valid
        self.assertEqual(result.study_card["concept"], "LCEL")

    def test_build_chain_result_invalid_payload(self):
        result = unit10_shared.build_chain_result("test_02", "LCEL", {"concept": "LCEL"})
        self.assertFalse(result.is_valid)
        self.assertIsNotNone(result.error_message)

    def test_render_chain_result_returns_list_of_str(self):
        payload = unit10_shared.build_fake_model_output("OutputParser", as_json_string=False)
        result = unit10_shared.build_chain_result("test_03", "OutputParser", payload)
        lines = unit10_shared.render_chain_result(result)
        self.assertIsInstance(lines, list)
        self.assertTrue(all(isinstance(ln, str) for ln in lines))

    # ---- §10 session stats ----

    def test_session_stats_structure(self):
        stats = unit10_shared.session_stats(5, 4, 7)
        self.assertEqual(stats["cases_loaded"], 5)
        self.assertEqual(stats["cases_valid"], 4)
        self.assertEqual(stats["mapping_rows"], 7)
        self.assertIn("pass_rate", stats)

    # ---- §11 backward-compat: lcel_migration and structured_chain_lab still work ----

    def test_lcel_migration_build_chain_debug_view(self):
        case = unit10.load_prompt_cases()[0]
        view = unit10.build_chain_debug_view(case)
        self.assertIn("PromptTemplate", view["stages"])
        self.assertIn(case["topic"], view["prompt"])

    def test_structured_chain_lab_extract_and_validate(self):
        cases = unit10_structured.load_parser_cases()
        raw = unit10_structured.extract_json_object(cases[0]["raw_output"])
        payload = json.loads(raw)
        validated = unit10_structured.validate_study_card(payload)
        self.assertEqual(validated["concept"], "LCEL")
        with self.assertRaises(ValueError):
            unit10_structured.validate_study_card({"concept": "LCEL"})

    # ---- §12 lcel_real_demo pure builders importable without API key ----

    def test_lcel_real_demo_build_functions_importable(self):
        """build_* functions must be importable and callable (with a mock) without API key."""
        # These functions are pure chains — they take an llm arg but don't call the API
        # Just verify they are callable attributes
        self.assertTrue(callable(unit10_real_demo.build_simple_chain))
        self.assertTrue(callable(unit10_real_demo.build_stream_chain))
        self.assertTrue(callable(unit10_real_demo.build_parallel_chain))
        self.assertTrue(callable(unit10_real_demo.build_json_chain))


class Unit11Tests(unittest.TestCase):
    # ---- §1 import safety ----

    def test_unit11_shared_import_safe(self):
        """unit11_shared 在没有 LangGraph / API Key 的情况下也能 import。"""
        self.assertTrue(hasattr(unit11_shared, "REQUIRED_GRAPH_CASE_KEYS"))

    def test_unit11_real_demo_import_safe(self):
        """react_agent_real 在没有 API Key 的情况下也能 import（不 sys.exit）。"""
        self.assertTrue(hasattr(unit11_real_demo, "build_minimal_agent"))

    def test_unit11_real_demo_no_exit_on_import(self):
        """react_agent_real 入口是 run_all_demos()，不是模块级 sys.exit。"""
        self.assertTrue(callable(unit11_real_demo.run_all_demos))
        self.assertTrue(callable(unit11_real_demo.main))

    # ---- §2 constants ----

    def test_valid_routes_constant(self):
        routes = unit11_shared.VALID_ROUTES
        self.assertIn("tool", routes)
        self.assertIn("direct", routes)
        self.assertIn("clarify", routes)

    def test_valid_tool_names_constant(self):
        tools = unit11_shared.VALID_TOOL_NAMES
        for name in ("get_weather", "get_datetime", "calculator", "no_tool"):
            self.assertIn(name, tools)

    def test_required_graph_case_keys(self):
        keys = unit11_shared.REQUIRED_GRAPH_CASE_KEYS
        self.assertIn("question", keys)
        self.assertIn("expected_route", keys)

    def test_required_thread_case_keys(self):
        keys = unit11_shared.REQUIRED_THREAD_CASE_KEYS
        for k in ("question", "expected_tool", "messages"):
            self.assertIn(k, keys)

    # ---- §3 data loading ----

    def test_load_graph_cases_schema(self):
        cases = unit11_shared.load_graph_cases()
        self.assertGreaterEqual(len(cases), 3)
        for c in cases:
            self.assertIn("question", c)
            self.assertIn("expected_route", c)
            self.assertIn(c["expected_route"], unit11_shared.VALID_ROUTES)

    def test_load_thread_cases_schema(self):
        cases = unit11_shared.load_thread_cases()
        self.assertGreaterEqual(len(cases), 2)
        for c in cases:
            for k in unit11_shared.REQUIRED_THREAD_CASE_KEYS:
                self.assertIn(k, c)
            self.assertIsInstance(c["messages"], list)

    def test_load_reducer_cases_schema(self):
        cases = unit11_shared.load_reducer_cases()
        self.assertGreaterEqual(len(cases), 2)
        for c in cases:
            for k in unit11_shared.REQUIRED_REDUCER_CASE_KEYS:
                self.assertIn(k, c)

    def test_load_runtime_cases_schema(self):
        cases = unit11_shared.load_runtime_cases()
        self.assertGreaterEqual(len(cases), 1)
        for c in cases:
            self.assertIn("case_id", c)
            self.assertIn("question", c)

    def test_validate_graph_cases_invalid_route_raises(self):
        bad = [{"question": "test", "expected_route": "invalid_route"}]
        with self.assertRaises(ValueError):
            unit11_shared.validate_graph_cases(bad)

    def test_validate_graph_cases_missing_key_raises(self):
        bad = [{"question": "test"}]
        with self.assertRaises(ValueError):
            unit11_shared.validate_graph_cases(bad)

    def test_validate_thread_cases_missing_key_raises(self):
        bad = [{"question": "test", "messages": []}]  # missing expected_tool
        with self.assertRaises(ValueError):
            unit11_shared.validate_thread_cases(bad)

    def test_validate_thread_cases_empty_raises(self):
        with self.assertRaises(ValueError):
            unit11_shared.validate_thread_cases([])

    # ---- §4 routing ----

    def test_classify_route_tool(self):
        self.assertEqual(unit11_shared.classify_route("帮我计算 3+5"), "tool")
        self.assertEqual(unit11_shared.classify_route("现在几点了"), "tool")
        self.assertEqual(unit11_shared.classify_route("查一下北京天气"), "tool")

    def test_classify_route_clarify(self):
        self.assertEqual(unit11_shared.classify_route(""), "clarify")
        self.assertEqual(unit11_shared.classify_route("ha"), "clarify")

    def test_classify_route_direct(self):
        self.assertEqual(unit11_shared.classify_route("LangGraph 为什么适合复杂工作流"), "direct")

    def test_simulate_graph_path_tool(self):
        path = unit11_shared.simulate_graph_path("帮我计算 3+5")
        self.assertEqual(path[0], "router")
        self.assertIn("tool_node", path)
        self.assertEqual(path[-1], "end")

    def test_simulate_graph_path_direct(self):
        path = unit11_shared.simulate_graph_path("LangGraph 为什么适合复杂工作流")
        self.assertIn("answer_node", path)
        self.assertEqual(path[-1], "end")

    def test_simulate_graph_path_clarify(self):
        path = unit11_shared.simulate_graph_path("")
        self.assertIn("clarify_node", path)
        self.assertEqual(path[-1], "end")

    def test_build_route_explanation_structure(self):
        result = unit11_shared.build_route_explanation("现在几点了", expected_route="tool")
        self.assertEqual(result["actual_route"], "tool")
        self.assertTrue(result["match"])
        self.assertIn("path", result)
        self.assertIn("why", result)

    def test_build_route_explanation_mismatch(self):
        result = unit11_shared.build_route_explanation("帮我算 3+5", expected_route="direct")
        self.assertFalse(result["match"])

    # ---- §5 reducer ----

    def test_append_messages_creates_new_list(self):
        orig = ["A", "B"]
        result = unit11_shared.append_messages(orig, ["C"])
        self.assertEqual(result, ["A", "B", "C"])
        self.assertEqual(orig, ["A", "B"])  # 原列表不变

    def test_append_messages_empty_new(self):
        orig = ["A"]
        result = unit11_shared.append_messages(orig, [])
        self.assertEqual(result, ["A"])

    def test_reduce_state_messages_append(self):
        state = {"messages": ["A", "B"], "route": "tool"}
        delta = {"messages": ["C"]}
        new_state = unit11_shared.reduce_state(state, delta)
        self.assertEqual(new_state["messages"], ["A", "B", "C"])
        self.assertEqual(new_state["route"], "tool")  # 未变

    def test_reduce_state_field_overwrite(self):
        state = {"messages": ["A"], "route": "tool", "tool_name": "calculator"}
        delta = {"route": "direct"}
        new_state = unit11_shared.reduce_state(state, delta)
        self.assertEqual(new_state["route"], "direct")  # 覆盖
        self.assertEqual(new_state["tool_name"], "calculator")  # 未变
        self.assertEqual(new_state["messages"], ["A"])  # 未变

    def test_reduce_state_empty_delta(self):
        state = {"messages": ["A"], "route": "direct"}
        new_state = unit11_shared.reduce_state(state, {})
        self.assertEqual(new_state["messages"], ["A"])
        self.assertEqual(new_state["route"], "direct")

    def test_reduce_state_does_not_mutate_original(self):
        state = {"messages": ["A"], "route": "tool"}
        _ = unit11_shared.reduce_state(state, {"messages": ["B"]})
        self.assertEqual(state["messages"], ["A"])  # 原state不变

    def test_build_reducer_trace_message_count(self):
        from pathlib import Path
        cases = unit11_shared.load_reducer_cases()
        # reducer_01：初始1条，delta追加2条 → 最终3条
        case01 = next(c for c in cases if c["case_id"] == "reducer_01_tool_flow")
        initial = case01["initial_state"]
        delta = case01["delta"]
        from dataclasses import fields
        node_delta = unit11_shared.NodeDelta(
            node_name="tool_node",
            messages=delta.get("messages", []),
            overrides={k: v for k, v in delta.items() if k != "messages"},
        )
        trace = unit11_shared.build_reducer_trace(initial, [node_delta])
        final_count = len(list(trace.final_state.get("messages", [])))
        self.assertEqual(final_count, case01["expected_messages_count"])

    def test_render_reducer_trace_returns_strings(self):
        state = {"messages": ["A"], "route": "tool"}
        nd = unit11_shared.NodeDelta("test_node", messages=["B"], overrides={"route": "done"})
        trace = unit11_shared.build_reducer_trace(state, [nd])
        lines = unit11_shared.render_reducer_trace(trace)
        self.assertIsInstance(lines, list)
        self.assertTrue(all(isinstance(l, str) for l in lines))

    # ---- §6 tool selection ----

    def test_select_tool_datetime(self):
        self.assertEqual(unit11_shared.select_tool("现在几点了"), "get_datetime")

    def test_select_tool_weather(self):
        self.assertEqual(unit11_shared.select_tool("北京天气如何"), "get_weather")

    def test_select_tool_calculator(self):
        self.assertEqual(unit11_shared.select_tool("请帮我算一下 24 / 3"), "calculator")

    def test_select_tool_no_tool(self):
        self.assertEqual(unit11_shared.select_tool("你好啊"), "no_tool")

    def test_build_tool_selection_trace(self):
        trace = unit11_shared.build_tool_selection_trace("现在几点了")
        self.assertEqual(trace["selected_tool"], "get_datetime")
        self.assertIn("reasoning", trace)
        self.assertIn("question", trace)

    # ---- §7 thread summary ----

    def test_summarize_thread_keep_last(self):
        messages = [
            {"role": "user", "content": "我学完了 LangGraph"},
            {"role": "assistant", "content": "下一步去学 RAG"},
        ]
        summary = unit11_shared.summarize_thread(messages, keep_last=1)
        self.assertEqual(len(summary["recent_messages"]), 1)
        self.assertEqual(summary["recent_messages"][0]["role"], "assistant")

    def test_summarize_thread_topics(self):
        messages = [
            {"role": "user", "content": "我学完了 LangGraph"},
            {"role": "assistant", "content": "下一步去学 RAG"},
        ]
        summary = unit11_shared.summarize_thread(messages)
        self.assertIn("LangGraph", summary["mentioned_topics"])
        self.assertIn("RAG", summary["mentioned_topics"])

    def test_summarize_thread_total_count(self):
        messages = [{"role": "user", "content": f"消息{i}"} for i in range(5)]
        summary = unit11_shared.summarize_thread(messages, keep_last=2)
        self.assertEqual(summary["total_messages"], 5)
        self.assertEqual(summary["kept_messages"], 2)

    def test_extract_topics_custom_keywords(self):
        messages = [{"role": "user", "content": "我在学习 TestTopic"}]
        topics = unit11_shared.extract_topics(
            messages, topic_keywords={"TestTopic": "CustomTopic"}
        )
        self.assertIn("CustomTopic", topics)

    def test_extract_topics_no_duplicates(self):
        messages = [
            {"role": "user", "content": "LangGraph 很好"},
            {"role": "user", "content": "LangGraph 还不错"},
        ]
        topics = unit11_shared.extract_topics(messages)
        self.assertEqual(topics.count("LangGraph"), 1)

    # ---- §8 backward-compat: legacy module functions still work ----

    def test_state_graph_lab_classify_route(self):
        self.assertEqual(unit11.classify_route("帮我计算 3+5"), "tool")
        self.assertEqual(unit11.classify_route(""), "clarify")
        self.assertEqual(unit11.classify_route("LangGraph 为什么适合复杂工作流"), "direct")

    def test_tool_workflow_agent_select_tool_and_summary(self):
        self.assertEqual(unit11_tools.select_tool("现在几点了"), "get_datetime")
        summary = unit11_tools.summarize_thread(
            [
                {"role": "user", "content": "我学完了 LangGraph"},
                {"role": "assistant", "content": "下一步去学 RAG"},
            ]
        )
        self.assertIn("LangGraph", summary["mentioned_topics"])
        self.assertIn("RAG", summary["mentioned_topics"])

    # ---- §9 react_agent_real pure builder functions importable without API key ----

    def test_react_agent_real_pure_builders_callable(self):
        self.assertTrue(callable(unit11_real_demo.build_minimal_agent))
        self.assertTrue(callable(unit11_real_demo.build_memory_agent))
        self.assertTrue(callable(unit11_real_demo.build_custom_state_graph))

    def test_react_agent_real_tools_importable(self):
        """TOOLS list and tool functions must be importable without API key."""
        self.assertTrue(hasattr(unit11_real_demo, "TOOLS"))
        self.assertGreater(len(unit11_real_demo.TOOLS), 0)

    def test_react_agent_real_check_env_returns_bool(self):
        """_check_env() must return bool, never sys.exit()."""
        result = unit11_real_demo._check_env()
        self.assertIsInstance(result, bool)

    # ---- §10 runtime result helpers ----

    def test_build_runtime_result_structure(self):
        result = unit11_shared.build_runtime_result(
            case_id="test_01",
            question="现在几点了",
            route="tool",
            answer="工具路径：时间是 10:00",
            tool_name="get_datetime",
        )
        self.assertEqual(result.case_id, "test_01")
        self.assertEqual(result.route, "tool")
        self.assertIsInstance(result.path, list)
        self.assertGreater(len(result.path), 0)

    def test_render_runtime_result_returns_strings(self):
        result = unit11_shared.build_runtime_result(
            "test_02", "LangGraph 为什么", "direct", "直接回答"
        )
        lines = unit11_shared.render_runtime_result(result)
        self.assertIsInstance(lines, list)
        self.assertTrue(all(isinstance(l, str) for l in lines))

    # ---- §11 session stats ----

    def test_session_stats_structure(self):
        stats = unit11_shared.session_stats(8, 5, 7, 4)
        self.assertEqual(stats["graph_cases_loaded"], 8)
        self.assertEqual(stats["thread_cases_loaded"], 5)
        self.assertIn("route_pass_rate", stats)
        self.assertIn("tool_pass_rate", stats)


class Unit12Tests(unittest.TestCase):
    def test_lexical_vectorizer_name_exposes_teaching_boundary(self):
        self.assertIs(local_embeddings.LocalEmbeddings, local_embeddings.LexicalVectorizer)

    def test_cjk_tokenizer_uses_bigrams_not_whole_sentences(self):
        self.assertEqual(local_embeddings.tokenize("RAG 标准流程"), ["rag", "标准", "准流", "流程"])


    # ---- §1 Import safety ----

    def test_unit12_shared_import_safe(self):
        """unit12_shared must be importable without API key or LangChain."""
        self.assertTrue(hasattr(unit12_shared, "REQUIRED_QUESTION_CASE_KEYS"))

    def test_retrieval_basics_import_safe(self):
        self.assertTrue(hasattr(unit12, "chunk_text"))
        self.assertTrue(hasattr(unit12, "retrieve_chunks"))

    def test_local_rag_qa_import_safe(self):
        self.assertTrue(hasattr(unit12_qa, "build_grounded_prompt"))
        self.assertTrue(hasattr(unit12_qa, "build_offline_answer"))

    # ---- §2 Constants ----

    def test_required_question_case_keys(self):
        keys = unit12_shared.REQUIRED_QUESTION_CASE_KEYS
        for k in ("case_id", "question", "expected_source_ids"):
            self.assertIn(k, keys)

    def test_required_retrieval_case_keys(self):
        keys = unit12_shared.REQUIRED_RETRIEVAL_CASE_KEYS
        for k in ("case_id", "query", "expected_top_source"):
            self.assertIn(k, keys)

    def test_required_chunk_case_keys(self):
        keys = unit12_shared.REQUIRED_CHUNK_CASE_KEYS
        for k in ("case_id", "text", "chunk_size", "chunk_overlap", "expected_chunk_count"):
            self.assertIn(k, keys)

    def test_valid_source_ids_constant(self):
        ids = unit12_shared.VALID_SOURCE_IDS
        for sid in ("rag-basics", "langchain-lcel", "langgraph-workflow"):
            self.assertIn(sid, ids)

    def test_grounded_constraint_phrase(self):
        self.assertIn(
            unit12_shared.GROUNDED_CONSTRAINT_PHRASE,
            unit12_shared.build_grounded_prompt("test", []),
        )

    # ---- §3 Data loading & validation ----

    def test_load_question_cases_schema(self):
        cases = unit12_shared.load_question_cases()
        self.assertGreaterEqual(len(cases), 3)
        for c in cases:
            for k in unit12_shared.REQUIRED_QUESTION_CASE_KEYS:
                self.assertIn(k, c, f"question case missing key: {k}")
            self.assertIsInstance(c["expected_source_ids"], list)

    def test_load_retrieval_cases_schema(self):
        cases = unit12_shared.load_retrieval_cases()
        self.assertGreaterEqual(len(cases), 3)
        for c in cases:
            for k in unit12_shared.REQUIRED_RETRIEVAL_CASE_KEYS:
                self.assertIn(k, c)

    def test_load_chunk_cases_schema(self):
        cases = unit12_shared.load_chunk_cases()
        self.assertGreaterEqual(len(cases), 3)
        for c in cases:
            for k in unit12_shared.REQUIRED_CHUNK_CASE_KEYS:
                self.assertIn(k, c)

    def test_validate_question_cases_missing_key_raises(self):
        bad = [{"question": "test"}]  # missing case_id and expected_source_ids
        with self.assertRaises(ValueError):
            unit12_shared.validate_question_cases(bad)

    def test_validate_question_cases_empty_raises(self):
        with self.assertRaises(ValueError):
            unit12_shared.validate_question_cases([])

    def test_validate_retrieval_cases_missing_key_raises(self):
        bad = [{"case_id": "x", "query": "test"}]  # missing expected_top_source
        with self.assertRaises(ValueError):
            unit12_shared.validate_retrieval_cases(bad)

    def test_validate_chunk_cases_empty_raises(self):
        with self.assertRaises(ValueError):
            unit12_shared.validate_chunk_cases([])

    # ---- §4 Source document loading ----

    def test_load_source_documents_count(self):
        docs = unit12_shared.load_source_documents()
        self.assertGreaterEqual(len(docs), 3, "Should load at least 3 source docs")

    def test_source_document_fields(self):
        docs = unit12_shared.load_source_documents()
        for doc in docs:
            self.assertTrue(hasattr(doc, "id"))
            self.assertTrue(hasattr(doc, "title"))
            self.assertTrue(hasattr(doc, "source"))
            self.assertTrue(hasattr(doc, "content"))
            self.assertTrue(hasattr(doc, "char_count"))

    def test_source_document_char_count_positive(self):
        docs = unit12_shared.load_source_documents()
        for doc in docs:
            self.assertGreater(doc.char_count, 50, f"{doc.source} char_count too small")

    def test_source_document_title_extracted(self):
        docs = unit12_shared.load_source_documents()
        rag_doc = next(d for d in docs if d.id == "rag-basics")
        self.assertIn("RAG", rag_doc.title)

    # ---- §5 Chunking ----

    def test_chunk_text_basic_overlap(self):
        """chunk_text must produce overlap between adjacent chunks."""
        text = "abcdefghij" * 8  # 80 chars
        chunks = unit12_shared.chunk_text(text, chunk_size=20, chunk_overlap=5)
        self.assertGreater(len(chunks), 1)
        self.assertEqual(chunks[0][-5:], chunks[1][:5])  # overlap region matches

    def test_chunk_text_empty_returns_empty(self):
        self.assertEqual(unit12_shared.chunk_text(""), [])

    def test_chunk_text_short_text_one_chunk(self):
        chunks = unit12_shared.chunk_text("hello", chunk_size=20, chunk_overlap=5)
        self.assertEqual(len(chunks), 1)
        self.assertEqual(chunks[0], "hello")

    def test_chunk_text_bad_chunk_size_raises(self):
        with self.assertRaises(ValueError):
            unit12_shared.chunk_text("abc", chunk_size=0)

    def test_chunk_text_bad_overlap_raises(self):
        with self.assertRaises(ValueError):
            unit12_shared.chunk_text("abc", chunk_size=5, chunk_overlap=5)

    def test_chunk_text_expected_counts(self):
        """Verify chunk counts for all chunk_cases.json cases."""
        for case in unit12_shared.load_chunk_cases():
            chunks = unit12_shared.chunk_text(
                case["text"],
                chunk_size=case["chunk_size"],
                chunk_overlap=case["chunk_overlap"],
            )
            self.assertEqual(
                len(chunks),
                case["expected_chunk_count"],
                f"[{case['case_id']}] expected {case['expected_chunk_count']} chunks, got {len(chunks)}",
            )

    def test_build_chunk_records_metadata(self):
        """ChunkRecord must carry full metadata: offset, char_count, source_title."""
        docs = unit12_shared.load_source_documents()
        rag_doc = next(d for d in docs if d.id == "rag-basics")
        records = unit12_shared.build_chunk_records(rag_doc, chunk_size=200, chunk_overlap=40)
        self.assertGreater(len(records), 0)
        first = records[0]
        self.assertEqual(first.chunk_id, "rag-basics#0")
        self.assertEqual(first.start_offset, 0)
        self.assertGreater(first.end_offset, 0)
        self.assertEqual(first.char_count, first.end_offset - first.start_offset)
        self.assertEqual(first.source_id, "rag-basics")
        self.assertIn("RAG", first.source_title)

    def test_chunk_all_documents_total(self):
        """chunk_all_documents must produce chunks for every document."""
        docs = unit12_shared.load_source_documents()
        all_chunks = unit12_shared.chunk_all_documents(docs)
        self.assertGreater(len(all_chunks), len(docs))  # at least 1 chunk per doc
        source_ids = {c.source_id for c in all_chunks}
        for doc in docs:
            self.assertIn(doc.id, source_ids)

    # ---- §6 Retrieval ----

    def test_rank_chunks_returns_retrieval_hits(self):
        docs = unit12_shared.load_source_documents()
        chunks = unit12_shared.chunk_all_documents(docs)
        hits = unit12_shared.rank_chunks("RAG", chunks, top_k=3)
        self.assertEqual(len(hits), 3)
        for hit in hits:
            self.assertTrue(hasattr(hit, "rank"))
            self.assertTrue(hasattr(hit, "score"))
            self.assertTrue(hasattr(hit, "source_id"))
            self.assertTrue(hasattr(hit, "content"))

    def test_rank_chunks_sorted_descending(self):
        docs = unit12_shared.load_source_documents()
        chunks = unit12_shared.chunk_all_documents(docs)
        hits = unit12_shared.rank_chunks("RAG", chunks, top_k=3)
        scores = [h.score for h in hits]
        self.assertEqual(scores, sorted(scores, reverse=True))

    def test_rank_chunks_top_k_honored(self):
        docs = unit12_shared.load_source_documents()
        chunks = unit12_shared.chunk_all_documents(docs)
        hits_2 = unit12_shared.rank_chunks("test", chunks, top_k=2)
        self.assertEqual(len(hits_2), 2)

    def test_rank_chunks_rag_query_hits_rag_source(self):
        """Query about RAG must produce at least one hit from rag-basics."""
        docs = unit12_shared.load_source_documents()
        chunks = unit12_shared.chunk_all_documents(docs)
        hits = unit12_shared.rank_chunks("RAG \u7684\u6807\u51c6\u6d41\u7a0b", chunks, top_k=3)
        source_ids = [h.source_id for h in hits]
        self.assertIn("rag-basics", source_ids)

    # ---- §7 Context assembly & Prompt ----

    def test_format_context_block_contains_source(self):
        docs = unit12_shared.load_source_documents()
        chunks = unit12_shared.chunk_all_documents(docs)
        hits = unit12_shared.rank_chunks("RAG", chunks, top_k=2)
        ctx_text = unit12_shared.format_context_block(hits)
        self.assertIn("[", ctx_text)
        self.assertIn("]", ctx_text)  # source attribution brackets present

    def test_build_context_block_structure(self):
        docs = unit12_shared.load_source_documents()
        chunks = unit12_shared.chunk_all_documents(docs)
        hits = unit12_shared.rank_chunks("RAG", chunks, top_k=2)
        ctx = unit12_shared.build_context_block("RAG \u662f\u4ec0\u4e48", hits)
        self.assertEqual(len(ctx.hits), 2)
        self.assertEqual(len(ctx.source_citations), 2)
        self.assertIsInstance(ctx.formatted_text, str)
        self.assertGreater(len(ctx.formatted_text), 0)

    def test_build_grounded_prompt_contains_constraint(self):
        docs = unit12_shared.load_source_documents()
        chunks = unit12_shared.chunk_all_documents(docs)
        hits = unit12_shared.rank_chunks("RAG", chunks, top_k=2)
        prompt = unit12_shared.build_grounded_prompt("RAG \u662f\u4ec0\u4e48", hits)
        self.assertIn(unit12_shared.GROUNDED_CONSTRAINT_PHRASE, prompt)

    def test_build_grounded_prompt_contains_question(self):
        docs = unit12_shared.load_source_documents()
        chunks = unit12_shared.chunk_all_documents(docs)
        hits = unit12_shared.rank_chunks("RAG", chunks, top_k=2)
        question = "RAG \u662f\u4ec0\u4e48"
        prompt = unit12_shared.build_grounded_prompt(question, hits)
        self.assertIn(question, prompt)

    def test_build_fallback_answer_no_hits(self):
        answer = unit12_shared.build_fallback_answer("test question", "no_hits")
        self.assertIsInstance(answer, str)
        self.assertGreater(len(answer), 10)

    def test_build_fallback_answer_low_score(self):
        answer = unit12_shared.build_fallback_answer("test question", "low_score")
        self.assertIsInstance(answer, str)

    # ---- §8 Grounded answer generation ----

    def test_build_grounded_answer_with_hits(self):
        docs = unit12_shared.load_source_documents()
        chunks = unit12_shared.chunk_all_documents(docs)
        hits = unit12_shared.rank_chunks("RAG \u6807\u51c6\u6d41\u7a0b", chunks, top_k=3)
        result = unit12_shared.build_grounded_answer("RAG \u6807\u51c6\u6d41\u7a0b", hits)
        self.assertTrue(result.has_hits)
        self.assertGreater(len(result.source_citations), 0)
        self.assertIsInstance(result.answer, str)
        self.assertEqual(result.fallback_reason, "")

    def test_build_grounded_answer_no_hits_fallback(self):
        result = unit12_shared.build_grounded_answer(
            "Kubernetes \u8c03\u5ea6\u7b56\u7565", [], min_score=0.01
        )
        self.assertFalse(result.has_hits)
        self.assertEqual(result.source_citations, [])
        self.assertIn("fallback_reason", result.__dataclass_fields__)
        self.assertIsInstance(result.fallback_reason, str)

    def test_build_grounded_answer_low_score_fallback(self):
        docs = unit12_shared.load_source_documents()
        chunks = unit12_shared.chunk_all_documents(docs)
        # Use a very high min_score to force fallback even with real hits
        hits = unit12_shared.rank_chunks("abcxyz1234", chunks, top_k=3)
        result = unit12_shared.build_grounded_answer("abcxyz1234", hits, min_score=0.99)
        self.assertFalse(result.has_hits)

    # ---- §9 Citation preview & debug snapshot ----

    def test_build_citation_preview_returns_strings(self):
        docs = unit12_shared.load_source_documents()
        chunks = unit12_shared.chunk_all_documents(docs)
        hits = unit12_shared.rank_chunks("RAG", chunks, top_k=3)
        lines = unit12_shared.build_citation_preview(hits)
        self.assertIsInstance(lines, list)
        self.assertEqual(len(lines), 3)
        self.assertTrue(all(isinstance(ln, str) for ln in lines))

    def test_build_retrieval_debug_snapshot_structure(self):
        docs = unit12_shared.load_source_documents()
        chunks = unit12_shared.chunk_all_documents(docs)
        hits = unit12_shared.rank_chunks("RAG", chunks, top_k=3)
        snap = unit12_shared.build_retrieval_debug_snapshot("RAG", chunks, hits)
        self.assertIn("question", snap)
        self.assertIn("total_chunks_searched", snap)
        self.assertIn("hits_returned", snap)
        self.assertIn("top_score", snap)
        self.assertIn("has_signal", snap)
        self.assertEqual(snap["total_chunks_searched"], len(chunks))
        self.assertEqual(snap["hits_returned"], 3)

    def test_render_retrieval_debug_snapshot_returns_strings(self):
        docs = unit12_shared.load_source_documents()
        chunks = unit12_shared.chunk_all_documents(docs)
        hits = unit12_shared.rank_chunks("RAG", chunks, top_k=2)
        snap = unit12_shared.build_retrieval_debug_snapshot("RAG", chunks, hits)
        lines = unit12_shared.render_retrieval_debug_snapshot(snap)
        self.assertIsInstance(lines, list)
        self.assertTrue(all(isinstance(ln, str) for ln in lines))

    # ---- §10 Session stats ----

    def test_session_stats_structure(self):
        stats = unit12_shared.session_stats(3, 9, 6)
        self.assertEqual(stats["docs_loaded"], 3)
        self.assertEqual(stats["chunks_built"], 9)
        self.assertEqual(stats["cases_validated"], 6)
        self.assertEqual(stats["avg_chunks_per_doc"], 3.0)

    def test_session_stats_zero_division_safe(self):
        stats = unit12_shared.session_stats(0, 0, 0)
        self.assertEqual(stats["avg_chunks_per_doc"], 0)

    # ---- §11 Backward-compat: retrieval_basics dict-format API ----

    def test_backward_compat_chunk_text(self):
        """retrieval_basics.chunk_text must still work (used by existing tests)."""
        text = "abcdefghij" * 8
        chunks = unit12.chunk_text(text, chunk_size=20, chunk_overlap=5)
        self.assertGreater(len(chunks), 1)
        self.assertEqual(chunks[0][-5:], chunks[1][:5])

    def test_backward_compat_retrieve_chunks(self):
        """retrieval_basics.retrieve_chunks must return dicts with 'score' and 'content'."""
        docs = unit12.load_source_documents()
        chunks = unit12.chunk_documents(docs)
        hits = unit12.retrieve_chunks("RAG \u7684\u6807\u51c6\u6d41\u7a0b", chunks, top_k=2)
        self.assertEqual(len(hits), 2)
        for hit in hits:
            self.assertIn("score", hit)
            self.assertIn("content", hit)
        joined = " ".join(str(hit["content"]) for hit in hits)
        self.assertIn("RAG", joined)

    def test_backward_compat_grounded_prompt_contains_keyword(self):
        """local_rag_qa.build_grounded_prompt must contain '参考片段' for existing tests."""
        docs = unit12.load_source_documents()
        chunks = unit12.chunk_documents(docs)
        hits = unit12.retrieve_chunks("RAG \u7684\u6807\u51c6\u6d41\u7a0b", chunks, top_k=2)
        prompt = unit12_qa.build_grounded_prompt("RAG \u7684\u6807\u51c6\u6d41\u7a0b", hits)
        self.assertIn("\u53c2\u8003\u7247\u6bb5", prompt)


class Unit13Tests(unittest.TestCase):

    # ---- §1 Import safety ----

    def test_unit13_shared_import_safe(self):
        """unit13_shared must be importable with no API key, no chromadb."""
        self.assertTrue(hasattr(unit13_shared, "REQUIRED_FILTER_CASE_KEYS"))

    def test_unit13_vectordb_import_safe(self):
        """vectordb_basics_new must be importable without API key."""
        self.assertTrue(hasattr(unit13, "load_filter_cases"))
        self.assertTrue(hasattr(unit13, "metadata_filter_match"))
        self.assertTrue(hasattr(unit13, "choose_index_strategy"))

    def test_unit13_persist_import_safe(self):
        """persistent_rag must be importable without chromadb installed."""
        self.assertTrue(hasattr(unit13_persist, "load_source_documents"))
        self.assertTrue(hasattr(unit13_persist, "build_source_manifest"))
        self.assertTrue(hasattr(unit13_persist, "diff_manifests"))

    # ---- §2 Constants ----

    def test_required_filter_case_keys(self):
        keys = unit13_shared.REQUIRED_FILTER_CASE_KEYS
        for k in ("case_id", "metadata", "filter", "expected"):
            self.assertIn(k, keys)

    def test_required_strategy_case_keys(self):
        keys = unit13_shared.REQUIRED_STRATEGY_CASE_KEYS
        for k in ("case_id", "doc_count", "update_frequency", "expected_engine"):
            self.assertIn(k, keys)

    def test_required_manifest_case_keys(self):
        keys = unit13_shared.REQUIRED_MANIFEST_CASE_KEYS
        for k in ("case_id", "previous", "current", "expected_needs_rebuild"):
            self.assertIn(k, keys)

    def test_valid_operators(self):
        ops = unit13_shared.VALID_OPERATORS
        for op in ("$eq", "$in", "$gte", "$lte"):
            self.assertIn(op, ops)

    # ---- §3 Data loading & validation ----

    def test_load_filter_cases_schema(self):
        cases = unit13_shared.load_filter_cases()
        self.assertGreaterEqual(len(cases), 12)
        for c in cases:
            for k in unit13_shared.REQUIRED_FILTER_CASE_KEYS:
                self.assertIn(k, c, f"filter case missing key: {k}")

    def test_load_strategy_cases_schema(self):
        cases = unit13_shared.load_strategy_cases()
        self.assertGreaterEqual(len(cases), 5)
        for c in cases:
            for k in unit13_shared.REQUIRED_STRATEGY_CASE_KEYS:
                self.assertIn(k, c)
            self.assertIn(c["update_frequency"], unit13_shared.VALID_UPDATE_FREQUENCIES)

    def test_load_manifest_cases_schema(self):
        cases = unit13_shared.load_manifest_cases()
        self.assertGreaterEqual(len(cases), 4)
        for c in cases:
            for k in unit13_shared.REQUIRED_MANIFEST_CASE_KEYS:
                self.assertIn(k, c)
            self.assertIsInstance(c["previous"], dict)
            self.assertIsInstance(c["current"], dict)

    def test_validate_filter_cases_missing_key_raises(self):
        bad = [{"case_id": "x", "metadata": {}}]  # missing filter and expected
        with self.assertRaises(ValueError):
            unit13_shared.validate_filter_cases(bad)

    def test_validate_filter_cases_empty_raises(self):
        with self.assertRaises(ValueError):
            unit13_shared.validate_filter_cases([])

    def test_validate_strategy_cases_bad_frequency_raises(self):
        bad = [{"case_id": "x", "doc_count": 100, "update_frequency": "weekly",
                "expected_engine": "Chroma"}]
        with self.assertRaises(ValueError):
            unit13_shared.validate_strategy_cases(bad)

    def test_validate_manifest_cases_missing_key_raises(self):
        bad = [{"case_id": "x", "previous": {}}]  # missing current and expected_needs_rebuild
        with self.assertRaises(ValueError):
            unit13_shared.validate_manifest_cases(bad)

    def test_load_source_documents_count_and_content(self):
        docs = unit13_shared.load_unit13_source_documents()
        self.assertGreaterEqual(len(docs), 2)
        for doc in docs:
            self.assertIn("source", doc)
            self.assertIn("content", doc)
            self.assertGreater(len(doc["content"]), 50)

    # ---- §4 metadata_filter_match - operators ----

    def test_filter_match_eq_true(self):
        self.assertTrue(unit13_shared.metadata_filter_match(
            {"topic": "rag"}, {"topic": {"$eq": "rag"}}
        ))

    def test_filter_match_eq_false(self):
        self.assertFalse(unit13_shared.metadata_filter_match(
            {"topic": "langchain"}, {"topic": {"$eq": "rag"}}
        ))

    def test_filter_match_shorthand_syntax(self):
        self.assertTrue(unit13_shared.metadata_filter_match(
            {"topic": "rag"}, {"topic": "rag"}
        ))

    def test_filter_match_in_true(self):
        self.assertTrue(unit13_shared.metadata_filter_match(
            {"topic": "vectordb"}, {"topic": {"$in": ["rag", "vectordb"]}}
        ))

    def test_filter_match_in_false(self):
        self.assertFalse(unit13_shared.metadata_filter_match(
            {"topic": "langchain"}, {"topic": {"$in": ["rag", "vectordb"]}}
        ))

    def test_filter_match_gte_true(self):
        self.assertTrue(unit13_shared.metadata_filter_match(
            {"score": 95}, {"score": {"$gte": 90}}
        ))

    def test_filter_match_lte_true(self):
        self.assertTrue(unit13_shared.metadata_filter_match(
            {"score": 70}, {"score": {"$lte": 75}}
        ))

    def test_filter_match_and_all_true(self):
        self.assertTrue(unit13_shared.metadata_filter_match(
            {"topic": "rag", "score": 95},
            {"$and": [{"topic": {"$eq": "rag"}}, {"score": {"$gte": 90}}]},
        ))

    def test_filter_match_and_partial_false(self):
        self.assertFalse(unit13_shared.metadata_filter_match(
            {"topic": "rag", "score": 75},
            {"$and": [{"topic": {"$eq": "rag"}}, {"score": {"$gte": 90}}]},
        ))

    def test_filter_match_or_first_true(self):
        self.assertTrue(unit13_shared.metadata_filter_match(
            {"topic": "rag", "score": 60},
            {"$or": [{"topic": {"$eq": "rag"}}, {"score": {"$gte": 90}}]},
        ))

    def test_filter_match_or_none_false(self):
        self.assertFalse(unit13_shared.metadata_filter_match(
            {"topic": "langchain", "score": 70},
            {"$or": [{"topic": {"$eq": "rag"}}, {"score": {"$gte": 90}}]},
        ))

    def test_filter_match_missing_field_returns_false(self):
        self.assertFalse(unit13_shared.metadata_filter_match(
            {"score": 95}, {"topic": {"$eq": "rag"}}
        ))

    def test_filter_match_null_filter_returns_true(self):
        self.assertTrue(unit13_shared.metadata_filter_match({"topic": "rag"}, None))
        self.assertTrue(unit13_shared.metadata_filter_match({"topic": "rag"}, {}))

    # ---- §5 apply_metadata_filter ----

    def test_apply_metadata_filter_count(self):
        records = [
            {"topic": "rag", "score": 95},
            {"topic": "langchain", "score": 80},
            {"topic": "rag", "score": 60},
        ]
        result = unit13_shared.apply_metadata_filter(records, {"topic": {"$eq": "rag"}})
        self.assertEqual(len(result), 2)

    def test_apply_metadata_filter_null_returns_all(self):
        records = [{"a": 1}, {"a": 2}]
        result = unit13_shared.apply_metadata_filter(records, None)
        self.assertEqual(len(result), 2)

    # ---- §6 validate_filter_expression ----

    def test_validate_filter_expression_valid_returns_empty(self):
        errors = unit13_shared.validate_filter_expression({"topic": {"$eq": "rag"}})
        self.assertEqual(errors, [])

    def test_validate_filter_expression_unknown_op_returns_error(self):
        errors = unit13_shared.validate_filter_expression({"topic": {"$regex": ".*"}})
        self.assertGreater(len(errors), 0)
        self.assertIn("$regex", errors[0])

    # ---- §7 choose_index_strategy ----

    def test_strategy_small_dataset_returns_inmemory(self):
        decision = unit13_shared.choose_index_strategy(100, "low")
        self.assertIn("InMemory", decision.engine)
        self.assertEqual(decision.doc_count, 100)
        self.assertEqual(decision.update_frequency, "low")

    def test_strategy_medium_high_returns_chromadb(self):
        decision = unit13_shared.choose_index_strategy(50_000, "high")
        self.assertEqual(decision.engine, "ChromaDB")

    def test_strategy_medium_low_returns_faiss(self):
        decision = unit13_shared.choose_index_strategy(50_000, "low")
        self.assertEqual(decision.engine, "FAISS")

    def test_strategy_large_dataset_returns_hnsw(self):
        decision = unit13_shared.choose_index_strategy(500_000, "low")
        self.assertIn("FAISS", decision.engine)
        self.assertIn("200k", decision.reason)

    def test_strategy_decision_has_summary(self):
        decision = unit13_shared.choose_index_strategy(1000, "medium")
        summary = decision.summary()
        self.assertIsInstance(summary, str)
        self.assertIn(decision.engine, summary)

    # ---- §8 build_source_manifest ----

    def test_build_source_manifest_keys_match_sources(self):
        docs = [
            {"id": "a", "source": "a.md", "content": "content a"},
            {"id": "b", "source": "b.md", "content": "content b"},
        ]
        manifest = unit13_shared.build_source_manifest(docs)
        self.assertIn("a.md", manifest)
        self.assertIn("b.md", manifest)
        self.assertEqual(len(manifest), 2)

    def test_build_source_manifest_hash_is_hex(self):
        docs = [{"id": "a", "source": "a.md", "content": "hello"}]
        manifest = unit13_shared.build_source_manifest(docs)
        h = manifest["a.md"]
        self.assertIsInstance(h, str)
        self.assertGreater(len(h), 10)

    # ---- §9 diff_manifests ----

    def test_diff_empty_to_nonempty_all_added(self):
        current = {"a.md": "hash1", "b.md": "hash2"}
        diff = unit13_shared.diff_manifests({}, current)
        self.assertEqual(sorted(diff.added), ["a.md", "b.md"])
        self.assertEqual(diff.removed, [])
        self.assertEqual(diff.changed, [])

    def test_diff_no_change(self):
        manifest = {"a.md": "hash1"}
        diff = unit13_shared.diff_manifests(manifest, manifest)
        self.assertFalse(diff.has_changes())
        self.assertEqual(diff.total_changes(), 0)

    def test_diff_content_changed(self):
        prev = {"a.md": "hash1"}
        curr = {"a.md": "hash2"}
        diff = unit13_shared.diff_manifests(prev, curr)
        self.assertIn("a.md", diff.changed)
        self.assertEqual(diff.added, [])
        self.assertEqual(diff.removed, [])

    def test_diff_doc_removed(self):
        prev = {"a.md": "hash1", "b.md": "hash2"}
        curr = {"a.md": "hash1"}
        diff = unit13_shared.diff_manifests(prev, curr)
        self.assertIn("b.md", diff.removed)
        self.assertEqual(diff.added, [])
        self.assertEqual(diff.changed, [])

    # ---- §10 needs_rebuild ----

    def test_needs_rebuild_true_when_added(self):
        diff = unit13_shared.ManifestDiff(added=["x.md"], removed=[], changed=[])
        self.assertTrue(unit13_shared.needs_rebuild(diff))

    def test_needs_rebuild_false_when_empty(self):
        diff = unit13_shared.ManifestDiff(added=[], removed=[], changed=[])
        self.assertFalse(unit13_shared.needs_rebuild(diff))

    def test_needs_rebuild_backward_compat_dict(self):
        """needs_rebuild must also accept dict format for backward compatibility."""
        self.assertTrue(unit13_shared.needs_rebuild({"added": ["a.md"], "removed": [], "changed": []}))
        self.assertFalse(unit13_shared.needs_rebuild({"added": [], "removed": [], "changed": []}))

    # ---- §11 docs_to_chunk_records ----

    def test_chunk_records_have_full_metadata(self):
        docs = [{"id": "test-doc", "source": "test-doc.md", "content": "A" * 300}]
        records = unit13_shared.docs_to_chunk_records(docs, chunk_size=200, overlap=40)
        self.assertGreater(len(records), 1)
        r = records[0]
        self.assertTrue(r.chunk_id.startswith("test-doc::chunk"))
        self.assertEqual(r.source, "test-doc.md")
        self.assertEqual(r.doc_id, "test-doc")
        self.assertEqual(r.chunk_index, 0)
        self.assertGreater(r.char_count, 0)

    def test_chunk_records_to_chroma_args_keys(self):
        docs = [{"id": "x", "source": "x.md", "content": "Hello world test content"}]
        records = unit13_shared.docs_to_chunk_records(docs)
        args = unit13_shared.chunk_records_to_chroma_args(records)
        self.assertIn("ids", args)
        self.assertIn("documents", args)
        self.assertIn("metadatas", args)
        self.assertEqual(len(args["ids"]), len(records))

    # ---- §12 filter_cases.json all expected values pass ----

    def test_all_filter_cases_json_pass(self):
        """Every case in filter_cases.json must produce the expected bool."""
        cases = unit13_shared.load_filter_cases()
        unit13_shared.validate_filter_cases(cases)
        failures = []
        for case in cases:
            result = unit13_shared.metadata_filter_match(case["metadata"], case["filter"])
            if result != case["expected"]:
                failures.append(f"{case['case_id']}: got {result}, expected {case['expected']}")
        self.assertEqual(failures, [], "\n".join(failures))

    # ---- §13 strategy_cases.json expected engines ----

    def test_all_strategy_cases_json_engine_match(self):
        """Every strategy case must match its expected_engine."""
        cases = unit13_shared.load_strategy_cases()
        unit13_shared.validate_strategy_cases(cases)
        failures = []
        for case in cases:
            decision = unit13_shared.choose_index_strategy(
                case["doc_count"], case["update_frequency"]
            )
            if decision.engine != case["expected_engine"]:
                failures.append(
                    f"{case['case_id']}: got {decision.engine!r}, "
                    f"expected {case['expected_engine']!r}"
                )
        self.assertEqual(failures, [], "\n".join(failures))

    # ---- §14 manifest_cases.json expected rebuild decisions ----

    def test_all_manifest_cases_json_rebuild_match(self):
        """Every manifest case must match its expected_needs_rebuild bool."""
        cases = unit13_shared.load_manifest_cases()
        unit13_shared.validate_manifest_cases(cases)
        failures = []
        for case in cases:
            diff = unit13_shared.diff_manifests(case["previous"], case["current"])
            result = unit13_shared.needs_rebuild(diff)
            if result != case["expected_needs_rebuild"]:
                failures.append(
                    f"{case['case_id']}: got {result}, "
                    f"expected {case['expected_needs_rebuild']}"
                )
        self.assertEqual(failures, [], "\n".join(failures))

    # ---- §15 Backward compat: unit13 / unit13_persist exports still work ----

    def test_backward_compat_metadata_filter_match(self):
        """unit13 (vectordb_basics_new) must still export metadata_filter_match."""
        for case in unit13.load_filter_cases():
            self.assertEqual(
                unit13.metadata_filter_match(case["metadata"], case["filter"]),
                case["expected"],
            )

    def test_backward_compat_manifest_diff(self):
        """unit13_persist must still export build_source_manifest, diff_manifests, needs_rebuild."""
        docs = unit13_persist.load_source_documents()
        current = unit13_persist.build_source_manifest(docs)
        diff = unit13_persist.diff_manifests({}, current)
        self.assertTrue(unit13_persist.needs_rebuild(diff))
        # diff is a ManifestDiff dataclass - use attribute access
        self.assertGreater(len(diff.added), 0)


class Unit14Tests(unittest.TestCase):
    # ------------------------------------------------------------------ #
    # §1  Import safety — no API calls at import time
    # ------------------------------------------------------------------ #

    def test_shared_import_safe(self):
        """unit14_shared must import without API calls or network access."""
        self.assertTrue(hasattr(unit14_shared, "TECH_KEYWORDS"))
        self.assertTrue(hasattr(unit14_shared, "CAREER_KEYWORDS"))
        self.assertTrue(hasattr(unit14_shared, "route_query"))

    def test_graph_import_safe(self):
        """rag_agent_graph.py must import and re-export route_query."""
        self.assertTrue(hasattr(unit14, "route_query"))
        self.assertTrue(hasattr(unit14, "should_retry_retrieval"))
        self.assertTrue(hasattr(unit14, "choose_next_step"))

    def test_eval_import_safe(self):
        """eval_runner.py must import and re-export judge_answer."""
        self.assertTrue(hasattr(unit14_eval, "judge_answer"))
        self.assertTrue(hasattr(unit14_eval, "run_offline_eval"))
        self.assertTrue(hasattr(unit14_eval, "load_eval_cases"))

    def test_runtime_import_safe(self):
        """langgraph_rag_runtime.py must import without crashing."""
        self.assertTrue(hasattr(unit14_runtime, "build_graph"))
        self.assertTrue(hasattr(unit14_runtime, "LANGGRAPH_AVAILABLE"))

    # ------------------------------------------------------------------ #
    # §2  Constants
    # ------------------------------------------------------------------ #

    def test_tech_keywords_not_empty(self):
        self.assertGreater(len(unit14_shared.TECH_KEYWORDS), 10)

    def test_career_keywords_not_empty(self):
        self.assertGreater(len(unit14_shared.CAREER_KEYWORDS), 5)

    def test_valid_routes_set(self):
        self.assertIn("tech", unit14_shared.VALID_ROUTES)
        self.assertIn("career", unit14_shared.VALID_ROUTES)
        self.assertIn("direct", unit14_shared.VALID_ROUTES)

    def test_valid_next_steps_set(self):
        for step in ("answer_directly", "rewrite_query", "fallback_to_direct_answer",
                     "answer_with_tech_retrieval", "answer_with_career_retrieval"):
            self.assertIn(step, unit14_shared.VALID_NEXT_STEPS)

    def test_required_keys_constants_exist(self):
        self.assertIn("case_id", unit14_shared.REQUIRED_ROUTE_CASE_KEYS)
        self.assertIn("case_id", unit14_shared.REQUIRED_EVAL_CASE_KEYS)
        self.assertIn("expected_retry", unit14_shared.REQUIRED_RETRY_CASE_KEYS)

    # ------------------------------------------------------------------ #
    # §3  Data loading & validation
    # ------------------------------------------------------------------ #

    def test_load_manual_cases_returns_list(self):
        cases = unit14_shared.load_manual_cases()
        self.assertIsInstance(cases, list)
        self.assertGreater(len(cases), 10, "manual_cases.json must have >10 entries")

    def test_manual_cases_have_required_fields(self):
        cases = unit14_shared.load_manual_cases()
        for case in cases:
            self.assertIn("type", case)
            self.assertIn("case_id", case)

    def test_validate_manual_cases_passes(self):
        cases = unit14_shared.load_manual_cases()
        # Should not raise
        unit14_shared.validate_manual_cases(cases)

    def test_validate_manual_cases_bad_type_raises(self):
        bad = [{"type": "unknown", "case_id": "x", "question": "q",
                "expected_route": "tech"}]
        with self.assertRaises(ValueError):
            unit14_shared.validate_manual_cases(bad)

    def test_load_eval_cases_returns_list(self):
        cases = unit14_shared.load_eval_cases()
        self.assertIsInstance(cases, list)
        self.assertGreater(len(cases), 5)

    def test_validate_eval_cases_passes(self):
        cases = unit14_shared.load_eval_cases()
        unit14_shared.validate_eval_cases(cases)

    def test_validate_eval_cases_missing_field_raises(self):
        bad = [{"case_id": "x", "question": "q",
                "expected_keywords": []}]  # missing expected_route
        with self.assertRaises(ValueError):
            unit14_shared.validate_eval_cases(bad)

    def test_manual_cases_all_types_present(self):
        cases = unit14_shared.load_manual_cases()
        types = {c.get("type") for c in cases}
        self.assertIn("route", types)
        self.assertIn("retry", types)
        self.assertIn("next_step", types)

    # ------------------------------------------------------------------ #
    # §4  route_query — all branches
    # ------------------------------------------------------------------ #

    def test_route_tech_rag(self):
        self.assertEqual(unit14_shared.route_query("RAG pipeline steps"), "tech")

    def test_route_tech_langgraph(self):
        self.assertEqual(unit14_shared.route_query("LangGraph workflow"), "tech")

    def test_route_tech_vectordb(self):
        # 向量 is in TECH_KEYWORDS
        self.assertIn(
            unit14_shared.route_query("向量数据库和检索引擎有什么区别"),
            ("tech",),
        )

    def test_route_tech_embedding(self):
        self.assertEqual(unit14_shared.route_query("embedding 相似度计算"), "tech")

    def test_route_career_interview(self):
        # 面试 is in CAREER_KEYWORDS
        self.assertEqual(unit14_shared.route_query("AI 工程师面试怎么准备"), "career")

    def test_route_career_resume(self):
        self.assertEqual(unit14_shared.route_query("简历里的 AI 项目怎么写"), "career")

    def test_route_direct_no_keywords(self):
        self.assertEqual(unit14_shared.route_query("你好，今天天气怎么样"), "direct")

    def test_route_direct_empty_string(self):
        self.assertEqual(unit14_shared.route_query(""), "direct")

    def test_route_query_with_decision_returns_dataclass(self):
        dec = unit14_shared.route_query_with_decision("embedding model")
        self.assertEqual(dec.route, "tech")
        self.assertGreater(dec.score_tech, 0)
        self.assertIsInstance(dec.reason, str)

    def test_manual_cases_route_all_pass(self):
        """All manual route cases must produce expected_route."""
        cases = unit14_shared.load_manual_cases()
        route_cases = [c for c in cases if c.get("type") == "route"]
        for case in route_cases:
            actual = unit14_shared.route_query(str(case["question"]))
            self.assertEqual(
                actual,
                case["expected_route"],
                msg=f"route_query failed for {case['case_id']!r}",
            )

    # ------------------------------------------------------------------ #
    # §5  should_retry_retrieval
    # ------------------------------------------------------------------ #

    def test_retry_empty_hits(self):
        self.assertTrue(unit14_shared.should_retry_retrieval([]))

    def test_retry_zero_score(self):
        self.assertTrue(unit14_shared.should_retry_retrieval([{"score": 0.0}]))

    def test_retry_low_score(self):
        self.assertTrue(unit14_shared.should_retry_retrieval([{"score": 0.05}], 0.1))

    def test_no_retry_exact_threshold(self):
        # score == threshold should NOT trigger retry (condition is <, not <=)
        self.assertFalse(unit14_shared.should_retry_retrieval([{"score": 0.1}], 0.1))

    def test_no_retry_high_score(self):
        self.assertFalse(unit14_shared.should_retry_retrieval([{"score": 0.5}]))

    def test_retry_decision_dataclass(self):
        dec = unit14_shared.build_retry_decision([{"score": 0.03}], 0.1)
        self.assertTrue(dec.should_retry)
        self.assertAlmostEqual(dec.best_score, 0.03)
        self.assertAlmostEqual(dec.threshold, 0.1)
        self.assertIsInstance(dec.reason, str)

    def test_manual_cases_retry_all_pass(self):
        """All manual retry cases must produce expected_retry."""
        cases = unit14_shared.load_manual_cases()
        retry_cases = [c for c in cases if c.get("type") == "retry"]
        for case in retry_cases:
            hits = [{"score": float(case["mock_top_score"])}]
            threshold = float(case.get("threshold", 0.1))
            dec = unit14_shared.build_retry_decision(hits, threshold)
            self.assertEqual(
                dec.should_retry,
                bool(case["expected_retry"]),
                msg=f"retry decision failed for {case['case_id']!r}",
            )

    # ------------------------------------------------------------------ #
    # §6  choose_next_step / build_next_step_decision
    # ------------------------------------------------------------------ #

    def test_next_step_direct_route(self):
        self.assertEqual(unit14_shared.choose_next_step("direct", []), "answer_directly")

    def test_next_step_tech_no_hits_first_retry(self):
        step = unit14_shared.choose_next_step("tech", [], retry_count=0, max_retries=1)
        self.assertEqual(step, "rewrite_query")

    def test_next_step_tech_no_hits_exhausted(self):
        step = unit14_shared.choose_next_step("tech", [], retry_count=1, max_retries=1)
        self.assertEqual(step, "fallback_to_direct_answer")

    def test_next_step_tech_good_hits(self):
        hits = [{"score": 0.45}]
        step = unit14_shared.choose_next_step("tech", hits)
        self.assertEqual(step, "answer_with_tech_retrieval")

    def test_next_step_career_good_hits(self):
        hits = [{"score": 0.55}]
        step = unit14_shared.choose_next_step("career", hits)
        self.assertEqual(step, "answer_with_career_retrieval")

    def test_next_step_from_question_string(self):
        """choose_next_step accepts a raw question and auto-routes."""
        step = unit14_shared.choose_next_step("LangGraph workflow", [{"score": 0.5}])
        self.assertEqual(step, "answer_with_tech_retrieval")

    def test_next_step_decision_dataclass_fields(self):
        dec = unit14_shared.build_next_step_decision("tech", [{"score": 0.4}])
        self.assertEqual(dec.normalized_step, "answer")
        self.assertEqual(dec.route, "tech")
        self.assertIsInstance(dec.reason, str)

    def test_manual_cases_next_step_all_pass(self):
        """All manual next_step cases must produce expected normalized step."""
        cases = unit14_shared.load_manual_cases()
        ns_cases = [c for c in cases if c.get("type") == "next_step"]
        for case in ns_cases:
            hits = [{"score": float(case["mock_top_score"])}]
            dec = unit14_shared.build_next_step_decision(
                str(case["route"]),
                hits,
                int(case.get("retry_count", 0)),
                int(case.get("max_retries", 1)),
            )
            self.assertEqual(
                dec.normalized_step,
                case["expected_step"],
                msg=f"next_step failed for {case['case_id']!r}",
            )

    # ------------------------------------------------------------------ #
    # §7  normalize_step
    # ------------------------------------------------------------------ #

    def test_normalize_answer_directly(self):
        self.assertEqual(unit14_shared.normalize_step("answer_directly"), "answer")

    def test_normalize_answer_tech(self):
        self.assertEqual(unit14_shared.normalize_step("answer_with_tech_retrieval"), "answer")

    def test_normalize_answer_career(self):
        self.assertEqual(unit14_shared.normalize_step("answer_with_career_retrieval"), "answer")

    def test_normalize_retry(self):
        self.assertEqual(unit14_shared.normalize_step("rewrite_query"), "retry")

    def test_normalize_fallback(self):
        self.assertEqual(unit14_shared.normalize_step("fallback_to_direct_answer"), "fallback")

    # ------------------------------------------------------------------ #
    # §8  judge_answer
    # ------------------------------------------------------------------ #

    def test_judge_all_matched(self):
        result = unit14_shared.judge_answer("RAG retrieval Prompt generation", ["retrieval", "Prompt", "generation"])
        self.assertTrue(result["passed"])
        self.assertAlmostEqual(result["score"], 1.0)
        self.assertEqual(result["missed"], [])

    def test_judge_partial_pass(self):
        result = unit14_shared.judge_answer("retrieval Prompt", ["retrieval", "Prompt", "generation"])
        self.assertTrue(result["passed"])  # 2/3 >= 0.5
        self.assertAlmostEqual(result["score"], round(2 / 3, 2))
        self.assertEqual(result["missed"], ["generation"])

    def test_judge_fail(self):
        result = unit14_shared.judge_answer("unrelated content", ["retrieval", "Prompt", "generation"])
        self.assertFalse(result["passed"])
        self.assertAlmostEqual(result["score"], 0.0)

    def test_judge_empty_keywords(self):
        result = unit14_shared.judge_answer("anything", [])
        self.assertTrue(result["passed"])
        self.assertAlmostEqual(result["score"], 1.0)

    def test_judge_exactly_half(self):
        result = unit14_shared.judge_answer("a b", ["a", "b", "c", "d"])
        # 2/4 = 0.5 → should pass (>= 0.5)
        self.assertTrue(result["passed"])

    # ------------------------------------------------------------------ #
    # §9  run_offline_eval / build_eval_summary
    # ------------------------------------------------------------------ #

    def test_eval_summary_fields(self):
        cases = unit14_shared.load_eval_cases()
        summary = unit14_shared.build_eval_summary(cases)
        self.assertEqual(summary.total, len(cases))
        self.assertEqual(summary.passed + summary.failed, summary.total)
        self.assertGreaterEqual(summary.pass_rate, 0.0)
        self.assertLessEqual(summary.pass_rate, 1.0)

    def test_eval_summary_route_accuracy(self):
        cases = unit14_shared.load_eval_cases()
        summary = unit14_shared.build_eval_summary(cases)
        # route_accuracy must be in [0, 1]
        self.assertGreaterEqual(summary.route_accuracy, 0.0)
        self.assertLessEqual(summary.route_accuracy, 1.0)

    def test_eval_with_good_answers(self):
        """Providing correct answers must yield passed==total for non-fail cases."""
        cases = unit14_shared.load_eval_cases()
        # Build answers that cover all keywords for each case
        answers = {}
        for case in cases:
            keywords = case.get("expected_keywords", [])
            answers[case["case_id"]] = " ".join(keywords)
        summary = unit14_shared.build_eval_summary(cases, answers)
        self.assertEqual(summary.passed, summary.total)

    def test_eval_fail_case_detected(self):
        """eval_fail_case has keywords that the stored answer does NOT contain."""
        cases = unit14_shared.load_eval_cases()
        fail_case = next((c for c in cases if c.get("case_id") == "eval_fail_case"), None)
        if fail_case is None:
            self.skipTest("eval_fail_case not found in eval_cases.json")
        result = unit14_shared.build_eval_result(fail_case, str(fail_case.get("answer", "")))
        self.assertFalse(result.passed)

    def test_run_offline_eval_backward_compat(self):
        """run_offline_eval (dict API) must return expected keys."""
        cases = unit14_eval.load_eval_cases()
        report = unit14_eval.run_offline_eval(cases)
        for key in ("passed", "total", "failed", "pass_rate", "route_accuracy", "results"):
            self.assertIn(key, report)

    def test_run_offline_eval_answers_override(self):
        """Passing answers dict must override case-embedded answer."""
        cases = unit14_eval.load_eval_cases()
        first = cases[0]
        keywords = first.get("expected_keywords", [])
        good_answer = " ".join(keywords)
        report = unit14_eval.run_offline_eval(cases, {first["case_id"]: good_answer})
        # First case should pass
        first_result = next(r for r in report["results"] if r["case_id"] == first["case_id"])
        self.assertTrue(first_result["passed"])

    # ------------------------------------------------------------------ #
    # §10  Knowledge loading
    # ------------------------------------------------------------------ #

    def test_load_knowledge_docs_all(self):
        docs = unit14_shared.load_knowledge_docs()
        self.assertIsInstance(docs, list)
        self.assertGreater(len(docs), 0)

    def test_load_knowledge_docs_tech_only(self):
        docs = unit14_shared.load_knowledge_docs("tech")
        for doc in docs:
            source = doc.get("source", "")
            self.assertIn("tech", source.lower(), msg=f"Expected tech-prefixed source, got {source}")

    def test_load_knowledge_docs_career_only(self):
        docs = unit14_shared.load_knowledge_docs("career")
        for doc in docs:
            source = doc.get("source", "")
            self.assertIn("career", source.lower())

    def test_format_context_empty(self):
        ctx = unit14_shared.format_context_for_prompt([])
        self.assertIn("无", ctx)

    def test_format_context_with_hits(self):
        hits = [{"content": "RAG pipeline explanation", "source": "tech-kb.md", "score": 0.42}]
        ctx = unit14_shared.format_context_for_prompt(hits)
        self.assertIn("RAG", ctx)
        self.assertIn("0.42", ctx)

    # ------------------------------------------------------------------ #
    # §11  Render helpers
    # ------------------------------------------------------------------ #

    def test_render_route_decision(self):
        dec = unit14_shared.route_query_with_decision("embedding retrieval pipeline")
        lines = unit14_shared.render_route_decision(dec)
        self.assertIsInstance(lines, list)
        self.assertTrue(any("route" in line for line in lines))

    def test_render_eval_summary(self):
        cases = unit14_shared.load_eval_cases()
        summary = unit14_shared.build_eval_summary(cases)
        lines = unit14_shared.render_eval_summary(summary)
        self.assertIsInstance(lines, list)
        self.assertTrue(any("pass_rate" in line for line in lines))

    # ------------------------------------------------------------------ #
    # §12  Runtime — build_graph is importable without crash
    # ------------------------------------------------------------------ #

    def test_runtime_build_graph_callable(self):
        self.assertTrue(callable(unit14_runtime.build_graph))

    def test_runtime_build_graph_returns_something(self):
        """build_graph must return a compiled graph or None when langgraph unavailable."""
        result = unit14_runtime.build_graph()
        # result is either None (no langgraph) or a compiled StateGraph
        if result is not None:
            self.assertTrue(callable(getattr(result, "invoke", None)))

    def test_runtime_offline_nodes(self):
        """Calling node functions directly must not crash."""
        state = {"question": "RAG pipeline", "retry_count": 0, "max_retries": 1}
        routed = unit14_runtime._route_node(state)
        self.assertIn("route", routed)
        state.update(routed)
        retrieved = unit14_runtime._retrieve_node(state)
        self.assertIn("hits", retrieved)

    # ------------------------------------------------------------------ #
    # §13  Backward compatibility (rag_agent_graph.py still works as before)
    # ------------------------------------------------------------------ #

    def test_backward_compat_route_query(self):
        self.assertEqual(unit14.route_query("LangGraph 和 RAG 怎么结合"), "tech")
        self.assertEqual(unit14.route_query("AI 工程师简历项目怎么写"), "career")

    def test_backward_compat_choose_next_step(self):
        self.assertEqual(unit14.choose_next_step("你好", []), "answer_directly")
        self.assertEqual(unit14.choose_next_step("LangGraph 和 RAG 怎么结合", []), "rewrite_query")

    def test_backward_compat_eval_runner(self):
        cases = unit14_eval.load_eval_cases()
        report = unit14_eval.run_offline_eval(cases)
        self.assertIn("passed", report)
        self.assertIn("total", report)


if __name__ == "__main__":
    unittest.main(verbosity=2)
