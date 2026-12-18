"""Synthetic rules tests only: no fabricated public/private betting records."""

import copy
import unittest
from unittest.mock import patch

import pandas as pd

from selection_learning.store import initial, validate
from sgo_research import draftkings as dk
from sgo_research import draftkings_paper as paper
from sgo_research.contracts import Unavailable
from tests.test_line_selections import panel

NOW = "2026-11-22T15:00Z"


def quote(**kw):
    return {
        "bookmaker": "draftkings",
        "jurisdiction": "US-WV",
        "jurisdiction_source": "synthetic exact WV bookmaker ticket",
        "jurisdiction_verified": True,
        "game_id": "2026_11_A_B",
        "player_id": "p1",
        "market": "receptions",
        "side": "over",
        "line": 4.5,
        "decimal_odds": 1.9,
        "quoted_at": "2026-11-22T14:59Z",
        "source": "synthetic fixture, not live odds",
        "kickoff_at": "2026-11-22T18:00Z",
        "provider_response_sha256": "a" * 64,
        "early_exit_plus": False,
        "settlement_rule": dk.CONTRACT,
        **kw,
    }


def compatible():
    r = panel().iloc[0].to_dict()
    r["position"] = "WR"
    r.update(
        dk_probability_population=dk.POPULATION,
        dk_probability_contract=dk.CONTRACT,
        dk_calibration_artifact_sha256="b" * 64,
        dk_joint_injury_void_validated=True,
        dk_probability_line=4.5,
        dk_probability_side="over",
        dk_settlement_mass={"win": 0.63, "loss": 0.27, "push": 0, "void": 0.1},
        dk_calibration={
            "n": 300,
            "weeks": 12,
            "gap": 0.02,
            "population": dk.POPULATION,
            "market": "receptions",
            "side": "over",
            "position": r["position"],
            "band_low": 0.7,
            "band_high": 0.8,
        },
    )
    return r


def facts(**kw):
    return {
        "game_id": "2026_11_A_B",
        "player_id": "p1",
        "market": "receptions",
        "verified": True,
        "source_sha256": "c" * 64,
        "available_at": "2026-11-24T12:00Z",
        "completed_at": "2026-11-22T22:00Z",
        "final": True,
        "fixture_state": "normally_completed",
        "any_play": True,
        "stats_observed": True,
        "includes_overtime": True,
        "actual": 3,
        "second_half_any_play": False,
        "injury_or_illness": True,
        "injury_statement_at": "2026-11-22T23:30Z",
        "team_or_league_source": "synthetic official team confirmation",
        "injury_confirmation_is_team_or_league": True,
        "injury_source_sha256": "f" * 64,
        "unconditionally_determined": False,
        **kw,
    }


class RulesTests(unittest.TestCase):
    def test_verified_edition_is_west_virginia_not_all_states(self):
        e = dk.evidence()
        self.assertEqual(e["jurisdiction"], "US-WV")
        self.assertIn("within West Virginia", e["clauses"]["jurisdiction"])
        self.assertEqual(len(e["sources"]), 3)

    def test_mass_value_void_and_push_not_losses(self):
        v = dk.value({"win": 0.6, "loss": 0.2, "push": 0.1, "void": 0.1}, 2)
        self.assertAlmostEqual(v["expected_profit_per_unit"], 0.4)
        self.assertAlmostEqual(v["fair_decimal_odds"], 4 / 3)
        self.assertAlmostEqual(v["hit_probability"], 0.75)
        self.assertEqual(
            dk.value({"win": 0, "loss": 0, "push": 0, "void": 1}, 2)[
                "expected_profit_per_unit"
            ],
            0,
        )
        for mass in [
            {"win": 0.7, "loss": 0.4, "push": 0, "void": 0},
            {"win": float("nan"), "loss": 0, "push": 0, "void": 0},
        ]:
            with self.assertRaises(ValueError):
                dk.value(mass, 2)

    def test_any_play_includes_special_teams_without_inventing_missing_zeros(self):
        self.assertIs(dk.participation(0, None, 2), True)
        self.assertIsNone(dk.participation(0, None, 0, complete=True))
        self.assertIsNone(dk.participation(0, 0, 0))
        self.assertIs(dk.participation(0, 0, 0, complete=True), False)

    def test_existing_frozen_probability_population_cannot_be_relabelled(self):
        result = dk.assess(quote(), panel().iloc[0].to_dict(), now=NOW)
        self.assertEqual(result["status"], "withheld")
        self.assertIn("any_play_population_not_validated", result["reasons"])
        self.assertIn("joint_injury_void_probability_missing", result["reasons"])
        self.assertIsNone(result["estimated_EV"])

    def test_unknown_jurisdiction_real_line_and_calibration_guards(self):
        base = compatible()
        for q in [
            quote(jurisdiction="US-NJ"),
            quote(jurisdiction_verified=False),
            quote(line=4),
            quote(line=5.5),
            quote(quoted_at="2026-11-22T14:00Z"),
            quote(early_exit_plus=True),
            quote(market="touchdowns"),
        ]:
            with self.subTest(q=q):
                self.assertEqual(dk.assess(q, base, now=NOW)["status"], "withheld")
        base["dk_calibration"]["n"] = 99
        self.assertEqual(dk.assess(quote(), base, now=NOW)["status"], "withheld")

    def test_joint_model_fixture_only_can_rank_at_actual_threshold(self):
        r = dk.assess(quote(), compatible(), now=NOW)
        self.assertEqual(r["status"], "WATCH")
        self.assertAlmostEqual(r["hit_probability"], 0.7)
        self.assertAlmostEqual(r["expected_profit_per_unit"], 0.63 * 0.9 - 0.27)
        self.assertTrue(r["paper_only"])
        self.assertFalse(r["UK_accessible"])
        self.assertEqual(r["line"], 4.5)

    def test_injury_rules_differ_for_sides(self):
        over = dk.grade(quote(), facts(), now="2026-11-24T13:00Z")
        under = dk.grade(quote(side="under"), facts(), now="2026-11-24T13:00Z")
        self.assertEqual(over["status"], "void")
        self.assertEqual(under["status"], "win")
        self.assertEqual(over["paper_profit"], 0)

    def test_second_half_play_and_late_confirmation(self):
        for f in [
            facts(second_half_any_play=True),
            facts(
                injury_statement_at="2026-11-23T01:00Z",
                confirmation_window_complete=True,
            ),
        ]:
            self.assertEqual(
                dk.grade(quote(), f, now="2026-11-24T13:00Z")["status"], "loss"
            )
        f = facts(injury_statement_at="2026-11-23T01:00Z")
        self.assertEqual(
            dk.grade(quote(), f, now="2026-11-24T13:00Z")["status"], "pending"
        )

    def test_unknown_evidence_never_becomes_loss_or_void(self):
        for f in [
            facts(any_play=None),
            facts(stats_observed=False),
            facts(second_half_any_play=None),
            facts(injury_or_illness=None),
            facts(unconditionally_determined=None),
            facts(fixture_state="abandoned"),
            facts(final=False),
            facts(includes_overtime=False),
            facts(actual=None),
        ]:
            with self.subTest(f=f):
                self.assertEqual(
                    dk.grade(quote(), f, now="2026-11-24T13:00Z")["status"], "pending"
                )

    def test_zero_nonparticipation_and_integer_push(self):
        self.assertEqual(
            dk.grade(quote(side="under"), facts(actual=0), now="2026-11-24T13:00Z")[
                "status"
            ],
            "win",
        )
        self.assertEqual(
            dk.grade(quote(), facts(any_play=False), now="2026-11-24T13:00Z")["status"],
            "void",
        )
        p = dk.grade(
            quote(line=3), facts(second_half_any_play=True), now="2026-11-24T13:00Z"
        )
        self.assertEqual((p["status"], p["paper_profit"]), ("push", 0))


class MemoryJournal:
    repository = "coverend401/nfl-props-research-selections"
    week = "2026-11"
    file = "selection-journals/2026-11.json"

    def __init__(self):
        self.data = {}
        self.writes = 0

    def read(self):
        return copy.deepcopy(self.data.get(self.file, initial())), None

    def write(self, before, after, version):
        validate(after)
        self.data[self.file] = after
        self.writes += 1


class PaperTests(unittest.TestCase):
    def test_native_freeze_refunds_metrics_separate_from_generic_journal(self):
        journal = MemoryJournal()
        record = dk.assess(quote(), compatible(), now=NOW)
        paper.freeze(journal, [record], "synthetic-release", "d" * 64, now=NOW)
        self.assertNotIn("selection-journals/2026-11.json", journal.data)
        native = paper.native(journal)
        state, _ = native.read()
        self.assertEqual(len(state["events"][0]["payload"]["top_picks"]), 1)
        with patch.object(paper, "time_gate"):
            out = paper.settle_state(
                state,
                pd.DataFrame([facts()]),
                now="2026-11-24T13:00Z",
                policy={},
                receipt_id="synthetic-proof",
            )
        m = paper.metrics(out)
        self.assertEqual(m["overall"]["voids"], 1)
        self.assertIsNone(m["overall"]["hit_rate_excluding_refunds"])
        self.assertEqual(m["overall"]["paper_roi_all_settled_stakes"], 0)
        self.assertEqual(m["top_picks"]["voids"], 1)
        self.assertTrue(m["champion_retained"])

    def test_seal_blocks_before_scoring_and_missing_results_stay_pending(self):
        journal = MemoryJournal()
        record = dk.assess(quote(), compatible(), now=NOW)
        paper.freeze(journal, [record], "synthetic-release", "d" * 64, now=NOW)
        state, _ = paper.native(journal).read()
        with (
            patch.object(paper, "time_gate", side_effect=ValueError("sealed")),
            self.assertRaisesRegex(ValueError, "sealed"),
        ):
            paper.settle_state(
                state,
                pd.DataFrame([facts()]),
                now=NOW,
                policy={},
                receipt_id="synthetic",
            )
        with patch.object(paper, "time_gate"):
            out = paper.settle_state(
                state,
                pd.DataFrame([facts(any_play=None)]),
                now="2026-11-24T13:00Z",
                policy={},
                receipt_id="synthetic",
            )
        self.assertEqual(out, state)
        with self.assertRaises(ValueError):
            paper.freeze(journal, [{**record, "status": "withheld"}], "s", "d", now=NOW)


class MoreEvidenceTests(unittest.TestCase):
    def test_exceptional_fixture_requires_real_bookmaker_resolution(self):
        q = quote(quote_id="synthetic-frozen-id")
        resolution = {
            "verified": True,
            "quote_id": q["quote_id"],
            "jurisdiction": "US-WV",
            "source": "https://sportsbook.draftkings.com/synthetic-test-receipt",
            "source_sha256": "d" * 64,
            "status": "void",
            "available_at": "2026-11-24T12:00Z",
        }
        result = dk.grade(
            q,
            facts(fixture_state="interrupted", bookmaker_resolution=resolution),
            now="2026-11-24T13:00Z",
        )
        self.assertEqual(result["status"], "void")
        resolution["quote_id"] = "another-bet"
        self.assertEqual(
            dk.grade(
                q,
                facts(fixture_state="interrupted", bookmaker_resolution=resolution),
                now="2026-11-24T13:00Z",
            )["status"],
            "pending",
        )

    def test_cumulative_read_does_not_rebase_or_duplicate_week_chains(self):
        journal = MemoryJournal()
        record = dk.assess(quote(), compatible(), now=NOW)
        paper.freeze(journal, [record], "synthetic-release", "d" * 64, now=NOW)
        state, _ = paper.native(journal).read()
        before = copy.deepcopy(state)
        with patch.object(paper, "time_gate"):
            out = paper.settle_state(
                state,
                pd.DataFrame([facts(second_half_any_play=True)]),
                now="2026-11-24T13:00Z",
                policy={},
                receipt_id="synthetic",
            )
        result = paper.metrics([out, out])
        self.assertEqual(result["overall"]["settled_n"], 1)
        self.assertEqual(result["overall"]["losses"], 1)
        self.assertEqual(state, before)

    def test_genuine_closing_identity_and_quote_time_guard(self):
        journal = MemoryJournal()
        record = dk.assess(quote(), compatible(), now=NOW)
        paper.freeze(journal, [record], "synthetic-release", "d" * 64, now=NOW)
        closing = {
            **record,
            "closing_verified": True,
            "response_sha256": "e" * 64,
            "source": "synthetic test only",
            "quoted_at": "2026-11-22T17:55Z",
            "decimal_odds": 1.8,
        }
        result = paper.record_closing(journal, record, closing, now="2026-11-24T13:00Z")
        self.assertEqual(result["status"], "same_threshold_quoted_price_clv")
        self.assertFalse(result["margin_removed"])
        with self.assertRaises((ValueError, Unavailable)):
            paper.record_closing(
                journal,
                record,
                {**closing, "quoted_at": "2026-11-22T18:01Z"},
                now="2026-11-24T13:00Z",
            )


class IntegrationGuards(unittest.TestCase):
    def test_generic_confirmation_and_bulk_csv_cannot_relabel_draftkings(self):
        from selection_learning.imports import compare
        from selection_learning.settlement import freeze
        from tests.test_line_selections import record

        for book in ["DraftKings", "draft kings", "DraftKings US-WV"]:
            with (
                self.subTest(book=book),
                self.assertRaisesRegex(ValueError, "DraftKings"),
            ):
                compare(pd.DataFrame([quote(bookmaker=book)]), panel(), now=NOW)
        old = record()
        old["bookmaker"] = "DraftKings"
        with self.assertRaisesRegex(ValueError, "native paper journal"):
            freeze(
                initial(),
                [old],
                now=NOW,
                release_id="synthetic",
                forecast_manifest_sha256="d" * 64,
            )

    def test_current_provider_rows_fail_without_jurisdiction_and_native_model(self):
        from sgo_research.draftkings_ui import decisions

        rows = [
            {
                "bookmaker": "draftkings",
                "game_id": "2026_11_A_B",
                "player_id": "p1",
                "model_market": "Receptions",
                "side": "Over",
                "line": 4.5,
                "decimal_odds": 1.9,
                "provider_updated_at": "2026-11-22T14:59Z",
                "raw_sha256": "a" * 64,
                "player_name": "Synthetic player",
            }
        ]
        results = decisions(rows, panel(), now=NOW)
        self.assertEqual(len(results), 1)
        self.assertEqual(results[0]["status"], "withheld")
        self.assertIn("quote_jurisdiction_unverified", results[0]["reasons"])
        self.assertIsNone(results[0]["model_probability"])
        self.assertIsNone(results[0]["estimated_EV"])


class DisplayTests(unittest.TestCase):
    def test_native_rankings_require_exact_release_identity_and_fresh_freeze(self):
        from sgo_research.draftkings_ui import frozen_rankings

        journal = MemoryJournal()
        r = dk.assess(quote(), compatible(), now=NOW)
        paper.freeze(journal, [r], "synthetic-release", "d" * 64, now=NOW)
        state, _ = paper.native(journal).read()
        frame = pd.DataFrame([compatible()])
        top, games = frozen_rankings(state, "synthetic-release", frame, now=NOW)
        self.assertEqual(len(top), 1)
        self.assertEqual(len(games), 1)
        for release, at, forecasts in [
            ("another-release", NOW, frame),
            ("synthetic-release", "2026-11-22T17:00Z", frame),
            ("synthetic-release", NOW, frame.assign(player_id="another-player")),
        ]:
            self.assertEqual(
                frozen_rankings(state, release, forecasts, now=at), ([], {})
            )


class MixedCaptureTests(unittest.TestCase):
    def test_combined_receipt_counts_native_capture_when_generic_is_already_frozen(
        self,
    ):
        from selection_learning.store import append
        from sgo_research.prospective_learning import freeze_verified
        from tests.test_line_selections import record

        j = MemoryJournal()
        g = {
            **record(),
            "provider_response_sha256": "a" * 64,
            "settlement_source": "synthetic source",
        }
        j.data[j.file] = append(
            initial(), "freeze", "synthetic-old-freeze", NOW, {"records": [g]}
        )
        n = dk.assess(quote(), compatible(), now=NOW)
        receipt = freeze_verified(
            j, [g, n], "synthetic-release", "b" * 64, NOW, retention_terms_ack=True
        )
        self.assertEqual(receipt["new_selections"], 1)
        self.assertEqual(receipt["native"]["new_selections"], 1)
        self.assertEqual(receipt["generic"]["new_selections"], 0)
        self.assertEqual(len(j.data[j.file]["events"]), 1)
        native_state, _ = paper.native(j).read()
        self.assertEqual(len(native_state["events"]), 1)
