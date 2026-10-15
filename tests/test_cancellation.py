"""Cancellation owns one job, stops real processes and retains diagnostic evidence."""
import ctypes
import http.client
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import threading
import time
import unittest
from unittest.mock import patch

from local_sim.cancellation import CancellationToken, CancelledError, cancellation_scope, run_process
from local_sim.pipeline import _state
from local_sim.solver import Solver
from local_sim.web import SimulationApp, create_server


def wait_for(predicate, timeout=8):
    end = time.monotonic() + timeout
    while time.monotonic() < end:
        value = predicate()
        if value:
            return value
        time.sleep(.02)
    raise AssertionError("Timed out waiting for cancellation evidence")


def alive(pid):
    if os.name == "nt":
        kernel = ctypes.WinDLL("kernel32", use_last_error=True)
        kernel.OpenProcess.restype = ctypes.c_void_p
        handle = kernel.OpenProcess(0x1000, False, pid)
        if not handle:
            return False
        try:
            result = ctypes.c_ulong()
            return bool(kernel.GetExitCodeProcess(ctypes.c_void_p(handle), ctypes.byref(result))) and result.value == 259
        finally:
            kernel.CloseHandle(ctypes.c_void_p(handle))
    try:
        os.kill(pid, 0)
        stat = Path(f"/proc/{pid}/stat")
        return not (stat.exists() and stat.read_text().split()[2] == "Z")
    except ProcessLookupError:
        return False


class CancellationProcessTests(unittest.TestCase):
    def test_native_process_and_child_stop_without_touching_unrelated_process(self):
        with tempfile.TemporaryDirectory() as temporary:
            directory = Path(temporary)
            ready = directory / "ready.json"
            token = CancellationToken()
            errors = []
            unrelated = subprocess.Popen([sys.executable, "-c", "import time; time.sleep(60)"],
                                          creationflags=subprocess.CREATE_NO_WINDOW if os.name == "nt" else 0)
            code = ("import subprocess,sys,time,json,os; from pathlib import Path; "
                    "child=subprocess.Popen([sys.executable,'-c','import time; time.sleep(60)']); "
                    "Path(sys.argv[1]).write_text(json.dumps([os.getpid(),child.pid])); time.sleep(60)")

            def worker():
                try:
                    with cancellation_scope(token), (directory / "stdout.log").open("wb") as out, (directory / "stderr.log").open("wb") as err:
                        run_process([sys.executable, "-c", code, str(ready)], cwd=directory, env=os.environ.copy(), stdout=out, stderr=err)
                except Exception as error:
                    errors.append(error)

            thread = threading.Thread(target=worker, daemon=True)
            thread.start()
            try:
                wait_for(lambda: ready.exists() and ready.stat().st_size)
                parent, child = json.loads(ready.read_text())
                self.assertTrue(alive(parent))
                self.assertTrue(alive(child))
                token.request()
                thread.join(timeout=8)
                self.assertFalse(thread.is_alive(), "Cancellation must wait for native process cleanup")
                self.assertIsInstance(errors[0], CancelledError)
                wait_for(lambda: not alive(parent) and not alive(child))
                self.assertIsNone(unrelated.poll(), "A same-executable unrelated process must survive")
                self.assertTrue((directory / "stdout.log").is_file())
            finally:
                token.request()
                thread.join(timeout=8)
                unrelated.terminate()
                unrelated.wait(timeout=5)

    def test_cancel_and_completion_are_serialized(self):
        token = CancellationToken()
        committed = []
        token.request()
        with self.assertRaises(CancelledError):
            token.commit(lambda: committed.append(True))
        self.assertEqual(committed, [])
        other = CancellationToken()
        other.commit(lambda: committed.append(True))
        self.assertFalse(other.request())
        self.assertEqual(committed, [True])


class CancellationWebTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)
        self.app = SimulationApp(self.root)
        self.addCleanup(self.app.close)
        self.server = create_server(self.app, 0)
        self.thread = threading.Thread(target=self.server.serve_forever, kwargs={"poll_interval": .02}, daemon=True)
        self.thread.start()
        self.addCleanup(self.stop_server)

    def stop_server(self):
        self.server.shutdown()
        self.thread.join(timeout=3)
        self.server.server_close()

    def case(self):
        return {"schema_version": 2, "name": "Cancellation test", "test_type": "impact", "specimen": {
            "topology": "gyroid", "dimensions_mm": [20, 20, 20], "cells_per_axis": [1, 1, 1],
            "samples_per_cell": 6, "shell_wall_thickness_mm": .3}}

    def http(self, method, path, body=None, headers=None):
        connection = http.client.HTTPConnection("127.0.0.1", self.server.server_port, timeout=5)
        try:
            connection.request(method, path, json.dumps(body or {}), {"Content-Type": "application/json", **(headers or {})})
            response = connection.getresponse()
            data = response.read()
            return response.status, json.loads(data)
        finally:
            connection.close()

    def terminal(self, identifier, status):
        wait_for(lambda: self.app.state(identifier)["status"] == status and self.app.active_job_id is None)
        return self.app.state(identifier)

    def test_queued_cancel_holds_slot_until_worker_stops_and_is_idempotent(self):
        release = threading.Event()
        self.app.executor.submit(release.wait)
        try:
            identifier = self.app.submit(self.case(), "prepare")["id"]
            code, data = self.http("POST", f"/api/runs/{identifier}/cancel")
            self.assertEqual(code, 202)
            self.assertEqual(data["state"]["status"], "cancelling")
            self.assertFalse(data["state"]["worker_stopped"])
            self.assertEqual(self.app.active_job_id, identifier)
            with self.assertRaisesRegex(RuntimeError, "Another job"):
                self.app.submit(self.case(), "prepare")
            release.set()
            state = self.terminal(identifier, "cancelled")
            self.assertTrue(state["worker_stopped"])
            self.assertNotIn("error", state)
            code, repeated = self.http("POST", f"/api/runs/{identifier}/cancel")
            self.assertEqual(code, 200)
            self.assertEqual(repeated["state"]["status"], "cancelled")
            self.assertEqual(self.app.run_detail(identifier)["request"], self.case())
            self.assertTrue((self.app.directory(identifier) / "events.jsonl").exists())
            following = self.app.submit(self.case(), "prepare")["id"]
            self.terminal(following, "prepared")
            self.assertNotEqual(following, identifier)
        finally:
            release.set()

    def test_cancellation_after_meshing_check_keeps_inputs_and_skips_solver_decks(self):
        entered, release = threading.Event(), threading.Event()

        def mesh(**kwargs):
            entered.set()
            release.wait(timeout=5)
            return None  # The post-meshing checkpoint runs before consuming it.

        with patch("local_sim.pipeline.generate_tpms", side_effect=mesh), patch("local_sim.pipeline.write_deck") as deck:
            try:
                identifier = self.app.submit(self.case(), "prepare")["id"]
                self.assertTrue(entered.wait(timeout=5))
                code, _ = self.http("POST", f"/api/runs/{identifier}/cancel")
                self.assertEqual(code, 202)
                self.assertEqual(self.app.state(identifier)["status"], "cancelling")
                self.assertEqual(self.app.active_job_id, identifier)
                self.assertEqual(self.app.cancel(identifier)["state"]["status"], "cancelling")
                release.set()
                self.terminal(identifier, "cancelled")
                deck.assert_not_called()
                self.assertEqual(json.loads((self.app.directory(identifier) / "request.json").read_text())["name"], self.case()["name"])
            finally:
                release.set()

    def test_prepared_cancellation_persists_and_origin_and_terminal_guards_apply(self):
        identifier = self.app.submit(self.case(), "prepare")["id"]
        self.terminal(identifier, "prepared")
        for headers in ({"Origin": "https://attacker.example"}, {"Host": "attacker.example"}):
            code, _ = self.http("POST", f"/api/runs/{identifier}/cancel", headers=headers)
            self.assertEqual(code, 403)
        self.assertEqual(self.app.state(identifier)["status"], "prepared")
        code, _ = self.http("POST", f"/api/runs/{identifier}/cancel")
        self.assertEqual(code, 200)
        self.assertEqual(self.app.state(identifier)["status"], "cancelled")
        reopened = SimulationApp(self.root)
        try:
            self.assertEqual(reopened.state(identifier)["status"], "cancelled")
            self.assertIsNone(reopened.active_job_id)
        finally:
            reopened.close()
        for status in ("completed", "failed"):
            _state(self.app.directory(identifier), status)
            code, result = self.http("POST", f"/api/runs/{identifier}/cancel")
            self.assertEqual(code, 409)
            self.assertEqual(result["error"]["type"], "CancellationConflict")
        self.app.curated["readonly"] = ("Reference", self.app.directory(identifier))
        code, _ = self.http("POST", "/api/runs/readonly/cancel")
        self.assertEqual(code, 403)
        code, _ = self.http("POST", "/api/runs/000000000000/cancel")
        self.assertEqual(code, 404)

    def test_running_native_tool_is_killed_through_http_and_logged_as_cancelled(self):
        identifier = self.app.submit(self.case(), "prepare")["id"]
        self.terminal(identifier, "prepared")
        directory = self.app.directory(identifier)
        ready = directory / "native-pid.txt"
        solver = Solver(self.root)

        def native_solve(run_directory, name):
            code = "import os,sys,time; from pathlib import Path; Path(sys.argv[1]).write_text(str(os.getpid())); print('native tool running',flush=True); time.sleep(60)"
            solver.run_tool("engine", ["-c", code, str(ready)], run_directory)
            raise AssertionError("Cancelled native solve must not return success")

        self.app.solver = solver
        self.app._solver_status_cache = (0, None)
        with patch.object(solver, "_executable", return_value=Path(sys.executable)), patch.object(solver, "solve", side_effect=native_solve):
            code, _ = self.http("POST", f"/api/runs/{identifier}/solve")
            self.assertEqual(code, 202)
            wait_for(lambda: ready.exists() and ready.stat().st_size)
            pid = int(ready.read_text())
            self.assertTrue(alive(pid))
            code, response = self.http("POST", f"/api/runs/{identifier}/cancel")
            self.assertEqual(code, 202)
            self.assertEqual(response["state"]["status"], "cancelling")
            self.terminal(identifier, "cancelled")
            self.assertFalse(alive(pid))
            self.assertIn("native tool running", (directory / "engine.log").read_text())
            events = [json.loads(line) for line in (directory / "events.jsonl").read_text().splitlines()]
            self.assertTrue(any(event.get("tool") == "engine" and event.get("action") == "cancelled" for event in events))
            self.assertFalse(any(event.get("stage") == "completed" for event in events))
            code, progress = self.http("GET", f"/api/runs/{identifier}/progress")
            self.assertEqual(code, 200)
            self.assertEqual(progress["status"], "cancelled")
            self.assertTrue(progress["worker_stopped"])
            self.assertIsNone(progress["error"])
            self.assertIn("retained", progress["cancellation_reason"])

    def test_cancel_during_python_postprocessing_cannot_commit_completion(self):
        identifier = self.app.submit(self.case(), "prepare")["id"]
        self.terminal(identifier, "prepared")
        entered, release = threading.Event(), threading.Event()
        solver = Solver(self.root)
        self.app.solver = solver
        self.app._solver_status_cache = (0, None)

        def process(*args):
            entered.set()
            release.wait(timeout=5)
            return {"numerical_status": "checks_passed"}

        with patch.object(solver, "_executable", return_value=Path(sys.executable)), \
             patch.object(solver, "solve", return_value=(self.root / "history.csv", [], {})), \
             patch("local_sim.cli.process", side_effect=process):
            try:
                self.app.solve_prepared(identifier)
                self.assertTrue(entered.wait(timeout=5))
                response = self.app.cancel(identifier)
                self.assertEqual(response["state"]["status"], "cancelling")
                self.assertEqual(self.app.active_job_id, identifier)
                release.set()
                self.terminal(identifier, "cancelled")
                events = (self.app.directory(identifier) / "events.jsonl").read_text()
                self.assertNotIn('"stage": "completed"', events)
            finally:
                release.set()

    def test_executor_submission_failure_does_not_reserve_worker_forever(self):
        self.app.executor.shutdown(wait=True)
        with self.assertRaises(RuntimeError):
            self.app.submit(self.case(), "prepare")
        self.assertIsNone(self.app.active_job_id)
        self.assertEqual(self.app.cancellations, {})
        jobs = list(self.app.jobs.glob("*/job.json"))
        self.assertEqual(len(jobs), 1)
        self.assertEqual(json.loads(jobs[0].read_text())["status"], "failed")

    def test_cancel_wins_prepared_solve_admission_race(self):
        identifier = self.app.submit(self.case(), "prepare")["id"]
        self.terminal(identifier, "prepared")

        def availability():
            # Models a cancellation arriving during the out-of-lock runtime check.
            self.app.cancel(identifier)
            return {"available": True}

        with patch.object(self.app, "solver_status", side_effect=availability):
            with self.assertRaisesRegex(ValueError, "Only a prepared"):
                self.app.solve_prepared(identifier)
        self.assertEqual(self.app.state(identifier)["status"], "cancelled")
        self.assertIsNone(self.app.active_job_id)
        self.assertEqual(self.app.cancellations, {})


if __name__ == "__main__":
    unittest.main()
