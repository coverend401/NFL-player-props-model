"""Bounded, offline chronological roof experiment. No 2026 outcomes are opened."""

import hashlib
import json
from pathlib import Path
from types import FunctionType

import joblib
import numpy as np
import pandas as pd

from scripts.train_all_markets import MARKETS as CONFIG
from season_intelligence.data import CERTIFIED, reconciled_source
from season_intelligence.probability import HurdleEmpirical
from stage1b.data import MARKETS
from weekly_learning.store import ROOT, encoded, sha

from .engine import POLICY, decide

OUTPUT = ROOT / "experiments/roof_scenarios" / POLICY["version"]
HISTORY = ROOT / "experiments/season_intelligence/sunday-20261121-v1"


def historical_pairs():
    # Physical parquet filters apply before materialising outcomes. No 2026 results.
    source, audit = FunctionType(
        reconciled_source.__code__,
        dict(reconciled_source.__globals__, FILTERS=[("season", "<=", 2025)]),
    )()
    panel = pd.read_parquet(
        HISTORY / "historical_predictions.parquet", filters=[("season", "<=", 2025)]
    )
    selection = json.loads((HISTORY / "selection.json").read_text())
    schedule = pd.read_parquet(
        CERTIFIED / "schedule.parquet",
        columns=["game_id", "season", "roof", "stadium_id", "stadium"],
        filters=[("season", "<=", 2025)],
    )
    schedule["known_retractable"] = False
    for year in range(2022, 2026):
        prior = schedule[
            schedule.season.lt(year) & schedule.roof.isin(["open", "closed"])
        ]
        venues = set(prior.stadium_id.dropna())
        ix = schedule.season.eq(year)
        schedule.loc[ix, "known_retractable"] = schedule.loc[ix].stadium_id.isin(venues)
    out, provenance = [], {}
    for key, cfg in CONFIG.items():
        market = cfg.get("model_name", key)
        hist = panel[panel.market.eq(market)].copy()
        cols = cfg["features"]
        data = source[["game_id", "player_id"] + cols].drop_duplicates(
            ["game_id", "player_id"]
        )
        hist = hist.drop(columns=[c for c in cols if c in hist]).merge(
            data, on=["game_id", "player_id"], validate="one_to_one"
        )
        for year, rows in hist.groupby("season", sort=True):
            path = (
                ROOT
                / f"experiments/script_adjustment/numerical-20261121-v5/chronological_backbones/{market}-{year}.joblib"
            )
            bundle = joblib.load(path)
            if (
                pd.Timestamp(bundle["last_training_outcome"])
                >= pd.to_datetime(rows.prediction_at, utc=True).min()
            ):
                raise ValueError("Future model outcomes")
            provenance[str(path.relative_to(ROOT))] = sha(path)
            x = rows[cols].copy()
            if x.isna().any().any():
                raise ValueError("Replay feature incompleteness")
            for roof, indoor in [("open", 0.0), ("closed", 1.0)]:
                x["indoor"] = indoor
                rows["baseline_" + roof] = (
                    x[cols[0]]
                    if bundle["model"] is None
                    else bundle["model"].predict(x)
                )
            # Existing enhanced point methods have no roof input. Preserve their
            # actual output, not an invented scaled baseline roof effect.
            rule = selection[market]
            admitted = rule["retrospective_point_gate"]
            for roof in ("open", "closed"):
                rows["mu_" + roof] = (
                    rows[rule["research_point_method"]]
                    if admitted
                    else rows["baseline_" + roof]
                )
            rows["method"] = rule["research_point_method"]
            out.append(
                rows[
                    [
                        "game_id",
                        "player_id",
                        "market",
                        "position",
                        "team",
                        "opponent_team",
                        "season",
                        "week",
                        "prediction_at",
                        "available_at",
                        "history_n",
                        "y",
                        "baseline",
                        "baseline_open",
                        "baseline_closed",
                        "mu_open",
                        "mu_closed",
                        "method",
                    ]
                ]
            )
    result = pd.concat(out, ignore_index=True).merge(
        schedule, on=["game_id", "season"], validate="many_to_one"
    )
    result["mu_actual"] = np.where(
        result.roof.isin(["closed", "dome"]), result.mu_closed, result.mu_open
    )
    result["baseline_actual"] = np.where(
        result.roof.isin(["closed", "dome"]),
        result.baseline_closed,
        result.baseline_open,
    )
    result["threshold_group"] = [
        int(hashlib.sha256(f"{g}/{p}/{m}".encode()).hexdigest()[:8], 16) % 3
        for g, p, m in zip(result.game_id, result.player_id, result.market)
    ]
    return result, {
        "source": audit,
        "models": provenance,
        "history_sha256": sha(HISTORY / "historical_predictions.parquet"),
        "schedule_sha256": sha(CERTIFIED / "schedule.parquet"),
    }


def price_rows(laws, rows, residual_quantiles):
    records = []
    for r in rows.to_dict("records"):
        line = max(
            0.5,
            float(
                np.floor(
                    (r["mu_open"] + r["mu_closed"]) / 2
                    + residual_quantiles[r["threshold_group"]]
                )
                + 0.5
            ),
        )
        item = {
            k: r[k]
            for k in [
                "game_id",
                "player_id",
                "market",
                "position",
                "season",
                "week",
                "roof",
                "y",
                "history_n",
            ]
        }
        item.update(line=line, threshold_kind="hypothetical_not_bookmaker")
        for roof, law in laws.items():
            priced = law.price(
                r["mu_" + roof], r["position"], MARKETS[r["market"]][3], line
            )
            item["p_" + roof] = priced["over"]
            item["covered_" + roof] = float(priced["q05"] <= r["y"] <= priced["q95"])
            item["absolute_width_" + roof] = priced["q95"] - priced["q05"]
            item["width_" + roof] = (priced["q95"] - priced["q05"]) / max(
                abs(r["mu_" + roof]), 1
            )
        item["observed_over"] = float(r["y"] > line)
        records.append(item)
    return pd.DataFrame(records)


def cell_evidence(calibration, roof, p, side, position):
    d = calibration[
        (calibration.roof.eq(roof)) & calibration.position.eq(position)
    ].copy()
    ps = d["p_" + roof] if side == "over" else 1 - d["p_" + roof]
    ys = d.observed_over if side == "over" else 1 - d.observed_over
    low = np.floor(min(p, 0.899999) * 10) / 10
    keep = ps.ge(low) & ps.lt(low + 0.1) & ps.ge(0.1) & ps.le(0.9)
    n = int(keep.sum())
    lower = 0.0
    if n >= POLICY["minimum_cell_player_games"]:
        units = (
            pd.DataFrame({"game_id": d.loc[keep, "game_id"], "win": ys[keep]})
            .groupby("game_id")
            .win.agg(["sum", "count"])
        )
        rng = np.random.default_rng(POLICY["cluster_bootstrap_seed"])
        ix = rng.integers(
            0, len(units), size=(POLICY["cluster_bootstrap_replicates"], len(units))
        )
        samples = units["sum"].to_numpy()[ix].sum(axis=1) / units["count"].to_numpy()[
            ix
        ].sum(axis=1)
        lower = float(np.quantile(samples, 0.025))
    return {
        "cluster_lower": lower,
        "calibration_n": n,
        "calibration_wins": float(ys[keep].sum()),
        "calibration_weeks": int(
            d.loc[keep, ["season", "week"]].drop_duplicates().shape[0]
        ),
        "calibration_gap": float(abs(ps[keep].mean() - ys[keep].mean())) if n else 1.0,
    }


def evaluate_folds(pairs):
    records, missing = [], []
    for year in (2023, 2024, 2025):
        for market in MARKETS:
            d = pairs[
                pairs.market.eq(market)
                & pairs.known_retractable
                & pairs.roof.isin(["open", "closed"])
            ]
            # Three disjoint periods: residual fitting, reliability calibration,
            # and later evaluation. Current evaluation outcomes cannot enter a gate.
            train = d[d.season.lt(year - 1)]
            cal = d[d.season.eq(year - 1)]
            test = d[d.season.eq(year)]
            if len(test) == 0 or len(cal) == 0:
                missing.append(
                    {
                        "season": year,
                        "market": market,
                        "reason": "no_calibration_or_test",
                    }
                )
                continue
            laws = {}
            for roof in ("open", "closed"):
                t = train[train.roof.eq(roof)]
                if len(t) < 100:
                    break
                if (
                    not pd.to_datetime(t.available_at, utc=True).max()
                    < pd.to_datetime(cal.prediction_at, utc=True).min()
                ):
                    raise ValueError("Probability fit is not earlier than calibration")
                laws[roof] = HurdleEmpirical().fit(t.mu_actual, t.y, t.position)
            if len(laws) != 2:
                missing.append(
                    {
                        "season": year,
                        "market": market,
                        "reason": "fewer_than_100_prior_observed_games_per_roof",
                    }
                )
                continue
            quantiles = np.quantile(train.y - train.mu_actual, [0.2, 0.5, 0.8])
            calibrated = price_rows(laws, cal, quantiles)
            tested = price_rows(laws, test, quantiles)
            if (
                not pd.to_datetime(cal.available_at, utc=True).max()
                < pd.to_datetime(test.prediction_at, utc=True).min()
            ):
                raise ValueError("Calibration outcome not available before evaluation")
            for r in tested.to_dict("records"):
                alternatives = []
                for side in ("over", "under"):
                    scenarios = []
                    for roof in ("open", "closed"):
                        p = r["p_" + roof] if side == "over" else 1 - r["p_" + roof]
                        cell = cell_evidence(calibrated, roof, p, side, r["position"])
                        scenarios.append(
                            {
                                **r,
                                **cell,
                                "roof": roof,
                                "side": side,
                                "probability": p,
                                "relative_interval_width": r["width_" + roof],
                                "independently_eligible": r["history_n"] >= 3
                                and 0.5 <= p <= 0.9,
                            }
                        )
                    decision = decide(*scenarios)
                    decision["minimum_scenario_calibration_n"] = min(
                        v["calibration_n"] for v in scenarios
                    )
                    decision["minimum_scenario_calibration_weeks"] = min(
                        v["calibration_weeks"] for v in scenarios
                    )
                    alternatives.append(
                        {
                            **r,
                            **decision,
                            "side": side,
                            "hit": r["observed_over"]
                            if side == "over"
                            else 1 - r["observed_over"],
                        }
                    )
                records.append(
                    max(
                        alternatives,
                        key=lambda x: (
                            x["statistical_pass"],
                            x["conservative_probability"] or -1,
                        ),
                    )
                )
    return pd.DataFrame(records), missing


def metrics(pairs, decisions):
    point = []
    for (market, roof), d in pairs[
        pairs.known_retractable & pairs.roof.isin(["open", "closed"])
    ].groupby(["market", "roof"]):
        point.append(
            {
                "market": market,
                "observed_roof": roof,
                "n": len(d),
                "baseline_mae": float(abs(d.baseline_actual - d.y).mean()),
                "enhanced_mae": float(abs(d.mu_actual - d.y).mean()),
                "enhanced_bias": float((d.mu_actual - d.y).mean()),
                "baseline_mean_roof_range": float(
                    abs(d.baseline_open - d.baseline_closed).mean()
                ),
                "enhanced_mean_roof_range": float(abs(d.mu_open - d.mu_closed).mean()),
            }
        )
    summary = {"point_metrics": point, "probability_evaluation_n": len(decisions)}
    if len(decisions):
        p = np.where(decisions.roof.eq("open"), decisions.p_open, decisions.p_closed)
        y = decisions.observed_over.to_numpy()
        summary["observed_condition_probability"] = {
            "brier": float(np.mean((p - y) ** 2)),
            "log_loss": float(
                np.mean(
                    -y * np.log(np.clip(p, 1e-6, 1 - 1e-6))
                    - (1 - y) * np.log(np.clip(1 - p, 1e-6, 1 - 1e-6))
                )
            ),
            "calibration_gap": float(abs(p.mean() - y.mean())),
        }
        selected = decisions[decisions.statistical_pass].copy()
        summary["selected_player_market_games"] = len(selected)
        summary["maximum_minimum_scenario_cell_n"] = int(
            decisions.minimum_scenario_calibration_n.max()
        )
        summary["probability_by_season_market_roof"] = []
        for (year, market, roof), g in decisions.groupby(["season", "market", "roof"]):
            ps = g["p_" + roof].to_numpy()
            ys = g.observed_over.to_numpy()
            summary["probability_by_season_market_roof"].append(
                {
                    "season": int(year),
                    "market": market,
                    "roof": roof,
                    "n": len(g),
                    "brier": float(np.mean((ps - ys) ** 2)),
                    "calibration_gap": float(abs(ps.mean() - ys.mean())),
                    "coverage90": float(g["covered_" + roof].mean()),
                    "mean_width90": float(g["absolute_width_" + roof].mean()),
                }
            )
        summary["rejection_reasons"] = (
            decisions.explode("reasons").reasons.value_counts().to_dict()
        )
        # Distinct player per game; never fill weak slots. Threshold alternatives
        # are not multiple independent legs.
        selected = selected.sort_values(
            "conservative_probability", ascending=False
        ).drop_duplicates(["game_id", "player_id"])
        for name, keys, n in [
            ("top_picks", ["season", "week"], 12),
            ("top_two", ["game_id"], 2),
        ]:
            top = selected.groupby(keys, group_keys=False).head(n)
            weekly = top.groupby(["season", "week"]).hit.mean()
            summary[name] = {
                "n": len(top),
                "fixtures": int(top.game_id.nunique()),
                "weeks": len(weekly),
                "hit_rate": float(top.hit.mean()) if len(top) else None,
                "worst_week": float(weekly.min()) if len(weekly) else None,
                "median_week": float(weekly.median()) if len(weekly) else None,
                "joint_probability": None,
                "roi": None,
            }
        summary["probability_by_market"] = [
            {"market": m, "n": len(d), "selected": int(d.statistical_pass.sum())}
            for m, d in decisions.groupby("market")
        ]
    summary.update(
        promotion="NOT_ELIGIBLE",
        reason="No verified historical T-60 roof/quote vintages or independent prospective subset calibration; shadow challenger only",
        restriction_baseline_additional_selections=0,
        restriction_baseline_hit_rate=None,
        paired_noninferiority="Not identifiable against an abstaining unknown-roof baseline",
        accumulator_reliability="Unestablished; no joint model or genuine historical tickets",
        commercial_returns=None,
        independent_final_test=False,
    )
    return summary


def run():
    OUTPUT.mkdir(parents=True, exist_ok=True)
    # Cache only this immutable protocol/source run; never overwrite an experiment.
    if (OUTPUT / "report.json").exists():
        raise ValueError("Experiment already completed; use its recorded results")
    pairs, provenance = historical_pairs()
    pairs.to_parquet(OUTPUT / "historical_pairs.parquet", index=False)
    decisions, missing = evaluate_folds(pairs)
    if len(decisions):
        decisions.to_parquet(OUTPUT / "hypothetical_decisions.parquet", index=False)
    report = metrics(pairs, decisions)
    report["missing_folds"] = missing
    (OUTPUT / "report.json").write_text(encoded(report))
    (OUTPUT / "provenance.json").write_text(
        encoded(
            {
                **provenance,
                "protocol_sha256": sha(Path(__file__).with_name("protocol.json")),
                "code_sha256": sha(Path(__file__)),
                "outcome_seal_respected": "historical reads physically limited to season<=2025",
            }
        )
    )
    print(
        json.dumps(
            {
                k: v
                for k, v in report.items()
                if k not in ["point_metrics", "missing_folds"]
            },
            default=str,
        )
    )


def assert_decisions_equal(expected, stored):
    # Arrow returns nested list columns as ndarray objects. Canonicalise only
    # those containers, retaining exact element values and order. Numerical
    # forecast/probability columns still require exact float equality.
    expected, stored = expected.copy(), stored.copy()
    for frame in (expected, stored):
        for column in ("reasons", "scenario_probabilities"):
            frame[column] = frame[column].map(
                lambda v: json.dumps(list(v), allow_nan=False)
            )
    pd.testing.assert_frame_equal(expected, stored, check_exact=True)


def verify():
    """Exact offline replay; never overwrites the immutable recorded experiment."""
    expected, _ = historical_pairs()
    stored = pd.read_parquet(OUTPUT / "historical_pairs.parquet")
    pd.testing.assert_frame_equal(expected, stored, check_exact=True)
    decisions, _ = evaluate_folds(expected)
    assert_decisions_equal(
        decisions, pd.read_parquet(OUTPUT / "hypothetical_decisions.parquet")
    )
    print("Exact historical point/scenario/decision replay passed; champion unchanged")


if __name__ == "__main__":
    import argparse

    parser = argparse.ArgumentParser()
    parser.add_argument("--verify", action="store_true")
    args = parser.parse_args()
    verify() if args.verify else run()
