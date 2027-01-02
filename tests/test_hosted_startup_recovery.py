"""Cold-serving admission must not reconstruct historical selection features."""

import importlib.metadata
import json
import sys
import unittest
from unittest.mock import patch

from research_platform.startup_events import event


class StartupLogTests(unittest.TestCase):
    def test_failure_logs_locations_without_secret_exception_text(self):
        secret = "synthetic-password-token-must-not-appear"
        with self.assertLogs("nfl.research.startup", level="WARNING") as logs:
            try:
                raise ValueError(secret)
            except ValueError as error:
                event("selected_release_admission_failed", error)
        text = " ".join(logs.output)
        self.assertNotIn(secret, text)
        self.assertIn('"exception": "ValueError"', text)
        self.assertIn('"line":', text)
        self.assertNotIn("/workspace/", text)


@unittest.skipUnless(
    sys.version_info[:2] == (3, 14)
    and importlib.metadata.version("certifi") == "2026.11.20",
    "Real Cloud admission requires its exact Python 3.14 runtime",
)
class ColdAdmissionTests(unittest.TestCase):
    def test_current_release_uses_exact_certified_snapshot_without_rebuilding(self):
        from research_platform import weekly_serving as serving
        from weekly_learning.store import ROOT

        profile = (
            ROOT / "research_runtime_profiles/routine-weekly-routine-initial-20261127"
        )
        directory = ROOT / "research_inference_releases/weekly-routine-initial-20261127"
        certificate = json.loads((profile / "certificate.json").read_text())
        self.assertEqual(certificate["schema"], 2)
        for name in ["served_frame.parquet", "served_fixtures.parquet"]:
            self.assertIn(str((profile / name).relative_to(ROOT)), certificate["files"])
        with (
            patch(
                "research_platform.weekly_frame.build",
                side_effect=AssertionError("No cold historical rebuild permitted"),
            ),
            patch.object(
                serving,
                "validate",
                side_effect=AssertionError("No recertification inside web worker"),
            ),
        ):
            frame, fixtures, release = serving.admit(profile, directory)
        self.assertEqual(
            serving.signature(frame), certificate["checks"]["frame_signature"]
        )
        self.assertEqual(serving.signature(fixtures), certificate["fixtures_signature"])
        self.assertEqual(len(frame), 457)
        self.assertEqual(release["release_id"], directory.name)

    def test_changed_frozen_model_is_rejected_before_loading_snapshot(self):
        from research_platform import weekly_serving as serving
        from weekly_learning.store import ROOT

        profile = (
            ROOT / "research_runtime_profiles/routine-weekly-routine-initial-20261127"
        )
        directory = ROOT / "research_inference_releases/weekly-routine-initial-20261127"
        original = serving.sha256

        def changed(path):
            return (
                "0" * 64
                if path.name == "model_passing_yards.joblib"
                else original(path)
            )

        with (
            patch.object(serving, "sha256", side_effect=changed),
            self.assertRaisesRegex(ValueError, "certificate/provenance mismatch"),
        ):
            serving.admit(profile, directory)

    def test_changed_served_frame_is_rejected_before_pricing(self):
        from research_platform import weekly_serving as serving
        from weekly_learning.store import ROOT

        profile = (
            ROOT / "research_runtime_profiles/routine-weekly-routine-initial-20261127"
        )
        directory = ROOT / "research_inference_releases/weekly-routine-initial-20261127"
        original = serving.sha256
        with (
            patch.object(
                serving,
                "sha256",
                side_effect=lambda p: (
                    "0" * 64 if p.name == "served_frame.parquet" else original(p)
                ),
            ),
            self.assertRaisesRegex(ValueError, "certificate/provenance mismatch"),
        ):
            serving.admit(profile, directory)


if __name__ == "__main__":
    unittest.main()
