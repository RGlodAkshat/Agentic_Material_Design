"""Live provider -> service -> SSE contracts, cancellation and final persistence."""
import http.client
import json
from pathlib import Path
import tempfile
import threading
import time
import unittest

from local_sim.agent import AgentService
from local_sim.web import SimulationApp, create_server
from tests.test_agent import FakeProvider, function_reply


class GatedProvider(FakeProvider):
    def __init__(self):
        super().__init__()
        self.entered = threading.Event()
        self.release = threading.Event()

    def generate(self, messages, system, declarations, *, on_text=None, cancelled=None, **kwargs):
        on_text("A **streamed** response")
        self.entered.set()
        while not self.release.wait(.01):
            if cancelled():
                raise RuntimeError("Generation cancelled")
        on_text(" with units: 12.5 N.")
        return {"text": "A **streamed** response with units: 12.5 N.", "calls": [], "tokens": 10}


class AgentStreamingTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.app = SimulationApp(Path(temp.name))
        self.addCleanup(self.app.close)
        self.provider = GatedProvider()
        self.addCleanup(self.provider.release.set)
        self.app._agent = AgentService(self.app, self.app.jobs / "_agent", provider=self.provider)
        self.service = self.app.agent

    def finish(self, key):
        deadline = time.monotonic()+3
        while time.monotonic() < deadline:
            turn = self.service.turn_snapshot(key)
            if turn["worker_stopped"]:
                return turn
            time.sleep(.01)
        self.fail("Worker did not stop")

    def start(self):
        turn = self.service.new_turn("Explain this")
        self.assertTrue(self.provider.entered.wait(2))
        return turn

    def test_live_snapshot_is_visible_before_completion_and_final_is_saved_once(self):
        turn = self.start()
        live = self.service.get("turns/"+turn["id"])
        self.assertFalse(live["worker_stopped"])
        self.assertEqual(live["stream"]["text"], "A **streamed** response")
        self.assertEqual(live["stream"]["phase"], "writing")
        self.assertNotIn("stream", self.service.store.read("turns", turn["id"]))
        self.provider.release.set()
        done = self.finish(turn["id"])
        self.assertEqual(done["status"], "completed")
        self.assertEqual(done["text"], "A **streamed** response with units: 12.5 N.")
        self.assertEqual(done["stream"]["phase"], "completed")
        messages = self.service.session(turn["session_id"])["messages"]
        self.assertEqual(len(messages), 2)
        self.assertEqual(messages[-1]["text"], done["text"])
        self.assertNotIn(turn["id"], self.service.live_responses)

    def test_cancel_keeps_partial_text_and_marks_it_incomplete(self):
        turn = self.start()
        cancelling = self.service.cancel_turn(turn["id"])
        self.assertEqual(cancelling["stream"]["text"], "A **streamed** response")
        done = self.finish(turn["id"])
        self.assertEqual(done["status"], "cancelled")
        self.assertEqual(done["partial_response"], "A **streamed** response")
        self.assertIn("Response incomplete", done["text"])
        self.assertEqual(done["tool_calls"], 0)
        self.assertIsNone(self.app.active_job_id)

    def test_streamed_public_tool_update_is_not_duplicated_in_final_answer(self):
        class ToolProvider(FakeProvider):
            def generate(self, messages, system, declarations, *, on_text=None, **kwargs):
                self.messages.append(messages)
                if len(self.messages) == 1:
                    on_text("Saving your stated preference.")
                    return {**function_reply("remember_note", {"note": "Impact first"}), "text": "Saving your stated preference."}
                on_text("Preference saved.")
                return {"text": "Preference saved.", "calls": [], "tokens": 2}
        self.service.provider = ToolProvider()
        turn = self.service.new_turn("Remember impact first")
        done = self.finish(turn["id"])
        self.assertEqual(done["text"], "Preference saved.")
        self.assertEqual(done["model_calls"], 2)
        self.assertEqual(done["tool_calls"], 1)
        self.assertEqual(done["stream"]["round"], 2)
        self.assertTrue(any(event["message"] == "Saving your stated preference." for event in done["events"]))

    def test_sse_sends_partial_then_reconnects_to_the_same_worker(self):
        turn = self.start()
        server = create_server(self.app, 0)
        worker = threading.Thread(target=server.serve_forever, kwargs={"poll_interval": .02}, daemon=True)
        worker.start()
        self.addCleanup(server.server_close)
        self.addCleanup(worker.join, 2)
        self.addCleanup(server.shutdown)
        route = "/api/agent/turns/" + turn["id"] + "/stream"
        def connect():
            connection = http.client.HTTPConnection("127.0.0.1", server.server_port, timeout=3)
            connection.request("GET", route)
            response = connection.getresponse()
            self.assertEqual(response.status, 200)
            self.assertIn("text/event-stream", response.getheader("Content-Type"))
            self.assertEqual(response.fp.readline(), b"event: turn\n")
            snapshot = json.loads(response.fp.readline().decode().removeprefix("data: "))
            return connection, response, snapshot
        first, response, snapshot = connect()
        self.assertEqual(snapshot["stream"]["text"], "A **streamed** response")
        self.assertFalse(snapshot["worker_stopped"])
        response.close(); first.close()
        second, response, snapshot = connect()
        self.assertEqual(snapshot["id"], turn["id"])
        self.assertEqual(snapshot["model_calls"], 1)
        response.close(); second.close()
        self.provider.release.set()
        self.finish(turn["id"])
        last, response, snapshot = connect()
        self.assertTrue(snapshot["worker_stopped"])
        self.assertEqual(snapshot["status"], "completed")
        response.close(); last.close()
        rejected = http.client.HTTPConnection("127.0.0.1", server.server_port, timeout=3)
        rejected.request("GET", route, headers={"Origin": "https://attacker.example"})
        response = rejected.getresponse()
        self.assertEqual(response.status, 403)
        response.read(); rejected.close()


if __name__ == "__main__":
    unittest.main()
