"""Roof challenger regression: no external requests or sealed outcome reads."""

import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

import pandas as pd
from streamlit.testing.v1 import AppTest

from roof_research.engine import decide, evaluate_quote, wilson_lower
from roof_research.integration import refresh_confirmations
from roof_research.learning import confirmation, cumulative, monitor
from roof_research.private import JournalOverlay, attach, performance
from selection_learning.store import initial
from weekly_learning.store import Store


def scenario(roof):
    return {
        "roof": roof,
        "game_id": "2026_13_PHI_ARI",
        "player_id": "player-1",
        "market": "receptions",
        "side": "over",
        "line": 3.5,
        "decimal_odds": 1.8,
        "bookmaker": "test_fixture_not_real_quote",
        "quoted_at": "2026-12-04T11:00:00Z",
        "probability": 0.72,
        "calibration_n": 400,
        "calibration_wins": 288,
        "calibration_weeks": 12,
        "calibration_gap": 0.01,
        "cluster_lower": 0.69,
        "relative_interval_width": 2.0,
        "independently_eligible": True,
    }


class RoofDecisions(unittest.TestCase):
    def test_conservative_minimum_not_average(self):
        a, b = scenario("open"), scenario("closed")
        b.update(probability=0.70, calibration_wins=280)
        r = decide(a, b)
        self.assertTrue(r["statistical_pass"])
        self.assertAlmostEqual(r["conservative_probability"], wilson_lower(280, 400))
        self.assertLess(r["conservative_probability"], 0.70)
        self.assertFalse(r["actionable"])
        self.assertIsNone(r["conservative_ev"])

    def test_quote_identity_and_direction_must_match(self):
        for key, value in [
            ("side", "under"),
            ("line", 4.5),
            ("player_id", "other"),
            ("game_id", "other"),
            ("decimal_odds", 2.0),
            ("bookmaker", "other"),
            ("quoted_at", "other"),
        ]:
            b = scenario("closed")
            b[key] = value
            self.assertIn(
                "scenario_quote_identity_mismatch",
                decide(scenario("open"), b)["reasons"],
            )

    def test_roof_labels_required(self):
        b = scenario("open")
        self.assertIn(
            "missing_labelled_scenarios", decide(scenario("open"), b)["reasons"]
        )

    def test_disagreement_and_inadequate_support(self):
        for field, value, reason in [
            ("probability", 0.6, "material_scenario_disagreement"),
            ("calibration_n", 99, "insufficient_scenario_calibration"),
            ("calibration_weeks", 7, "insufficient_scenario_calibration"),
            ("calibration_gap", 0.051, "scenario_calibration_failure"),
            ("relative_interval_width", 3.1, "scenario_uncertainty_excessive"),
            ("independently_eligible", False, "existing_selection_criteria_failed"),
            ("probability", float("nan"), "invalid_scenario_statistics"),
        ]:
            b = scenario("closed")
            b[field] = value
            r = decide(scenario("open"), b)
            self.assertFalse(r["statistical_pass"])
            self.assertIn(reason, r["reasons"])

    def test_integer_push_excluded(self):
        a, b = scenario("open"), scenario("closed")
        a["line"] = b["line"] = 4
        self.assertIn("unsupported_line_or_push", decide(a, b)["reasons"])

    def test_price_and_promotion_both_required(self):
        a, b = scenario("open"), scenario("closed")
        self.assertFalse(decide(a, b, genuine_quote=True)["actionable"])
        self.assertFalse(decide(a, b, promotion_approved=True)["actionable"])
        self.assertTrue(
            decide(a, b, genuine_quote=True, promotion_approved=True)["actionable"]
        )
        self.assertLess(
            decide(a, b, genuine_quote=True)["conservative_ev"], 0.72 * 1.8 - 1
        )

    def test_quote_wrapper_uses_actual_engine_signatures(self):
        a = scenario("open")
        row = {**a, "relative_width": 2}
        result = {"status": "WATCH", "hit_probability": 0.72, "relative_width": 2}
        with (
            patch(
                "selection_learning.engine.admit_quote", return_value=(a, row)
            ) as admission,
            patch(
                "selection_learning.engine.evaluate", return_value=result
            ) as evaluation,
        ):
            r = evaluate_quote(
                a,
                {"open": pd.DataFrame(), "closed": pd.DataFrame()},
                lambda roof, result: scenario(roof),
                now="2026-12-04T11:00Z",
            )
        self.assertEqual(admission.call_count, 2)
        self.assertEqual(evaluation.call_count, 2)
        self.assertTrue(r["statistical_pass"])
        self.assertFalse(r["actionable"])

    def test_unavailable_probability_never_substituted(self):
        with (
            patch("selection_learning.engine.admit_quote", return_value=({}, {})),
            patch(
                "selection_learning.engine.evaluate",
                return_value={"status": "probability_unavailable"},
            ),
        ):
            r = evaluate_quote(
                {}, {"open": None, "closed": None}, Mock(), now="2026-12-04T11:00Z"
            )
        self.assertFalse(r["actionable"])

    def test_invalid_counts(self):
        for wins, n in [(1, 0), (401, 400), (-1, 400)]:
            with self.assertRaises(ValueError):
                wilson_lower(wins, n)


class RoofLearning(unittest.TestCase):
    def evidence(self):
        return {
            "game_id": "2026_13_PHI_ARI",
            "roof": "closed",
            "source": "synthetic_test_only",
            "evidence_at": "2026-12-06T15:00Z",
            "available_at": "2026-12-06T15:01Z",
            "retrieved_at": "2026-12-06T15:05Z",
        }

    def test_confirmation_cannot_backdate_late_information(self):
        r = confirmation(
            self.evidence(), "2026-12-06T18:00Z", decision_at="2026-12-06T15:06Z"
        )
        self.assertTrue(r["predecision_verified"])
        r = confirmation(
            self.evidence(), "2026-12-06T16:00Z", decision_at="2026-12-06T15:06Z"
        )
        self.assertFalse(r["predecision_verified"])
        self.assertIn("settlement_only", r["usage"])

    def test_missing_timing_and_future_evidence_rejected(self):
        r = self.evidence()
        r.pop("source")
        with self.assertRaises(ValueError):
            confirmation(r, "2026-12-06T18:00Z", decision_at="2026-12-06T15:06Z")
        r = self.evidence()
        r["evidence_at"] = "2026-12-06T16:00Z"
        with self.assertRaises(ValueError):
            confirmation(r, "2026-12-06T18:00Z", decision_at="2026-12-06T15:06Z")

    def test_confirmation_overlay_immutable_and_idempotent(self):
        with tempfile.TemporaryDirectory() as temp:
            store = Store(temp)
            a = refresh_confirmations(
                store,
                "test",
                [self.evidence()],
                {"2026_13_PHI_ARI": "2026-12-06T18:00Z"},
                decision_at="2026-12-06T15:06Z",
            )
            b = refresh_confirmations(
                store,
                "test",
                [self.evidence()],
                {"2026_13_PHI_ARI": "2026-12-06T18:00Z"},
                decision_at="2026-12-06T15:06Z",
            )
            self.assertEqual(a, b)
            store.validate(a)
            self.assertEqual(
                json.loads((a / "evidence.json").read_text())["reassess_games"],
                ["2026_13_PHI_ARI"],
            )

    def test_zero_is_scored_missing_is_not_zero(self):
        frame = pd.DataFrame(
            [
                {
                    "market": "receptions",
                    "team": "PHI",
                    "player_id": "p",
                    "game_id": "2026_13_PHI_ARI",
                    "enhanced_open": 2.0,
                    "enhanced_closed": 2.0,
                    "actual": 0.0,
                    "roof": "open",
                    "outcome_status": "scored",
                },
                {
                    "market": "receptions",
                    "team": "PHI",
                    "player_id": "q",
                    "game_id": "2026_13_PHI_ARI",
                    "enhanced_open": 2.0,
                    "enhanced_closed": 2.0,
                    "actual": None,
                    "roof": "open",
                    "outcome_status": "missing_player_result",
                },
            ]
        )
        r = monitor(frame)
        self.assertEqual(r["cohorts"][0]["scored"], 1)
        self.assertEqual(r["cohorts"][0]["mae"], 2.0)
        self.assertIsNone(r["selection_accuracy"])

    def test_settlement_gate_precedes_pair_or_outcome_file_access(self):
        from roof_research.learning import settle

        with (
            patch(
                "weekly_learning.admission.validate_receipt",
                side_effect=ValueError("closed"),
            ),
            patch("pandas.read_parquet") as read,
            self.assertRaises(ValueError),
        ):
            settle(Mock(), Path("/none"), None, None, Path("/source"), {})
        read.assert_not_called()

    def test_no_journal_contamination(self):
        journal = Mock()
        before = initial()
        after = initial()
        JournalOverlay(journal).write(before, after, "version")
        journal.write.assert_called_once_with(before, after, "version")
        self.assertEqual(performance(initial())["frozen"], 0)
        with self.assertRaises(ValueError):
            attach({}, {"actionable": False}, {})

    def test_empty_cumulative(self):
        with tempfile.TemporaryDirectory() as temp:
            self.assertEqual(cumulative(Store(temp))["cycles"], 0)

    def test_weekly_hooks_and_trust_coverage(self):
        from weekly_learning.code_trust import code_paths

        source = Path("weekly_learning/routine.py").read_text()
        self.assertIn("capture_roof(store, directory)", source)
        self.assertIn(
            "settle_roof(store, meta, players, games, source, policy)", source
        )
        self.assertIn("JournalOverlay(journal)", source)
        self.assertIn("roof_research/protocol.json", code_paths())
        self.assertIn("roof_research/engine.py", code_paths())


class RoofPresentation(unittest.TestCase):
    def test_real_streamlit_component_render(self):
        app = AppTest.from_string("""
import pandas as pd
from roof_research.ui import render
pairs=pd.DataFrame([dict(game_id='2026_13_PHI_ARI', player='Synthetic test',market='Receptions',baseline_open=4.1,baseline_closed=4.2,enhanced_open=4.4,enhanced_closed=4.4)])
render(pairs)
""").run(timeout=30)
        self.assertFalse(app.exception)
        self.assertIn(
            "pricing restricted", " ".join(str(x.value) for x in app.markdown)
        )
        self.assertEqual(len(app.dataframe), 1)


class RecordedRoofEvidence(unittest.TestCase):
    def test_all_nine_markets_and_zero_change_to_historical_champion_replay(self):
        d = pd.read_parquet(
            "experiments/roof_scenarios/roof-v1-20261204/historical_pairs.parquet"
        )
        self.assertEqual(d.market.nunique(), 9)
        self.assertEqual(len(d), 48926)
        self.assertTrue(d.season.le(2025).all())
        self.assertEqual(float(abs(d.baseline - d.baseline_actual).max()), 0.0)
        self.assertFalse(d.duplicated(["game_id", "player_id", "market"]).any())

    def test_current_labelled_pairs_preserve_endpoints_and_do_not_invent_prices(self):
        d = pd.read_parquet(
            "experiments/roof_scenarios/roof-v1-20261204/current_shadow_pairs.parquet"
        )
        self.assertEqual((len(d), d.game_id.nunique()), (86, 2))
        self.assertTrue(
            d[["baseline_open", "baseline_closed"]]
            .min(axis=1)
            .eq(d.roof_scenario_low)
            .all()
        )
        self.assertTrue(
            d[["baseline_open", "baseline_closed"]]
            .max(axis=1)
            .eq(d.roof_scenario_high)
            .all()
        )
        self.assertTrue(d.conservative_probability.isna().all())
        self.assertNotIn("decimal_odds", d)

    def test_calibration_support_failure_is_retained_not_relaxed(self):
        r = json.loads(
            Path("experiments/roof_scenarios/roof-v1-20261204/report.json").read_text()
        )
        self.assertEqual(r["selected_player_market_games"], 0)
        self.assertEqual(r["promotion"], "NOT_ELIGIBLE")
        self.assertIsNone(r["commercial_returns"])
        self.assertFalse(r["independent_final_test"])


class RoofReplayFormat(unittest.TestCase):
    def test_arrow_nested_container_normalisation_preserves_exact_probabilities(self):
        import numpy as np

        from roof_research.experiment import assert_decisions_equal

        a = pd.DataFrame(
            {"reasons": [[]], "scenario_probabilities": [[0.7, 0.72]], "p_open": [0.7]}
        )
        b = pd.DataFrame(
            {
                "reasons": [np.array([], dtype=object)],
                "scenario_probabilities": [np.array([0.7, 0.72])],
                "p_open": [0.7],
            }
        )
        assert_decisions_equal(a, b)
        b.loc[0, "p_open"] = 0.7000000000000001
        with self.assertRaises(AssertionError):
            assert_decisions_equal(a, b)


class RoofPromotionSafeguards(unittest.TestCase):
    def test_missing_cluster_bound_cannot_pass(self):
        a, b = scenario("open"), scenario("closed")
        b.pop("cluster_lower")
        self.assertFalse(decide(a, b)["statistical_pass"])

    def test_no_evidence_keeps_unknown_status_on_availability_refresh(self):
        from roof_research.integration import reassess

        with tempfile.TemporaryDirectory() as temp:
            store = Store(temp)
            store.publish(
                "roof_shadows",
                "test",
                documents={
                    "capture.json": {
                        "game_kickoffs": {"2026_13_PHI_ARI": "2026-12-06T18:00Z"}
                    }
                },
            )
            r = reassess(store, "test", now="2026-12-04T11:00Z")
            self.assertEqual(
                r["fixtures"]["2026_13_PHI_ARI"]["status"],
                "unconfirmed_scenarios_restricted",
            )
            self.assertFalse(r["selection_promotion"])

    def test_all_nine_fixed_shrinkage_trials_failed_without_retuning(self):
        p = Path("experiments/roof_scenarios/roof-v1-20261204/targeted_challenger.json")
        r = json.loads(p.read_text())
        self.assertEqual(len(r["markets"]), 9)
        self.assertFalse(any(x["statistical_gate_pass"] for x in r["markets"]))
        self.assertEqual(r["promotion"], "RETAIN_CHAMPION")
