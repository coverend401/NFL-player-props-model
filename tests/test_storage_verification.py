import base64
import io
import json
import os
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path
from unittest.mock import MagicMock, Mock, patch

from scripts.verify_selection_storage import main, verify
from selection_learning.probe import FILE
from selection_learning.store import StorageError


class VerificationTests(unittest.TestCase):
    def journal(self, reject=True):
        journal = Mock()
        journal.read.return_value = ({"schema": 1, "events": []}, None)
        saved, generation = {}, [0]

        def call(method, path, payload=None):
            self.assertEqual(path, "/contents/" + FILE)
            if method == "GET":
                return dict(saved) if saved else None
            if saved and payload.get("sha") != saved["sha"] and reject:
                raise StorageError(
                    "Private selection storage: concurrent update; reload before retry"
                )
            content = json.loads(base64.b64decode(payload["content"]))
            self.assertNotIn("events", content)
            self.assertNotIn("records", content)
            generation[0] += 1
            saved.update(sha=str(generation[0]), content=payload["content"])

        journal.call.side_effect = call
        return journal

    def test_live_probe_contract_never_creates_selection_or_settlement(self):
        result = verify(self.journal())
        self.assertEqual(result["status"], "PASS")
        self.assertTrue(result["stale_sha_rejected"])
        self.assertTrue(result["journal_history_unchanged"])
        self.assertEqual(result["selection_records_created"], 0)
        self.assertEqual(result["settlement_records_created"], 0)
        self.assertEqual(result["verified_readbacks"], 4)

    def test_broken_cas_fails_closed(self):
        with self.assertRaises(ValueError):
            verify(self.journal(reject=False))

    def test_journal_change_cannot_be_reported_as_success(self):
        journal = self.journal()
        journal.read.side_effect = [
            ({"events": []}, None),
            None,
            None,
            ({"events": []}, "changed"),
        ]
        with self.assertRaises(ValueError):
            verify(journal)

    def test_authenticated_but_invisible_repo_is_specific_and_never_logs_token(self):
        with tempfile.TemporaryDirectory() as directory:
            output = Path(directory) / "report.json"
            response = MagicMock()
            response.__enter__.return_value.status_code = 200
            log = io.StringIO()
            with (
                patch.dict(
                    os.environ,
                    {
                        "NFL_SELECTION_GITHUB_REPOSITORY": "coverend401/nfl-props-research-selections",
                        "NFL_SELECTION_GITHUB_TOKEN": "synthetic-private-never-log",
                        "NFL_STORAGE_PROBE_REPORT": str(output),
                    },
                ),
                patch(
                    "scripts.verify_selection_storage.verify",
                    side_effect=StorageError(
                        "Private selection storage: repository unavailable"
                    ),
                ),
                patch(
                    "scripts.verify_selection_storage.requests.get",
                    return_value=response,
                ) as get,
                redirect_stdout(log),
            ):
                self.assertEqual(main(), 1)
            self.assertEqual(get.call_args.args[0], "https://api.github.com/user")
            self.assertTrue(get.call_args.kwargs["stream"])
            report = json.loads(output.read_text())
            self.assertEqual(report["code"], "PAT_AUTHENTICATED_REPOSITORY_NOT_VISIBLE")
            self.assertEqual(report["pat_authentication_status_http"], 200)
            self.assertNotIn(
                "synthetic-private-never-log", log.getvalue() + output.read_text()
            )

    def test_wrong_repo_setting_stops_before_authentication_or_any_write(self):
        with (
            tempfile.TemporaryDirectory() as directory,
            patch.dict(
                os.environ,
                {
                    "NFL_SELECTION_GITHUB_REPOSITORY": "wrong/repository",
                    "NFL_STORAGE_PROBE_REPORT": str(Path(directory) / "report.json"),
                },
            ),
            patch("scripts.verify_selection_storage.verify") as probe,
            patch("scripts.verify_selection_storage.requests.get") as get,
            redirect_stdout(io.StringIO()),
        ):
            self.assertEqual(main(), 1)
            probe.assert_not_called()
            get.assert_not_called()
