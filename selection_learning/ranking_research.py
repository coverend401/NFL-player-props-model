"""Finite prospective ranking comparisons; never replaces displayed champion picks."""

import hashlib
import math
import re
from pathlib import Path

from .engine import eligible_quotes, rankings

VERSION = "matched-ranking-shadows-v1"


def stratum(r):
    # Compare actual quote pools at like market, direction, price and model
    # probability difficulty. A probability band is not independent calibration.
    boundaries = [1, 1.25, 1.5, 1.75, 2, 2.5, 3, float("inf")]
    odds = next(
        i
        for i in range(len(boundaries) - 1)
        if boundaries[i] <= r["decimal_odds"] < boundaries[i + 1]
    )
    return (
        r["market"],
        r["side"],
        odds,
        int(r["hit_probability"] * 10),
        r.get("line_type", "unspecified"),
    )


def matched(slots, pool, *, objective):
    chosen, used = [], set()
    for baseline in slots:
        choices = [
            r
            for r in pool
            if stratum(r) == stratum(baseline)
            and (r["game_id"], r["player_id"]) not in used
            and (objective != "game" or r["game_id"] == baseline["game_id"])
        ]
        if not choices:
            return None  # Do not claim an improvement by silently dropping hard slots.
        if objective == "top":

            def order(r):
                gap = r.get("calibration_gap")
                gap = (
                    gap if isinstance(gap, (int, float)) and math.isfinite(gap) else 1.0
                )
                return (
                    -(r["hit_probability"] - gap),
                    r["relative_width"],
                    r["role_variability"],
                    r["quote_id"],
                )
        else:

            def order(r):
                return (
                    r["role_variability"],
                    r["relative_width"],
                    -r["hit_probability"],
                    r["quote_id"],
                )

        best = min(choices, key=order)
        chosen.append(best["quote_id"])
        used.add((best["game_id"], best["player_id"]))
    return chosen


def freeze_comparison(records, now):
    pool = eligible_quotes(records, now=now)
    top, games = rankings(records, now=now)
    return {
        "version": VERSION,
        "implementation_sha256": hashlib.sha256(
            Path(__file__).read_bytes()
        ).hexdigest(),
        "scope": "Prospectively frozen shadow rankings only; unchanged champion; no probability recalibration or joint model",
        "matching": "Same count, market, side, decimal-price band, model-probability band and line type; Top 2 also same fixture. Coverage failures abstain, not wins.",
        "top": {
            "champion": [r["quote_id"] for r in top],
            "challenger": matched(top, pool, objective="top"),
        },
        "games": {
            g: {
                "champion": [r["quote_id"] for r in picks],
                "challenger": matched(picks, pool, objective="game"),
            }
            for g, picks in games.items()
        },
        "promotion": "DISABLED; >=8 prospective weeks, paired week uncertainty, multiplicity correction and no calibration/price/coverage regression required; owner approval still required",
    }


def evaluate(state):
    """First frozen slate decision; no selecting snapshots by their later hit rate."""
    import numpy as np

    from .store import validate

    states = state if isinstance(state, list) else [state]
    for item in states:
        validate(item)
    implementation = hashlib.sha256(Path(__file__).read_bytes()).hexdigest()
    quotes, results, snapshots = {}, {}, {}
    for event in [e for item in states for e in item["events"]]:
        p = event["payload"]
        if event["kind"] == "freeze":
            for r in p["records"]:
                if r["quote_id"] in quotes and quotes[r["quote_id"]] != r:
                    raise ValueError("Frozen quote identity changed")
                quotes[r["quote_id"]] = r
            shadow = p.get("ranking_shadows")
            if shadow is None or shadow["version"] != VERSION:
                continue
            if not re.fullmatch(
                r"[a-f0-9]{64}", str(shadow.get("implementation_sha256", ""))
            ):
                raise ValueError("Frozen ranking implementation identity missing")
            slates = {"_".join(r["game_id"].split("_")[:2]) for r in p["records"]}
            if len(slates) != 1:
                continue
            key = (shadow["implementation_sha256"], next(iter(slates)))
            if key not in snapshots:
                snapshots[key] = (event["at"], shadow)
        elif event["kind"] == "settlement":
            old = results.get(p["quote_id"])
            if old is not None and old != p:
                raise ValueError("Conflicting quoted outcome")
            results[p["quote_id"]] = p
    rows = []
    for (source, slate), (at, shadow) in sorted(snapshots.items()):
        for objective, blocks in [
            ("top_picks", [shadow["top"]]),
            ("top2", list(shadow["games"].values())),
        ]:
            a = [q for b in blocks for q in b["champion"]]
            b = [
                q
                for block in blocks
                if block["challenger"] is not None
                for q in block["challenger"]
            ]
            combined = set(a + b)
            status = "pending" if any(q not in results for q in combined) else "settled"
            if any(block["challenger"] is None for block in blocks):
                status = "unmatched_coverage_abstain"
            if any(q not in quotes for q in combined):
                raise ValueError("Ranking comparison references an unfrozen quote")
            # Pushes remain in stake accounting but cannot create a matched binary
            # advantage by dropping one method's void/push observations.
            if status == "settled" and any(
                results[q]["status"] == "push" for q in combined
            ):
                status = "push_affected_not_binary_comparable"
            if any(float(quotes[q]["line"]).is_integer() for q in combined):
                status = "integer_line_calibration_not_validated_for_comparison"
            row = {
                "slate": slate,
                "implementation_sha256": source,
                "frozen_at": at,
                "objective": objective,
                "status": status,
                "champion_n": len(a),
                "challenger_n": len(b),
            }
            if status == "settled" and a and b:
                row.update(
                    champion_hit_rate=float(
                        np.mean([results[q]["status"] == "win" for q in a])
                    ),
                    challenger_hit_rate=float(
                        np.mean([results[q]["status"] == "win" for q in b])
                    ),
                )
                for name, ids in [("champion", a), ("challenger", b)]:
                    row[name + "_mean_odds"] = float(
                        np.mean([quotes[q]["decimal_odds"] for q in ids])
                    )
                    row[name + "_paper_roi"] = float(
                        np.mean(
                            [
                                quotes[q]["decimal_odds"] - 1
                                if results[q]["status"] == "win"
                                else -1
                                for q in ids
                            ]
                        )
                    )
                    probabilities = np.array(
                        [quotes[q]["hit_probability"] for q in ids]
                    )
                    actual = np.array([results[q]["status"] == "win" for q in ids])
                    row[name + "_brier"] = float(np.mean((probabilities - actual) ** 2))
                    row[name + "_log_loss"] = float(
                        -np.mean(
                            actual * np.log(np.clip(probabilities, 1e-15, 1))
                            + (1 - actual)
                            * np.log(np.clip(1 - probabilities, 1e-15, 1))
                        )
                    )
            rows.append(row)
    summary = []
    implementations = {implementation} | {r["implementation_sha256"] for r in rows}
    for source, objective in [
        (s, o) for s in sorted(implementations) for o in ["top_picks", "top2"]
    ]:
        scored = [
            r
            for r in rows
            if r["objective"] == objective
            and r["implementation_sha256"] == source
            and "champion_hit_rate" in r
        ]
        deltas = np.array(
            [r["challenger_hit_rate"] - r["champion_hit_rate"] for r in scored]
        )
        ci = (
            np.quantile(
                np.random.default_rng(3122026)
                .choice(deltas, (2000, len(deltas)), replace=True)
                .mean(axis=1),
                [0.025, 0.975],
            ).tolist()
            if len(deltas) >= 8
            else None
        )
        familywise = (
            np.quantile(
                np.random.default_rng(3122026)
                .choice(deltas, (2000, len(deltas)), replace=True)
                .mean(axis=1),
                [0.0125, 0.9875],
            ).tolist()
            if len(deltas) >= 8
            else None
        )
        review = bool(
            source == implementation
            and familywise is not None
            and familywise[0] > 0
            and deltas.mean() >= 0.02
            and sum(r["champion_n"] for r in scored) >= 100
        )
        if scored:
            review &= bool(
                np.quantile([r["challenger_hit_rate"] for r in scored], 0.25)
                >= np.quantile([r["champion_hit_rate"] for r in scored], 0.25)
            )
            for metric, direction in [
                ("paper_roi", 1),
                ("brier", -1),
                ("log_loss", -1),
            ]:
                review &= bool(
                    direction
                    * np.mean(
                        [
                            r["challenger_" + metric] - r["champion_" + metric]
                            for r in scored
                        ]
                    )
                    >= 0
                )
        summary.append(
            {
                "objective": objective,
                "implementation_sha256": source,
                "current_implementation": source == implementation,
                "prospective_weeks": len(scored),
                "paired_legs_per_method": sum(r["champion_n"] for r in scored),
                "week_hit_rate_difference": float(deltas.mean())
                if len(deltas)
                else None,
                "paired_week95": ci,
                "familywise_week975": familywise,
                "review_eligible": review,
                "promotion": "RETAIN_CHAMPION; no automatic promotion authorised",
            }
        )
    return {
        "version": VERSION,
        "weekly": rows,
        "comparisons": summary,
        "scope": "Genuine quoted prospective shadow comparison only; first slate snapshot may have partial coverage; not a complete-ticket backtest or independent final holdout",
    }
