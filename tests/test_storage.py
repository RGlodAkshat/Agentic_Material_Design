"""Atomic status writes must tolerate brief Windows reader locks."""
import json
from pathlib import Path
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from local_sim.pipeline import _save
from local_sim.fileio import read_text


class AtomicStorageTests(unittest.TestCase):
    def test_transient_windows_read_lock_retries_then_returns_complete_json(self):
        with patch("local_sim.fileio.os", SimpleNamespace(name="nt")), \
             patch.object(Path, "read_text", side_effect=[PermissionError("replace in progress"), '{"status":"solving"}']) as reader, \
             patch("local_sim.fileio.time.sleep") as sleep:
            self.assertEqual(json.loads(read_text("status.json")), {"status": "solving"})
        self.assertEqual(reader.call_count, 2)
        sleep.assert_called_once_with(.01)

    def test_persistent_read_permission_error_remains_visible_after_bounded_retries(self):
        with patch("local_sim.fileio.os", SimpleNamespace(name="nt")), \
             patch.object(Path, "read_text", side_effect=PermissionError("persistent read lock")) as reader, \
             patch("local_sim.fileio.time.sleep") as sleep:
            with self.assertRaisesRegex(PermissionError, "persistent read lock"):
                read_text("status.json")
        self.assertEqual(reader.call_count, 10)
        self.assertEqual(sleep.call_count, 9)

    def test_reads_do_not_retry_missing_files_or_non_windows_permission_errors(self):
        with patch.object(Path, "read_text", side_effect=FileNotFoundError("missing")), patch("local_sim.fileio.time.sleep") as sleep:
            with self.assertRaises(FileNotFoundError): read_text("missing.json")
            sleep.assert_not_called()
        with patch("local_sim.fileio.os", SimpleNamespace(name="posix")), \
             patch.object(Path, "read_text", side_effect=PermissionError("real permission error")), \
             patch("local_sim.fileio.time.sleep") as sleep:
            with self.assertRaises(PermissionError): read_text("status.json")
            sleep.assert_not_called()
    def test_transient_windows_lock_retries_without_truncating_previous_json(self):
        with tempfile.TemporaryDirectory() as directory:
            target = Path(directory) / "status.json"
            _save(target, {"status": "prepared"})
            replace = Path.replace
            attempts = []

            def locked_once(source, destination):
                attempts.append(source)
                if len(attempts) == 1:
                    self.assertEqual(json.loads(target.read_text(encoding="utf-8")), {"status": "prepared"})
                    raise PermissionError("temporary reader lock")
                return replace(source, destination)

            with patch("local_sim.pipeline.os", SimpleNamespace(name="nt")), \
                 patch.object(Path, "replace", locked_once), \
                 patch("local_sim.pipeline.time.sleep") as sleep:
                _save(target, {"status": "solving"})
            self.assertEqual(len(attempts), 2)
            sleep.assert_called_once_with(.01)
            self.assertEqual(json.loads(target.read_text(encoding="utf-8")), {"status": "solving"})
            self.assertFalse(target.with_suffix(".json.tmp").exists())

    def test_persistent_windows_lock_is_reported_after_bounded_retries(self):
        with tempfile.TemporaryDirectory() as directory:
            target = Path(directory) / "status.json"
            _save(target, {"status": "prepared"})
            with patch("local_sim.pipeline.os", SimpleNamespace(name="nt")), \
                 patch.object(Path, "replace", side_effect=PermissionError("persistent lock")) as replace, \
                 patch("local_sim.pipeline.time.sleep") as sleep:
                with self.assertRaisesRegex(PermissionError, "persistent lock"):
                    _save(target, {"status": "solving"})
            self.assertEqual(replace.call_count, 10)
            self.assertEqual(sleep.call_count, 9)
            self.assertEqual(json.loads(target.read_text(encoding="utf-8")), {"status": "prepared"})

    def test_other_file_errors_are_not_retried(self):
        with tempfile.TemporaryDirectory() as directory:
            target = Path(directory) / "status.json"
            with patch.object(Path, "replace", side_effect=OSError("disk error")), \
                 patch("local_sim.pipeline.time.sleep") as sleep:
                with self.assertRaisesRegex(OSError, "disk error"):
                    _save(target, {"status": "solving"})
            sleep.assert_not_called()


if __name__ == "__main__":
    unittest.main()
