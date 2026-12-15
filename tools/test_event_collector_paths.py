"""Exercise the public collector's file boundary without starting a game."""
import json
import os
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import Mock, patch
from uuid import uuid4

from tools import stage4_event_collector as collector


class CollectorPathTests(unittest.TestCase):
    def setUp(self):
        sandbox = Path(self.enterContext(tempfile.TemporaryDirectory())).resolve()
        self.api = sandbox / "public API"
        self.state = sandbox / "host data"
        self.sessions = self.state / "evidence" / "player-sessions"
        self.run = self.sessions / str(uuid4())
        self.enterContext(patch.object(collector, "__file__", str(self.api / "tools" / "collector.py")))
        self.enterContext(patch.dict(os.environ, {"SCAPI_STATE_ROOT": str(self.state)}))

    def invoke(self, folder, *, root=None, stage="stage4", override=None, factory=None):
        # An existing stop file is the next distinct validation after path checks.
        # It lets the real entry point run without calling the game client.
        folder.mkdir(parents=True, exist_ok=True)
        files = {"--journal": folder / "events.sqlite3", "--status-file": folder / "status.json",
                 "--stop-file": folder / "collector.stop"}
        if factory is None:
            files["--stop-file"].touch()
        if override:
            files.update(override)
        argv = ["collector", "--pid", "1", "--capacity", "4096", "--batch-limit", "256", "--poll-ms", "50"]
        for key, path in files.items():
            argv.extend((key, str(path)))
        with patch.object(sys, "argv", argv):
            return collector.main(client_factory=factory or self.fail, evidence_root=root, evidence_stage=stage)

    def assert_accepted(self, folder, **options):
        with self.assertRaisesRegex(ValueError, "^choose unused status/stop paths$"):
            self.invoke(folder, **options)

    def assert_rejected(self, folder, **options):
        with self.assertRaises(ValueError) as error:
            self.invoke(folder, **options)
        self.assertNotIn("choose unused", str(error.exception))

    def test_host_session(self):
        self.assert_accepted(self.run / "episodes" / "current", root=self.run)

    def test_new_host_session_writes_journal_and_status(self):
        episode = self.run / "episodes" / "current"
        client = Mock(process={"pid": 1})
        client.request.return_value = {"result": "ok"}
        client.peek.return_value = {"events_generation": 1, "state": 0}
        reader = Mock(epoch=1, generation=1)
        reader.read_batch.return_value = ({"flags": 0, "lost": 0}, [])
        reader.header.return_value = {"flags": 0, "lost": 0}
        write_status = collector.write_status

        def stop_when_ready(path, status):
            write_status(path, status)
            if status["running"]:
                (episode / "collector.stop").touch()

        with patch.object(collector, "StreamReader", return_value=reader), \
                patch.object(collector, "write_status", side_effect=stop_when_ready):
            self.assertEqual(self.invoke(episode, root=self.run, factory=lambda _: client), 0)
        status = json.loads((episode / "status.json").read_text())
        self.assertFalse(status["running"])
        self.assertEqual(status["capture_stop_result"], "ok")
        self.assertTrue((episode / "events.sqlite3").is_file())
        self.assertIsNotNone(status["persisted"]["closed_ns"])

    def test_development_directories(self):
        for configured in (True, False):
            if not configured:
                del os.environ["SCAPI_STATE_ROOT"]
            for stage in ("stage4", "stage5"):
                with self.subTest(configured=configured, stage=stage):
                    self.assert_accepted(self.api / "evidence" / stage, stage=stage)
            run = self.api / "evidence" / "custom" / "run"
            self.assert_accepted(run, root=run)

    def test_host_outputs_stay_in_the_selected_session(self):
        sibling = self.sessions / str(uuid4())
        for flag in ("--journal", "--status-file", "--stop-file"):
            with self.subTest(flag=flag):
                self.assert_rejected(self.run, root=self.run, override={flag: sibling / "file"})

    def test_only_explicit_session_below_configured_state_is_accepted(self):
        for root in (self.state / "knowledge", self.sessions, self.state.parent / "outside"):
            with self.subTest(root=root):
                self.assert_rejected(root, root=root)
        self.assert_rejected(self.run, stage=os.path.relpath(self.run, self.api / "evidence"))
        for state in ("relative", ""):
            with self.subTest(state=state), patch.dict(os.environ, {"SCAPI_STATE_ROOT": state}):
                self.assert_rejected(self.run, root=self.run)


if __name__ == "__main__":
    unittest.main()
