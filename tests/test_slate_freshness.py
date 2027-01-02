import unittest

from weekly_learning.slate_freshness import require_upcoming


class SlateFreshnessTests(unittest.TestCase):
    def test_previous_week_rejected(self):
        with self.assertRaisesRegex(ValueError, "rollover required"):
            require_upcoming(
                {"game_kickoffs": {"2026_14_X_Y": "2026-12-15T01:15Z"}},
                now="2026-12-16T23:00Z",
            )

    def test_current_week_and_exact_cutoff(self):
        manifest = {"game_kickoffs": {"2026_15_X_Y": "2026-12-18T01:15Z"}}
        self.assertEqual(require_upcoming(manifest, now="2026-12-18T00:14:59Z"), 1)
        with self.assertRaisesRegex(ValueError, "stale"):
            require_upcoming(manifest, now="2026-12-18T00:15Z")

    def test_partial_slate_retains_upcoming_games(self):
        manifest = {
            "game_kickoffs": {"old": "2026-12-18T01:15Z", "future": "2026-12-20T18:00Z"}
        }
        self.assertEqual(require_upcoming(manifest, now="2026-12-19T00:00Z"), 1)

    def test_missing_fixture_and_naive_clock_fail(self):
        with self.assertRaises(ValueError):
            require_upcoming({})
        with self.assertRaises(ValueError):
            require_upcoming(
                {"game_kickoffs": {"x": "2026-12-18T01:15Z"}}, now="2026-12-17"
            )
