"""HTTP integration checks for the local worker; never execute a FE solver."""
import http.client
import contextlib
import io
import json
from pathlib import Path
import tempfile
import threading
import time
import unittest
from unittest.mock import Mock, patch

from local_sim.solver import Solver
from local_sim.web import ROOT, SimulationApp, create_server, main


class WebServerTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)
        # A tiny read-only legacy case exercises replay without a large report.
        curated = self.root / "results/local_v1/impact"
        curated.mkdir(parents=True)
        (curated / "summary.json").write_text(json.dumps({"numerical_status": "fixture_verified"}))
        (curated / "case.json").write_text(json.dumps({
            "name": "Saved baseline", "specimen": {"size_mm": 20, "cells_per_axis": 1,
            "samples_per_cell": 6, "shell_wall_thickness_mm": .3}}))
        self.app = SimulationApp(self.root, solver=None)
        self.addCleanup(self.app.close)
        self.server = create_server(self.app, port=0)
        self.addCleanup(self.server.server_close)
        self.thread = threading.Thread(target=self.server.serve_forever, kwargs={"poll_interval": .05}, daemon=True)
        self.thread.start()
        self.addCleanup(self.stop_server)

    def stop_server(self):
        self.server.shutdown()
        self.thread.join(timeout=2)

    def request(self, method, path, body=None, headers=None):
        connection = http.client.HTTPConnection("127.0.0.1", self.server.server_port, timeout=5)
        try:
            supplied = {"Content-Type": "application/json", **(headers or {})}
            connection.request(method, path, body=None if body is None else json.dumps(body), headers=supplied)
            response = connection.getresponse()
            content = response.read()
            return response.status, json.loads(content) if response.getheader("Content-Type") == "application/json" else content
        finally:
            connection.close()

    def tiny_case(self):
        return {"schema_version": 2, "name": "Tiny HTTP preparation", "test_type": "impact",
                "specimen": {"topology": "gyroid", "dimensions_mm": [20, 20, 20],
                             "cells_per_axis": [1, 1, 1], "samples_per_cell": 6, "shell_wall_thickness_mm": .3}}

    def prepare(self):
        code, submitted = self.request("POST", "/api/jobs", {"action": "prepare", "request": self.tiny_case()})
        self.assertEqual(code, 202, submitted)
        self.assertEqual(submitted["state"]["status"], "queued")
        identifier = submitted["id"]
        self.assertRegex(identifier, r"^[a-f0-9]{12}$")
        detail = self.wait_status(identifier, "prepared")
        return identifier, detail

    def wait_status(self, identifier, expected):
        deadline = time.monotonic() + 10
        detail = None
        while time.monotonic() < deadline:
            code, detail = self.request("GET", f"/api/runs/{identifier}")
            self.assertEqual(code, 200, detail)
            if detail["state"]["status"] == expected:
                return detail
            if detail["state"]["status"] == "failed" and expected != "failed":
                self.fail(f"Unexpected worker failure: {detail['state']}")
            time.sleep(.03)
        self.fail(f"Worker did not reach {expected}: {detail}")

    def test_bootstrap_project_schema_and_readonly_legacy_baseline(self):
        code, data = self.request("GET", "/api/bootstrap")
        self.assertEqual(code, 200)
        self.assertEqual(data["project"], {
            "title": "Virtual Simulation of TPMS Lattice Structures Under Compression and Drop Impact",
            "subtitle": "Dual Degree Project Simulation Report", "author": "Akshat Kumar",
            "roll_number": "22B4513", "supervisor": "Prof. Alankar",
            "department": "Department of Mechanical Engineering", "institution": "Indian Institute of Technology Bombay",
            "report_date": "July 31, 2026", "status": "Simulation-only preliminary report",
            "material_note": "Material parameters are assumed until calibrated against printed PLA controls."})
        self.assertEqual(data["capabilities"]["schema_version"], 2)
        schema = data["capabilities"]["input_schema"]
        self.assertFalse(schema["additionalProperties"])
        self.assertEqual(schema["properties"]["loading_axis"]["enum"], ["x", "y", "z"])
        self.assertFalse(data["solver"]["available"])
        self.assertTrue(data["runs"][0]["read_only"])
        code, baseline = self.request("GET", "/api/runs/baseline-gyroid")
        self.assertEqual(code, 200)
        self.assertTrue(baseline["read_only"])
        self.assertEqual(baseline["request"]["schema_version"], 2)
        self.assertEqual(baseline["request"]["specimen"]["shell_wall_thickness_mm"], .3)
        self.assertNotIn("relative_density", baseline["request"]["specimen"])
        code, _ = self.request("POST", "/api/runs/baseline-gyroid/solve", {})
        self.assertEqual(code, 400)
        self.assertFalse(self.app.jobs.exists())

    def test_agent_navigation_serves_html_and_browser_modules(self):
        # The real navigation target must serve the Agent UI, rather than a
        # JSON "Unknown route" response; follow its module imports as well.
        self.app.web = ROOT / "web"
        code, page = self.request("GET", "/agent")
        self.assertEqual(code, 200)
        self.assertIn(b"Research Agent", page)
        self.assertIn(b'/assets/agent.js', page)
        self.assertIn(b'id="chat-mode"', page)
        self.assertNotIn(b'id="agent-panel-research"', page)
        self.assertNotIn(b'class="agent-tabs"', page)
        for name in ("agent.js", "agent-evidence.js", "agent-extensions.js", "agent-models.js", "agent-chat-ui.js",
                     "agent-icons.js", "agent.css", "agent-chat.css"):
            with self.subTest(asset=name):
                code, content = self.request("GET", f"/assets/{name}")
                self.assertEqual(code, 200)
                self.assertGreater(len(content), 100)

    def test_conversation_actions_and_modes_are_routed_and_origin_guarded(self):
        from local_sim.agent import AgentService
        from tests.test_agent import FakeProvider
        self.app._agent = AgentService(self.app, self.app.jobs / "_agent", provider=FakeProvider())
        code, session = self.request("POST", "/api/agent/sessions", {})
        self.assertEqual(code, 200)
        base = "/api/agent/sessions/" + session["id"]
        code, record = self.request("POST", base + "/rename", {"title": "HTTP conversation"})
        self.assertEqual(code, 200)
        self.assertEqual(record["title"], "HTTP conversation")
        code, _ = self.request("POST", base + "/delete", {}, {"Origin": "https://attacker.example"})
        self.assertEqual(code, 403)
        self.assertFalse(self.app.agent.store.read("sessions", session["id"]).get("deleted_at"))
        code, _ = self.request("POST", base + "/delete", {})
        self.assertEqual(code, 200)
        code, _ = self.request("GET", base)
        self.assertEqual(code, 404)
        code, _ = self.request("POST", base + "/restore", {})
        self.assertEqual(code, 200)
        code, restored = self.request("GET", base)
        self.assertEqual(code, 200)
        self.assertEqual(restored["title"], "HTTP conversation")
        for mode in ("analysis", "unknown"):
            code, _ = self.request("POST", "/api/agent/chat", {"message": "Read a run", "mode": mode})
            self.assertEqual(code, 400)
        self.assertEqual(self.app.agent.store.list("turns"), [])
        self.assertIsNone(self.app.active_job_id)

    def test_second_server_cannot_share_a_listening_port(self):
        with self.assertRaises(OSError):
            duplicate = create_server(None, self.server.server_port)
            duplicate.server_close()

    def test_busy_port_rejects_startup_before_recovering_saved_jobs(self):
        active = self.root / "runs/web/123456abcdef"
        active.mkdir(parents=True)
        manifest = active / "job.json"
        original = json.dumps({"id": "123456abcdef", "status": "solving"})
        manifest.write_text(original)
        with patch("local_sim.web.SimulationApp") as app_factory, contextlib.redirect_stderr(io.StringIO()) as output:
            with self.assertRaises(SystemExit) as exited:
                main(["--port", str(self.server.server_port), "--jobs-root", str(self.root / "runs/web")])
        self.assertEqual(exited.exception.code, 2)
        self.assertIn("already in use", output.getvalue())
        app_factory.assert_not_called()
        self.assertEqual(manifest.read_text(), original)

    def test_invalid_parameters_do_not_create_jobs(self):
        invalid = self.tiny_case()
        invalid["material"] = {"id": "custom", "youngs_modulus_mpa": -1, "density_kg_m3": 1240, "poissons_ratio": .3}
        for route in ("/api/validate", "/api/jobs"):
            with self.subTest(route=route):
                code, response = self.request("POST", route, {"request": invalid, "action": "prepare"})
                self.assertEqual(code, 400, response)
        self.assertFalse(self.app.jobs.exists())
        self.assertIsNone(self.app.active_job_id)

    def test_ssh_forwarded_localhost_origin_allows_browser_modules_and_api(self):
        self.app.web = ROOT / "web"
        for authority in ("localhost:8876", "127.0.0.1:8876", "[::1]:8876"):
            headers = {"Host": authority, "Origin": "http://" + authority}
            with self.subTest(authority=authority):
                code, module = self.request("GET", "/assets/app.js", headers=headers)
                self.assertEqual(code, 200)
                self.assertIn(b"/api/bootstrap", module)
                code, _ = self.request("POST", "/api/validate", {"request": self.tiny_case()}, headers)
                self.assertEqual(code, 200)
        self.assertFalse(self.app.jobs.exists())

    def test_forwarding_does_not_allow_other_origins(self):
        for origin in ("http://localhost:8877", "http://127.0.0.1:8876",
                       "https://localhost:8876", "http://attacker.example:8876", "null"):
            with self.subTest(origin=origin):
                code, _ = self.request("POST", "/api/validate", {"request": self.tiny_case()},
                                       {"Host": "localhost:8876", "Origin": origin})
                self.assertEqual(code, 403)

    def test_cross_origin_nonlocal_host_and_traversal_are_rejected(self):
        for headers in ({"Host": "attacker.example"}, {"Origin": "https://attacker.example"},
                        {"Origin": "http://localhost:1"}):
            with self.subTest(headers=headers):
                code, _ = self.request("POST", "/api/jobs", {"request": self.tiny_case()}, headers)
                self.assertEqual(code, 403)
        for route in ("/assets/%2e%2e/case.json", "/api/runs/baseline-gyroid/artifacts/../../case.json",
                      "/api/runs/baseline-gyroid/artifacts/secret.txt", "/api/runs/../mesh"):
            with self.subTest(route=route):
                code, _ = self.request("GET", route)
                self.assertIn(code, (403, 404))
        self.assertFalse(self.app.jobs.exists())

    def test_rejected_post_with_delayed_body_returns_403_without_windows_reset(self):
        payload = json.dumps({"request": self.tiny_case()}).encode()
        connection = http.client.HTTPConnection("127.0.0.1", self.server.server_port, timeout=3)
        try:
            connection.putrequest("POST", "/api/jobs", skip_host=True)
            connection.putheader("Host", "attacker.example")
            connection.putheader("Content-Type", "application/json")
            connection.putheader("Content-Length", str(len(payload)))
            connection.endheaders()
            # Model separate network packets: rejection occurs before body send.
            time.sleep(.03)
            connection.send(payload)
            response = connection.getresponse()
            self.assertEqual(response.status, 403)
            self.assertIn("localhost requests only", json.loads(response.read())["error"]["message"])
        finally:
            connection.close()
        self.assertFalse(self.app.jobs.exists())

    def test_real_async_preparation_produces_mesh_and_persists_without_fake_results(self):
        identifier, detail = self.prepare()
        self.assertFalse(detail["read_only"])
        self.assertIsNone(detail["summary"])
        self.assertEqual(detail["state"]["numerical_status"], "not_solved")
        code, progress = self.request("GET", f"/api/runs/{identifier}/progress")
        self.assertEqual(code, 200)
        self.assertEqual(progress["phase"], "prepared")
        self.assertEqual(progress["percent"], 100)
        self.assertIsNone(progress["eta_s"])
        self.assertGreater(progress["outputs"]["node_count"], 0)
        self.assertGreater(len(progress["events"]), 0)
        self.assertFalse(progress["outputs"]["history_available"])
        self.assertNotIn("history", detail["artifacts"])
        self.assertNotIn("animation", detail["artifacts"])
        code, mesh = self.request("GET", f"/api/runs/{identifier}/mesh")
        self.assertEqual(code, 200)
        self.assertGreater(len(mesh["vertices_mm"]), 0)
        self.assertGreater(len(mesh["triangles"]), 0)
        self.assertEqual(mesh["dimensions_mm"], [20, 20, 20])
        for artifact in ("history", "animation"):
            code, _ = self.request("GET", f"/api/runs/{identifier}/{artifact}")
            self.assertEqual(code, 404)
        self.app.close()
        reopened = SimulationApp(self.root, solver=None)
        self.addCleanup(reopened.close)
        matching = [run for run in reopened.list_runs() if run["id"] == identifier]
        self.assertEqual(len(matching), 1)
        self.assertEqual(matching[0]["status"], "prepared")

    def test_unavailable_solver_rejects_solve_without_creating_a_job(self):
        code, response = self.request("POST", "/api/jobs", {"action": "run", "request": self.tiny_case()})
        self.assertEqual(code, 409, response)
        self.assertFalse(self.app.jobs.exists())
        identifier, _ = self.prepare()
        before = list(self.app.jobs.glob("*/job.json"))
        code, response = self.request("POST", f"/api/runs/{identifier}/solve", {})
        self.assertEqual(code, 409, response)
        self.assertEqual(list(self.app.jobs.glob("*/job.json")), before)
        self.assertEqual(self.app.state(identifier)["status"], "prepared")
        self.assertFalse((self.app.directory(identifier) / "execution.lock").exists())

    def test_solver_failure_bridges_real_backend_and_is_preserved(self):
        identifier, _ = self.prepare()
        solver = Mock(spec=Solver)
        solver.threads, solver.target, solver.lima_instance = 2, "linux64", None
        solver._executable.return_value = self.root / "mock-executable"
        solver.solve.side_effect = RuntimeError("Deliberate test solver failure")
        self.app.solver = solver
        self.app._solver_status_cache = (0, None)
        code, response = self.request("POST", f"/api/runs/{identifier}/solve", {})
        self.assertEqual(code, 202, response)
        detail = self.wait_status(identifier, "failed")
        self.assertEqual(detail["state"]["error"]["message"], "Deliberate test solver failure")
        solver.solve.assert_called_once_with(self.app.directory(identifier), "impact")
        solver.run_tool.assert_not_called()
        self.assertIsNone(detail["summary"])
        self.assertNotIn("history", detail["artifacts"])
        self.assertNotIn("animation", detail["artifacts"])
        code, progress = self.request("GET", f"/api/runs/{identifier}/progress")
        self.assertEqual(code, 200)
        self.assertEqual(progress["status"], "failed")
        self.assertIsNone(progress["percent"])
        self.assertIsNone(progress["eta_s"])
        self.assertEqual(progress["error"]["message"], "Deliberate test solver failure")
        code, activity = self.request("GET", f"/api/runs/{identifier}/artifacts/events.jsonl")
        self.assertEqual(code, 200)
        self.assertIn(b"Deliberate test solver failure", activity)

    def test_independent_job_directory_does_not_recover_another_workers_job(self):
        # A preview server must not mark a live job in the normal workspace failed.
        active = self.root / "runs/web/123456abcdef"
        active.mkdir(parents=True)
        manifest = active / "job.json"
        original = json.dumps({"id": "123456abcdef", "status": "solving"})
        manifest.write_text(original)
        separate = self.root / "runs/ui_checks"
        preview = SimulationApp(self.root, jobs_root=separate)
        self.addCleanup(preview.close)
        self.assertEqual(preview.jobs, separate.resolve())
        self.assertEqual(manifest.read_text(), original)
        self.assertNotIn("123456abcdef", [item["id"] for item in preview.list_runs()])


if __name__ == "__main__":
    unittest.main()
