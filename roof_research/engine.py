"""Line-specific conservative roof decisions; no provider or journal side effects."""

import json
import math
from pathlib import Path
from statistics import NormalDist

POLICY = json.loads(Path(__file__).with_name("protocol.json").read_text())
IDENTITY = (
    "game_id",
    "player_id",
    "market",
    "side",
    "line",
    "decimal_odds",
    "bookmaker",
    "quoted_at",
)


def wilson_lower(successes, n):
    if n <= 0 or not 0 <= successes <= n:
        raise ValueError("Invalid reliability counts")
    z = NormalDist().inv_cdf(0.975)
    p = successes / n
    return (
        p + z * z / (2 * n) - z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n))
    ) / (1 + z * z / n)


def decide(opened, closed, *, genuine_quote=False, promotion_approved=False):
    """Both inputs must be priced/admitted independently by the existing engine.

    Accepts only identical genuine quotes for actionable eligibility. A shadow
    decision is not a recommended bet, even if every statistical gate passes.
    """
    reasons = []
    if opened.get("side") not in ("over", "under"):
        reasons.append("invalid_selection_direction")
    if genuine_quote and any(not opened.get(k) for k in IDENTITY):
        reasons.append("incomplete_genuine_quote")
    if any(opened.get(k) != closed.get(k) for k in IDENTITY):
        reasons.append("scenario_quote_identity_mismatch")
    if opened.get("roof") != "open" or closed.get("roof") != "closed":
        reasons.append("missing_labelled_scenarios")
    probabilities, lower = [], []
    for scenario in (opened, closed):
        p = scenario.get("probability")
        n, wins = scenario.get("calibration_n", 0), scenario.get("calibration_wins", 0)
        numeric = (
            p,
            scenario.get("relative_interval_width"),
            scenario.get("calibration_gap"),
            scenario.get("cluster_lower"),
        )
        if any(
            not isinstance(x, (int, float)) or not math.isfinite(x) for x in numeric
        ):
            reasons.append("invalid_scenario_statistics")
            continue
        if (
            not 0 <= p <= 1
            or not 0 <= wins <= n
            or n < POLICY["minimum_cell_player_games"]
            or scenario.get("calibration_weeks", 0) < POLICY["minimum_cell_weeks"]
        ):
            reasons.append("insufficient_scenario_calibration")
            continue
        if abs(scenario["calibration_gap"]) > POLICY["maximum_cell_calibration_gap"]:
            reasons.append("scenario_calibration_failure")
        if (
            not 0
            <= scenario["relative_interval_width"]
            <= POLICY["maximum_relative_interval_width"]
        ):
            reasons.append("scenario_uncertainty_excessive")
        if scenario.get("independently_eligible") is not True:
            reasons.append("existing_selection_criteria_failed")
        probabilities.append(p)
        if not 0 <= scenario["cluster_lower"] <= 1:
            reasons.append("invalid_cluster_uncertainty")
        lower.append(min(p, wilson_lower(wins, n), scenario["cluster_lower"]))
    conservative = min(lower) if len(lower) == 2 else None
    if (
        len(probabilities) == 2
        and abs(probabilities[0] - probabilities[1])
        > POLICY["maximum_scenario_probability_difference"]
    ):
        reasons.append("material_scenario_disagreement")
    if (
        conservative is None
        or conservative < POLICY["minimum_conservative_probability"]
    ):
        reasons.append("conservative_probability_below_requirement")
    try:
        line = float(opened["line"])
        odds = float(opened["decimal_odds"]) if genuine_quote else None
        if not math.isfinite(line) or line < 0.5 or line.is_integer():
            reasons.append("unsupported_line_or_push")
        if genuine_quote and (not math.isfinite(odds) or not 1 < odds <= 1000):
            reasons.append("invalid_quoted_price")
    except (KeyError, TypeError, ValueError):
        reasons.append("invalid_quote")
    passed = not reasons
    return {
        "schema": "roof_decision_v1",
        "policy": POLICY["version"],
        **{k: opened.get(k) for k in IDENTITY},
        "status": "scenario_robust_shadow" if passed else "scenario_restricted",
        "statistical_pass": passed,
        "actionable": passed and genuine_quote and promotion_approved,
        "conservative_probability": conservative,
        "scenario_probabilities": probabilities,
        "conservative_ev": conservative * odds - 1
        if passed and genuine_quote
        else None,
        "reasons": sorted(set(reasons)),
        "joint_probability": None,
    }


def evaluate_quote(
    raw, scenario_forecasts, reliability, *, now, promotion_approved=False
):
    """Use unchanged admission, pricing and availability gates for each scenario.

    Caller supplies the separately certified scenario frames and externally
    validated reliability cells. No low/high midpoint can enter this interface.
    """
    from selection_learning.engine import admit_quote, evaluate

    results = []
    for roof in ("open", "closed"):
        frame = scenario_forecasts[roof]
        quote, _row = admit_quote(raw, frame, now=now)
        result = evaluate(raw, frame, now=now)
        if result["status"] == "probability_unavailable":
            return {
                "actionable": False,
                "statistical_pass": False,
                "status": "scenario_restricted",
                "reasons": ["scenario_probability_unavailable"],
            }
        cell = reliability(roof, result)
        results.append(
            {
                **quote,
                **cell,
                "roof": roof,
                "probability": result["hit_probability"],
                "relative_interval_width": result["relative_width"],
                "independently_eligible": result["status"] == "WATCH",
            }
        )
    return decide(*results, genuine_quote=True, promotion_approved=promotion_approved)
