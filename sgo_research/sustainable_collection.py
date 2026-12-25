"""Opt-in bounded NFL collection and private selection bridge. No scheduling."""

from datetime import timedelta
from urllib.parse import urlencode

from .client import redact_events
from .contracts import FREE_BOOKS, STAT_MARKETS, Unavailable, account_limits, utc


def price_parameters(spec, players, books, *, cursor=None, stats=None):
    if (
        not spec.get("eventID")
        or not 1 <= len(players) <= 6
        or len(set(players)) != len(players)
    ):
        raise Unavailable(
            "Verified event and one to six unique provider player IDs required"
        )
    if not books or not set(books) <= set(FREE_BOOKS):
        raise Unavailable("Unsupported free bookmaker")
    if cursor is not None:
        raise Unavailable("Event-specific prices do not paginate")
    if any(
        not isinstance(p, str) or not p or any(c in p for c in ",&?") for p in players
    ):
        raise Unavailable("Invalid player identity")
    stats = tuple(STAT_MARKETS) if stats is None else tuple(stats)
    if (
        not stats
        or len(set(stats)) != len(stats)
        or not set(stats) <= set(STAT_MARKETS)
    ):
        raise Unavailable("Unsupported or duplicated player-prop market filter")
    params = {
        "leagueID": "NFL",
        "eventIDs": spec["eventID"],
        "playerID": ",".join(players),
        "bookmakerID": ",".join(sorted(books)),
        "oddID": ",".join(f"{s}-{p}-game-ou-over" for p in players for s in stats),
        "includeOpposingOdds": "true",
        "includeAltLines": "false",
        "includeOpenCloseOdds": "false",
        "started": "false",
        "ended": "false",
        "live": "false",
        "limit": 1,
    }
    if len(urlencode(params)) > 4096:
        raise Unavailable(
            "Filter URL too long; split the player batch, never remove filters"
        )
    return params


class Collector:
    def __init__(self, transport, *, clock, terms_ack=False, cache=None):
        self.quote_archive = None
        self.transport, self.clock, self.terms_ack, self.cache = (
            transport,
            clock,
            terms_ack,
            cache,
        )

    def account(self):
        body, proof = self.transport.request("/account/usage", objects=1)
        limits = account_limits(body, require_end=False)
        self.transport.quota.observe(limits, self.clock())
        return {
            "active_amateur": True,
            "limits": limits,
            "reset_verified": bool(limits["per-month"].get("end")),
            "proof": proof,
        }

    def prices(self, spec, players, books, *, stats=None):
        if not self.terms_ack:
            raise Unavailable("Permitted private caching/retention terms required")
        now = self.clock()
        kick = utc(spec["kickoff"])
        if not timedelta(0) <= now - utc(spec.get("catalogue_at")) <= timedelta(
            days=1
        ) or not set(players) <= set(spec.get("players", {})):
            raise Unavailable("Verified recent provider player catalogue required")
        if now >= kick - timedelta(minutes=60):
            raise Unavailable("T60 closed")
        params = price_parameters(spec, players, books, stats=stats)
        import hashlib
        import json

        key = hashlib.sha256(json.dumps(params, sort_keys=True).encode()).hexdigest()
        if self.cache is not None:
            existing = self.cache.cached(key, now, ttl=600)
            if existing is not None:
                return {**existing, "cache_hit": True}
        usage = self.account()
        body, proof = self.transport.request("/events", params, objects=1)
        events = body.get("data")
        if not isinstance(events, list) or len(events) > 1:
            self.transport.quota.stop("EVENT_BOUND", proof)
            raise Unavailable("Provider event-object bound exceeded")
        # A cursor may be returned at limit=1 even for an exact event filter.
        # Accept only the one independently verified fixture below; never follow
        # this cursor or claim additional event/market coverage.
        clean = redact_events(events, self.clock())
        for event in clean:
            if event["eventID"] != spec["eventID"] and spec["eventID"] not in event.get(
                "aliases", []
            ):
                raise Unavailable("Wrong event identity")
            if abs((utc(event["status"]["startsAt"]) - kick).total_seconds()) > 60:
                raise Unavailable("Wrong event kickoff")
            from .contracts import team_key

            returned = [
                team_key(event["teams"][side]["names"]["short"])
                for side in ("away", "home")
            ]
            if returned != spec["game_id"].split("_")[-2:]:
                raise Unavailable("Wrong event fixture teams")
            if self.clock() >= kick - timedelta(minutes=60):
                raise Unavailable("T60 crossed during retrieval")
            if any(
                o.get("statID") not in (stats or STAT_MARKETS)
                for o in event.get("odds", {}).values()
            ):
                raise Unavailable("Provider ignored market filter; no quotes accepted")
            if any(
                book not in books
                for odd in event.get("odds", {}).values()
                for book in odd.get("byBookmaker", {})
            ):
                raise Unavailable(
                    "Provider ignored bookmaker filter; no quotes accepted"
                )
            if any(
                (o.get("playerID") or o.get("statEntityID")) not in players
                for o in event.get("odds", {}).values()
            ):
                raise Unavailable("Provider ignored player filter; no quotes accepted")
        result = {
            "events": clean,
            "bounded_partial": bool(body.get("nextCursor")),
            "pagination_followed": False,
            "request_scope": params,
            "retrieved_at": self.clock().isoformat(),
            "raw_sha256": proof["raw_sha256"],
            "response_security": proof,
            "authenticated_response": True,
            "account_tier": "Amateur",
            "usage": usage["limits"],
            "cache_hit": False,
        }
        if self.cache is not None:
            self.cache.save_cache(key, result, self.clock())
        return result


def admitted_propositions(snapshot, slate, release, forecasts, now, *, rules):
    """Only verified source rules may enter normalised line-specific selection.

    Rules are bookmaker/market-specific documented settlement evidence, not a
    blanket assumption about voiding inactive/nonparticipating players.
    """
    import pandas as pd

    from scripts.build_slate import MARKETS as MARKET_LABELS
    from selection_learning.engine import evaluate
    from selection_learning.imports import normalise

    from .analysis import comparisons

    rows, issues = comparisons(snapshot, slate, release, now)
    accepted = []
    for r in rows:
        if r.get("bookmaker") == "draftkings":
            from .draftkings import assess, quote_input

            quote = quote_input(r)
            matched = forecasts[
                forecasts.game_id.eq(quote["game_id"])
                & forecasts.player_id.eq(quote["player_id"])
                & forecasts.market.eq(quote["market"])
            ]
            decision = (
                assess(quote, matched.iloc[0].to_dict(), now=now)
                if len(matched) == 1
                else {
                    "status": "withheld",
                    "reasons": ["forecast_identity_or_eligibility_unavailable"],
                }
            )
            if decision["status"] == "WATCH" and not set(
                r.get("comparison_status", "").split("; ")
            ) - {"settlement_rules_unverified", "UK_bookmaker_variant_unverified", ""}:
                accepted.append(decision)
            else:
                issues.append(
                    {
                        "reason": "draftkings_native_restricted",
                        "details": decision.get("reasons", []),
                        "game_id": r.get("game_id"),
                    }
                )
            continue
        rule = rules.get((r["bookmaker"], r["model_market"]))
        reasons = set(r.get("comparison_status", "").split("; "))
        if (
            r.get("bookmaker") in ("fanduel", "draftkings", "betmgm")
            and rule
            and rule.get("source")
        ):
            reasons -= {
                "UK_bookmaker_variant_unverified",
                "settlement_rules_unverified",
            }
        if not r.get("eligible") and reasons:
            issues.append(
                {"reason": "quote_comparison_restricted", "details": sorted(reasons)}
            )
            continue
        if (
            not rule
            or rule.get("settlement_rule") != "offensive_participation_full_refund_push"
            or not rule.get("source")
        ):
            issues.append(
                {"reason": "settlement_rules_unverified", "game_id": r["game_id"]}
            )
            continue
        raw = {
            "game_id": r["game_id"],
            "player_id": r["player_id"],
            "market": {v: k for k, v in MARKET_LABELS.items()}[r["model_market"]],
            "team": r["team"],
            "side": r["side"].lower(),
            "line": r["line"],
            "decimal_odds": r["decimal_odds"],
            "bookmaker": r["bookmaker"],
            "quoted_at": r["provider_updated_at"],
            "settlement_rule": rule["settlement_rule"],
            "source": "SportsGameOdds authenticated provider quote",
            "line_type": "primary"
            if r.get("primary_scope_verified")
            else "unspecified",
        }
        normal = normalise(pd.DataFrame([raw]), forecasts)
        for quote in normal:
            admitted = evaluate(quote, forecasts, now=now)
            admitted["provider_updated_at"] = r["provider_updated_at"]
            admitted["provider_retrieved_at"] = r["retrieved_at"]
            admitted["provider_response_sha256"] = r["raw_sha256"]
            admitted["settlement_source"] = rule["source"]
            admitted["jurisdiction"] = (
                "US research benchmark; UK availability unverified"
            )
            accepted.append(admitted)
    return accepted, issues


def discovery_parameters(after, before, books, *, cursor=None):
    a, b = utc(after), utc(before)
    if (
        b <= a
        or b - a > timedelta(days=8)
        or not books
        or not set(books) <= set(FREE_BOOKS)
    ):
        raise Unavailable("Invalid bounded NFL metadata scope")
    params = {
        "leagueID": "NFL",
        "startsAfter": a.isoformat(),
        "startsBefore": b.isoformat(),
        "bookmakerID": ",".join(sorted(books)),
        "oddID": "points-home-game-ml-home",
        "started": "false",
        "ended": "false",
        "live": "false",
        "includeOpposingOdds": "false",
        "includeAltLines": "false",
        "includeOpenCloseOdds": "false",
        "limit": 8,
    }
    if cursor is not None:
        if not isinstance(cursor, str) or not 1 <= len(cursor) <= 1024:
            raise Unavailable("Invalid documented cursor")
        params["cursor"] = cursor
    return params


def discover(collector, after, before, books, *, maximum_pages=2, page_limit=8):
    if (
        maximum_pages not in (1, 2)
        or type(page_limit) is not int
        or not 1 <= page_limit <= 8
    ):
        raise Unavailable("Two metadata pages / eight events per page maximum")
    events = []
    cursor = None
    seen = set()
    for page in range(maximum_pages):
        collector.account()
        params = discovery_parameters(after, before, books, cursor=cursor)
        params["limit"] = page_limit
        body, proof = collector.transport.request("/events", params, objects=page_limit)
        data = body.get("data")
        if not isinstance(data, list) or len(data) > page_limit:
            raise Unavailable("Metadata event limit exceeded")
        accepted = redact_events(data, collector.clock())
        for event in accepted:
            if not utc(after) <= utc(event["status"]["startsAt"]) <= utc(before):
                raise Unavailable("Metadata date mismatch")
            if event["eventID"] in seen:
                raise Unavailable("Duplicated paginated event")
            seen.add(event["eventID"])
            event["odds"] = {}
            event["catalogue_response_sha256"] = proof["raw_sha256"]
            events.append(event)
        cursor = body.get("nextCursor")
        if not cursor:
            break
    return {
        "events": events,
        "next_cursor": cursor,
        "bounded_partial": bool(cursor),
        "retrieved_at": collector.clock().isoformat(),
        "authenticated_response": True,
        "price_quotes": 0,
    }


def fixture_spec(event, release, retrieved_at):
    from .contracts import team_key

    away = team_key(event["teams"]["away"]["names"]["short"])
    home = team_key(event["teams"]["home"]["names"]["short"])
    kickoff = utc(event["status"]["startsAt"])
    matched = [
        g
        for g, t in release["game_kickoffs"].items()
        if g.split("_")[-2:] == [away, home]
        and abs((utc(t) - kickoff).total_seconds()) <= 60
    ]
    if len(matched) != 1 or not event.get("catalogue_response_sha256"):
        raise Unavailable("No authenticated unique fixture catalogue match")
    return {
        "eventID": event["eventID"],
        "game_id": matched[0],
        "kickoff": kickoff.isoformat(),
        "catalogue_at": retrieved_at,
        "players": event.get("players", {}),
        "event": event,
    }
