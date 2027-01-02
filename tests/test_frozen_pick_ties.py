"""Regression for the exact Mooney/Shaheed frozen replay failure; no model fitting."""

import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

import pandas as pd

from scripts.build_slate import compute_top_picks
from scripts.verify_frozen_weekly_replay import (
    KEYS,
    recorded_tie_picks,
    recorded_tie_validation,
)

ROOT = Path(__file__).resolve().parents[1]


class FrozenTieTests(unittest.TestCase):
    def setUp(self):
        directory = ROOT / "research_inference_releases/weekly-routine-48588037880-1"
        self.slate = pd.read_parquet(directory / "slate.parquet")
        self.recorded = pd.read_parquet(directory / "top_picks.parquet")

    def assertSame(self, expected, actual):
        pd.testing.assert_frame_equal(
            expected.sort_values(KEYS).reset_index(drop=True),
            actual.sort_values(KEYS).reset_index(drop=True),
            check_exact=True,
        )

    def test_exact_ci_case_is_replayed_under_different_tie_orders(self):
        for seed in [0, 1, 7]:
            shuffled = self.slate.sample(frac=1, random_state=seed)
            actual = recorded_tie_picks(
                shuffled, self.recorded, compute_top_picks, side_filter="Over"
            )
            self.assertSame(self.recorded, actual)

    def test_lower_score_cannot_be_admitted_by_recorded_preference(self):
        forged = self.recorded.copy()
        game = "2026_14_NYG_SEA"
        all_rows = compute_top_picks(
            self.slate, top_n_per_game=len(self.slate), side_filter="Over"
        )
        cutoff = forged.loc[forged.game_id.eq(game), "confidence"].min()
        lower = all_rows[
            all_rows.game_id.eq(game) & all_rows.confidence.lt(cutoff)
        ].iloc[0]
        index = forged.index[forged.game_id.eq(game)][-1]
        forged.loc[index] = lower[forged.columns]
        actual = recorded_tie_picks(
            self.slate, forged, compute_top_picks, side_filter="Over"
        )
        with self.assertRaises(AssertionError):
            self.assertSame(forged, actual)

    def test_recorded_probabilities_are_recomputed_not_trusted(self):
        forged = self.recorded.copy()
        forged.loc[forged.index[0], "model_probability"] = 0.123
        actual = recorded_tie_picks(
            self.slate, forged, compute_top_picks, side_filter="Over"
        )
        with self.assertRaises(AssertionError):
            self.assertSame(forged, actual)


class DelegationTests(unittest.TestCase):
    def test_original_integrity_guard_runs_before_reading_tie_preference(self):
        def original(directory, repo, *, replay=False):
            raise ValueError("original source integrity rejection")

        module = SimpleNamespace(validate_operational=original)
        with patch("pandas.read_parquet") as read:
            with (
                recorded_tie_validation(module),
                self.assertRaisesRegex(ValueError, "original source integrity"),
            ):
                module.validate_operational("unused", "unused", replay=True)
            read.assert_not_called()
        self.assertIs(module.validate_operational, original)
