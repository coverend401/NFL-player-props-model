import unittest

from selection_learning.engine import rankings
from selection_learning.ranking_research import evaluate, freeze_comparison, stratum
from selection_learning.store import append, initial
from tests.test_line_selections import AT
from tests.test_line_selections import record as original_record


def record(**changes):
    return {**original_record(), **changes}


class RankingResearchTests(unittest.TestCase):
    def test_distinct_objectives_are_shadow_only_with_matched_counts(self):
        records = [
            record(
                quote_id="a",
                player_id="a",
                hit_probability=0.79,
                role_variability=0.5,
                calibration_gap=0.0,
            ),
            record(
                quote_id="b",
                player_id="b",
                hit_probability=0.78,
                role_variability=0.1,
                calibration_gap=0.05,
            ),
            record(
                quote_id="c",
                player_id="c",
                hit_probability=0.77,
                role_variability=0.2,
                calibration_gap=0.03,
            ),
        ]
        before = rankings(records, now=AT)
        shadow = freeze_comparison(records, AT)
        self.assertEqual(before, rankings(records, now=AT))
        self.assertEqual(
            len(shadow["top"]["champion"]), len(shadow["top"]["challenger"])
        )
        fixture = records[0]["game_id"]
        by_id = {r["quote_id"]: r for r in records}
        block = shadow["games"][fixture]
        self.assertEqual(block["challenger"][0], "b")
        for a, b in zip(block["champion"], block["challenger"], strict=True):
            self.assertEqual(stratum(by_id[a]), stratum(by_id[b]))
        self.assertIn("DISABLED", shadow["promotion"])

    def test_no_eligible_prices_never_forces_picks(self):
        shadow = freeze_comparison([], AT)
        self.assertEqual(shadow["top"]["champion"], [])
        self.assertEqual(shadow["games"], {})

    def test_no_retrospective_shadow_for_old_freezes(self):
        s = append(
            initial(),
            "freeze",
            "old",
            AT,
            {"records": [record()], "top_picks": [], "top2": {}},
        )
        self.assertEqual(evaluate(s)["weekly"], [])

    def test_pending_results_cannot_be_scored_or_promoted(self):
        r = record()
        shadow = freeze_comparison([r], AT)
        s = append(
            initial(), "freeze", "new", AT, {"records": [r], "ranking_shadows": shadow}
        )
        report = evaluate(s)
        self.assertTrue(all(row["status"] == "pending" for row in report["weekly"]))
        self.assertTrue(
            all(row["paired_week95"] is None for row in report["comparisons"])
        )

    def test_outcome_fields_cannot_change_frozen_rankings(self):
        a = [record(quote_id="a"), record(quote_id="b", player_id="b")]
        before = freeze_comparison(a, AT)
        after = freeze_comparison(
            [{**r, "actual": 999, "outcome": "win"} for r in a], AT
        )
        self.assertEqual(before, after)


if __name__ == "__main__":
    unittest.main()
