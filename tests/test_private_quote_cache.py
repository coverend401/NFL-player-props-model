"""No live provider/storage requests; private snapshots are never selections."""

import base64
import copy
import json
import unittest
from datetime import timedelta

from sgo_research.contracts import Unavailable
from sgo_research.quote_cache import INDEX, QuoteCache, encoded, latest_scopes
from tests import test_sgo_research as f


def snapshot():
    s = f.snapshot()
    s["request_scope"] = {
        "leagueID": "NFL",
        "eventIDs": "synthetic_event",
        "playerID": "SYNTH_PLAYER_1_NFL",
        "bookmakerID": "williamhill",
        "oddID": "rushing_yards-SYNTH_PLAYER_1_NFL-game-ou-over",
        "includeAltLines": "false",
    }
    return s


class Journal:
    repository = "coverend401/nfl-props-research-selections"

    def __init__(self):
        self.files, self.version, self.conflict = {}, 0, False

    def call(self, method, suffix="", payload=None):
        if not suffix:
            return {"private": True, "full_name": self.repository}
        if method == "GET":
            return copy.deepcopy(self.files.get(suffix))
        current = self.files.get(suffix)
        if self.conflict or payload.get("sha") != (current["sha"] if current else None):
            raise Unavailable("concurrent update")
        self.version += 1
        self.files[suffix] = {
            "sha": str(self.version),
            "size": len(base64.b64decode(payload["content"])),
            "encoding": "base64",
            "content": payload["content"],
        }


class PrivateQuoteTests(unittest.TestCase):
    def test_private_cas_readback_separate_from_journal(self):
        j = Journal()
        cache = QuoteCache(j)
        receipt = cache.save_snapshot(snapshot(), f.GID, f.RID)
        self.assertEqual(receipt["status"], "private_cache_verified")
        self.assertEqual(len(cache.snapshots()), 1)
        self.assertTrue(all(k.startswith("/contents/research-odds/") for k in j.files))

    def test_changed_line_and_withdrawal_do_not_revive_old_quotes(self):
        old = snapshot()
        new = copy.deepcopy(old)
        new["retrieved_at"] = (f.NOW + timedelta(seconds=10)).isoformat()
        # An empty provider response for the same complete requested scope
        # withdraws that scope even if an earlier response had both sides.
        new["events"] = []
        values = latest_scopes([old, new])
        old_yards = [
            o
            for e in values[1]["events"]
            for o in e["odds"].values()
            if o["statID"] == "rushing_yards"
        ]
        self.assertEqual(old_yards, [])

    def test_conflict_and_hash_mismatch_fail_closed(self):
        j = Journal()
        cache = QuoteCache(j)
        cache.save_snapshot(snapshot(), f.GID, f.RID)
        j.conflict = True
        with self.assertRaises(Unavailable):
            cache.save_snapshot(snapshot(), f.GID, f.RID)
        j.conflict = False
        body = j.files["/contents/" + INDEX]
        value = json.loads(base64.b64decode(body["content"]))
        next(iter(value["batches"].values()))["sha256"] = "0" * 64
        body["content"] = base64.b64encode(encoded(value)).decode()
        with self.assertRaisesRegex(Unavailable, "integrity"):
            cache.snapshots()

    def test_unknown_rules_show_quotes_without_selection_or_ev_claim(self):
        from sgo_research.quote_ui import table

        rows, _ = table([snapshot()], f.slate(), f.REL, f.NOW)
        self.assertTrue(rows)
        self.assertTrue(
            all(not r["selection_eligible"] and r["estimated_EV"] is None for r in rows)
        )
        self.assertTrue(
            all("settlement_rules_unverified" in r["research_status"] for r in rows)
        )

    def test_non_authenticated_snapshot_rejected(self):
        s = snapshot()
        s["authenticated_response"] = False
        with self.assertRaises(Unavailable):
            QuoteCache(Journal()).save_snapshot(s, f.GID, f.RID)

    def test_request_priority_covers_both_starting_workloads_not_provider_order(self):
        import pandas as pd

        from sgo_research.automated import ordered_players

        rows = []
        players = {}
        for team in ["PIT", "CIN"]:
            for pos, work in [("QB", 30), ("RB", 15), ("WR", 8)]:
                pid = team + pos
                players[pid] = {"name": pid}
                rows.append(
                    {
                        "player": pid,
                        "player_id": pid,
                        "team": team,
                        "position": pos,
                        "recent_opportunities": work,
                    }
                )
        players = {"unused_reserve": {"name": "Unused Reserve"}, **players}
        result = ordered_players({"players": players}, pd.DataFrame(rows))
        self.assertEqual(set(result[:2]), {"PITQB", "CINQB"})
        self.assertEqual(set(result[2:4]), {"PITRB", "CINRB"})
        self.assertNotIn("unused_reserve", result)

    def test_live_failure_diagnostics_are_exact_and_secret_safe(self):
        from sgo_research.automated import safe_code
        from sgo_research.secure_transport import ApiFailure

        self.assertEqual(
            safe_code(Unavailable("CAS readback failed; no provider call")),
            "QUOTA_READBACK_MISMATCH",
        )
        self.assertEqual(
            safe_code(Unavailable("CAS state conflict; no retry")),
            "QUOTA_STATE_CONFLICT",
        )
        self.assertEqual(
            safe_code(ValueError("synthetic confidential body")),
            "OPTIONAL_ODDS_STAGE_FAILED_CLOSED",
        )
        self.assertEqual(
            safe_code(ApiFailure("synthetic confidential body")),
            "OPTIONAL_ODDS_STAGE_FAILED_CLOSED",
        )

    def test_consecutive_quota_claims_use_current_state_without_weakening_cas(self):
        from unittest.mock import Mock, patch

        from sgo_research.automated import claim_window
        from sgo_research.controlled_recovery import state_digest
        from sgo_research.github_quota import GitHubAPI
        from sgo_research.sustainable_budget import AtomicBudget, migration_proposal
        from tests.test_odds_roof_sustainable import cleared

        initial = cleared()
        initial["calls"] = []
        state = migration_proposal(
            initial, expected_sha256=state_digest(initial), now=f.NOW
        )
        original = copy.deepcopy(state["reservations"])
        import hashlib
        from urllib.parse import parse_qs, urlparse

        def blob(value):
            raw = encoded(value)
            return hashlib.sha1(
                b"blob " + str(len(raw)).encode() + b"\0" + raw, usedforsecurity=False
            ).hexdigest()

        initial_state = copy.deepcopy(state)
        history = {}
        writes = [0]
        forced_conflict = [False]

        def request(method, url, **kwargs):
            nonlocal state
            reply = Mock(status_code=200)
            if method == "GET" and "/contents/" not in url:
                reply.json.return_value = {"private": True}
            elif method == "GET":
                ref = parse_qs(urlparse(url).query).get("ref", [None])[0]
                # Branch-tip reads lag even with HTTP revalidation; an immutable
                # acknowledged commit remains independently readable.
                observed = history[ref] if ref else initial_state
                reply.json.return_value = {
                    "content": base64.b64encode(encoded(observed)).decode(),
                    "sha": blob(observed),
                }
            else:
                body = kwargs["json"]
                if forced_conflict[0] or body["sha"] != blob(state):
                    reply.status_code = 409
                else:
                    state = json.loads(base64.b64decode(body["content"]))
                    writes[0] += 1
                    commit = f"{writes[0]:040x}"
                    history[commit] = copy.deepcopy(state)
                    reply.json.return_value = {
                        "content": {"sha": blob(state)},
                        "commit": {"sha": commit},
                    }
            return reply

        budget = AtomicBudget(
            "coverend401/nfl-props-research-quota", GitHubAPI("synthetic-test-token")
        )
        with patch("requests.request", side_effect=request):
            for i in range(3):
                self.assertTrue(claim_window(budget, "synthetic-" + str(i), f.NOW))
            self.assertEqual(state["reservations"], original)
            self.assertEqual(len(state["collection_windows"]), 3)
            state["collection_windows"]["foreign-update"] = {
                "claimed_at": f.NOW.isoformat()
            }
            with self.assertRaises(Unavailable):
                claim_window(budget, "synthetic-conflict", f.NOW)
            self.assertNotIn("synthetic-conflict", state["collection_windows"])

    def test_quota_write_requires_independent_content_and_commit_provenance(self):
        from unittest.mock import Mock, patch

        from sgo_research.diagnostics import CollectionBlocked
        from sgo_research.github_quota import GitHubAPI

        api = GitHubAPI("synthetic-token")
        api.commit_scoped_reads = True
        reply = Mock(status_code=201)
        reply.json.return_value = {
            "content": {"sha": "0" * 40},
            "commit": {"sha": "1" * 40},
        }
        with (
            patch("requests.request", return_value=reply),
            self.assertRaises(CollectionBlocked) as caught,
        ):
            api(
                "PUT",
                "repos/coverend401/nfl-props-research-quota/contents/quota.json",
                {"content": base64.b64encode(b"{}").decode(), "sha": "2" * 40},
            )
        self.assertEqual(caught.exception.code, "QUOTA_WRITE_PROVENANCE")
        self.assertEqual(api._written_commits, {})
