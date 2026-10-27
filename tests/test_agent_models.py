"""Per-request model/effort admission, persistence and actual SDK configuration."""
from copy import deepcopy
import importlib.util
from pathlib import Path
import tempfile
import threading
import time
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch

from local_sim.agent import AgentService
from local_sim.agent_llm import GeminiProvider, model_options, resolve_model_selection
from local_sim.web import SimulationApp
from tests.test_agent import FakeProvider, function_reply
from tests.test_agent_stage34 import ResearchProvider


class RecordingProvider(FakeProvider):
    def __init__(self, replies=None, gate=None):
        super().__init__(replies)
        self.selections = []
        self.gate = gate

    def generate(self, messages, system, declarations, **kwargs):
        self.selections.append(deepcopy(kwargs.get("selection")))
        if self.gate is not None:
            self.gate.wait(3)
            return {"text": "Selection retained.", "calls": [], "tokens": 1}
        return super().generate(messages, system, declarations, **kwargs)


class AgentModelTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)
        self.app = SimulationApp(self.root)
        self.addCleanup(self.app.close)

    def service(self, provider):
        self.app._agent = AgentService(self.app, self.app.jobs / "_agent", provider=provider)
        return self.app.agent

    def finished(self, service, key):
        deadline = time.monotonic() + 4
        while time.monotonic() < deadline:
            turn = service.store.read("turns", key)
            if turn["worker_stopped"]:
                self.assertEqual(turn["status"], "completed", turn.get("text"))
                return turn
            time.sleep(.01)
        self.fail("Response did not finish")

    def test_configured_model_default_and_known_model_options(self):
        self.assertEqual(resolve_model_selection("gemini-3.6-flash"), {"model": "gemini-3.6-flash", "effort": "auto"})
        self.assertEqual(resolve_model_selection("gemini-3.6-flash", "high"), {"model": "gemini-3.6-flash", "effort": "high"})
        self.assertEqual(resolve_model_selection("gemini-3.6-flash", "high", {"model": "gemini-3.8-flash"})["effort"], "auto")
        options = model_options("custom-configured-model")
        self.assertTrue(options[0]["default"])
        self.assertEqual(options[0]["efforts"], ["auto"])
        for effort in ("auto", "low", "medium", "high"):
            self.assertEqual(resolve_model_selection("gemini-3.6-flash", selection={"model": "gemini-3.1-pro-preview", "effort": effort})["effort"], effort)

    def test_invalid_selection_rejected_before_a_session_or_cloud_request(self):
        provider = RecordingProvider()
        service = self.service(provider)
        for selection in (["high"], {"model": "http://arbitrary-endpoint"}, {"model": 7}, {"effort": "extreme"},
                          {"effort": None}, {"project": "different-project"}, {"model": "test-provider", "effort": "high"}):
            with self.subTest(selection=selection), self.assertRaises(ValueError):
                service.post("chat", {"message": "Do not run anything", "llm": selection})
        self.assertEqual(service.store.list("sessions"), [])
        self.assertEqual(service.store.list("turns"), [])
        self.assertEqual(provider.selections, [])
        self.assertIsNone(self.app.active_job_id)

    def test_tool_loop_and_saved_messages_keep_one_selection(self):
        provider = RecordingProvider([function_reply("remember_note", {"note": "Model selection QA."}),
                                      {"text": "Recorded.", "calls": [], "tokens": 2}])
        service = self.service(provider)
        choice = {"model": "gemini-3.6-flash", "effort": "high"}
        expected = deepcopy(choice)
        turn = service.post("chat", {"message": "Remember my preference", "llm": choice})
        choice["model"], choice["effort"] = "gemini-3.8-flash", "low"
        done = self.finished(service, turn["id"])
        self.assertEqual(provider.selections, [expected, expected])
        self.assertEqual(done["llm"], expected)
        for message in service.session(turn["session_id"])["messages"]:
            self.assertEqual(message["llm"], expected)
        # Existing persisted conversations remain readable after a restart.
        service.close()
        reopened = AgentService(self.app, service.store.root, provider=FakeProvider())
        self.addCleanup(reopened.close)
        self.assertEqual(reopened.session(turn["session_id"])["messages"][-1]["llm"], expected)

    def test_parallel_sessions_do_not_share_mutable_model_settings(self):
        gate = threading.Event()
        self.addCleanup(gate.set)
        provider = RecordingProvider(gate=gate)
        service = self.service(provider)
        choices = [{"model": "gemini-3.6-flash", "effort": "high"}, {"model": "gemini-3.5-flash-lite", "effort": "low"}]
        turns = [service.new_turn("Independent question", llm=choice) for choice in choices]
        gate.set()
        for turn, choice in zip(turns, choices):
            self.assertEqual(self.finished(service, turn["id"])["llm"], choice)
        self.assertCountEqual(provider.selections, choices)

    def test_direct_research_records_the_same_selection_in_its_source_report(self):
        provider = ResearchProvider()
        service = self.service(provider)
        choice = {"model": "gemini-3.5-flash-lite", "effort": "medium"}
        turn = service.post("research", {"query": "Public gyroid literature", "llm": choice})
        done = self.finished(service, turn["id"])
        self.assertEqual(provider.last_selection, choice)
        report = service.store.read("research", done["artifacts"][0]["research_id"])
        self.assertEqual(report["llm"], choice)
        self.assertEqual(done["model_calls"], 1)
        self.assertIsNone(self.app.active_job_id)

    def test_chat_research_subrequest_uses_the_pinned_chat_choice(self):
        provider = ResearchProvider([function_reply("research_web", {"query": "Public materials research"}),
                                     {"text": "Public evidence reviewed.", "calls": [], "tokens": 2}])
        service = self.service(provider)
        choice = {"model": "gemini-3.8-flash", "effort": "medium"}
        turn = service.new_turn("Find public evidence", allow_web=True, llm=choice)
        done = self.finished(service, turn["id"])
        self.assertEqual(provider.last_selection, choice)
        self.assertEqual(done["model_calls"], 3)


try:
    SDK_AVAILABLE = importlib.util.find_spec("google.genai") is not None
except ModuleNotFoundError:
    SDK_AVAILABLE = False


@unittest.skipUnless(SDK_AVAILABLE, "Optional requirements-llm.txt is not installed")
class GeminiSDKSelectionTests(unittest.TestCase):
    def setUp(self):
        self.provider = GeminiProvider(Path("."))
        self.settings = {"project": "inference-project", "quota_project": "quota-project", "location": "global",
                         "model": "gemini-3.6-flash", "effort": "auto", "timeout_seconds": 30}

    def generate(self, choice, research=False):
        with patch.object(self.provider, "settings", return_value=self.settings), \
             patch("google.genai.Client") as client_factory, \
             patch("google.auth.default", return_value=(Mock(), None)) as auth, \
             patch("google.auth.transport.requests.Request"):
            client = client_factory.return_value.__enter__.return_value
            client.models.generate_content.return_value = SimpleNamespace(candidates=[], usage_metadata=None)
            if research:
                result = self.provider.research("A public question", selection=choice)
            else:
                result = self.provider.generate([{"role": "user", "parts": [{"text": "Hello"}]}], "Be brief", [], final=True, selection=choice)
            kwargs = client.models.generate_content.call_args.kwargs
            auth.assert_called_once()
            self.assertEqual(auth.call_args.kwargs["quota_project_id"], "quota-project")
            self.assertEqual(client_factory.call_args.kwargs["project"], "inference-project")
            return kwargs, result, client_factory.call_args.kwargs["http_options"]

    def test_actual_sdk_model_thinking_level_and_auto_are_configured(self):
        for effort in ("auto", "low", "medium", "high"):
            choice = {"model": "gemini-3.8-flash", "effort": effort}
            with self.subTest(effort=effort):
                kwargs, result, http = self.generate(choice)
                self.assertEqual(kwargs["model"], choice["model"])
                thinking = kwargs["config"].thinking_config
                if effort == "auto":
                    self.assertIsNone(thinking)
                else:
                    self.assertEqual(thinking.thinking_level.value, effort.upper())
                    self.assertIsNone(thinking.thinking_budget)
                self.assertEqual(result["llm"], choice)
                self.assertTrue(kwargs["config"].automatic_function_calling.disable)
                self.assertLessEqual(http.timeout, 120000)
                if effort == "high":
                    self.assertGreaterEqual(kwargs["config"].max_output_tokens, 8192)
                    self.assertGreaterEqual(http.timeout, 90000)

    def test_google_search_gets_the_selected_model_and_effort(self):
        kwargs, _, _ = self.generate({"model": "gemini-3.5-flash-lite", "effort": "medium"}, research=True)
        self.assertEqual(kwargs["model"], "gemini-3.5-flash-lite")
        self.assertEqual(kwargs["config"].thinking_config.thinking_level.value, "MEDIUM")
        self.assertIsNotNone(kwargs["config"].tools[0].google_search)
        self.assertFalse(kwargs["config"].tools[0].function_declarations)

    def test_gemini_stream_keeps_public_text_usage_calls_and_signatures(self):
        from google.genai import types
        deltas = []
        chunks = [
            types.GenerateContentResponse(candidates=[types.Candidate(content=types.Content(role="model", parts=[
                types.Part(text="Private thought", thought=True), types.Part(text="Measured ")]))]),
            types.GenerateContentResponse(candidates=[types.Candidate(content=types.Content(role="model", parts=[
                types.Part(text="force.")]))]),
            types.GenerateContentResponse(candidates=[types.Candidate(content=types.Content(role="model", parts=[
                types.Part(function_call=types.FunctionCall(name="read_run", args={"run_id": "baseline-gyroid"}, id="call-1"), thought_signature=b"signed")]),
                finish_reason="STOP")], usage_metadata=types.GenerateContentResponseUsageMetadata(total_token_count=123))]
        with patch.object(self.provider, "settings", return_value=self.settings), \
             patch("google.genai.Client") as client_factory, \
             patch("google.auth.default", return_value=(Mock(), None)), \
             patch("google.auth.transport.requests.Request"):
            client = client_factory.return_value.__enter__.return_value
            client.models.generate_content_stream.return_value = iter(chunks)
            result = self.provider.generate([], "Use evidence", [{"name": "read_run", "description": "Read evidence"}], on_text=deltas.append)
        self.assertEqual(deltas, ["Measured ", "force."])
        self.assertEqual(result["text"], "Measured force.")
        self.assertEqual(result["tokens"], 123)
        self.assertEqual(result["calls"], [{"name": "read_run", "args": {"run_id": "baseline-gyroid"}, "id": "call-1"}])
        self.assertTrue(result["content"]["parts"][-1]["thought_signature"])
        client.models.generate_content.assert_not_called()
        self.assertTrue(client.models.generate_content_stream.call_args.kwargs["config"].automatic_function_calling.disable)

    def test_cancelled_or_incomplete_gemini_stream_cannot_return_tools(self):
        from google.genai import types
        chunk = types.GenerateContentResponse(candidates=[types.Candidate(content=types.Content(role="model", parts=[
            types.Part(function_call=types.FunctionCall(name="read_run", args={"run_id": "baseline-gyroid"}))]))])
        for cancelled, message in ((lambda: False, "before completion"), (lambda: True, "cancelled")):
            with patch.object(self.provider, "settings", return_value=self.settings), \
                 patch("google.genai.Client") as client_factory, \
                 patch("google.auth.default", return_value=(Mock(), None)), \
                 patch("google.auth.transport.requests.Request"):
                client_factory.return_value.__enter__.return_value.models.generate_content_stream.return_value = iter([chunk])
                with self.assertRaisesRegex(RuntimeError, message):
                    self.provider.generate([], "Use evidence", [], on_text=lambda _: None, cancelled=cancelled)


if __name__ == "__main__":
    unittest.main()
