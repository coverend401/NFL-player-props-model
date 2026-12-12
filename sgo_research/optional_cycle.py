"""Approved future hook after model publication. Disabled policy performs no I/O."""

from .contracts import Unavailable
from .prospective_learning import freeze_verified
from .sustainable_collection import admitted_propositions


def run(
    policy,
    collector,
    tasks,
    slate,
    release,
    forecasts,
    rules,
    journal,
    now,
    *,
    max_tasks=3,
):
    """One foreground unit; pacing/remaining units belong to approved scheduling.

    At most three fresh account+price pairs fit six calls/minute. No retry or
    background polling. Already published model-only forecasts are independent.
    """
    if policy.get("enabled") is not True:
        return {
            "status": "disabled",
            "provider_calls": 0,
            "model_forecasts_preserved": True,
        }
    if not 1 <= max_tasks <= 3 or len(tasks) > max_tasks:
        raise ValueError("At most three collection tasks per foreground unit")
    completed = []
    for spec, players, books in tasks:
        try:
            snapshot = collector.prices(spec, players, books)
            archive = vars(collector).get("quote_archive")
            cache_receipt = (
                archive.save_snapshot(snapshot, spec["game_id"], release["release_id"])
                if archive is not None
                else {"status": "not_configured"}
            )
            from .analysis import normalise

            quote_rows, _ = normalise(snapshot)
            records, issues = admitted_propositions(
                snapshot, slate, release, forecasts, now(), rules=rules
            )
            if records:
                receipt = freeze_verified(
                    journal,
                    records,
                    release["release_id"],
                    release["manifest_sha256"],
                    now(),
                    retention_terms_ack=policy.get("retention_terms_ack") is True,
                )
            else:
                receipt = {"status": "no_admitted_propositions", "new_selections": 0}
            completed.append(
                {
                    "fixture": spec["game_id"],
                    "status": "collected",
                    "recording": receipt,
                    "quote_cache": cache_receipt,
                    "quote_sides": len(quote_rows),
                    "bookmakers": sorted({r["bookmaker"] for r in quote_rows}),
                    "markets": sorted({r["model_market"] for r in quote_rows}),
                    "response_security": snapshot.get("response_security", {}),
                    "unmatched_or_restricted": len(issues),
                }
            )
        except (Unavailable, ValueError, OSError, KeyError, TypeError) as error:
            from .automated import safe_code

            completed.append(
                {
                    "fixture": spec.get("game_id"),
                    "status": "blocked",
                    "code": safe_code(error),
                }
            )
            break
    return {
        "status": "bounded_optional_cycle",
        "tasks": completed,
        "model_forecasts_preserved": True,
    }


def round_robin_tasks(specs, players_by_event, books, *, max_batches=3):
    """Cover fixtures first, then extra player batches; never claim full coverage."""
    if not 1 <= max_batches <= 3:
        raise ValueError("At most three player batches per fixture")
    ordered = sorted(specs, key=lambda s: (s["kickoff"], s["game_id"]))
    tasks = []
    for batch in range(max_batches):
        for spec in ordered:
            players = list(dict.fromkeys(players_by_event.get(spec["eventID"], [])))
            chosen = players[batch * 6 : (batch + 1) * 6]
            if not chosen:
                continue
            if not set(chosen) <= set(spec.get("players", {})):
                raise ValueError("Unverified player catalogue identity")
            tasks.append((spec, chosen, books))
    return tasks


def run_window(
    policy,
    collector,
    tasks,
    slate,
    release,
    forecasts,
    rules,
    journal,
    now,
    *,
    sleep=None,
    maximum_seconds=900,
):
    """Bounded foreground pacing, no retry after any failed provider operation.

    Core model publication must happen before invoking this optional stage.
    Durable rate checks remain authoritative after each local waiting period.
    """
    import time
    from datetime import timedelta

    from .contracts import utc

    if policy.get("enabled") is not True:
        return {
            "status": "disabled",
            "provider_calls": 0,
            "model_forecasts_preserved": True,
        }
    if not 1 <= maximum_seconds <= 900 or len(tasks) > 48:
        raise ValueError("Bounded window limit")
    sleep = sleep or time.sleep
    started = now()
    results = []
    waited = 0.0
    for spec, players, books in tasks:
        if now() - started >= timedelta(seconds=maximum_seconds):
            break
        if now() >= utc(spec["kickoff"]) - timedelta(minutes=60):
            continue
        try:
            wait = collector.transport.quota.wait_seconds(now())
        except (Unavailable, ValueError, OSError, KeyError, TypeError):
            results.append(
                {
                    "fixture": spec["game_id"],
                    "status": "blocked",
                    "code": "QUOTA_PREFLIGHT_BLOCKED",
                }
            )
            break
        if wait:
            if now() - started + timedelta(seconds=wait) > timedelta(
                seconds=maximum_seconds
            ):
                break
            while wait > 0:
                part = min(20, wait)
                sleep(part)
                waited += part
                wait -= part
        if now() >= utc(spec["kickoff"]) - timedelta(minutes=60):
            continue
        result = run(
            policy,
            collector,
            [(spec, players, books)],
            slate,
            release,
            forecasts,
            rules,
            journal,
            now,
            max_tasks=1,
        )
        results += result.get("tasks", [])
        if any(x["status"] == "blocked" for x in result.get("tasks", [])):
            break
    return {
        "status": "bounded_window",
        "results": results,
        "completed_tasks": sum(r["status"] == "collected" for r in results),
        "uncompleted_tasks": len(tasks)
        - sum(r["status"] == "collected" for r in results),
        "rate_wait_seconds": waited,
        "model_forecasts_preserved": True,
        "full_fixture_coverage_claimed": False,
    }
