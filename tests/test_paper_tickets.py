import unittest
from unittest.mock import patch

import pandas as pd

from selection_learning.settlement import freeze
from selection_learning.store import GitHubJournal, StorageError, append, initial
from selection_learning.tickets import freeze_ticket, performance, settle_tickets
from tests.test_line_selections import AT, record


class TicketTests(unittest.TestCase):
    def setUp(self):
        self.legs = [
            {**record(), "quote_id": "one"},
            {
                **record(),
                "quote_id": "two",
                "player_id": "other",
                "game_id": "2026_11_C_D",
            },
        ]
        self.state = freeze(
            initial(),
            self.legs,
            now=AT,
            release_id="synthetic",
            forecast_manifest_sha256="synthetic",
        )
        self.quote = {
            "quote_ids": ["one", "two"],
            "bookmaker": "SYNTHETIC",
            "source": "unit test only",
            "quoted_at": "2026-11-22T14:59Z",
            "decimal_odds": 4.0,
            "confirmed_available": True,
            "settlement_policy": "all_decisive_only",
        }

    def capture(self, state=None, quote=None):
        with patch("selection_learning.engine.datetime") as clock:
            clock.now.return_value = pd.Timestamp(AT)
            return freeze_ticket(
                state or self.state, ["one", "two"], quote or self.quote, now=AT
            )

    def test_real_combined_quote_required_and_cross_player_joint_withheld(self):
        state = self.capture()
        p = state["events"][-1]["payload"]
        self.assertIsNone(p["assessment"]["joint_probability"])
        self.assertIsNone(p["assessment"]["expected_value"])
        self.assertEqual(self.capture(state), state)
        with self.assertRaises(ValueError):
            self.capture(quote={**self.quote, "confirmed_available": False})
        with self.assertRaises(ValueError):
            self.capture(quote={**self.quote, "quote_ids": ["one"]})

    def test_paper_ticket_settles_from_recorded_leg_receipts_only(self):
        state = self.capture()
        for q in ["one", "two"]:
            state = append(
                state,
                "settlement",
                q,
                "2026-11-24T12:00Z",
                {"quote_id": q, "status": "win", "receipt_id": "synthetic"},
            )
        settled = settle_tickets(state, now="2026-11-24T12:01Z")
        r = performance(settled)
        self.assertEqual((r["paper_wins"], r["paper_profit_units"]), (1, 3.0))
        self.assertIsNone(r["actual_roi"])
        self.assertIsNone(r["seasonal_success_probability"])
        self.assertEqual(settle_tickets(settled, now="2026-11-24T12:02Z"), settled)

    def test_push_does_not_invent_reduced_ticket_odds(self):
        state = self.capture()
        for q, status in [("one", "win"), ("two", "push")]:
            state = append(
                state,
                "settlement",
                q,
                "2026-11-24T12:00Z",
                {"quote_id": q, "status": status, "receipt_id": "synthetic"},
            )
        r = performance(settle_tickets(state, now="2026-11-24T12:01Z"))
        self.assertEqual((r["settled_tickets"], r["pending_tickets"]), (0, 1))
        self.assertIsNone(r["paper_roi"])

    def test_late_or_unfrozen_ticket_never_recorded(self):
        with self.assertRaises(ValueError):
            freeze_ticket(
                self.state, ["one", "two"], self.quote, now="2026-11-22T17:01Z"
            )
        with self.assertRaises(ValueError):
            freeze_ticket(initial(), ["one", "two"], self.quote, now=AT)


class BoundedHistoryTests(unittest.TestCase):
    def test_season_reads_are_bounded_and_do_not_relax_calibration_history(self):
        seen = []

        def read(self):
            seen.append(self.week)
            return initial(), None

        journal = GitHubJournal("synthetic/private", "synthetic-token", week="2026-18")
        with patch.object(GitHubJournal, "read", read):
            self.assertEqual(journal.performance_states(), [])
        self.assertEqual(len(seen), 17)
        self.assertNotIn("2026-18", seen)
        with self.assertRaises(StorageError):
            journal.prior_state(5)


if __name__ == "__main__":
    unittest.main()
