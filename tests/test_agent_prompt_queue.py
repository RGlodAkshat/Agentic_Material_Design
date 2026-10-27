"""Durable FIFO chat scheduling, history isolation and captured permissions."""
from copy import deepcopy
from pathlib import Path
import tempfile
import threading
import time
import unittest

from local_sim.agent import AgentService
from local_sim.web import SimulationApp
from tests.test_agent import FakeProvider


class QueueProvider(FakeProvider):
    def __init__(self):
        super().__init__()
        self.entered = threading.Event()
        self.release = threading.Event()
        self.calls = []
        self.fail_first = False

    def generate(self, messages, system, declarations, *, cancelled=None, **kwargs):
        index = len(self.calls)
        self.calls.append({"messages": deepcopy(messages), "system": system, "selection": kwargs.get("selection")})
        self.entered.set()
        if index == 0:
            while not self.release.wait(.01):
                if cancelled():
                    raise RuntimeError("Cancelled")
            if self.fail_first:
                raise RuntimeError("Offline test failure")
        return {"text": "Reply " + str(index+1), "calls": [], "tokens": 1}


class PromptQueueTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.app = SimulationApp(Path(temp.name))
        self.addCleanup(self.app.close)
        self.provider = QueueProvider()
        self.service = AgentService(self.app, self.app.jobs / "_agent", provider=self.provider)
        self.app._agent = self.service
        self.addCleanup(self.provider.release.set)

    def wait(self, predicate):
        deadline = time.monotonic()+5
        while time.monotonic() < deadline:
            if predicate():
                return
            time.sleep(.01)
        self.fail("Queue did not reach expected state")

    def start(self):
        first = self.service.new_turn("First prompt")
        self.assertTrue(self.provider.entered.wait(2))
        return first, first["session_id"]

    def done(self, turn):
        self.wait(lambda: self.service.turn_snapshot(turn["id"])["worker_stopped"])

    def test_fifo_has_previous_answers_but_never_future_questions(self):
        first, session = self.start()
        second = self.service.new_turn("Second prompt", session_id=session)
        third = self.service.new_turn("Third prompt", session_id=session)
        self.assertEqual(len(self.service.session(session)["messages"]), 1)
        self.assertEqual([q["id"] for q in self.service.session(session)["queued_turns"]], [second["id"], third["id"]])
        self.provider.release.set(); self.done(third)
        history = self.service.session(session)["messages"]
        self.assertEqual([m["text"] for m in history], ["First prompt", "Reply 1", "Second prompt", "Reply 2", "Third prompt", "Reply 3"])
        self.assertNotIn("Third prompt", str(self.provider.calls[1]["messages"]))
        self.assertIn("Reply 1", str(self.provider.calls[1]["messages"]))
        self.assertEqual(self.service.session(session)["queued_turns"], [])

    def test_captured_model_attachments_and_permissions_are_used_at_dispatch(self):
        first, session = self.start()
        source = self.service.import_file("notes.md", "User supplied observations")
        choice = {"model": "gemini-3.1-pro-preview", "effort": "high"}
        execution = {"policy": "run", "budgets": {"max_cases": 2, "total_seconds": 120}}
        second = self.service.new_turn("Use these settings", session_id=session, import_ids=[source["id"]], llm=choice, execution=execution)
        choice["effort"] = "low";execution["budgets"]["max_cases"] = 20
        self.provider.release.set();self.done(second)
        call = self.provider.calls[1]
        self.assertEqual(call["selection"]["effort"], "high")
        self.assertIn(source["id"], call["system"])
        turn = self.service.turn_snapshot(second["id"])
        self.assertEqual(turn["execution"]["budgets"]["max_cases"], 2)
        self.assertIsNone(self.app.active_job_id)

    def test_remove_and_clear_do_not_send_or_erase_current_response(self):
        first, session = self.start()
        second = self.service.new_turn("Remove me", session_id=session)
        third = self.service.new_turn("Clear me", session_id=session)
        removed = self.service.post("turns/"+second["id"]+"/cancel", {})
        self.assertEqual(removed["status"], "cancelled");self.assertTrue(removed["worker_stopped"])
        self.assertEqual(len(self.service.session(session)["queued_turns"]), 1)
        self.service.post("sessions/"+session+"/queue/clear", {})
        self.assertEqual(self.service.session(session)["active_turn_id"], first["id"])
        self.provider.release.set();self.done(first)
        self.assertEqual(len(self.provider.calls), 1)
        self.assertEqual(len(self.service.session(session)["messages"]), 2)
        self.assertEqual(self.service.turn_snapshot(third["id"])["status"], "cancelled")

    def test_stop_pauses_followups_and_resume_runs_them(self):
        first, session = self.start()
        second = self.service.new_turn("After stop", session_id=session)
        self.service.cancel_turn(first["id"]);self.done(first)
        self.assertEqual(self.service.turn_snapshot(second["id"])["status"], "queue_paused")
        time.sleep(.05);self.assertEqual(len(self.provider.calls), 1)
        self.service.post("sessions/"+session+"/queue/resume", {})
        self.done(second)
        self.assertEqual(len(self.provider.calls), 2)

    def test_provider_failure_pauses_followups_without_losing_them(self):
        first, session = self.start();self.provider.fail_first = True
        second = self.service.new_turn("After recovery", session_id=session)
        self.provider.release.set();self.done(first)
        self.assertEqual(self.service.turn_snapshot(first["id"])["status"], "failed")
        self.assertEqual(self.service.session(session)["queued_turns"][0]["status"], "queue_paused")
        self.service.queue_action(session, "resume");self.done(second)

    def test_restart_keeps_waiting_prompts_paused_until_resume(self):
        first, session = self.start()
        second = self.service.new_turn("Persist me", session_id=session)
        # Graceful close must not dispatch another prompt while shutting down.
        self.service.close()
        provider = FakeProvider()
        reopened = AgentService(self.app, self.service.store.root, provider=provider)
        self.addCleanup(reopened.close)
        self.assertEqual(reopened.session(session)["queued_turns"][0]["id"], second["id"])
        self.assertEqual(reopened.session(session)["queued_turns"][0]["status"], "queue_paused")
        self.assertEqual(provider.messages, [])
        reopened.queue_action(session, "resume")
        self.wait(lambda: reopened.turn_snapshot(second["id"])["worker_stopped"])
        self.assertEqual(reopened.turn_snapshot(second["id"])["status"], "completed")

    def test_third_conversation_waits_for_slot_and_is_not_rejected(self):
        first, session = self.start()
        # Hold both conversation slots under the lock for deterministic admission.
        with self.service.lock:
            other = self.service.new_turn("Other conversation")
            third = self.service.new_turn("Third conversation")
            self.assertEqual(third["status"], "waiting")
        self.provider.release.set();self.done(third)
        self.assertEqual(self.service.turn_snapshot(third["id"])["status"], "completed")

    def test_many_waiting_prompts_and_delete_guard(self):
        first, session = self.start()
        turns = [self.service.new_turn("Queued "+str(i), session_id=session) for i in range(35)]
        self.assertEqual(len(self.service.session(session)["queued_turns"]), 35)
        self.assertEqual(self.service.bootstrap()["sessions"][0]["queued_count"], 35)
        with self.assertRaises(RuntimeError):
            self.service.edit_session(session, "delete")
        self.service.queue_action(session, "clear")
        self.provider.release.set();self.done(first)
        self.assertTrue(all(self.service.turn_snapshot(t["id"])["worker_stopped"] for t in turns))


if __name__ == "__main__":
    unittest.main()
