"""Progress must reflect real log records and stay bounded while a worker writes."""
import json
from datetime import datetime, timedelta, timezone
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from local_sim.monitoring import parse_engine_progress, progress_snapshot, read_events, record_event, tail_file


class MonitoringTests(unittest.TestCase):
    def test_native_phase_elapsed_uses_its_own_start_and_exposes_native_diagnostics(self):
        now = datetime(2026, 10, 14, 10, 0, tzinfo=timezone.utc)
        with tempfile.TemporaryDirectory() as root:
            directory = Path(root)
            (directory / "impact_0000.out").write_text("Native Starter diagnostic")
            for tool, expected_phase in (("starter", "starter"), ("engine", "engine"), ("th_to_csv", "converting")):
                with self.subTest(tool=tool):
                    event = {"time": (now - timedelta(seconds=3)).isoformat(), "tool": tool, "action": "started"}
                    (directory / "events.jsonl").write_text(json.dumps(event) + "\n")
                    with patch("local_sim.monitoring.datetime") as clock:
                        clock.now.return_value = now
                        clock.fromisoformat.side_effect = datetime.fromisoformat
                        snapshot = progress_snapshot(directory, {"status": "solving", "updated_at": (now - timedelta(seconds=90)).isoformat()}, identifier="test")
                    self.assertEqual(snapshot["phase"], expected_phase)
                    self.assertEqual(snapshot["stage_elapsed_s"], 3)
                    log = next(item for item in snapshot["logs"] if item["name"] == "impact_0000.out")
                    self.assertEqual(log["text"], "Native Starter diagnostic")
                    self.assertEqual(log["download"], "/api/runs/test/artifacts/impact_0000.out")

    def test_solver_time_percentage_and_native_eta(self):
        text = 'NC= 100 T= 2.5D-03 DT= 1.0E-07\nELAPSED TIME= 12.0 s REMAINING TIME= 36.0 s\n'
        result = parse_engine_progress(text, .01)
        self.assertEqual(result['percent'], 25)
        self.assertEqual(result['eta_s'], 36)
        self.assertEqual(result['cycles'], 100)
        self.assertEqual(result['time_step_s'], 1e-7)

    def test_partial_new_record_does_not_reuse_previous_eta(self):
        text = 'NC= 10 T= .001 DT= 1E-7\nELAPSED TIME= 1 s REMAINING TIME= 9 s\nNC= 20 T= .002 DT= 1E-7\nELAPSED TIME='
        result = parse_engine_progress(text, .01)
        self.assertEqual(result['percent'], 20)
        self.assertIsNone(result['eta_s'])
        self.assertIsNone(parse_engine_progress('', .01)['percent'])
        self.assertIsNone(parse_engine_progress(text, None)['percent'])

    def test_tail_is_bounded_and_handles_missing_files(self):
        with tempfile.TemporaryDirectory() as root:
            path = Path(root)/'engine.log'
            self.assertIsNone(tail_file(path))
            path.write_text('old first line\n' + 'recent line\n' * 20000)
            result = tail_file(path, limit=1000)
            self.assertTrue(result['truncated'])
            self.assertLessEqual(len(result['text'].encode()), 1000)
            self.assertNotIn('old first line', result['text'])

    def test_events_skip_an_incomplete_last_write(self):
        with tempfile.TemporaryDirectory() as root:
            record_event(root, 'preparing', 'Inputs saved')
            with (Path(root)/'events.jsonl').open('a') as stream:
                stream.write('{"time":')
            self.assertEqual(len(read_events(root)), 1)

    def test_preparing_unknown_progress_and_failed_state_cannot_look_complete(self):
        with tempfile.TemporaryDirectory() as root:
            directory = Path(root)
            (directory/'metadata.json').write_text(json.dumps({'duration_s':.01,'test_type':'impact'}))
            (directory/'engine.log').write_text('NC= 100 T= .005 DT= 1E-7\nELAPSED TIME= 5 s REMAINING TIME= 5 s\n')
            snapshot = progress_snapshot(directory, {'status':'preparing'}, identifier='abc')
            self.assertIsNone(snapshot['percent'])
            self.assertIsNone(snapshot['eta_s'])
            snapshot = progress_snapshot(directory, {'status':'failed','error':{'message':'disk error'}}, identifier='abc')
            self.assertIsNone(snapshot['percent'])
            self.assertIsNone(snapshot['eta_s'])
            self.assertEqual(snapshot['error']['message'], 'disk error')

    def test_conversion_is_separate_from_engine_advancement(self):
        with tempfile.TemporaryDirectory() as root:
            directory = Path(root)
            (directory/'metadata.json').write_text(json.dumps({'duration_s':.01,'test_type':'impact'}))
            (directory/'engine.log').write_text('NC= 100 T= .01 DT= 1E-7\nNORMAL TERMINATION\n')
            snapshot = progress_snapshot(directory, {'status':'solving'}, identifier='abc')
            self.assertEqual(snapshot['phase'], 'converting')
            self.assertIsNone(snapshot['percent'])
            self.assertIsNone(snapshot['eta_s'])
            self.assertEqual(snapshot['logs'][0]['download'], '/api/runs/abc/artifacts/engine.log')


if __name__ == '__main__':
    unittest.main()
