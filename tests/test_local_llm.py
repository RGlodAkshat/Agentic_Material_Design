"""Real HTTP adapter contracts, tool round trips and local/cloud isolation."""
from copy import deepcopy
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import os
from pathlib import Path
import tempfile
import threading
import time
import unittest
from unittest.mock import Mock, patch

from local_sim.agent import AgentService, declaration
from local_sim.agent_analysis import run_evidence, field_unit, selected_run_context
from local_sim.agent_llm import LOCAL_MODEL, SERVER_LOCAL_MODEL, resolve_model_selection
from local_sim.local_llm import AgentProvider, OllamaProvider, compact
from local_sim.web import SimulationApp


class LocalProviderTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)
        self.requests = []
        self.replies = []
        self.redirect = False
        self.installed_models = [LOCAL_MODEL]
        owner = self

        class Handler(BaseHTTPRequestHandler):
            def log_message(self, *args):
                pass

            def do_GET(self):
                owner.requests.append(("GET", self.path, None))
                self.send_response(200)
                self.end_headers()
                self.wfile.write(json.dumps({"models": [{"name": name, "digest": "sha256:fixture", "size": 3300000000}
                                                       for name in owner.installed_models]}).encode())

            def do_POST(self):
                body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
                owner.requests.append(("POST", self.path, body))
                if owner.redirect:
                    self.send_response(302)
                    self.send_header("Location", "https://example.com/never-send-context")
                    self.end_headers()
                    return
                self.send_response(200)
                self.end_headers()
                reply = owner.replies.pop(0)
                if body.get("stream"):
                    chunks = reply if isinstance(reply, list) else [{**reply, "done": True}]
                    try:
                        for chunk in chunks:
                            delay = chunk.get("fixture_delay", 0)
                            if delay:
                                time.sleep(delay)
                            self.wfile.write(json.dumps(chunk).encode()+b"\n")
                            self.wfile.flush()
                    except (BrokenPipeError, ConnectionResetError):
                        pass
                else:
                    self.wfile.write(json.dumps(reply).encode())

        self.server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        self.addCleanup(self.server.server_close)
        self.thread = threading.Thread(target=self.server.serve_forever, kwargs={"poll_interval": .02}, daemon=True)
        self.thread.start()
        self.addCleanup(self.stop)
        self.environment = patch.dict(os.environ, {"LLM_PROVIDER": "ollama", "OLLAMA_BASE_URL": f"http://127.0.0.1:{self.server.server_port}",
            "OLLAMA_MODEL": LOCAL_MODEL, "OLLAMA_CONTEXT_LENGTH": "16384", "OLLAMA_TIMEOUT_SECONDS": "15"})
        self.environment.start()
        self.addCleanup(self.environment.stop)
        self.provider = OllamaProvider(self.root)

    def stop(self):
        self.server.shutdown()
        self.thread.join(2)

    @staticmethod
    def reply(text="", calls=None, reason="stop"):
        return {"message": {"content": text, "thinking": "PRIVATE_NOT_A_PUBLIC_UPDATE", "tool_calls": calls or []},
                "done_reason": reason, "prompt_eval_count": 15, "eval_count": 4, "eval_duration": 200000000}

    def test_structured_review_uses_json_schema_without_xml_tools_or_cloud(self):
        schema={"type":"object","properties":{"next_option_id":{"type":"string"}},"required":["next_option_id"]}
        self.replies=[self.reply(json.dumps({"next_option_id":"option_2"}))]
        response=self.provider.generate_structured([],"Review recorded measurements",schema)
        body=self.requests[-1][2]
        self.assertEqual(body['format'],schema)
        self.assertNotIn('tools',body)
        self.assertFalse(body['stream'])
        self.assertIn('JSON response schema',body['messages'][0]['content'])
        self.assertEqual(response['structured'],{'next_option_id':'option_2'})
        self.assertNotIn('PRIVATE',json.dumps(response))

    def test_tool_roundtrip_preserves_roles_names_and_arguments_without_thoughts(self):
        tools = [declaration("remember_note", "Save an explicit preference", {"note": {"type": "string"}}, ["note"])]
        self.replies = [self.reply("I will save your preference.", [{"function": {"name": "remember_note", "arguments": {"note": "Impact first"}}}]),
                        self.reply("Saved the preference.")]
        messages = [{"role": "user", "parts": [{"text": "Remember impact first"}]}]
        response = self.provider.generate(messages, "Follow recorded facts", tools)
        self.assertEqual(response["calls"][0]["args"], {"note": "Impact first"})
        self.assertNotIn("PRIVATE", json.dumps(response))
        messages += [response["content"], {"role": "user", "parts": [{"function_response": {
            "name": "remember_note", "response": {"result": {"saved": True}}}}]}]
        final = self.provider.generate(messages, "Follow recorded facts", tools, final=True)
        bodies = [body for method, path, body in self.requests if method == "POST"]
        self.assertFalse(bodies[0]["think"])
        self.assertEqual(bodies[0]["model"], LOCAL_MODEL)
        self.assertEqual(bodies[0]["tools"][0]["function"]["parameters"]["required"], ["note"])
        self.assertEqual(bodies[1]["messages"][-2]["role"], "assistant")
        self.assertEqual(bodies[1]["messages"][-1]["role"], "tool")
        self.assertEqual(bodies[1]["messages"][-1]["tool_name"], "remember_note")
        self.assertNotIn("tools", bodies[1])
        self.assertEqual(final["text"], "Saved the preference.")

    def test_local_efforts_have_explicit_runtime_meaning(self):
        for effort in ("auto", "low", "high"):
            self.replies.append(self.reply("Hello"))
            self.provider.generate([], "Be brief", [], selection={"model": LOCAL_MODEL, "effort": effort})
            body = self.requests[-1][2]
            self.assertEqual(body["think"], effort == "high")
        with self.assertRaises(ValueError):
            resolve_model_selection(LOCAL_MODEL, selection={"effort": "medium"})

    def test_server_default_and_per_model_availability_match_installed_models(self):
        self.installed_models = [SERVER_LOCAL_MODEL]
        with patch.dict(os.environ, {"OLLAMA_MODEL": SERVER_LOCAL_MODEL, "OLLAMA_CONTEXT_LENGTH": "32768"}):
            router = AgentProvider(self.root)
            router.cloud = Mock()
            router.cloud.status.return_value = {"configured": False, "message": "No cloud settings"}
            status = router.status()
            self.assertEqual(status["model"], SERVER_LOCAL_MODEL)
            self.assertTrue(status["configured"])
            options = {item["id"]: item for item in status["model_options"]}
            self.assertTrue(options[SERVER_LOCAL_MODEL]["available"])
            self.assertFalse(options[LOCAL_MODEL]["available"])
            self.assertFalse(router.selection_status({"model": LOCAL_MODEL})["configured"])
            self.replies = [self.reply("Server response")]
            result = router.generate([], "Be brief", [], on_text=lambda _: None)
            body = next(body for method, _, body in self.requests if method == "POST")
            self.assertEqual(body["model"], SERVER_LOCAL_MODEL)
            self.assertEqual(body["options"]["num_ctx"], 32768)
            self.assertEqual(result["llm"]["model"], SERVER_LOCAL_MODEL)
            with self.assertRaisesRegex(RuntimeError, "unavailable"):
                router.research("Do not send this to cloud", selection={"model": SERVER_LOCAL_MODEL})
            router.cloud.generate.assert_not_called()
            router.cloud.research.assert_not_called()

    def test_server_selection_can_override_laptop_default_without_cloud_routing(self):
        self.replies = [self.reply("35B selected")]
        result = self.provider.generate([], "Be brief", [], selection={"model": SERVER_LOCAL_MODEL, "effort": "high"})
        self.assertEqual(self.requests[-1][2]["model"], SERVER_LOCAL_MODEL)
        self.assertTrue(self.requests[-1][2]["think"])
        self.assertEqual(result["llm"]["model"], SERVER_LOCAL_MODEL)
        with patch.dict(os.environ, {"OLLAMA_MODEL": "unapproved-model"}), self.assertRaisesRegex(RuntimeError, "OLLAMA_MODEL"):
            self.provider.settings()

    def test_empty_optional_sources_do_not_mask_the_selected_example(self):
        self.replies = [self.reply(calls=[{"function": {"name": "run_simulations", "arguments": {
            "title": "Example", "example_id": "gyroid_quick_impact", "import_id": "", "requests_json": ""}}}])]
        result = self.provider.generate([], "Use the selected example", [declaration("run_simulations", "Run")])
        self.assertEqual(result["calls"][0]["args"], {"title": "Example", "example_id": "gyroid_quick_impact"})

    def test_mass_and_active_test_strain_are_computed_with_units(self):
        app = Mock()
        app.run_detail.return_value = {"name": "Impact", "state": {"status": "completed"},
            "metadata": {"mass_kg": .000799}, "summary": {"metrics": {"maximum_compression_mm": .184}},
            "request": {"test_type": "impact"}, "artifacts": {}, "case": {
                "test_type": "impact", "loading_axis": "z", "specimen": {"dimensions_mm": [20, 20, 20]},
                "impact": {"duration_s": .004}, "compression": {"terminal_strain": .05}}}
        data = run_evidence(app, "real-id")
        self.assertNotIn("compression", data["resolved"])
        self.assertAlmostEqual(data["derived_quantities"]["specimen_mass_g"], .799)
        self.assertIn("0.799 g", data["metric_display"]["specimen_mass_kg"])
        self.assertAlmostEqual(data["derived_quantities"]["maximum_engineering_compression_strain"], .0092)
        self.assertEqual(field_unit("positive_loading_work_per_mass_j_kg"), "J/kg")
        self.assertEqual(field_unit("initial_stiffness_n_mm"), "N/mm")

    def test_unavailable_tools_and_truncated_calls_are_never_returned_for_execution(self):
        for name, reason in (("execute_shell", "stop"), ("remember_note", "length")):
            self.replies.append(self.reply(calls=[{"function": {"name": name, "arguments": {}}}], reason=reason))
            with self.assertRaises(RuntimeError):
                self.provider.generate([], "Be brief", [declaration("remember_note", "Save")])

    def test_real_ndjson_stream_delivers_public_deltas_and_buffers_complete_tools(self):
        self.replies = [[
            {"message": {"thinking": "PRIVATE_NOT_PUBLIC"}, "done": False},
            {"message": {"content": "Hello "}, "done": False},
            {"message": {"content": "world. ", "tool_calls": [{"function": {"name": "remember_note", "arguments": {"note": "Impact first"}}}]}, "done": False},
            {"done": True, "done_reason": "stop", "prompt_eval_count": 10, "eval_count": 3, "fixture_delay": .05}]]
        deltas, at_delivery = [], []
        def receive(text):
            deltas.append(text)
            at_delivery.append(time.monotonic())
        start = time.monotonic()
        result = self.provider.generate([], "Be brief", [declaration("remember_note", "Save")], on_text=receive)
        self.assertTrue(next(body for method, _, body in self.requests if method == "POST")["stream"])
        self.assertEqual(deltas, ["Hello ", "world. "])
        self.assertEqual(result["text"], "Hello world.")
        self.assertGreater(time.monotonic() - at_delivery[0], .04)
        self.assertEqual(result["calls"][0]["args"]["note"], "Impact first")
        self.assertEqual(result["tokens"], 13)
        self.assertNotIn("PRIVATE", json.dumps(result)+"".join(deltas))

    def test_cancelled_or_unterminated_stream_never_returns_partial_tool_calls(self):
        tool = {"message": {"tool_calls": [{"function": {"name": "remember_note", "arguments": {"note": "Do not execute"}}}]}, "done": False}
        self.replies = [[{"message": {"content": "Partial answer"}, "done": False}, tool]]
        deltas = []
        with self.assertRaisesRegex(RuntimeError, "before completion"):
            self.provider.generate([], "Be brief", [declaration("remember_note", "Save")], on_text=deltas.append)
        self.assertEqual(deltas, ["Partial answer"])
        stop = threading.Event()
        self.replies = [[{"message": {"content": "Partial answer"}, "done": False}, tool, {"done": True}]]
        with self.assertRaisesRegex(RuntimeError, "cancelled"):
            self.provider.generate([], "Be brief", [], on_text=lambda _: stop.set(), cancelled=stop.is_set)

    def test_stream_redirects_still_cannot_receive_private_prompts(self):
        self.redirect = True
        with self.assertRaisesRegex(RuntimeError, "redirects"):
            self.provider.generate([], "Private context", [], on_text=lambda _: None)

    def test_redirects_and_remote_endpoints_cannot_receive_local_prompts(self):
        self.redirect = True
        with self.assertRaisesRegex(RuntimeError, "redirects"):
            self.provider.generate([], "Private project data", [])
        for endpoint in ("https://example.com", "http://127.0.0.1@example.com", "http://localhost:11434/api", "http://192.168.1.5:11434"):
            with patch.dict(os.environ, {"OLLAMA_BASE_URL": endpoint}), self.assertRaisesRegex(RuntimeError, "loopback"):
                self.provider.settings()

    def test_router_local_failure_never_calls_cloud_or_adc(self):
        router = AgentProvider(self.root)
        router.cloud = Mock()
        router.cloud.status.return_value = {"configured": False, "message": "No cloud settings"}
        self.assertTrue(router.status()["configured"])
        self.assertEqual(router.status()["model"], LOCAL_MODEL)
        self.replies = [{"error": "A local inference failure"}]
        with self.assertRaisesRegex(RuntimeError, "local inference failure"):
            router.generate([], "Context", [], selection={"model": LOCAL_MODEL, "effort": "auto"})
        with self.assertRaisesRegex(RuntimeError, "unavailable"):
            router.research("Find a paper", selection={"model": LOCAL_MODEL})
        router.cloud.generate.assert_not_called()
        router.cloud.research.assert_not_called()

    def test_oversized_context_is_rejected_before_sending_private_data(self):
        with self.assertRaisesRegex(RuntimeError, "context is full"):
            self.provider.generate([], "A"*60000, [])
        self.assertFalse(self.requests)

    def test_history_compaction_preserves_statistics_and_labels_omitted_data(self):
        result = compact({"columns": {"force": list(range(600))}, "statistics": {"max": 599, "min": 0}})
        self.assertEqual(result["statistics"]["max"], 599)
        self.assertTrue(result["columns"]["force"]["omitted"])
        self.assertEqual(result["columns"]["force"]["last"][-1], 599)

    def test_agent_reads_guide_and_executes_real_memory_tool_over_local_http(self):
        (self.root/"docs").mkdir()
        (self.root/"docs/agent_mechanics.md").write_text("# Reference\nA force limit depends on the application.")
        app = SimulationApp(self.root)
        self.addCleanup(app.close)
        router = AgentProvider(self.root)
        router.cloud = Mock()
        router.cloud.status.return_value = {"configured": False, "message": "Cloud not configured"}
        service = AgentService(app, app.jobs/"_agent", provider=router)
        self.addCleanup(service.close)
        self.replies = [self.reply(calls=[{"function": {"name": "remember_note", "arguments": {"note": "My demo objective is low peak force."}}}]),
                        self.reply("I saved your demo preference.")]
        turn = service.new_turn("Remember my demo objective is low peak force.", llm={"model": LOCAL_MODEL})
        deadline = time.monotonic()+4
        while time.monotonic() < deadline:
            done = service.store.read("turns", turn["id"])
            if done["worker_stopped"]:
                break
            time.sleep(.01)
        self.assertEqual(done["status"], "completed", done.get("text"))
        self.assertIn("low peak force", service.store.memory()["text"])
        body = next(body for method, _, body in self.requests if method == "POST")
        self.assertIn("A force limit depends on the application", body["messages"][0]["content"])
        self.assertNotIn("research_web", [t["function"]["name"] for t in body["tools"]])
        with self.assertRaisesRegex(ValueError, "Web research is unavailable"):
            service.new_turn("Search", llm={"model": LOCAL_MODEL}, mode="research")
        self.assertEqual(len(service.store.list("turns")), 1)
        router.cloud.generate.assert_not_called()

    def test_selected_run_metrics_reach_local_http_without_a_model_tool_call(self):
        directory = self.root / "results/local_v1/impact"
        directory.mkdir(parents=True)
        (directory / "summary.json").write_text(json.dumps({
            "metrics": {"peak_contact_force_n": 5375.956, "maximum_compression_mm": .3730791},
            "numerical_status": "checks_passed", "checks": [{"name": "energy", "status": "passed", "value": .001}]}))
        app = SimulationApp(self.root)
        self.addCleanup(app.close)
        service = AgentService(app, app.jobs / "_agent", provider=self.provider)
        self.addCleanup(service.close)
        self.replies = [self.reply("The attached run reached 5375.956 N.")]
        turn = service.new_turn("What happened in this test?", run_id="baseline-gyroid", mode="chat", llm={"model": LOCAL_MODEL})
        deadline = time.monotonic()+4
        while time.monotonic() < deadline:
            done = service.store.read("turns", turn["id"])
            if done["worker_stopped"]:
                break
            time.sleep(.01)
        self.assertEqual(done["status"], "completed", done.get("text"))
        bodies = [body for method, _, body in self.requests if method == "POST"]
        self.assertEqual(len(bodies), 1)
        message = bodies[0]["messages"][-1]
        self.assertEqual(message["role"], "user")
        self.assertIn('"run_id": "baseline-gyroid"', message["content"])
        self.assertIn('"peak_contact_force_n": 5375.956', message["content"])
        self.assertIn('"numerical_status": "checks_passed"', message["content"])
        self.assertIn("0.3730791 mm", message["content"])
        self.assertTrue(message["content"].endswith("What happened in this test?"))
        self.assertIsNone(app.active_job_id)

    def test_preloaded_context_preserves_check_outcomes_and_marks_nested_details(self):
        app = Mock()
        app.run_detail.return_value = {"name": "Saved impact", "state": {"status": "completed"}, "metadata": {},
            "request": {"test_type": "impact", "impact": {"duration_s": .002}, "compression": {"terminal_strain": .5}},
            "case": {}, "artifacts": {}, "summary": {"numerical_status": "checks_failed", "metrics": {"unknown": None},
                "checks": [{"name": "convergence", "status": "failed", "value": {"passed": False, "comparisons": ["many details"]}},
                           {"name": "energy", "status": "passed", "value": .001}]}}
        full = run_evidence(app, "baseline-gyroid")
        context = selected_run_context(full)
        self.assertEqual(context["checks"][0]["status"], "failed")
        self.assertFalse(context["checks"][0]["value"]["passed"])
        self.assertIn("not preloaded", context["checks"][0]["value_details"])
        self.assertEqual(context["checks"][1]["value"], .001)
        self.assertIsNone(context["metrics"]["unknown"])
        self.assertNotIn("compression", context["request"])
        self.assertIn("compression", full["request"])  # Never mutate recorded evidence.


if __name__ == "__main__":
    unittest.main()
