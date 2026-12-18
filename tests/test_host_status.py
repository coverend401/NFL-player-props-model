import json
import tempfile
import unittest
from datetime import UTC, datetime
from pathlib import Path
from unittest.mock import patch

from weekly_learning import host_status
from weekly_learning.store import Store


class HostedEvidenceTests(unittest.TestCase):
    def setup_root(self, root):
        (root / "weekly_learning_state").mkdir()
        (root / "bundle").mkdir()
        (root / "bundle/manifest.json").write_text(
            json.dumps({"release_id": "test", "game_kickoffs": {"game": "future"}})
        )
        (root / "weekly_learning_state/selected_research.json").write_text(
            json.dumps({"path": "bundle", "release_id": "test"})
        )

    def report(self, **changes):
        return {
            "host": host_status.HOST,
            "release_id": "test",
            "status": "PASS",
            "code": "AUTHENTICATED_RELEASE_VERIFIED",
            "attempts": 1,
            "checked_at": datetime.now(UTC).isoformat(),
            "fixtures": 1,
            "workspaces": 9,
            **changes,
        }

    def test_no_password_trace_or_arbitrary_fields_can_be_persisted(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            self.setup_root(root)
            with patch.object(host_status, "ROOT", root):
                p = host_status.record(
                    Store(root / "weekly_learning_state"),
                    self.report(password="synthetic-secret", trace="private"),
                    "test",
                )
            text = (p / "report.json").read_text()
            self.assertNotIn("synthetic-secret", text)
            self.assertNotIn("trace", text)

    def test_wrong_release_or_incomplete_pass_is_rejected(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            self.setup_root(root)
            for change in [
                {"release_id": "old"},
                {"host": "https://example.com"},
                {"workspaces": 1},
                {"fixtures": 0},
                {"attempts": 3},
            ]:
                with (
                    patch.object(host_status, "ROOT", root),
                    self.assertRaises(ValueError),
                ):
                    host_status.record(
                        Store(root / "weekly_learning_state"),
                        self.report(**change),
                        "test",
                    )


if __name__ == "__main__":
    unittest.main()
