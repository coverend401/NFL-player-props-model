"""Native WV full-game straight-prop rules. Never relabel offensive-only laws.

Outcome probabilities are mutually exclusive WIN/LOSS/PUSH/VOID masses, not an
independently guessed injury discount. No new predictive method is fitted here.
"""

import json
import math
from datetime import UTC, datetime, timedelta
from pathlib import Path

from selection_learning.engine import digest
from weekly_learning.admission import utc

ROOT = Path(__file__).resolve().parents[1]
EVIDENCE = ROOT / "research_inputs/settlement/draftkings-20261211/evidence.json"
CONTRACT = "draftkings-US-WV-full-game-v1"
POPULATION = "any-play-including-nonparticipants-and-injury-voids-v1"
MARKETS = {
    "passing_yards",
    "passing_attempts",
    "completions",
    "rushing_yards",
    "rushing_attempts",
    "qb_rushing_yards",
    "qb_rushing_attempts",
    "receiving_yards",
    "receptions",
}


def evidence():
    from weekly_learning.store import sha

    doc = json.loads(EVIDENCE.read_text())
    if doc["bookmaker"] != "draftkings" or doc["jurisdiction"] != "US-WV":
        raise ValueError("DraftKings rule identity changed")
    return {**doc, "sha256": sha(EVIDENCE)}


def value(mass, odds):
    """Full-stake refunds have zero profit; never treat void as a loss or win."""
    if set(mass) != {"win", "loss", "push", "void"}:
        raise ValueError("Complete mutually exclusive settlement mass required")
    p = {k: float(v) for k, v in mass.items()}
    odds = float(odds)
    if (
        not math.isfinite(odds)
        or odds <= 1
        or odds > 1000
        or any(not math.isfinite(x) or not 0 <= x <= 1 for x in p.values())
        or abs(sum(p.values()) - 1) > 1e-9
    ):
        raise ValueError("Invalid probabilities or decimal price")
    action = p["win"] + p["loss"]
    return {
        **p,
        "expected_profit_per_unit": p["win"] * (odds - 1) - p["loss"],
        "fair_decimal_odds": 1 + p["loss"] / p["win"] if p["win"] else None,
        "hit_probability": p["win"] / action if action else None,
        "probability_basis": "win conditional on win/loss; refunds excluded",
        "implied_probability": 1 / odds,
    }


def participation(offense=None, defense=None, special=None, *, complete=False):
    numbers = [offense, defense, special]
    for x in numbers:
        if x is not None and (
            not math.isfinite(float(x)) or float(x) < 0 or not float(x).is_integer()
        ):
            raise ValueError("Invalid participation counts")
    if any(x is not None and float(x) > 0 for x in numbers):
        return True
    return False if complete and all(x is not None for x in numbers) else None


def restrictions(q, row, *, now=None):
    """Only immutable forecast fields can establish predictive compatibility.

    A quote/provider/manual CSV cannot assert its own calibration or population.
    Existing frozen rows do not contain the required native evidence.
    """
    now = utc(now or datetime.now(UTC))
    reasons = []
    if q.get("bookmaker", "").lower() != "draftkings":
        reasons.append("wrong_bookmaker")
    if (
        q.get("jurisdiction") != "US-WV"
        or not q.get("jurisdiction_source")
        or q.get("jurisdiction_verified") is not True
    ):
        reasons.append("quote_jurisdiction_unverified")
    if (
        q.get("market") not in MARKETS
        or q.get("period", "full_game") != "full_game"
        or q.get("bet_type", "straight") != "straight"
    ):
        reasons.append("unsupported_market_or_bet_type")
    if q.get("early_exit_plus", None) is not False:
        reasons.append("early_exit_plus_not_excluded")
    if q.get("side") not in {"over", "under"}:
        reasons.append("unsupported_direction")
    try:
        line, odds = float(q["line"]), float(q["decimal_odds"])
        if (
            not math.isfinite(line)
            or line < 0.5
            or not math.isfinite(odds)
            or not 1 < odds <= 1000
        ):
            raise ValueError()
        if line.is_integer():
            reasons.append("integer_push_probability_not_validated")
        quoted = utc(q["quoted_at"])
        built = utc(row["selection_built_at"])
        kick = utc(row["kickoff_at"])
        if (
            not built <= quoted <= now
            or (now - quoted).total_seconds() > 1800
            or (kick - now).total_seconds() <= 3600
        ):
            reasons.append("quote_freshness_or_T60_failed")
    except (KeyError, ValueError, TypeError):
        reasons.append("invalid_quote_values_or_timestamps")
    if any(q.get(k) != row.get(k) for k in ["game_id", "player_id", "market"]):
        reasons.append("fixture_player_market_mismatch")
    if not q.get("provider_response_sha256") or not q.get("source"):
        reasons.append("genuine_quote_provenance_missing")
    if row.get("dk_probability_line") != q.get("line") or row.get(
        "dk_probability_side"
    ) != q.get("side"):
        reasons.append("actual_line_specific_probability_missing")
    if row.get("dk_probability_population") != POPULATION:
        reasons.append("any_play_population_not_validated")
    if row.get("dk_probability_contract") != CONTRACT or not row.get(
        "dk_calibration_artifact_sha256"
    ):
        reasons.append("bookmaker_specific_calibration_missing")
    if (
        q.get("side") == "over"
        and row.get("dk_joint_injury_void_validated") is not True
    ):
        reasons.append("joint_injury_void_probability_missing")
    return sorted(set(reasons))


def assess(q, row, *, now=None):
    reasons = restrictions(q, row, now=now)
    # These are the existing thresholds, applied to native non-refund outcomes.
    calibration = row.get("dk_calibration", {})
    if not (
        calibration.get("n", 0) >= 100
        and calibration.get("weeks", 0) >= 8
        and isinstance(calibration.get("gap"), (int, float))
        and 0 <= calibration["gap"] <= 0.05
        and calibration.get("population") == POPULATION
        and calibration.get("side") == q.get("side")
        and calibration.get("market") == q.get("market")
        and calibration.get("position") == row.get("position")
    ):
        reasons.append("settlement_probability_band_evidence_insufficient")
    result = {
        "status": "withheld",
        "reasons": sorted(set(reasons)),
        "settlement_rule": CONTRACT,
        "jurisdiction": "US-WV rules; quote jurisdiction requires separate proof",
        "estimated_EV": None,
        "model_probability": None,
        "financial_scope": "US reference-market paper research, not UK-executable betting",
    }
    if reasons:
        return result
    p = value(row.get("dk_settlement_mass", {}), q["decimal_odds"])
    if p["hit_probability"] is None:
        return {**result, "reasons": ["no_nonrefunded_outcome_probability"]}
    if (
        not calibration.get("band_low", 1)
        <= p["hit_probability"]
        < calibration.get("band_high", 0)
    ):
        return {**result, "reasons": ["actual_probability_band_not_validated"]}
    if (
        p["hit_probability"] is None
        or not 0.5 <= p["hit_probability"] <= 0.9
        or row.get("history_n", 0) < 3
        or row.get("recent_opportunities", 0) <= 0
        or not isinstance(row.get("calibration_gap"), (int, float))
        or not 0 <= row["calibration_gap"] <= 0.05
        or row.get("diagnostic_n", 0) < 100
        or row.get("probability_supported") is not True
        or row.get("probability_mode") in ["unavailable", "original_normal"]
        or not all(
            isinstance(row.get(k), (int, float)) and math.isfinite(row[k])
            for k in ["relative_width", "role_variability"]
        )
    ):
        return {**result, "reasons": ["existing_probability_or_workload_guard_failed"]}
    if p["push"] != 0:
        return {**result, "reasons": ["invalid_push_mass_for_half_line"]}
    q = {
        **q,
        "bookmaker": "draftkings",
        "line": float(q["line"]),
        "decimal_odds": float(q["decimal_odds"]),
        "quoted_at": utc(q["quoted_at"]).isoformat(),
    }
    rule = evidence()
    record = {
        **row,
        **q,
        **p,
        "status": "WATCH",
        "settlement_rule": CONTRACT,
        "settlement_evidence_sha256": rule["sha256"],
        "settlement_source": rule["sources"][0]["source"],
        "estimated_EV": p["expected_profit_per_unit"],
        "model_probability": p["hit_probability"],
        "forecast_sha256": digest(row),
        "settlement_mass": row["dk_settlement_mass"],
        "retrieved_at": utc(now or datetime.now(UTC)).isoformat(),
        "expires_at": min(
            utc(q["quoted_at"]) + timedelta(minutes=30),
            utc(row["kickoff_at"]) - timedelta(minutes=60),
        ).isoformat(),
        "paper_only": True,
        "UK_accessible": False,
        "reason": "Native WV settlement-aware probability; prospective paper testing only",
    }
    record["quote_id"] = quote_identity(record)
    return record


def grade(q, facts, *, now):
    """Grade only verified post-finality facts; missing evidence stays pending."""
    pending = lambda reason: {
        "status": "pending",
        "reason": reason,
        "paper_profit": None,
    }
    if q.get("settlement_rule") != CONTRACT or q.get("jurisdiction") != "US-WV":
        return pending("unverified_rule_or_jurisdiction")
    if (
        q.get("market") not in MARKETS
        or q.get("side") not in {"over", "under"}
        or q.get("early_exit_plus") is not False
    ):
        return pending("unsupported_market_or_protection")
    if (
        not facts.get("source_sha256")
        or facts.get("verified") is not True
        or utc(facts.get("available_at", now)) > utc(now)
    ):
        return pending("unverified_outcome_evidence")
    if any(q.get(k) != facts.get(k) for k in ["game_id", "player_id", "market"]):
        return pending("outcome_identity_mismatch")
    if (
        facts.get("final") is not True
        or not facts.get("completed_at")
        or utc(facts["completed_at"]) >= utc(now)
    ):
        return pending("fixture_not_final")
    if (
        not q.get("kickoff_at")
        or not q.get("quoted_at")
        or utc(q["quoted_at"]) >= utc(q["kickoff_at"])
    ):
        return pending("only_pregame_straight_propositions_supported")
    if facts.get("fixture_state") != "normally_completed":
        resolution = facts.get("bookmaker_resolution", {})
        from urllib.parse import urlparse

        if (
            resolution.get("verified") is True
            and resolution.get("quote_id") == q.get("quote_id")
            and q.get("quote_id")
            and resolution.get("jurisdiction") == "US-WV"
            and urlparse(resolution.get("source", "")).hostname
            == "sportsbook.draftkings.com"
            and resolution.get("source_sha256")
            and resolution.get("status") in {"win", "loss", "push", "void"}
            and resolution.get("available_at")
            and utc(resolution["available_at"]) <= utc(now)
        ):
            status = resolution["status"]
            return {
                "status": status,
                "reason": "verified_official_exceptional_fixture_resolution",
                "paper_profit": float(q["decimal_odds"]) - 1
                if status == "win"
                else -1.0
                if status == "loss"
                else 0.0,
            }
        return pending("official_exceptional_fixture_resolution_required")
    if type(facts.get("any_play")) is not bool:
        return pending("any_play_participation_unknown")
    if facts["any_play"] is False:
        return {
            "status": "void",
            "reason": "confirmed_no_participation",
            "paper_profit": 0.0,
        }
    if (
        facts.get("stats_observed") is not True
        or facts.get("includes_overtime") is not True
    ):
        return pending("missing_or_incomplete_statistics")
    outcome = facts.get("actual")
    if outcome is None or not math.isfinite(float(outcome)):
        return pending("missing_outcome")
    outcome = float(outcome)
    if "yards" not in q["market"] and (outcome < 0 or not outcome.is_integer()):
        raise ValueError("Invalid count statistic")
    delta = outcome - float(q["line"])
    won = delta > 0 if q["side"] == "over" else delta < 0
    if q["side"] == "over" and facts.get("second_half_any_play") is not True:
        if type(facts.get("second_half_any_play")) is not bool:
            return pending("second_half_participation_unknown")
        if type(facts.get("injury_or_illness")) is not bool:
            return pending("injury_evidence_unknown")
        if facts["injury_or_illness"]:
            if (
                not facts.get("injury_statement_at")
                or not facts.get("team_or_league_source")
                or facts.get("injury_confirmation_is_team_or_league") is not True
                or not facts.get("injury_source_sha256")
                or not q.get("kickoff_at")
                or utc(facts["injury_statement_at"]) < utc(q["kickoff_at"])
                or utc(facts["injury_statement_at"]) > utc(now)
            ):
                return pending("official_injury_confirmation_missing")
            timely = utc(facts["injury_statement_at"]) <= utc(
                facts["completed_at"]
            ) + timedelta(hours=2)
            if timely:
                if type(facts.get("unconditionally_determined")) is not bool:
                    return pending("unconditional_settlement_exception_unresolved")
                if facts["unconditionally_determined"] is True and not facts.get(
                    "unconditional_source_sha256"
                ):
                    return pending("unconditional_exception_provenance_missing")
                if facts["unconditionally_determined"] is False:
                    return {
                        "status": "void",
                        "reason": "qualifying_first_half_injury_or_illness",
                        "paper_profit": 0.0,
                    }
            elif facts.get("confirmation_window_complete") is not True:
                return pending("confirmation_window_not_verified_complete")
    status = "push" if delta == 0 else "win" if won else "loss"
    return {
        "status": status,
        "actual": outcome,
        "reason": "verified_native_full_game_settlement",
        "paper_profit": 0.0
        if status == "push"
        else float(q["decimal_odds"]) - 1
        if won
        else -1.0,
    }


def quote_input(row):
    """Bookmaker/jurisdiction metadata is not inferred from the brand name."""
    from scripts.build_slate import MARKETS

    return {
        "game_id": row.get("game_id"),
        "player_id": row.get("player_id"),
        "market": {v: k for k, v in MARKETS.items()}.get(row.get("model_market")),
        "side": str(row.get("side", "")).lower(),
        "line": row.get("line"),
        "decimal_odds": row.get("decimal_odds"),
        "bookmaker": row.get("bookmaker"),
        "quoted_at": row.get("provider_updated_at"),
        "source": "SportsGameOdds authenticated full-game straight quote",
        "provider_response_sha256": row.get("raw_sha256"),
        "jurisdiction": row.get("jurisdiction"),
        "jurisdiction_source": row.get("jurisdiction_source"),
        "jurisdiction_verified": row.get("jurisdiction_verified") is True,
        "early_exit_plus": False,
        "period": "full_game",
        "bet_type": "straight",
    }


def is_draftkings(name):
    """Never allow a brand spelling/region suffix to enter the generic ledger."""
    import re

    return re.sub("[^a-z]", "", str(name).casefold()).startswith("draftkings")


def quote_identity(record):
    return digest(
        {
            k: record[k]
            for k in [
                "bookmaker",
                "jurisdiction",
                "game_id",
                "player_id",
                "market",
                "side",
                "line",
                "decimal_odds",
                "quoted_at",
                "settlement_rule",
            ]
        }
    )
