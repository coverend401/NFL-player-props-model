"""Immutable genuine quoted paper tickets; no assumed joint probability or bet placement."""

from datetime import UTC, datetime

import pandas as pd

from .engine import digest, eligible_quotes, ticket, utc
from .store import append, validate


def freeze_ticket(state, quote_ids, quote, *, now=None):
    validate(state)
    now = utc(now or datetime.now(UTC))
    records = {
        r["quote_id"]: r
        for e in state["events"]
        if e["kind"] == "freeze"
        for r in e["payload"]["records"]
    }
    if (
        len(quote_ids) < 2
        or len(set(quote_ids)) != len(quote_ids)
        or not set(quote_ids) <= records.keys()
    ):
        raise ValueError("Ticket requires distinct previously frozen legs")
    if (
        set(quote.get("quote_ids", [])) != set(quote_ids)
        or quote.get("settlement_policy") != "all_decisive_only"
    ):
        raise ValueError(
            "Confirm the exact quoted legs and decisive-leg settlement policy"
        )
    legs = [records[q] for q in quote_ids]
    if any(now >= utc(r["kickoff_at"]) - pd.Timedelta(minutes=60) for r in legs):
        raise ValueError("Ticket capture is past T-60")
    if set(quote_ids) - {
        r["quote_id"] for r in eligible_quotes(list(records.values()), now=now)
    }:
        raise ValueError("Ticket leg expired, superseded or no longer supported")
    assessment = ticket(legs, ticket_quote=quote)
    if not assessment["combined_price_verified_by_owner"]:
        raise ValueError("Actual combined ticket price required")
    identity = digest(
        {
            "legs": sorted(quote_ids),
            "bookmaker": quote["bookmaker"],
            "quoted_at": quote["quoted_at"],
            "decimal_odds": quote["decimal_odds"],
        }
    )
    if any(
        e["kind"] == "ticket_freeze" and e["id"] == identity for e in state["events"]
    ):
        return state
    payload = {
        "quote_ids": sorted(quote_ids),
        "quote": quote,
        "frozen_at": now.isoformat(),
        "game_ids": sorted({r["game_id"] for r in legs}),
        "paper_stake": 1.0,
        "assessment": assessment,
        "scope": "Genuine owner-recorded combined quote; fixed one-unit paper ticket; not a placed wager. Push/void/repriced tickets remain unresolved without verified settlement.",
    }
    return append(state, "ticket_freeze", identity, now.isoformat(), payload)


def settle_tickets(state, *, now):
    validate(state)
    now = utc(now)
    outcomes = {
        e["payload"]["quote_id"]: e
        for e in state["events"]
        if e["kind"] == "settlement"
    }
    result = state
    for event in state["events"]:
        if event["kind"] != "ticket_freeze":
            continue
        if any(
            e["kind"] == "ticket_settlement" and e["id"] == event["id"]
            for e in result["events"]
        ):
            continue
        p = event["payload"]
        if any(q not in outcomes for q in p["quote_ids"]):
            continue
        evidence = [outcomes[q] for q in p["quote_ids"]]
        if any(
            utc(e["at"]) > now or not e["payload"].get("receipt_id") for e in evidence
        ):
            raise ValueError("Ticket outcome lacks completed operational evidence")
        if any(e["payload"]["status"] not in {"win", "loss"} for e in evidence):
            continue  # Never infer bookmaker repricing after push/void.
        won = all(e["payload"]["status"] == "win" for e in evidence)
        payload = {
            "ticket_id": event["id"],
            "status": "win" if won else "loss",
            "paper_profit_units": float(p["quote"]["decimal_odds"]) - 1
            if won
            else -1.0,
            "receipt_ids": sorted({e["payload"]["receipt_id"] for e in evidence}),
            "scope": "One-unit paper outcome at the frozen actual combined price; no actual betting return inferred",
        }
        result = append(
            result, "ticket_settlement", event["id"], now.isoformat(), payload
        )
    return result


def performance(states):
    states = states if isinstance(states, list) else [states]
    tickets, results, quotes = {}, {}, {}
    for state in states:
        validate(state)
        for event in state["events"]:
            if event["kind"] == "freeze":
                quotes.update({r["quote_id"]: r for r in event["payload"]["records"]})
            elif event["kind"] == "ticket_freeze":
                tickets[event["id"]] = event
            elif event["kind"] == "ticket_settlement":
                results[event["id"]] = event["payload"]
    if set(results) - set(tickets):
        raise ValueError("Ticket settlement has no frozen ticket")
    # Repeated quotes of exactly the same legs are not independent ticket wins.
    selected, seen = [], set()
    for identity, event in sorted(tickets.items(), key=lambda x: utc(x[1]["at"])):
        ids = event["payload"]["quote_ids"]
        if any(q not in quotes for q in ids):
            raise ValueError("Ticket references an unfrozen proposition")
        key = tuple(
            sorted(
                tuple(
                    quotes[q][c]
                    for c in ["game_id", "player_id", "market", "side", "line"]
                )
                for q in ids
            )
        )
        if key not in seen:
            seen.add(key)
            selected.append(identity)
    rows = [
        {
            "ticket_id": key,
            "legs": len(tickets[key]["payload"]["quote_ids"]),
            "game_ids": tickets[key]["payload"]["game_ids"],
            "offered_odds": tickets[key]["payload"]["quote"]["decimal_odds"],
            **results[key],
        }
        for key in selected
        if key in results
    ]
    return {
        "frozen_ticket_records": len(tickets),
        "distinct_leg_sets": len(selected),
        "settled_tickets": len(rows),
        "pending_tickets": len(selected) - len(rows),
        "paper_wins": sum(r["status"] == "win" for r in rows),
        "paper_profit_units": sum(r["paper_profit_units"] for r in rows),
        "paper_roi": sum(r["paper_profit_units"] for r in rows) / len(rows)
        if rows
        else None,
        "actual_roi": None,
        "seasonal_success_probability": None,
        "tickets": rows,
        "scope": "Recorded genuine-price paper tickets only. Tickets may overlap; no independent season-success estimate or manufactured combined prices.",
    }
