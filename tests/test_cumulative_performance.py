"""Performance evidence never manufactures outcomes, prices or independent samples."""

import json
import unittest

import pandas as pd

from selection_learning.store import append, initial
from weekly_learning.performance import (
    PROTOCOL,
    canonical,
    matched_replay,
    patterns,
    point_metrics,
    selection_metrics,
    selection_performance,
)


def row(**changes):
    return {
        "game_id": "2026_12_NE_LAC",
        "player_id": "player",
        "market": "receptions",
        "season": 2026,
        "week": 12,
        "status": "scored",
        "actual": 0.0,
        "projection": 2.0,
        "prediction_at": "2026-11-27T10:00Z",
        "capture_frozen_at": "2026-11-27T10:01Z",
        "release_id": "first",
        **changes,
    }


def journal(*, later_only=False):
    s = initial()
    for index, price in enumerate([1.8, 2.0]):
        q = {
            "game_id": "2026_12_NE_LAC",
            "player_id": "p",
            "market": "receptions",
            "side": "over",
            "line": 3.5,
            "decimal_odds": price,
            "hit_probability": 0.7,
            "quote_id": str(index),
        }
        s = append(
            s,
            "freeze",
            str(index),
            f"2026-11-27T10:0{index}:00Z",
            {
                "records": [q],
                "top_picks": [str(index)],
                "top2": {q["game_id"]: [str(index)]},
            },
        )
        if index or not later_only:
            s = append(
                s,
                "settlement",
                "outcome" + str(index),
                "2026-12-03T10:00Z",
                {
                    "freeze_id": str(index),
                    "quote_id": str(index),
                    "status": "win",
                    "hit_probability": 0.7,
                },
            )
    return s


class ForecastTests(unittest.TestCase):
    def test_enhanced_pairing_handles_existing_baseline_columns_without_suffixes(self):
        actual = pd.DataFrame([row(baseline=999.0, enhanced_projection=888.0)])
        candidates = pd.DataFrame([row(baseline=2.0, enhanced_projection=1.0)])
        paired, excluded = matched_replay(actual, candidates)
        self.assertEqual(excluded, 0)
        self.assertEqual(
            (paired.iloc[0].baseline, paired.iloc[0].enhanced_projection), (2.0, 1.0)
        )

    def test_automatic_material_promotion_is_not_authorised(self):
        from weekly_learning.promotion import owner_approval

        with self.assertRaisesRegex(ValueError, "explicit owner approval"):
            owner_approval(None, {}, {})

    def test_refreshes_never_select_the_smallest_error(self):
        f = pd.DataFrame(
            [
                row(),
                row(
                    prediction_at="2026-11-28T10:00Z",
                    projection=0.0,
                    release_id="later",
                ),
            ]
        )
        d = canonical(f.sample(frac=1, random_state=3))
        self.assertEqual(len(d), 1)
        self.assertEqual(d.iloc[0].projection, 2)

    def test_true_zero_preserved_missing_not_scored(self):
        f = pd.DataFrame(
            [
                row(),
                row(
                    player_id="missing",
                    actual=float("nan"),
                    status="missing_player_observation",
                ),
            ]
        )
        m = point_metrics(f)
        self.assertEqual((m["n"], m["zero_outcomes"], m["mae"]), (1, 1, 2))

    def test_cannot_pool_yardage_and_count_error(self):
        m = point_metrics(
            pd.DataFrame([row(), row(market="receiving_yards", actual=70.0)])
        )
        self.assertIsNone(m["mae"])
        self.assertEqual(m["n"], 2)

    def test_nonfinite_scored_outcome_is_an_integrity_error(self):
        with self.assertRaises(ValueError):
            point_metrics(pd.DataFrame([row(actual=float("nan"))]))

    def test_two_weeks_cannot_justify_recurring_bias(self):
        f = pd.DataFrame([row(player_id=str(i), week=11 + i % 2) for i in range(200)])
        p = patterns(f, json.loads(PROTOCOL.read_text()))[0]
        self.assertEqual(p["status"], "monitor_insufficient_or_inconclusive")
        self.assertIsNone(p["week_bootstrap95"])
        self.assertEqual(p["promotion"], "NOT_AUTHORISED")


class SelectionTests(unittest.TestCase):
    def test_empty_private_history_has_no_invented_hit_rate_or_roi(self):
        report = selection_performance(initial())
        self.assertIsNone(report["top_picks"]["hit_rate"])
        self.assertIsNone(report["top2"]["paper_roi"])
        self.assertIsNone(report["actual_roi"])
        self.assertIsNone(report["accumulator"]["seasonal_success_probability"])

    def test_quote_refresh_not_two_independent_winners_or_better_price(self):
        report = selection_performance(journal())["top_picks"]
        self.assertEqual(
            (report["settled_n"], report["quote_updates_excluded"]), (1, 1)
        )
        self.assertAlmostEqual(report["paper_profit_units"], 0.8)
        self.assertEqual(report["weekly_summary"]["weeks"], 1)

    def test_missing_earliest_selection_does_not_backfill_a_later_winner(self):
        report = selection_performance(journal(later_only=True))["top2"]
        self.assertEqual(report["settled_n"], 0)
        self.assertEqual(report["pending_n"], 1)
        self.assertIsNone(report["hit_rate"])
        self.assertEqual(report["weekly_summary"]["weeks"], 0)
        self.assertEqual(report["weekly_summary"]["incomplete_weeks"], 1)
        self.assertEqual(report["rolling4"]["pending_n"], 1)

    def test_push_stake_returned_and_integer_calibration_not_fabricated(self):
        f = pd.DataFrame(
            [
                {
                    "status": "win",
                    "line": 3.5,
                    "decimal_odds": 2.0,
                    "hit_probability": 0.8,
                },
                {
                    "status": "loss",
                    "line": 4.0,
                    "decimal_odds": 1.5,
                    "hit_probability": 0.6,
                },
                {
                    "status": "push",
                    "line": 5.0,
                    "decimal_odds": 1.8,
                    "hit_probability": 0.7,
                },
            ]
        )
        m = selection_metrics(f)
        self.assertEqual((m["binary_n"], m["pushes"], m["calibration_n"]), (2, 1, 1))
        self.assertEqual(m["hit_rate"], 0.5)
        self.assertEqual(m["paper_roi"], 0.0)
        self.assertAlmostEqual(m["brier"], 0.04)

    def test_all_probability_band_boundaries_counted_once(self):
        f = pd.DataFrame(
            [
                {
                    "status": "win",
                    "line": 0.5,
                    "decimal_odds": 1.5,
                    "hit_probability": i / 10,
                }
                for i in range(11)
            ]
        )
        m = selection_metrics(f)
        self.assertEqual(sum(b["n"] for b in m["probability_bands"]), 11)


if __name__ == "__main__":
    unittest.main()
