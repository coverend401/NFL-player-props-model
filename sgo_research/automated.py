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


def run(*, now=None, policy=None):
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
    if not entries:
        raise Unavailable("No verified bookmaker-specific settlement rules")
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
    forecasts, _fixtures, release = selected()
    # Only the current certified serving frame supplies allowed identities.
    from research_platform.enhanced_engine import eligible_rows

    forecasts = eligible_rows(forecasts, clock())
    windows = []
    for g, kickoff in release["game_kickoffs"].items():
        minutes = (utc(kickoff) - clock()).total_seconds() / 60
        if 60 < minutes <= 180 and g in set(forecasts.game_id):
            bucket = (
                "180-120" if minutes > 120 else "120-90" if minutes > 90 else "90-60"
            )
            windows.append((g, kickoff, bucket))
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
    windows = [
        (g, k, bucket)
        for g, k, bucket in windows
        if claim_window(budget, g + ":" + bucket, clock())
    ]
    if not windows:
        return {
            "status": "window_already_claimed",
            "provider_calls": 0,
            "model_forecasts_preserved": True,
        }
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
    journal.read()  # Prove private storage before consuming provider objects.
    collector = Collector(
        Transport(os.environ["SPORTSGAMEODDS_API_KEY"], budget, clock=clock),
        clock=clock,
        terms_ack=True,
        cache=Store(
            Path(tempfile.gettempdir()) / "nfl-sgo-v2-cache.sqlite", persistent=False
        ),
    )
    books = sorted({r["bookmaker"] for r in entries})
    times = [utc(k) for _, k, _ in windows]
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
        eligible_names = set(own.player.map(name_key))
        selected_players = [
            pid
            for pid, p in spec["players"].items()
            if name_key(
                p.get("name")
                or " ".join(filter(None, [p.get("firstName"), p.get("lastName")]))
            )
            in eligible_names
        ]
        specs.append(spec)
        players[spec["eventID"]] = selected_players
    tasks = round_robin_tasks(
        specs,
        players,
        books,
        max_batches=min(3, int(policy.get("normal_batches_per_fixture", 2))),
    )
    # Separate independent Stage1A pricing inputs from enhanced selection inputs.
    assert set(forecasts.market) <= set(MARKETS)
    return run_window(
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


def main():
    try:
        result = run()
    except (Unavailable, ValueError, OSError, KeyError, TypeError):
        result = {
            "status": "blocked",
            "code": "OPTIONAL_ODDS_STAGE_FAILED_CLOSED",
            "model_forecasts_preserved": True,
        }
    # No quotes, names, secrets, provider body or arbitrary exception string.
    print(json.dumps(result, sort_keys=True))


if __name__ == "__main__":
    main()
