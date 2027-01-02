"""Separate native paper journal in the existing private repository; no fake bets.

Generic offensive-participation journals/settlers never receive these records.
All probabilities/calibration are on resolved win/loss outcomes; refunds are
reported separately. This module never fetches bookmaker data or results.
"""

import copy
import json
import math
from datetime import UTC, datetime
from pathlib import Path

import pandas as pd

from selection_learning.engine import digest, rankings
from selection_learning.store import append, validate
from weekly_learning.admission import time_gate, utc, validate_receipt
from weekly_learning.store import ROOT, Store, sha

from .draftkings import CONTRACT, grade, quote_identity, value


def native(journal):
    if journal.week is None:
        raise ValueError("Native bookmaker journal requires an explicit week")
    other = copy.copy(journal)
    other.file = "draftkings-paper/" + journal.week + ".json"
    return other


def freeze(journal, records, release_id, manifest_sha, *, now):
    if not records or any(
        r.get("status") != "WATCH"
        or r.get("settlement_rule") != CONTRACT
        or r.get("jurisdiction") != "US-WV"
        or not r.get("settlement_evidence_sha256")
        or not r.get("provider_response_sha256")
        or not r.get("forecast_sha256")
        for r in records
    ):
        raise ValueError(
            "Only genuinely sourced, native admitted paper propositions may freeze"
        )
    now = utc(now)
    if any(
        not utc(r["quoted_at"]) <= now < utc(r["expires_at"])
        or now >= utc(r["kickoff_at"]) - pd.Timedelta(minutes=60)
        for r in records
    ):
        raise ValueError("Native freeze is expired or post-decision")
    journal = native(journal)
    before, version = journal.read()
    validate(before)
    existing = {
        r["quote_id"]
        for e in before["events"]
        if e["kind"] == "freeze"
        for r in e["payload"]["records"]
    }
    incoming = [r for r in records if r["quote_id"] not in existing]
    if not incoming:
        return {"status": "already_frozen", "new_selections": 0}
    if len({r["quote_id"] for r in incoming}) != len(incoming):
        raise ValueError("Duplicate native quotes")
    incoming = copy.deepcopy(incoming)
    for r in incoming:
        if r["quote_id"] != quote_identity(r):
            raise ValueError("Native quote identity changed before freeze")
        probability = value(r["settlement_mass"], r["decimal_odds"])
        if (
            probability["hit_probability"] != r["hit_probability"]
            or probability["expected_profit_per_unit"] != r["expected_profit_per_unit"]
        ):
            raise ValueError("Native probability or EV changed before freeze")
    previous = [
        r
        for e in before["events"]
        if e["kind"] == "freeze"
        for r in e["payload"]["records"]
    ]
    top, groups = rankings(previous + incoming, now=now)
    ids = {r["quote_id"] for r in incoming}
    payload = {
        "release_id": release_id,
        "forecast_manifest_sha256": manifest_sha,
        "frozen_at": now.isoformat(),
        "capture_tier": "genuine_predecision_capture",
        "paper_stake": 1.0,
        "records": incoming,
        "top_picks": [r["quote_id"] for r in top if r["quote_id"] in ids],
        "top2": {
            g: [r["quote_id"] for r in rs if r["quote_id"] in ids]
            for g, rs in groups.items()
        },
        "game_kickoffs": {r["game_id"]: r["kickoff_at"] for r in incoming},
        "financial_scope": "US-WV reference-market fixed one-unit paper research; not UK-executable bets",
    }
    after = append(before, "freeze", digest(payload), now.isoformat(), payload)
    journal.write(before, after, version)
    return {"status": "privately_frozen_native", "new_selections": len(incoming)}


def metrics(state):
    states = state if isinstance(state, list) else [state]
    events = {}
    for item in states:
        validate(item)
        for event in item["events"]:
            key = (event["kind"], event["id"])
            if key in events and events[key]["sha256"] != event["sha256"]:
                raise ValueError("Divergent native journal history")
            events[key] = event
    events = list(events.values())
    forecasts = {
        (e["id"], r["quote_id"]): r
        for e in events
        if e["kind"] == "freeze"
        for r in e["payload"]["records"]
    }
    rows = [e["payload"] for e in events if e["kind"] == "settlement"]
    if any(
        (r["freeze_id"], r["quote_id"]) not in forecasts
        or r["status"] not in {"win", "loss", "push", "void"}
        for r in rows
    ):
        raise ValueError("Invalid native settlement linkage or status")

    def summary(items):
        binary = [r for r in items if r["status"] in {"win", "loss"}]
        profit = sum(r["paper_profit"] for r in items)
        return {
            "settled_n": len(items),
            "wins": sum(r["status"] == "win" for r in binary),
            "losses": sum(r["status"] == "loss" for r in binary),
            "pushes": sum(r["status"] == "push" for r in items),
            "voids": sum(r["status"] == "void" for r in items),
            "hit_rate_excluding_refunds": sum(r["status"] == "win" for r in binary)
            / len(binary)
            if binary
            else None,
            "brier": sum(r["brier"] for r in binary) / len(binary) if binary else None,
            "log_loss": sum(r["log_loss"] for r in binary) / len(binary)
            if binary
            else None,
            "settlement_brier": sum(r["settlement_brier"] for r in items) / len(items)
            if items
            else None,
            "settlement_log_loss": sum(r["settlement_log_loss"] for r in items)
            / len(items)
            if items
            else None,
            "expected_voids": sum(r["settlement_mass"]["void"] for r in items),
            "expected_pushes": sum(r["settlement_mass"]["push"] for r in items),
            "expected_profit_units": sum(r["expected_profit_per_unit"] for r in items),
            "paper_profit_units": profit,
            "paper_roi_all_settled_stakes": profit / len(items) if items else None,
            "paper_roi_nonrefund_stakes": profit / len(binary) if binary else None,
            "actual_roi": None,
        }

    report = {
        "overall": summary(rows),
        "frozen_n": len(forecasts),
        "pending_n": len(forecasts) - len(rows),
        "by": {},
        "champion_retained": True,
        "promotion": "No automatic methodology promotion",
        "scope": "Genuine quoted prices only; fixed one-unit paper returns, no actual bets",
    }
    for field in ["market", "bookmaker", "jurisdiction", "probability_band"]:
        report["by"][field] = [
            {field: key, **summary([r for r in rows if r[field] == key])}
            for key in sorted({r[field] for r in rows})
        ]
    for group in ["top_picks", "top2"]:
        chosen = set()
        for e in events:
            if e["kind"] != "freeze":
                continue
            keys = e["payload"][group]
            if group == "top2":
                keys = [q for qs in keys.values() for q in qs]
            chosen.update((e["id"], q) for q in keys)
        report[group] = summary(
            [r for r in rows if (r["freeze_id"], r["quote_id"]) in chosen]
        )
        weeks = sorted(
            {"_".join(forecasts[k]["game_id"].split("_")[:2]) for k in chosen}
        )
        report[group]["by_slate"] = []
        for slate in weeks:
            expected = {
                k
                for k in chosen
                if "_".join(forecasts[k]["game_id"].split("_")[:2]) == slate
            }
            scored = [r for r in rows if (r["freeze_id"], r["quote_id"]) in expected]
            report[group]["by_slate"].append(
                {
                    "slate": slate,
                    "frozen_n": len(expected),
                    "pending_n": len(expected) - len(scored),
                    **summary(scored),
                }
            )
    report["closing_line_value"] = [
        e["payload"]["comparison"]
        for e in events
        if e["kind"] == "weekly_report" and e["payload"].get("kind") == "native_closing"
    ]
    report["by_slate"] = [
        {
            "slate": slate,
            **summary(
                [r for r in rows if "_".join(r["game_id"].split("_")[:2]) == slate]
            ),
        }
        for slate in sorted(
            {"_".join(r["game_id"].split("_")[:2]) for r in forecasts.values()}
        )
    ]
    return report


def record_closing(journal, frozen, closing, *, now):
    from .prospective_learning import closing_comparison

    if utc(closing["quoted_at"]) > utc(now):
        raise ValueError("Closing quote cannot come from the future")
    if closing.get("jurisdiction") != frozen.get("jurisdiction"):
        raise ValueError("Closing quote jurisdiction differs from frozen proposition")
    comparison = closing_comparison(frozen, closing)
    if comparison["status"] == "no_verified_closing_price":
        return comparison
    journal = native(journal)
    state, version = journal.read()
    if not any(
        e["kind"] == "freeze"
        and any(r["quote_id"] == frozen["quote_id"] for r in e["payload"]["records"])
        for e in state["events"]
    ):
        raise ValueError("Closing evidence requires an original native frozen quote")
    payload = {
        "kind": "native_closing",
        "quote_id": frozen["quote_id"],
        "comparison": comparison,
        "source_sha256": closing["response_sha256"],
    }
    after = append(
        state, "weekly_report", digest(payload), utc(now).isoformat(), payload
    )
    journal.write(state, after, version)
    return comparison


def settle_state(state, facts, *, now, policy, receipt_id):
    validate(state)
    now = utc(now)
    out = state
    if facts.duplicated(["game_id", "player_id", "market"]).any():
        raise ValueError("Ambiguous native outcomes")
    lookup = {
        tuple(r[k] for k in ["game_id", "player_id", "market"]): r
        for r in facts.to_dict("records")
    }
    for e in state["events"]:
        if e["kind"] != "freeze":
            continue
        for r in e["payload"]["records"]:
            season, week = map(int, r["game_id"].split("_")[:2])
            time_gate(policy, season, week, capture=e["payload"], now=now)
            identity = e["id"] + ":" + r["quote_id"]
            if any(
                x["kind"] == "settlement" and x["id"] == identity for x in out["events"]
            ):
                continue
            f = lookup.get(tuple(r[k] for k in ["game_id", "player_id", "market"]))
            if f is None:
                continue
            result = grade(r, f, now=now)
            if result["status"] == "pending":
                continue
            p = r["hit_probability"]
            binary = result["status"] in {"win", "loss"}
            win = result["status"] == "win"
            settled = {
                **result,
                "freeze_id": e["id"],
                "quote_id": r["quote_id"],
                **{
                    k: r[k]
                    for k in [
                        "game_id",
                        "player_id",
                        "market",
                        "bookmaker",
                        "jurisdiction",
                        "expected_profit_per_unit",
                    ]
                },
                "hit_probability": p,
                "probability_band": str(int(min(p, 0.999999) * 10) * 10)
                + "–"
                + str(int(min(p, 0.999999) * 10) * 10 + 10)
                + "%",
                "brier": (p - int(win)) ** 2 if binary else None,
                "log_loss": -math.log(max(1e-15, min(1 - 1e-15, p if win else 1 - p)))
                if binary
                else None,
                "settlement_mass": r["settlement_mass"],
                "settlement_brier": sum(
                    (p - float(k == result["status"])) ** 2
                    for k, p in r["settlement_mass"].items()
                ),
                "settlement_log_loss": -math.log(
                    max(1e-15, r["settlement_mass"][result["status"]])
                ),
                "receipt_id": receipt_id,
                "settlement_rule": CONTRACT,
                "scope": "paper only",
            }
            out = append(out, "settlement", identity, now.isoformat(), settled)
    return out


def reconcile_cycle(journal, cycle, *, now=None):
    """The existing operational receipt and full-week seal remain authoritative."""
    now = utc(now or datetime.now(UTC))
    journal = native(journal)
    before, version = journal.read()
    freezes = [e for e in before["events"] if e["kind"] == "freeze"]
    if not freezes:
        return {"status": "no_native_frozen_selections", "champion_retained": True}
    policy = json.loads((ROOT / "weekly_learning/policy.json").read_text())
    for e in freezes:
        for game in e["payload"]["game_kickoffs"]:
            season, week = map(int, game.split("_")[:2])
            time_gate(policy, season, week, capture=e["payload"], now=now)
    cycle = Path(cycle).resolve()
    cycle.relative_to(ROOT / "weekly_learning_state/cycles")
    Store(ROOT / "weekly_learning_state").validate(cycle)
    report = json.loads((cycle / "report.json").read_text())
    if report.get("mode") != "operational" or report.get("status") not in {
        "completed",
        "completed_with_missing",
    }:
        raise ValueError("Native settlement requires admitted operational results")
    matches = [
        p
        for p in (ROOT / "weekly_learning_state/sources").glob(
            "*/operational_admission.json"
        )
        if sha(p) == report.get("admission_sha256")
    ]
    if len(matches) != 1:
        raise ValueError("Native result admission missing or ambiguous")
    receipt = validate_receipt(ROOT, matches[0], policy, now=now)
    if sha(matches[0].parent / "sources.json") != report["sources_sha256"]:
        raise ValueError("Native result source changed")
    # Existing reconciled boxes are not assumed to contain complete any-play or
    # official injury/second-half evidence. Only explicit verified facts can grade.
    frame = pd.read_parquet(cycle / "reconciled.parquet")
    if "dk_verified_facts" not in frame:
        return {
            "status": "pending_native_participation_and_injury_evidence",
            "champion_retained": True,
        }
    facts = pd.DataFrame([x for x in frame.dk_verified_facts if isinstance(x, dict)])
    if facts.empty:
        return {"status": "native_outcomes_pending", "champion_retained": True}
    if not facts.game_id.isin({g["game_id"] for g in receipt["allowed_games"]}).all():
        raise ValueError("Native outcomes outside admitted games")
    after = settle_state(
        before, facts, now=now, policy=policy, receipt_id=report["admission_sha256"]
    )
    if after == before:
        return {"status": "native_outcomes_pending", "champion_retained": True}
    performance = metrics(after)
    after = append(
        after,
        "weekly_report",
        digest(performance),
        now.isoformat(),
        {"draftkings_paper": performance, "cycle": cycle.name},
    )
    journal.write(before, after, version)
    return {"status": "native_reconciled", "champion_retained": True}


def reconcile_available(store):
    """Bounded weekly hook. No journal is created merely to demonstrate plumbing."""
    import os

    from selection_learning.store import GitHubJournal

    if not (
        os.environ.get("NFL_SELECTION_GITHUB_REPOSITORY")
        and os.environ.get("NFL_SELECTION_GITHUB_TOKEN")
    ):
        return {
            "status": "native_private_storage_unconfigured",
            "champion_retained": True,
        }
    backend = GitHubJournal(
        os.environ["NFL_SELECTION_GITHUB_REPOSITORY"],
        os.environ["NFL_SELECTION_GITHUB_TOKEN"],
    )
    folders = backend.call("GET", "/contents/draftkings-paper")
    if folders is None:
        return {"status": "no_native_frozen_selections", "champion_retained": True}
    import re

    if not isinstance(folders, list) or len(folders) > 180:
        raise ValueError("Native journal season bound exceeded")
    done = []
    policy = json.loads((ROOT / "weekly_learning/policy.json").read_text())
    for entry in sorted(folders, key=lambda x: x.get("name", "")):
        match = re.fullmatch(r"(20\d{2})-(0[1-9]|1[0-8])\.json", entry.get("name", ""))
        if not match:
            continue
        year, week = map(int, match.groups())
        if year != policy["operational_scope"]["season"]:
            continue
        journal = GitHubJournal(
            backend.repository, backend._token, week=f"{year}-{week:02d}"
        )
        state, _ = native(journal).read()
        freezes = [e for e in state["events"] if e["kind"] == "freeze"]
        if not freezes:
            continue
        try:
            for e in freezes:
                time_gate(policy, year, week, capture=e["payload"])
        except ValueError:
            done.append({"week": week, "status": "sealed"})
            continue
        choices = []
        for report in (store.root / "cycles").glob("*/report.json"):
            data = json.loads(report.read_text())
            if (
                data.get("mode") == "operational"
                and data.get("status") in {"completed", "completed_with_missing"}
                and any(
                    g.startswith(f"{year}_{week:02d}_")
                    for g in data.get("capture", {}).get("game_kickoffs", {})
                )
            ):
                choices.append((data["completed_at"], report.parent))
        if choices:
            done.append({"week": week, **reconcile_cycle(journal, max(choices)[1])})
    states = []
    last = None
    for entry in sorted(folders, key=lambda x: x.get("name", "")):
        match = re.fullmatch(r"(20\d{2})-(0[1-9]|1[0-8])\.json", entry.get("name", ""))
        if not match or int(match[1]) != policy["operational_scope"]["season"]:
            continue
        j = native(
            GitHubJournal(
                backend.repository, backend._token, week=f"{match[1]}-{match[2]}"
            )
        )
        state, version = j.read()
        states.append(state)
        last = j, state, version
    if last and any(e["kind"] == "freeze" for state in states for e in state["events"]):
        report = {
            "cumulative_native_performance": metrics(states),
            "source_event_sha256": sorted(
                {
                    e["sha256"]
                    for state in states
                    for e in state["events"]
                    if e["kind"] in {"freeze", "settlement"}
                }
            ),
            "promotion": "RETAIN_CHAMPION; native settlement population requires separate chronological challenger validation",
        }
        j, state, version = last
        after = append(
            state,
            "weekly_report",
            "native-season-" + digest(report),
            datetime.now(UTC).isoformat(),
            report,
        )
        if after != state:
            j.write(state, after, version)
    return {
        "status": "native_weekly_evaluation",
        "weeks": done,
        "champion_retained": True,
    }
