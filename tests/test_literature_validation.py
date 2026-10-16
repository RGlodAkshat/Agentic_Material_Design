"""Check analysis integrity independently of costly native solver execution."""
import hashlib
import http.client
import json
from pathlib import Path
import tempfile
import threading
import unittest

import numpy as np

from local_sim.literature_validation import measure_elastic_modulus
from local_sim.validation_evidence import PUBLICATION, evidence_path
from local_sim.web import SimulationApp, create_server


class ElasticComparisonTests(unittest.TestCase):
    def history(self):
        # A 40 mm coupon with known 2 GPa apparent stiffness and a 0.02 MPa
        # preload. Its engineering displacement is not its GL strain.
        strain = np.linspace(0, .003, 301)
        return {
            "time_s": np.linspace(0, .008, 301),
            "platen_displacement_mm": 40*(1-np.sqrt(1-2*strain)),
            "contact_force_n": (2000*strain+.02)*1600,
            "part_kinetic_energy_j": np.full(301, .002),
            "rotation_energy_j": np.full(301, .001),
            "internal_energy_j": np.ones(301),
            "kinetic_energy_j": np.full(301, 999999),
        }

    def measure(self, h):
        return measure_elastic_modulus(h, height_mm=40, area_mm2=1600,
            loading_duration_s=.008, fit_window=[.0005, .002])

    def test_recovers_known_coupon_stiffness_with_preload_and_excludes_platen_energy(self):
        result = self.measure(self.history())
        self.assertAlmostEqual(result["elastic_modulus_mpa"], 2000, places=7)
        self.assertAlmostEqual(result["intercept_mpa"], .02, places=9)
        self.assertAlmostEqual(result["r_squared"], 1)
        self.assertAlmostEqual(result["maximum_specimen_kinetic_to_internal_in_fit"], .003)

    def test_hold_samples_do_not_change_loading_stiffness(self):
        h = self.history()
        for key, values in h.items():
            tail = np.full(30, values[-1])
            if key == "time_s":
                tail = np.linspace(.0081, .01, 30)
            elif key == "platen_displacement_mm":
                tail[:] = 40*(1-np.sqrt(1-.002))
            elif key == "contact_force_n":
                tail[:] = 1000000  # Corrupt hold force must not enter the fit.
            h[key] = np.r_[values, tail]
        self.assertAlmostEqual(self.measure(h)["elastic_modulus_mpa"], 2000, places=7)

    def test_missing_specimen_energy_is_unavailable(self):
        h = self.history()
        del h["part_kinetic_energy_j"]
        self.assertIsNone(self.measure(h)["maximum_specimen_kinetic_to_internal_in_fit"])

    def test_invalid_or_inadequate_history_is_rejected(self):
        h = self.history()
        h["time_s"][20] = h["time_s"][19]
        with self.assertRaisesRegex(ValueError, "times must increase"):
            self.measure(h)
        h = self.history()
        h["contact_force_n"][50] = np.nan
        with self.assertRaises(ValueError):
            self.measure(h)
        with self.assertRaisesRegex(ValueError, "twelve"):
            self.measure({k: v[::50] for k, v in self.history().items()})
        h = self.history()
        h["contact_force_n"] *= -1
        with self.assertRaisesRegex(ValueError, "positive"):
            self.measure(h)


class EvidenceServingTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        (self.root/"web").mkdir()
        (self.root/"web/guide.html").write_text("<!doctype html><title>Validation handbook</title>")
        self.base = self.root/"results"/PUBLICATION
        self.base.mkdir(parents=True)
        self.artifact = self.base/"history.csv"
        self.artifact.write_bytes(b"time_s,contact_force_n\n0,0\n1,2\n")
        manifest = self.base/"evidence_manifest.json"
        manifest.write_text(json.dumps({"files": {"history.csv": {
            "sha256": hashlib.sha256(self.artifact.read_bytes()).hexdigest()}}}))
        (self.base/"validation.json").write_text(json.dumps({
            "artifact_files": ["history.csv", "evidence_manifest.json"],
            "bundle": {"path": "evidence.zip", "sha256": "unused"},
            "evidence_manifest_sha256": hashlib.sha256(manifest.read_bytes()).hexdigest()}))
        self.app = SimulationApp(self.root, solver=None)
        self.addCleanup(self.app.close)
        self.server = create_server(self.app, port=0)
        self.addCleanup(self.server.server_close)
        self.thread = threading.Thread(target=self.server.serve_forever,
            kwargs={"poll_interval": .02}, daemon=True)
        self.thread.start()
        self.addCleanup(self.stop)

    def stop(self):
        self.server.shutdown()
        self.thread.join(timeout=2)

    def get(self, path):
        connection = http.client.HTTPConnection("127.0.0.1", self.server.server_port)
        try:
            connection.request("GET", path)
            response = connection.getresponse()
            return response.status, response.read(), response.getheader("Content-Type")
        finally:
            connection.close()

    def test_published_index_page_and_unchanged_evidence_are_accessible(self):
        self.assertEqual(self.get("/guide/validation")[0], 200)
        self.assertEqual(self.get("/api/validation")[0], 200)
        code, body, mime = self.get("/api/validation/artifacts/history.csv")
        self.assertEqual(code, 200)
        self.assertEqual(body, self.artifact.read_bytes())
        # Windows may register .csv with Excel rather than text/csv.
        self.assertIn(mime, ("text/csv", "application/vnd.ms-excel"))

    def test_unlisted_and_traversal_paths_are_denied(self):
        for path in ("../validation.json", "validation.json", "not-published.log"):
            with self.subTest(path=path):
                with self.assertRaises(PermissionError):
                    evidence_path(self.root, path)
        self.assertEqual(self.get("/api/validation/artifacts/%2e%2e/validation.json")[0], 403)

    def test_altered_native_artifact_is_not_served_as_unchanged_evidence(self):
        self.artifact.write_bytes(b"modified results")
        code, body, _ = self.get("/api/validation/artifacts/history.csv")
        self.assertEqual(code, 409, body)
        self.assertIn(b"checksum mismatch", body)

    def test_changed_manifest_cannot_authorise_changed_results(self):
        (self.base/"evidence_manifest.json").write_text('{"files": {}}')
        with self.assertRaisesRegex(RuntimeError, "manifest checksum"):
            evidence_path(self.root, "history.csv")


if __name__ == "__main__":
    unittest.main()
