"""Publication integrity and HTTP routing for the recorded Experiment 1 chapter."""
import csv
import hashlib
import http.client
import json
from pathlib import Path
import tempfile
import threading
import unittest

from local_sim.web import ROOT, SimulationApp, create_server


class ExperimentPublicationTests(unittest.TestCase):
    def setUp(self):
        self.directory = ROOT / "web/guides/experiment-1"
        self.snapshot = json.loads((self.directory / "snapshot.json").read_text(encoding="utf8"))

    def test_published_original_bytes_and_input_fingerprints_are_preserved(self):
        for name, expected in self.snapshot["evidence_sha256"].items():
            with self.subTest(artifact=name):
                self.assertEqual(hashlib.sha256((self.directory / name).read_bytes()).hexdigest(), expected)
        for row in self.snapshot["rows"]:
            actual = hashlib.sha256(json.dumps(row["request"], sort_keys=True, allow_nan=False).encode()).hexdigest()
            self.assertEqual(actual, row["request_sha256"])

    def test_partial_study_and_measured_improvement_are_reported_honestly(self):
        data = self.snapshot
        self.assertEqual(data["requested_attempts"], 13)
        self.assertEqual(data["completed_solver_runs"], 10)
        self.assertEqual(data["remaining_attempts"], 3)
        self.assertEqual(data["study_status"], "paused")
        self.assertEqual(len(data["validation_failures"]), 3)
        baseline = data["rows"][0]
        best = next(r for r in data["rows"] if r["iteration"] == data["preferred_tested_iteration"])
        self.assertEqual(best["iteration"], 9)
        expected = 100 * (baseline["metrics"]["peak_contact_force_n"] - best["metrics"]["peak_contact_force_n"]) / baseline["metrics"]["peak_contact_force_n"]
        self.assertAlmostEqual(data["force_reduction_percent"], expected)
        self.assertLessEqual(best["metrics"]["maximum_compression_mm"], 2.5)
        self.assertLessEqual(best["metrics"]["specimen_mass_kg"], .050)
        for row in (baseline, best):
            path = self.directory / f"run-{row['iteration']:02d}-history.csv"
            with path.open(encoding="utf-8-sig", newline="") as stream:
                values = list(csv.DictReader(stream))
            self.assertAlmostEqual(max(float(v["contact_force_n"]) for v in values), row["metrics"]["peak_contact_force_n"], places=5)
            self.assertTrue(any(c["name"] == "convergence" and c["status"] == "unavailable" for c in row["checks"]))

    def test_chapter_route_navigation_and_local_evidence_are_served_without_jobs(self):
        with tempfile.TemporaryDirectory() as folder:
            app = SimulationApp(ROOT, jobs_root=Path(folder)/"jobs")
            server = create_server(app, port=0)
            thread = threading.Thread(target=server.serve_forever, kwargs={"poll_interval": .02}, daemon=True)
            thread.start()
            try:
                for path in ("/guide/experiments", "/assets/guides/experiments.js", "/assets/guides/experiment-1/snapshot.json", "/assets/guides/experiment-1/force-time.svg"):
                    connection = http.client.HTTPConnection("127.0.0.1", server.server_port, timeout=5)
                    try:
                        connection.request("GET", path)
                        response = connection.getresponse(); body = response.read()
                        self.assertEqual(response.status, 200, path)
                        if path == "/guide/experiments":
                            self.assertIn(b'data-chapter="experiments"', body)
                            self.assertIn(b'Experiments and Results', body)
                    finally:
                        connection.close()
                self.assertIsNone(app.active_job_id)
                self.assertEqual(list(app.jobs.glob("*/job.json")), [])
            finally:
                server.shutdown(); thread.join(timeout=3); server.server_close(); app.close()


if __name__ == "__main__":
    unittest.main()
