"""Optional foreground bookmaker window; no registration, retries or promotion.

The existing research publication completes independently before this hook. It
requires separately approved code/policy, quota-v2 admission and documented book
settlement rules. The diagnostic exception can never authorise this entrypoint.
"""

import copy
import json
import os
from datetime import UTC, datetime, timedelta
from pathlib import Path

from .contracts import Unavailable, name_key, utc
from .sustainable_budget import AtomicBudget

ROOT = Path(__file__).resolve().parents[1]
POLICY = ROOT / "sgo_research/collection_policy.json"


def claim_window(budget, identity, now):
    before, version = budget.read()
    if before.get("halt") or before.get("mode") != budget.MODE:
        raise Unavailable(
            "Routine quota admission missing; diagnostic permits do not apply"
        )
    old = before.get("collection_windows", {})
    if identity in old:
        return False
    desired = copy.deepcopy(before)
    desired.setdefault("collection_windows", {})[identity] = {
        "claimed_at": utc(now).isoformat(),
        "status": "claimed_no_automatic_retry",
    }
    budget.commit(before, desired, version)
    return True


def ordered_players(spec, forecasts):
    """Documented eligible identities; cover starting workloads before reserves.

    This changes request ordering only, never forecasts or selection ranking.
    """
    own = forecasts.drop_duplicates("player_id").copy()
    own["name_key"] = own.player.map(name_key)
    # Repeated markets may carry different opportunity counts: use the largest
    # observed pregame workload for request prioritisation, never future stats.
    workload = forecasts.groupby("player_id").recent_opportunities.max()
    own["workload"] = own.player_id.map(workload).fillna(0)
    own = own.sort_values(["workload", "player_id"], ascending=[False, True])
    ordered = []
    for positions in [("QB",), ("RB",), ("WR", "TE")]:
        for team in sorted(own.team.unique()):
            rows = own[own.team.eq(team) & own.position.isin(positions)]
            if not rows.empty:
                ordered.append(rows.iloc[0].name_key)
    ordered += list(own.name_key)
    names = {}
    for pid, player in spec["players"].items():
        name = name_key(
            player.get("name")
            or " ".join(filter(None, [player.get("firstName"), player.get("lastName")]))
        )
        names.setdefault(name, []).append(pid)
    return list(
        dict.fromkeys(
            names[name][0] for name in ordered if len(names.get(name, [])) == 1
        )
    )


def run(*, now=None, policy=None, preview=False, progress=None):
    progress = progress if progress is not None else {}
    progress["stage"] = "configuration"
    policy = policy or json.loads(POLICY.read_text())
    if policy.get("enabled") is not True:
        return {
            "status": "disabled",
            "provider_calls": 0,
            "model_forecasts_preserved": True,
        }
    # Every enabled failure is contained by the CLI; no model pointer is changed.
    if os.environ.get("SGO_AUTOMATIC_COLLECTION_APPROVED") != "1":
        raise Unavailable("Automatic collection approval not configured")
    required = (
        "SPORTSGAMEODDS_API_KEY",
        "SGO_GITHUB_QUOTA_TOKEN",
        "NFL_SELECTION_GITHUB_TOKEN",
        "NFL_SELECTION_GITHUB_REPOSITORY",
    )
    if any(not os.environ.get(k) for k in required):
        raise Unavailable("Required protected research credentials unavailable")
    if os.environ.get("SGO_PRIVATE_CACHE_TERMS_ACK") != "1":
        raise Unavailable("Provider private retention terms acknowledgement missing")
    # Empty by default. Never fabricate a universal player-prop settlement rule.
    rules_path = ROOT / "sgo_research/settlement_rules.json"
    entries = json.loads(rules_path.read_text())["verified_rules"]
    # Genuine reference prices may be collected without selection eligibility.
    # The unchanged admission bridge still rejects every unverified rule.
    rules = {}
    from urllib.parse import urlparse

    hosts = {
        "fanduel": {"www.fanduel.com", "support.fanduel.com"},
        "draftkings": {"sportsbook.draftkings.com", "help.draftkings.com"},
        "betmgm": {"www.betmgm.com", "sports.betmgm.com"},
    }
    for r in entries:
        url = urlparse(r["source"])
        if (
            url.scheme != "https"
            or url.hostname not in hosts.get(r["bookmaker"], set())
            or not r.get("source_sha256")
            or len(r["source_sha256"]) != 64
            or not r.get("reviewed_at")
        ):
            raise Unavailable("Unverified settlement source provenance")
        rules[(r["bookmaker"], r["market"])] = r
    import tempfile

    import pandas as pd

    from research_platform.weekly_serving import selected
    from scripts.build_slate import MARKETS
    from selection_learning.store import GitHubJournal

    from .github_quota import GitHubAPI
    from .optional_cycle import round_robin_tasks, run_window
    from .secure_transport import Transport
    from .store import Store
    from .sustainable_collection import Collector, discover, fixture_spec

    clock = now or (lambda: datetime.now(UTC))
    progress["stage"] = "certified_serving_admission"
    forecasts, _fixtures, release = selected()
    # Only the current certified serving frame supplies allowed identities.
    from research_platform.enhanced_engine import eligible_rows

    forecasts = eligible_rows(forecasts, clock())
    windows = []
    for g, kickoff in release["game_kickoffs"].items():
        minutes = (utc(kickoff) - clock()).total_seconds() / 60
        if 60 < minutes and (preview or minutes <= 180) and g in set(forecasts.game_id):
            bucket = (
                "180-120" if minutes > 120 else "120-90" if minutes > 90 else "90-60"
            )
            if preview:
                bucket = "owner-preview-" + clock().date().isoformat()
            windows.append((g, kickoff, bucket))
    if preview:
        # Explicit manual action only: one metadata page, at most eight fixtures
        # and one player batch each. No automatic pagination or retries.
        windows = sorted(windows, key=lambda x: (x[1], x[0]))[:8]
    if not windows:
        return {
            "status": "outside_collection_window",
            "provider_calls": 0,
            "model_forecasts_preserved": True,
        }
    budget = AtomicBudget(
        "coverend401/nfl-props-research-quota",
        GitHubAPI(os.environ["SGO_GITHUB_QUOTA_TOKEN"]),
    )
    # Stable per-fixture windows survive data-only release ID changes.
    pending = []
    for g, k, bucket in windows:
        progress.update(stage="quota_window_claim", fixture=g)
        if claim_window(budget, g + ":" + bucket, clock()):
            pending.append((g, k, bucket))
    windows = pending
    if not windows:
        return {
            "status": "window_already_claimed",
            "provider_calls": 0,
            "model_forecasts_preserved": True,
        }
    progress.pop("fixture", None)
    release_id = release["release_id"]
    pointer = json.loads(
        (ROOT / "weekly_learning_state/selected_research.json").read_text()
    )
    if pointer["release_id"] != release_id:
        raise Unavailable("Selected release identity changed")
    release = {**release, "manifest_sha256": pointer["manifest_sha256"]}
    directory = ROOT / pointer["path"]
    slate = pd.read_parquet(directory / "slate.parquet")
    week = release["fixture_slate"]
    journal = GitHubJournal(
        os.environ["NFL_SELECTION_GITHUB_REPOSITORY"],
        os.environ["NFL_SELECTION_GITHUB_TOKEN"],
        week=f"{week['season']}-{week['week']:02d}",
    )
    progress["stage"] = "private_selection_storage_read"
    journal.read()  # Prove private storage before consuming provider objects.
    collector = Collector(
        Transport(os.environ["SPORTSGAMEODDS_API_KEY"], budget, clock=clock),
        clock=clock,
        terms_ack=True,
        cache=Store(
            Path(tempfile.gettempdir()) / "nfl-sgo-v2-cache.sqlite", persistent=False
        ),
    )
    from .market import US_BOOKS
    from .quote_cache import QuoteCache

    collector.quote_archive = QuoteCache(journal)
    books = sorted(
        set(US_BOOKS)
        | {r["bookmaker"] for r in entries}
        | ({"williamhill", "unibet"} if preview else set())
    )
    times = [utc(k) for _, k, _ in windows]
    progress["stage"] = "bounded_metadata_discovery"
    catalogue = discover(
        collector,
        (min(times) - timedelta(seconds=1)).isoformat(),
        (max(times) + timedelta(seconds=1)).isoformat(),
        books,
        maximum_pages=1,
        page_limit=min(8, len(windows)),
    )
    specs, players = [], {}
    for event in catalogue["events"]:
        spec = fixture_spec(event, release, catalogue["retrieved_at"])
        if spec["game_id"] not in {g for g, k, b in windows}:
            continue
        own = forecasts[forecasts.game_id.eq(spec["game_id"])]
        selected_players = ordered_players(spec, own)
        specs.append(spec)
        players[spec["eventID"]] = selected_players
    tasks = round_robin_tasks(
        specs,
        players,
        books,
        max_batches=1
        if preview
        else min(3, int(policy.get("normal_batches_per_fixture", 2))),
    )
    # Separate independent Stage1A pricing inputs from enhanced selection inputs.
    assert set(forecasts.market) <= set(MARKETS)
    progress["stage"] = "bounded_price_collection"
    result = run_window(
        {**policy, "retention_terms_ack": True},
        collector,
        tasks,
        slate,
        release,
        forecasts,
        rules,
        journal,
        clock,
    )
    result["metadata_events_returned"] = len(catalogue["events"])
    result["fixtures_matched"] = len(specs)
    result["metadata_partial"] = catalogue["bounded_partial"]
    result["release_id"] = release_id
    if preview and not collector.transport.failed:
        import time

        wait = budget.wait_seconds(clock())
        if wait <= 60:
            while wait > 0:
                part = min(20, wait)
                time.sleep(part)
                wait -= part
            usage = collector.account()
            result["provider_usage"] = usage["limits"]
            result["account_response_proof"] = usage["proof"]
    return result


def safe_code(error):
    # Exact, constant diagnostics only. Never log an arbitrary exception body,
    # response, URL, credential, user identity or partial token.
    from .diagnostics import safe_diagnostic
    from .secure_transport import ApiFailure

    if isinstance(error, ApiFailure) and error.code in {
        "KEY_FORMAT",
        "LOCAL_TRANSPORT_HALTED",
        "ENDPOINT_NOT_APPROVED",
        "CREDENTIAL_ECHO",
        "RESPONSE_SIZE_LIMIT",
        "PROVIDER_NETWORK",
        "PROVIDER_AUTH_INVALID",
        "PROVIDER_AUTH_FORBIDDEN",
        "PROVIDER_RATE_LIMIT",
        "PROVIDER_SUBSCRIPTION_RESTRICTION",
        "PROVIDER_HTTP",
        "PROVIDER_JSON",
        "PROVIDER_ERROR_ENVELOPE",
        "EVENT_BOUND",
    }:
        return error.code
    if getattr(error, "code", None) == "QUOTA_WRITE_PROVENANCE":
        return "QUOTA_WRITE_PROVENANCE"
    code, _ = safe_diagnostic(error)
    if code != "UNKNOWN":
        return code
    return {
        "CAS state conflict; no retry": "QUOTA_STATE_CONFLICT",
        "CAS write conflict; no retry": "QUOTA_WRITE_CONFLICT",
        "CAS readback failed; no provider call": "QUOTA_READBACK_MISMATCH",
        "Required protected research credentials unavailable": "PROTECTED_CREDENTIAL_MISSING",
        "Private selection storage: token rejected": "SELECTION_TOKEN_REJECTED",
        "Private selection storage: permission denied": "SELECTION_PERMISSION_DENIED",
        "Private selection storage: repository unavailable": "SELECTION_REPOSITORY_UNAVAILABLE",
        "Private selection storage network failure; no retry": "SELECTION_NETWORK_UNAVAILABLE",
    }.get(str(error), "OPTIONAL_ODDS_STAGE_FAILED_CLOSED")


def main():
    import argparse

    parser = argparse.ArgumentParser()
    parser.add_argument(
        "--preview",
        action="store_true",
        help="Owner-authorised bounded foreground collection, still before T-60",
    )
    parser.add_argument("--report", type=Path)
    args = parser.parse_args()
    progress = {}
    try:
        result = run(preview=args.preview, progress=progress)
    except (Unavailable, ValueError, OSError, KeyError, TypeError) as error:
        result = {
            "status": "blocked",
            "code": safe_code(error),
            **progress,
            "model_forecasts_preserved": True,
        }
    # No quotes, names, secrets, provider body or arbitrary exception string.
    safe = json.dumps(result, sort_keys=True)
    if args.report is not None:
        args.report.write_text(safe + "\n")
    print(safe)


if __name__ == "__main__":
    main()
