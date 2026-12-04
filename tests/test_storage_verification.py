import base64
import json
import unittest
from unittest.mock import Mock

from scripts.verify_selection_storage import verify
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
