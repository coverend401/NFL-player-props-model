"""Synthetic-only tests; no provider or real private-journal writes."""

import copy
import hashlib
import json
import tempfile
import unittest
from datetime import UTC, datetime, timedelta
from pathlib import Path
from unittest.mock import Mock, patch

import numpy as np
import pandas as pd
import requests

from roof_research.announcements import resolve, validate
from roof_research.pooled import Calibrator
from sgo_research.contracts import Unavailable
from sgo_research.prospective_learning import closing_comparison, freeze_verified
from sgo_research.secure_transport import (
    ApiFailure,
    ProviderAuth,
    Transport,
    read_checked,
)
from sgo_research.sustainable_budget import (
    AtomicBudget,
    initial_extension,
    migration_proposal,
    monthly_projection,
    observe,
    reserve,
)
from sgo_research.sustainable_collection import discovery_parameters, price_parameters
from tests import test_sunday_recovery as recovery_fixtures
from tests.test_sgo_research import usage

KEY = "synthetic_not_live_credential"
NOW = datetime(2027, 8, 1, 12, tzinfo=UTC)


class Response:
    def __init__(self, body, status=200, chunks=None):
        self.status_code = status
        self.raw = json.dumps(body).encode() if not isinstance(body, bytes) else body
        self.chunks = chunks
        self.closed = False
        self.content_accessed = False

    @property
    def content(self):
        self.content_accessed = True
        raise AssertionError("Streaming code must not materialise response.content")

    def iter_content(self, size):
        return iter(self.chunks or [self.raw])

    def close(self):
        self.closed = True


def cleared():
    _store, _api, state = recovery_fixtures.RecoveryTests().setup_store()
    state["halt"] = None
    return state


def limits():
    from sgo_research.contracts import account_limits

    return account_limits(usage())


class ResponseTests(unittest.TestCase):
    def test_key_split_between_chunks_is_rejected_without_exposing_it(self):
        response = Response(
            b"", chunks=[b'{"x":"' + KEY[:9].encode(), KEY[9:].encode() + b'"}']
        )
        with self.assertRaises(ApiFailure) as error:
            read_checked(response, KEY)
        self.assertEqual(error.exception.code, "CREDENTIAL_ECHO")
        self.assertTrue(response.closed)
        self.assertNotIn(KEY, str(error.exception))

    def test_oversize_scan_incomplete_is_unknown_not_false_clean(self):
        response = Response(b"", chunks=[b"a" * 32, b"b" * 32, KEY.encode()])
        with self.assertRaises(ApiFailure) as error:
            read_checked(response, KEY, maximum=40)
        self.assertEqual(error.exception.code, "RESPONSE_SIZE_LIMIT")
        self.assertIsNone(error.exception.metadata["credential_echo"])
        self.assertFalse(error.exception.metadata["credential_scan_complete"])
        self.assertLessEqual(error.exception.metadata["response_bytes_observed"], 64)
        self.assertTrue(response.closed)

    def test_decoded_unicode_echo_and_http_errors_are_distinct(self):
        encoded = (f"\\u{ord(KEY[0]):04x}" + KEY[1:]).encode()
        response = Response(b'{"error":"' + encoded + b'"}', status=401)
        quota = Mock()
        transport = Transport(
            KEY, quota, get=Mock(return_value=response), clock=lambda: NOW
        )
        with self.assertRaises(ApiFailure) as error:
            transport.request("/account/usage")
        self.assertEqual(error.exception.code, "CREDENTIAL_ECHO")
        quota.stop.assert_called_once()
        with self.assertRaises(ApiFailure):
            transport.request("/account/usage")
        self.assertEqual(transport.get.call_count, 1)

    def test_statuses_auth_rate_subscription_and_success(self):
        for status, body, code in [
            (401, {"error": "invalid key"}, "PROVIDER_AUTH_INVALID"),
            (403, {"error": "inactive"}, "PROVIDER_AUTH_FORBIDDEN"),
            (429, {"error": "rate"}, "PROVIDER_RATE_LIMIT"),
            (
                403,
                {"error": "subscription upgrade required"},
                "PROVIDER_SUBSCRIPTION_RESTRICTION",
            ),
            (
                200,
                {"success": False, "error": "tier required"},
                "PROVIDER_SUBSCRIPTION_RESTRICTION",
            ),
        ]:
            quota = Mock()
            get = Mock(return_value=Response(body, status))
            with self.assertRaises(ApiFailure) as error:
                Transport(KEY, quota, get=get, clock=lambda: NOW).request(
                    "/account/usage"
                )
            self.assertEqual(error.exception.code, code)
            self.assertEqual(get.call_count, 1)
            quota.before_http.assert_called_once_with("/account/usage", 1, NOW)
        quota = Mock()
        body, proof = Transport(
            KEY,
            quota,
            get=Mock(return_value=Response({"success": True, "data": []})),
            clock=lambda: NOW,
        ).request("/events", {}, objects=1)
        self.assertTrue(body["success"])
        self.assertFalse(proof["credential_echo"])
        quota.complete_attempt.assert_called_once_with("accepted")

    def test_persisted_halt_precedes_all_provider_requests(self):
        quota = Mock()
        quota.before_http.side_effect = Unavailable("halted")
        get = Mock()
        with self.assertRaises(Unavailable):
            Transport(KEY, quota, get=get, clock=lambda: NOW).request("/account/usage")
        get.assert_not_called()

    def test_header_auth_no_redirects_or_queries_with_credentials(self):
        quota = Mock()
        get = Mock(return_value=Response({"data": {}}))
        Transport(KEY, quota, get=get, clock=lambda: NOW).request("/account/usage")
        args, kw = get.call_args
        self.assertNotIn(KEY, args[0])
        self.assertFalse(kw["allow_redirects"])
        self.assertTrue(kw["stream"])
        request = requests.Request(
            "GET", args[0], headers={"Authorization": "wrong"}
        ).prepare()
        ProviderAuth(KEY)(request)
        self.assertNotIn("Authorization", request.headers)
        self.assertEqual(request.headers["x-api-key"], KEY)


class BudgetTests(unittest.TestCase):
    def test_original_81_11_are_not_modified_by_extension(self):
        state = cleared()
        old = copy.deepcopy(state)
        new = initial_extension(state)
        self.assertEqual(state, old)
        self.assertEqual(new["reserved_objects"], 81)
        self.assertEqual(new["reservations"], old["reservations"])
        self.assertEqual(len(new["reservations"]), 11)

    def test_active_halt_cannot_be_bypassed_by_account_check(self):
        state = cleared()
        state["halt"] = "manual_review_required"
        with self.assertRaises(Unavailable):
            reserve(state, "/account/usage", 1, NOW, attempt_id="a")

    def test_each_attempt_minimum_including_usage_empty_and_failure_is_retained(self):
        state = cleared()
        state["calls"] = []
        s = reserve(state, "/account/usage", 1, NOW, attempt_id="a")
        self.assertEqual(s["accounting_v2"]["attempts"][0]["objects"], 1)
        with self.assertRaisesRegex(Unavailable, "in-flight"):
            reserve(s, "/account/usage", 1, NOW, attempt_id="b")
        s["accounting_v2"]["attempts"][0]["status"] = (
            "network_error_reservation_retained"
        )
        t = reserve(s, "/account/usage", 1, NOW + timedelta(seconds=1), attempt_id="b")
        self.assertEqual(sum(x["objects"] for x in t["accounting_v2"]["attempts"]), 2)

    def test_six_in_any_rolling_minute(self):
        s = cleared()
        s["calls"] = []
        for i in range(6):
            s = reserve(
                s, "/account/usage", 1, NOW + timedelta(seconds=i), attempt_id=str(i)
            )
            s["accounting_v2"]["attempts"][-1]["status"] = "accepted"
        with self.assertRaisesRegex(Unavailable, "Six"):
            reserve(
                s, "/account/usage", 1, NOW + timedelta(seconds=59), attempt_id="seven"
            )
        reserve(s, "/account/usage", 1, NOW + timedelta(seconds=61), attempt_id="later")

    def test_price_needs_fresh_actual_free_usage(self):
        s = cleared()
        s["calls"] = []
        with self.assertRaisesRegex(Unavailable, "Fresh"):
            reserve(s, "/events", 1, NOW, attempt_id="a")
        s = observe(s, limits(), NOW)
        reserve(s, "/events", 1, NOW + timedelta(seconds=20), attempt_id="b")
        with self.assertRaisesRegex(Unavailable, "Fresh"):
            reserve(s, "/events", 1, NOW + timedelta(seconds=31), attempt_id="c")
        bad = limits()
        bad["per-month"]["used_entities"] = 2000
        s = observe(cleared(), bad, NOW)
        with self.assertRaisesRegex(Unavailable, "2000"):
            reserve(s, "/events", 1, NOW, attempt_id="blocked")

    def test_monthly_plan_counts_account_calls_and_minimums(self):
        self.assertEqual(monthly_projection()["reserved_objects"], 730)
        worst = monthly_projection(windows=3, batches=3)
        self.assertEqual(worst["reserved_objects"], 1530)
        self.assertTrue(worst["within_2000_before_existing_or_external_usage"])
        self.assertFalse(
            monthly_projection(windows=4, batches=4)[
                "within_2000_before_existing_or_external_usage"
            ]
        )

    def test_migration_is_pure_explicit_and_stale_state_rejected(self):
        s = cleared()
        digest = hashlib.sha256(json.dumps(s, sort_keys=True).encode()).hexdigest()
        new = migration_proposal(s, expected_sha256=digest)
        self.assertEqual(new["mode"], "period_accounting_v2")
        self.assertEqual(s["mode"], "lifetime_no_reset_v1")
        self.assertEqual(new["reservations"], s["reservations"])
        with self.assertRaises(Unavailable):
            migration_proposal(s, expected_sha256="stale")


class ScopeTests(unittest.TestCase):
    def test_filters_preserve_players_markets_books_and_pagination(self):
        q = price_parameters(
            {"eventID": "VERIFIED_FROM_SYNTHETIC_TEST"}, ["one", "two"], ["fanduel"]
        )
        self.assertEqual(q["playerID"], "one,two")
        self.assertEqual(len(q["oddID"].split(",")), 14)
        self.assertEqual(q["limit"], 1)
        with self.assertRaises(Unavailable):
            price_parameters({"eventID": "e"}, ["p"], ["fanduel"], cursor="not allowed")
        d = discovery_parameters(
            NOW, NOW + timedelta(days=1), ["fanduel"], cursor="opaque-value"
        )
        self.assertEqual(d["cursor"], "opaque-value")
        self.assertEqual(d["limit"], 8)

    def test_no_private_selection_without_actual_quote_or_terms(self):
        journal = Mock()
        with self.assertRaises(Unavailable):
            freeze_verified(
                journal, [], "release", "sha", NOW, retention_terms_ack=True
            )
        journal.read.assert_not_called()

    def test_clv_requires_real_same_threshold_and_closing_evidence(self):
        f = {
            "game_id": "g",
            "player_id": "p",
            "market": "receptions",
            "side": "over",
            "bookmaker": "synthetic",
            "kickoff_at": (NOW + timedelta(hours=1)).isoformat(),
            "line": 3.5,
            "decimal_odds": 2.0,
        }
        c = {
            **f,
            "decimal_odds": 1.8,
            "quoted_at": (NOW + timedelta(minutes=55)).isoformat(),
        }
        self.assertIsNone(closing_comparison(f, c)["price_clv"])
        c.update(closing_verified=True, source="synthetic test", response_sha256="test")
        self.assertAlmostEqual(closing_comparison(f, c)["price_clv"], 1 / 1.8 - 1 / 2)
        c["line"] = 4.5
        self.assertIsNone(closing_comparison(f, c)["price_clv"])


class RoofEvidenceTests(unittest.TestCase):
    def fixture(self):
        return {
            "game_id": "2027_01_HOU_IND",
            "kickoff_at": (NOW + timedelta(days=1)).isoformat(),
            "home_tokens": ["Colts"],
            "away_tokens": ["Texans"],
            "date_tokens": ["2027-08-02"],
        }

    def record(self):
        return {
            "url": "https://www.colts.com/news/synthetic-test-not-real",
            "game_id": "2027_01_HOU_IND",
            "kickoff_at": (NOW + timedelta(days=1)).isoformat(),
            "published_at": NOW.isoformat(),
            "retrieved_at": NOW.isoformat(),
            "home_token": "Colts",
            "away_token": "Texans",
            "game_date": "2027-08-02",
            "statement": "Colts vs Texans 2027-08-02: the roof will be open.",
        }

    def test_explicit_official_statement_and_conflicting_sources(self):
        r = resolve([self.record()], self.fixture(), NOW)
        self.assertEqual(r["status"], "confirmed")
        self.assertEqual(r["roof"], "open")
        other = self.record()
        other["url"] = "https://www.nfl.com/synthetic-test"
        other["statement"] = other["statement"].replace("open", "closed")
        r = resolve([self.record(), other], self.fixture(), NOW)
        self.assertEqual(r["status"], "conflicting_official_announcements")
        self.assertFalse(r["actionable"])

    def test_venue_type_conditional_language_and_wrong_fixture_do_not_confirm(self):
        for text in [
            "Colts vs Texans 2027-08-02: retractable stadium.",
            "Colts vs Texans 2027-08-02: the roof may be open.",
            "Colts vs Texans 2027-08-02: the roof will not be open.",
        ]:
            r = self.record()
            r["statement"] = text
            self.assertEqual(resolve([r], self.fixture(), NOW)["status"], "unconfirmed")
        r = self.record()
        r["game_id"] = "wrong"
        with self.assertRaises(ValueError):
            validate(r, self.fixture(), NOW)

    def test_late_confirmation_is_settlement_only(self):
        r = self.record()
        r["published_at"] = (NOW + timedelta(hours=23, minutes=5)).isoformat()
        r["retrieved_at"] = r["published_at"]
        result = resolve([r], self.fixture(), NOW + timedelta(hours=23, minutes=5))
        self.assertEqual(result["status"], "unconfirmed")
        self.assertFalse(result["records"][0]["predecision_verified"])

    def test_minimum_effective_games_is_not_reduced_for_pooling(self):
        with self.assertRaisesRegex(ValueError, "100 independent"):
            Calibrator("pooled").fit(
                np.full(200, 0.6),
                np.tile([0, 1], 100),
                np.zeros(200),
                ["WR"] * 200,
                ["same-game"] * 200,
                ["week"] * 200,
            )

    def test_cluster_uncertainty_and_stable_pooling(self):
        p = np.linspace(0.2, 0.8, 240)
        y = (np.arange(240) % 3 != 0).astype(float)
        cal = Calibrator("partial_roof").fit(
            p,
            y,
            np.arange(240) % 2,
            ["WR"] * 240,
            [str(i) for i in range(240)],
            [str(i // 12) for i in range(240)],
        )
        mean, lo, hi = cal.predict(np.array([0.7, 0.8]), np.array([0, 1]), ["WR", "WR"])
        self.assertTrue(np.all(lo <= mean))
        self.assertTrue(np.all(mean <= hi))
        self.assertEqual(cal.effective_games, 240)

    def test_real_chronological_outputs_preserve_all_markets_and_no_promotion(self):
        p = Path("experiments/odds_roof_evidence/20261204/pooled_report.json")
        r = json.loads(p.read_text())
        self.assertEqual(len(r["metrics"]), 18)
        self.assertEqual(len({x["market"] for x in r["metrics"]}), 9)
        self.assertFalse(any(x["promotion"] for x in r["metrics"]))
        self.assertEqual(r["new_live_selections"], 0)
        self.assertFalse(r["independent_final_test"])


class AtomicAndIntegrationTests(unittest.TestCase):
    def test_exact_sha_no_retry_and_legacy_records_preserved(self):
        from tests.test_sgo_private_quota import API

        api = API()
        api.state = cleared()
        digest = hashlib.sha256(
            json.dumps(api.state, sort_keys=True).encode()
        ).hexdigest()
        desired = migration_proposal(api.state, expected_sha256=digest)
        adapter = AtomicBudget("coverend401/nfl-props-research-quota", api)
        before, version = adapter.read()
        adapter.commit(before, desired, version)
        self.assertEqual(api.state["reserved_objects"], 81)
        self.assertEqual(len(api.state["reservations"]), 11)
        # Older deployed readers reject v2; there can be no mixed untracked writers.
        from sgo_research.github_quota import GitHubQuotaStore

        with tempfile.TemporaryDirectory() as temp, self.assertRaises(Unavailable):
            GitHubQuotaStore("example/private-quota", Path(temp) / "cache", api=api)
        before, version = adapter.read()
        api.conflict = 1
        with self.assertRaises(Unavailable):
            adapter.commit(before, copy.deepcopy(before), version)
        self.assertEqual(api.conflict, 0)

    def test_new_atomic_request_and_account_observation(self):
        from tests.test_sgo_private_quota import API

        api = API()
        state = cleared()
        state["calls"] = []
        api.state = migration_proposal(
            state,
            expected_sha256=hashlib.sha256(
                json.dumps(state, sort_keys=True).encode()
            ).hexdigest(),
        )
        adapter = AtomicBudget("coverend401/nfl-props-research-quota", api)
        adapter.before_http("/account/usage", 1, NOW)
        adapter.complete_attempt("accepted")
        adapter.observe(limits(), NOW)
        adapter.before_http("/events", 1, NOW + timedelta(seconds=1))
        self.assertEqual(len(api.state["accounting_v2"]["attempts"]), 2)
        self.assertEqual(api.state["reserved_objects"], 81)

    def test_real_collector_code_with_synthetic_provider_and_no_network(self):
        from sgo_research.sustainable_collection import (
            Collector,
            discover,
            fixture_spec,
        )
        from tests import test_sgo_research as f

        state = Mock()
        transport = Mock()
        e = f.event()
        e["eventID"] = "synthetic-event"
        e["aliases"] = []
        transport.request.side_effect = [
            (f.usage(), {}),
            ({"data": [e]}, {"raw_sha256": "metadata-test-hash"}),
            (f.usage(), {}),
            ({"data": [e]}, {"raw_sha256": "price-test-hash"}),
        ]
        transport.quota = state
        collector = Collector(transport, clock=lambda: f.NOW, terms_ack=True)
        catalogue = discover(
            collector,
            f.NOW,
            f.NOW + timedelta(days=1),
            ["williamhill"],
            maximum_pages=1,
        )
        spec = fixture_spec(catalogue["events"][0], f.REL, catalogue["retrieved_at"])
        snapshot = collector.prices(spec, ["SYNTH_PLAYER_1_NFL"], ["williamhill"])
        self.assertEqual(len(snapshot["events"]), 1)
        self.assertEqual(transport.request.call_count, 4)
        state.observe.assert_called()

    def test_us_benchmark_quote_bridge_and_qb_market_identity(self):
        from scripts.build_slate import MARKETS as labels
        from sgo_research.sustainable_collection import admitted_propositions
        from tests import test_sgo_research as f

        snap = f.snapshot()
        for e in snap["events"]:
            for odd in e["odds"].values():
                odd["byBookmaker"]["fanduel"] = odd["byBookmaker"].pop("williamhill")
        slate = f.slate()
        slate = slate[
            slate.market.isin(["Passing Yards", "Rushing Yards", "Rushing Attempts"])
        ].copy()
        slate["position"] = "QB"
        slate["market"] = slate.market.map(
            {
                "Passing Yards": "Passing Yards",
                "Rushing Yards": "QB Rushing Yards",
                "Rushing Attempts": "QB Rushing Attempts",
            }
        )
        forecasts = slate.copy()
        forecasts["market"] = forecasts.market.map({v: k for k, v in labels.items()})
        forecasts["selection_built_at"] = (f.NOW - timedelta(hours=1)).isoformat()
        forecasts["kickoff_at"] = f.KICK.isoformat()
        forecasts["enhanced_projection"] = forecasts.projection
        forecasts["baseline"] = forecasts.projection
        for k, v in {
            "probability_supported": True,
            "probability_mode": "research_empirical",
            "calibration_gap": 0.01,
            "diagnostic_n": 200,
            "history_n": 8,
            "recent_opportunities": 10,
            "role_variability": 0.1,
            "relative_width": 1.0,
            "why_pick": "synthetic test",
            "principal_risk": "synthetic only",
            "opponent": "PIT",
            "q05": 0,
            "q95": 40,
        }.items():
            forecasts[k] = v
        rules = {
            ("fanduel", m): {
                "settlement_rule": "offensive_participation_full_refund_push",
                "source": "synthetic-rules-not-actual-book-evidence",
            }
            for m in slate.market
        }
        from tests.test_line_selections import price

        with (
            patch("selection_learning.engine.price", side_effect=price),
            patch(
                "selection_learning.engine.band_evidence",
                return_value={"supported": True},
            ),
        ):
            rows, _issues = admitted_propositions(
                snap, slate, f.REL, forecasts, f.NOW, rules=rules
            )
        self.assertEqual(
            {r["market"] for r in rows},
            {"passing_yards", "qb_rushing_yards", "qb_rushing_attempts"},
        )
        self.assertEqual(len(rows), 6)
        self.assertTrue(all("US research benchmark" in r["jurisdiction"] for r in rows))
        for r in rows:
            self.assertAlmostEqual(
                r["expected_profit_per_unit"],
                r["hit_probability"] * r["decimal_odds"] - 1,
            )

    def test_unverified_rules_cannot_be_assumed_for_us_prices(self):
        from sgo_research.sustainable_collection import admitted_propositions
        from tests import test_sgo_research as f

        rows, _ = admitted_propositions(
            f.snapshot(), f.slate(), f.REL, pd.DataFrame(), f.NOW, rules={}
        )
        self.assertEqual(rows, [])


class OptionalAndArchiveTests(unittest.TestCase):
    def test_disabled_automatic_hook_has_no_io(self):
        from sgo_research.optional_cycle import run

        collector, journal = Mock(), Mock()
        result = run(
            {"enabled": False},
            collector,
            [],
            None,
            None,
            None,
            None,
            journal,
            lambda: NOW,
        )
        self.assertEqual(result["provider_calls"], 0)
        collector.prices.assert_not_called()
        journal.read.assert_not_called()

    def test_archive_preserves_legacy_and_retains_recent_or_inflight_records(self):
        from sgo_research.sustainable_budget import archive_proposal

        state = initial_extension(cleared())
        original = copy.deepcopy(state["reservations"])
        old = (NOW - timedelta(days=40)).isoformat()
        recent = NOW.isoformat()
        state["accounting_v2"]["attempts"] = [
            {"id": "old", "at": old, "status": "accepted", "objects": 1},
            {"id": "recent", "at": recent, "status": "accepted", "objects": 1},
            {"id": "uncertain", "at": old, "status": "inflight", "objects": 1},
        ]
        desired, archive = archive_proposal(state, NOW)
        self.assertEqual([a["id"] for a in archive["attempts"]], ["old"])
        self.assertEqual(
            {a["id"] for a in desired["accounting_v2"]["attempts"]},
            {"recent", "uncertain"},
        )
        self.assertEqual(desired["reservations"], original)
        self.assertEqual(state["reserved_objects"], 81)
        self.assertEqual(len(state["accounting_v2"]["attempts"]), 3)

    def test_applying_confirmations_never_edits_input_or_old_forecast(self):
        from roof_research.announcements import apply_confirmations

        f = RoofEvidenceTests()
        fixture = f.fixture()
        r = resolve([f.record()], fixture, NOW)
        original = pd.DataFrame(
            [
                {
                    "game_id": fixture["game_id"],
                    "kickoff_at": fixture["kickoff_at"],
                    "roof": None,
                }
            ]
        )
        result, proof = apply_confirmations(original, {fixture["game_id"]: r}, NOW)
        self.assertIsNone(original.iloc[0]["roof"])
        self.assertEqual(result.iloc[0]["roof"], "open")
        self.assertEqual(len(proof), 1)


class DiagnosticAndContinuityTests(unittest.TestCase):
    def test_prepared_single_probe_bound_includes_charged_usage(self):
        from sgo_research.reviewed_diagnostic import OneShot
        from sgo_research.sustainable_collection import fixture_spec
        from tests import test_sgo_research as f

        transport = Mock()
        transport._key = KEY
        event = f.event()
        event["eventID"] = "synthetic-event"
        transport.request.side_effect = [
            (f.usage(), {}),
            ({"data": [event]}, {"raw_sha256": "metadata-proof"}),
            ({"data": [event]}, {"raw_sha256": "price-proof"}),
        ]
        original = transport.request
        collector = OneShot(transport, clock=lambda: f.NOW, terms_ack=True)
        catalogue = collector.discover_one(
            f.NOW, f.NOW + timedelta(days=1), ["williamhill"]
        )
        spec = fixture_spec(catalogue["events"][0], f.REL, catalogue["retrieved_at"])
        collector.price_one(spec, "SYNTH_PLAYER_1_NFL", ["williamhill"])
        self.assertEqual(original.call_count, 3)
        self.assertEqual(collector.calls, 3)
        self.assertTrue(
            all(c.kwargs.get("objects") == 1 for c in original.call_args_list)
        )
        with self.assertRaises(Unavailable):
            collector.discover_one(f.NOW, f.NOW + timedelta(days=1), ["williamhill"])
        self.assertEqual(original.call_count, 3)

    def test_probability_learning_cannot_read_outcomes_before_admission(self):
        from roof_research.prospective import review_cycle

        store = Mock()
        store.root = Path("/synthetic-tests-only")
        with (
            patch(
                "pathlib.Path.read_text",
                return_value=json.dumps({"mode": "historical"}),
            ),
            patch("pandas.read_parquet") as read,
            self.assertRaises(ValueError),
        ):
            review_cycle(store, Path("/synthetic-cycle"))
        read.assert_not_called()

    def test_prospective_shadow_hook_does_not_promote_or_change_champion(self):
        source = Path("weekly_learning/routine.py").read_text()
        self.assertIn("capture_roof_probabilities(store, directory)", source)
        self.assertIn(
            'review_roof_probabilities(store, store.root / "cycles" / cycle)', source
        )
        self.assertIn("champion_retained", source)

    def test_frozen_model_artifact_and_timestamp_are_checked(self):
        import sys

        if sys.version_info[:2] != (3, 14):
            self.skipTest("Original research artifact runtime is Python 3.14")
        from roof_research.prospective import ARTIFACT, PROOF
        from weekly_learning.store import sha

        proof = json.loads(PROOF.read_text())
        self.assertEqual(sha(ARTIFACT), proof["artifact_sha256"])
        self.assertEqual(len(proof["markets"]), 9)
        self.assertTrue(
            all(
                pd.Timestamp(v["fit_before"]) < pd.Timestamp(proof["fitted_at"])
                for v in proof["markets"].values()
            )
        )


class FinalSafetyTests(unittest.TestCase):
    def test_size_and_echo_flags_can_both_be_true(self):
        response = Response(b"a" * 60 + KEY.encode())
        with self.assertRaises(ApiFailure) as error:
            read_checked(response, KEY, maximum=40)
        self.assertEqual(error.exception.code, "CREDENTIAL_ECHO")
        self.assertTrue(error.exception.metadata["size_exceeded"])
        self.assertTrue(error.exception.metadata["credential_echo"])

    def test_migration_rejects_nonquiescent_legacy_collector(self):
        state = cleared()
        state["calls"] = [NOW.isoformat()]
        digest = hashlib.sha256(json.dumps(state, sort_keys=True).encode()).hexdigest()
        with self.assertRaisesRegex(Unavailable, "Quiesce"):
            migration_proposal(state, expected_sha256=digest, now=NOW)

    def test_repeated_genuine_quote_does_not_create_new_freeze(self):
        journal = Mock()
        journal.read.return_value = (
            {
                "events": [
                    {
                        "kind": "freeze",
                        "payload": {"records": [{"quote_id": "already"}]},
                    }
                ]
            },
            "v",
        )
        result = freeze_verified(
            journal,
            [
                {
                    "quote_id": "already",
                    "provider_response_sha256": "proof",
                    "settlement_source": "synthetic",
                }
            ],
            "release",
            "sha",
            NOW,
            retention_terms_ack=True,
        )
        self.assertEqual(result["new_selections"], 0)
        journal.write.assert_not_called()


class CorruptLedgerTests(unittest.TestCase):
    def test_corrupt_v2_reservations_and_duplicate_attempts_fail_closed(self):
        from sgo_research.sustainable_budget import validate_accounting

        s = initial_extension(cleared())
        s["accounting_v2"]["attempts"] = [
            {"id": "one", "objects": -1, "at": NOW.isoformat(), "path": "/events"}
        ]
        with self.assertRaises(Unavailable):
            validate_accounting(s)
        s["accounting_v2"]["attempts"] = [
            {"id": "one", "objects": 1, "at": NOW.isoformat(), "path": "/events"}
        ] * 2
        with self.assertRaises(Unavailable):
            validate_accounting(s)


class SlateCoverageOrderingTests(unittest.TestCase):
    def test_round_robin_covers_games_before_repeating_a_fixture(self):
        from sgo_research.optional_cycle import round_robin_tasks

        specs = [
            {
                "eventID": str(i),
                "game_id": "synthetic" + str(i),
                "kickoff": (NOW + timedelta(hours=4)).isoformat(),
                "players": {str(p): {} for p in range(12)},
            }
            for i in range(3)
        ]
        tasks = round_robin_tasks(
            specs, {str(i): [str(p) for p in range(12)] for i in range(3)}, ["fanduel"]
        )
        self.assertEqual(
            [s["eventID"] for s, p, b in tasks], ["0", "1", "2", "0", "1", "2"]
        )
        self.assertTrue(all(len(p) == 6 for s, p, b in tasks))

    def test_disabled_slate_window_does_not_poll_or_access_journal(self):
        from sgo_research.optional_cycle import run_window

        collector, journal = Mock(), Mock()
        result = run_window(
            {"enabled": False},
            collector,
            [],
            None,
            None,
            None,
            None,
            journal,
            lambda: NOW,
        )
        self.assertEqual(result["provider_calls"], 0)
        collector.transport.quota.wait_seconds.assert_not_called()


class PublishedForecastContinuityTests(unittest.TestCase):
    def test_slate_quota_failure_preserves_already_published_model(self):
        from sgo_research.optional_cycle import run_window

        collector = Mock()
        collector.transport.quota.wait_seconds.side_effect = Unavailable("halt")
        spec = {
            "game_id": "synthetic",
            "kickoff": (NOW + timedelta(hours=4)).isoformat(),
        }
        result = run_window(
            {"enabled": True},
            collector,
            [(spec, ["player"], ["fanduel"])],
            None,
            None,
            None,
            None,
            Mock(),
            lambda: NOW,
        )
        self.assertTrue(result["model_forecasts_preserved"])
        self.assertEqual(result["completed_tasks"], 0)
        collector.prices.assert_not_called()


class FixtureDriftTests(unittest.TestCase):
    def test_matching_id_does_not_allow_price_fixture_team_drift(self):
        from sgo_research.sustainable_collection import Collector
        from tests import test_sgo_research as f

        event = f.event()
        event["eventID"] = "synthetic-event"
        spec = {
            "eventID": "synthetic-event",
            "game_id": f.GID,
            "kickoff": f.KICK.isoformat(),
            "catalogue_at": f.NOW.isoformat(),
            "players": event["players"],
        }
        event["teams"]["home"]["names"]["short"] = "BUF"
        transport = Mock()
        transport.request.side_effect = [
            (f.usage(), {}),
            ({"data": [event]}, {"raw_sha256": "synthetic"}),
        ]
        with self.assertRaisesRegex(Unavailable, "fixture teams"):
            Collector(transport, clock=lambda: f.NOW, terms_ack=True).prices(
                spec, ["SYNTH_PLAYER_1_NFL"], ["williamhill"]
            )
