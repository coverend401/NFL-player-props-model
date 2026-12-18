"""Synthetic CAS and provider fixtures only. Never exercises live credentials."""

import copy
import unittest
from datetime import timedelta
from unittest.mock import Mock

from sgo_research.contracts import Unavailable
from sgo_research.controlled_recovery import ControlledBudget, state_digest
from sgo_research.secure_transport import ApiFailure, Transport
from tests import test_sunday_recovery as fixtures
from tests.test_odds_roof_sustainable import KEY, NOW, Response, limits


class ControlledRecoveryTests(unittest.TestCase):
    def setup_budget(self):
        _, api, _before = fixtures.RecoveryTests().setup_store()
        api.state["calls"] = []
        budget = ControlledBudget(
            "coverend401/nfl-props-research-quota",
            api,
            diagnostic_id="synthetic-test",
            clock=lambda: NOW,
        )
        original = copy.deepcopy(api.state)
        budget.grant(expected_sha="1", expected_digest=state_digest(original))
        return budget, api, original

    def test_grant_preserves_halt_and_all_historical_fields(self):
        budget, api, original = self.setup_budget()
        self.assertEqual({k: api.state[k] for k in original}, original)
        with self.assertRaises(Unavailable):
            budget.grant(
                expected_sha=str(api.version), expected_digest=state_digest(api.state)
            )
        budget.before_http("/account/usage", 1, NOW)
        budget.complete_attempt("accepted")
        budget.observe(limits(), NOW)
        budget.before_http("/events", 1, NOW)
        budget.complete_attempt("accepted")
        self.assertEqual(api.state["reservations"], original["reservations"])
        self.assertEqual(api.state["reserved_objects"], 81)
        self.assertEqual(api.state["halt"], "manual_review_required")
        budget.close()
        with self.assertRaises(Unavailable):
            budget.before_http("/account/usage", 1, NOW)

    def test_expiry_scope_cas_and_rolling_limit(self):
        budget, _api, _ = self.setup_budget()
        with self.assertRaises(Unavailable):
            budget.before_http("/events", 1, NOW)
        for _ in range(6):
            budget.before_http("/account/usage", 1, NOW)
            budget.complete_attempt("accepted")
        with self.assertRaisesRegex(Unavailable, "Six request"):
            budget.before_http("/account/usage", 1, NOW)
        budget.clock = lambda: NOW + timedelta(hours=1)
        with self.assertRaises(Unavailable):
            budget.before_http("/account/usage", 1, budget.clock())
        other, api2, _ = self.setup_budget()
        api2.conflict = 1
        with self.assertRaises(Unavailable):
            other.before_http("/account/usage", 1, NOW)
        self.assertEqual(api2.state.get("accounting_v2", {}).get("attempts", []), [])

    def test_echo_terminates_and_oversize_does_not_resolve_old_incident(self):
        budget, api, _ = self.setup_budget()
        with self.assertRaises(ApiFailure) as error:
            Transport(
                KEY,
                budget,
                get=Mock(return_value=Response({"echo": KEY})),
                clock=lambda: NOW,
            ).request("/account/usage")
        self.assertEqual(error.exception.code, "CREDENTIAL_ECHO")
        self.assertEqual(api.state["controlled_diagnostic"]["status"], "terminated")
        with self.assertRaises(Unavailable):
            budget.before_http("/account/usage", 1, NOW)
        budget, api, _ = self.setup_budget()
        from unittest.mock import patch

        with (
            patch(
                "sgo_research.secure_transport.read_checked",
                side_effect=ApiFailure(
                    "RESPONSE_SIZE_LIMIT", {"credential_echo": None}
                ),
            ),
            self.assertRaises(ApiFailure),
        ):
            Transport(
                KEY, budget, get=Mock(return_value=Response({})), clock=lambda: NOW
            ).request("/account/usage")
        self.assertEqual(api.state["controlled_diagnostic"]["status"], "active")
        self.assertEqual(api.state["halt"], "manual_review_required")
        self.assertFalse(
            api.state["controlled_diagnostic"]["original_incident_resolved"]
        )
        self.assertEqual(
            api.state["accounting_v2"]["attempts"][0]["status"],
            "response_size_limit_reservation_retained",
        )


class ProviderContractTests(unittest.TestCase):
    def test_exact_event_cursor_does_not_trigger_followup_or_hide_prices(self):
        from sgo_research.sustainable_collection import Collector
        from tests import test_sgo_research as f

        event = f.event()
        event["eventID"] = "synthetic-event"
        event["odds"] = {
            k: v for k, v in event["odds"].items() if v["statID"] == "receiving_yards"
        }
        for odd in event["odds"].values():
            for quote in odd["byBookmaker"].values():
                quote.pop("isMainLine", None)
        transport = Mock()
        transport.request.side_effect = [
            (f.usage(), {}),
            (
                {"data": [event], "nextCursor": "synthetic-cursor"},
                {"raw_sha256": "synthetic"},
            ),
        ]
        spec = {
            "eventID": "synthetic-event",
            "game_id": f.GID,
            "kickoff": f.KICK.isoformat(),
            "catalogue_at": f.NOW.isoformat(),
            "players": event["players"],
        }
        snapshot = Collector(transport, clock=lambda: f.NOW, terms_ack=True).prices(
            spec, ["SYNTH_PLAYER_1_NFL"], ["williamhill"], stats=["receiving_yards"]
        )
        self.assertTrue(snapshot["bounded_partial"])
        self.assertFalse(snapshot["pagination_followed"])
        self.assertEqual(transport.request.call_count, 2)
        from sgo_research.analysis import comparisons

        rows, _ = comparisons(
            snapshot,
            f.slate(),
            {"release_id": f.RID, "game_kickoffs": {f.GID: f.KICK.isoformat()}},
            f.NOW,
        )
        self.assertTrue(rows)
        self.assertTrue(
            all("main_line_unverified" not in r["comparison_status"] for r in rows)
        )

    def test_explicit_alternate_is_not_accepted_as_primary(self):
        from sgo_research.analysis import comparisons
        from tests import test_sgo_research as f

        snap = {
            "events": [f.event()],
            "retrieved_at": f.NOW.isoformat(),
            "authenticated_response": True,
            "request_scope": {"includeAltLines": "false"},
        }
        for odd in snap["events"][0]["odds"].values():
            for quote in odd["byBookmaker"].values():
                quote["isMainLine"] = False
        rows, _ = comparisons(
            snap,
            f.slate(),
            {"release_id": f.RID, "game_kickoffs": {f.GID: f.KICK.isoformat()}},
            f.NOW,
        )
        self.assertTrue(
            all("main_line_unverified" in r["comparison_status"] for r in rows)
        )


class AutomationSafetyTests(unittest.TestCase):
    def test_disabled_automation_does_not_resolve_release_or_touch_network(self):
        from unittest.mock import patch

        from sgo_research.automated import run

        with patch("requests.get") as get, patch("requests.request") as request:
            r = run(policy={"enabled": False})
        self.assertEqual(r["provider_calls"], 0)
        get.assert_not_called()
        request.assert_not_called()

    def test_active_diagnostic_cannot_authorise_routine_collection(self):
        from sgo_research.automated import claim_window

        budget, api, _ = ControlledRecoveryTests().setup_budget()
        with self.assertRaises(Unavailable):
            claim_window(budget, "synthetic-fixture:180-120", NOW)
        self.assertNotIn("collection_windows", api.state)

    def test_durable_window_claim_cas_is_idempotent_and_conflict_safe(self):
        from sgo_research.automated import claim_window
        from sgo_research.sustainable_budget import AtomicBudget, migration_proposal
        from tests.test_odds_roof_sustainable import cleared
        from tests.test_sgo_private_quota import API

        api = API()
        api.state = cleared()
        api.state["calls"] = []
        api.state = migration_proposal(
            api.state, expected_sha256=state_digest(api.state), now=NOW
        )
        budget = AtomicBudget("coverend401/nfl-props-research-quota", api)
        self.assertTrue(claim_window(budget, "synthetic-fixture:180-120", NOW))
        self.assertFalse(claim_window(budget, "synthetic-fixture:180-120", NOW))
        api.conflict = 1
        with self.assertRaises(Unavailable):
            claim_window(budget, "different-fixture:180-120", NOW)
        self.assertNotIn("different-fixture:180-120", api.state["collection_windows"])

    def test_empty_rules_allow_reference_mode_but_not_outside_window(self):
        from unittest.mock import patch

        from sgo_research.automated import run

        env = {
            k: "synthetic-value"
            for k in (
                "SPORTSGAMEODDS_API_KEY",
                "SGO_GITHUB_QUOTA_TOKEN",
                "NFL_SELECTION_GITHUB_TOKEN",
                "NFL_SELECTION_GITHUB_REPOSITORY",
            )
        }
        env.update(
            SGO_AUTOMATIC_COLLECTION_APPROVED="1", SGO_PRIVATE_CACHE_TERMS_ACK="1"
        )
        with (
            patch.dict("os.environ", env),
            patch("requests.request") as request,
            patch(
                "research_platform.weekly_serving.selected",
                return_value=(
                    __import__("pandas").DataFrame(),
                    None,
                    {"game_kickoffs": {}},
                ),
            ),
            patch(
                "research_platform.enhanced_engine.eligible_rows",
                return_value=__import__("pandas").DataFrame(),
            ),
        ):
            result = run(policy={"enabled": True})
        self.assertEqual(result["status"], "outside_collection_window")
        request.assert_not_called()

    def test_request_and_object_ceiling_cannot_be_renewed(self):
        budget, api, _ = ControlledRecoveryTests().setup_budget()
        at = [NOW]
        budget.clock = lambda: at[0]
        for i in range(12):
            if i == 6:
                at[0] += timedelta(seconds=61)
            budget.before_http("/account/usage", 1, at[0])
            budget.complete_attempt("accepted")
        at[0] += timedelta(seconds=61)
        with self.assertRaisesRegex(Unavailable, "bound"):
            budget.before_http("/account/usage", 1, at[0])
        self.assertEqual(api.state["reserved_objects"], 81)
        self.assertEqual(len(api.state["accounting_v2"]["attempts"]), 12)

    def test_future_routine_cutover_requires_separate_approval_and_exact_cas(self):
        from sgo_research.sustainable_budget import AtomicBudget

        budget, api, original = ControlledRecoveryTests().setup_budget()
        budget.before_http("/account/usage", 1, NOW)
        budget.complete_attempt("accepted")
        budget.observe(limits(), NOW)
        budget.close()
        budget.clock = lambda: NOW + timedelta(seconds=61)
        args = {
            "expected_sha": str(api.version),
            "expected_digest": state_digest(api.state),
            "diagnostic_receipt_sha256": "a" * 64,
        }
        with self.assertRaises(Unavailable):
            budget.approved_routine_cutover(**args)
        self.assertEqual(api.state["halt"], "manual_review_required")
        budget.approved_routine_cutover(**args, owner_approved=True)
        self.assertEqual(api.state["mode"], AtomicBudget.MODE)
        self.assertIsNone(api.state["halt"])
        self.assertEqual(api.state["reservations"], original["reservations"])
        self.assertFalse(
            api.state["routine_existing_key_review"]["original_incident_resolved"]
        )

    def test_unrequested_bookmaker_is_not_silently_admitted(self):
        from sgo_research.sustainable_collection import Collector
        from tests import test_sgo_research as f

        event = f.event()
        spec = {
            "eventID": event["eventID"],
            "game_id": f.GID,
            "kickoff": f.KICK.isoformat(),
            "catalogue_at": f.NOW.isoformat(),
            "players": event["players"],
        }
        transport = Mock()
        transport.request.side_effect = [
            (f.usage(), {}),
            ({"data": [event]}, {"raw_sha256": "synthetic"}),
        ]
        with self.assertRaisesRegex(Unavailable, "bookmaker filter"):
            Collector(transport, clock=lambda: f.NOW, terms_ack=True).prices(
                spec, ["SYNTH_PLAYER_1_NFL"], ["fanduel"]
            )

    def test_stateless_schedule_does_not_understate_catalogue_cost(self):
        from sgo_research.sustainable_budget import scheduled_projection

        self.assertEqual(scheduled_projection()["reserved_objects"], 870)
        self.assertEqual(
            scheduled_projection(windows=3, batches=3)["reserved_objects"], 1785
        )
        self.assertEqual(
            scheduled_projection(windows=3, batches=3, kickoff_groups=16)[
                "reserved_objects"
            ],
            1920,
        )

    def test_one_fixture_discovery_reserves_one_not_eight_objects(self):
        from sgo_research.sustainable_collection import discover
        from tests import test_sgo_research as f

        collector = Mock()
        collector.clock.return_value = f.NOW
        collector.transport.request.return_value = (
            {"data": [f.event()], "nextCursor": "synthetic-next"},
            {"raw_sha256": "synthetic"},
        )
        result = discover(
            collector,
            f.NOW.isoformat(),
            f.KICK.isoformat(),
            ["fanduel"],
            maximum_pages=1,
            page_limit=1,
        )
        self.assertTrue(result["bounded_partial"])
        self.assertEqual(collector.transport.request.call_count, 1)
        self.assertEqual(collector.transport.request.call_args.kwargs["objects"], 1)
        self.assertEqual(collector.transport.request.call_args.args[1]["limit"], 1)
