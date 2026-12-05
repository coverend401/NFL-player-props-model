"""Guard the real Actions persistence boundary; no workflow secrets are loaded."""

import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


class VerificationWorkflowTests(unittest.TestCase):
    def test_verification_receipts_include_audit_and_only_research_destinations(self):
        source = (ROOT / ".github/workflows/weekly_learning.yml").read_text()
        job = source.split("  verify_storage_host:", 1)[1]
        self.assertIn("github.event_name == 'workflow_dispatch'", job)
        self.assertIn("if: inputs.mode == 'verify-storage-host'", job)
        self.assertIn(
            "git add weekly_learning_state/operational_checks weekly_learning_state/audit",
            job,
        )
        self.assertIn("'weekly_learning_state/audit/'", job)
        self.assertIn(
            "git push --atomic origin HEAD:sportsgameodds-free-feasibility HEAD:research-serving",
            job,
        )
        self.assertNotIn("weekly_learning.routine", job)
        self.assertNotIn("weekly_learning.cli", job)
        self.assertNotIn("HEAD:main", job)

    def test_manual_verification_cannot_shadow_required_cycle_check(self):
        source = (ROOT / ".github/workflows/weekly_learning.yml").read_text()
        cycle = source.split("  cycle:", 1)[1].split("    runs-on:", 1)[0]
        self.assertIn("'cycle-not-requested' || 'cycle'", cycle)
        self.assertIn("inputs.mode != 'verify-storage-host'", cycle)
        self.assertIn("inputs.mode != 'verify-host'", cycle)
