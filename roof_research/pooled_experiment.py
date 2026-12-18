"""One finite chronological comparison, using the archived point forecasts only."""

import json
from pathlib import Path

import numpy as np
import pandas as pd

from season_intelligence.probability import HurdleEmpirical
from stage1b.data import MARKETS
from weekly_learning.store import ROOT, encoded, sha

from .pooled import Calibrator

PROTOCOL = Path(__file__).with_name("pooled_protocol.json")
OUTPUT = ROOT / "experiments/odds_roof_evidence/20261204"
SOURCE = ROOT / "experiments/roof_scenarios/roof-v1-20261204/historical_pairs.parquet"


def priced(rows, law, quantiles, both=False):
    result = []
    for r in rows.to_dict("records"):
        line = max(
            0.5,
            float(
                np.floor(
                    (r["baseline_open"] + r["baseline_closed"]) / 2
                    + quantiles[r["threshold_group"]]
                )
                + 0.5
            ),
        )
        roofs = (
            ("open", "closed")
            if both
            else (("closed",) if r["roof"] in ("closed", "dome") else ("open",))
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
        item.update(line=line, observed=float(r["y"] > line))
        for roof in roofs:
            mu = r["baseline_" + roof]
            p = law.price(mu, r["position"], MARKETS[r["market"]][3], line)
            item["p_" + roof] = p["over"]
            item["width_" + roof] = (p["q95"] - p["q05"]) / max(abs(mu), 1)
        result.append(item)
    return pd.DataFrame(result)


def score(rows):
    p = rows.p.to_numpy()
    y = rows.observed.to_numpy()
    err = p - y
    return {
        "n": len(rows),
        "fixtures": int(rows.game_id.nunique()),
        "brier": float(np.mean(err**2)),
        "log_loss": float(
            np.mean(
                -y * np.log(np.clip(p, 1e-6, 1))
                - (1 - y) * np.log(np.clip(1 - p, 1e-6, 1))
            )
        ),
        "calibration_gap": float(abs(err.mean())),
    }


def run():
    if (OUTPUT / "pooled_report.json").exists():
        raise ValueError("Immutable completed experiment; do not retune")
    protocol = json.loads(PROTOCOL.read_text())
    d = pd.read_parquet(SOURCE, filters=[("season", "<=", 2025)])
    if not d.season.le(2025).all():
        raise ValueError("Final outcome seal")
    outputs = []
    for year in (2023, 2024, 2025):
        for market, allrows in d.groupby("market"):
            if year == 2023:
                fit = allrows[allrows.season.eq(2022) & allrows.week.le(8)]
                cal = allrows[allrows.season.eq(2022) & allrows.week.ge(9)]
            else:
                fit = allrows[allrows.season.lt(year - 1)]
                cal = allrows[allrows.season.eq(year - 1)]
            test = allrows[
                allrows.season.eq(year)
                & allrows.known_retractable
                & allrows.roof.isin(["open", "closed"])
            ]
            if len(test) == 0:
                continue
            if (
                not pd.to_datetime(fit.available_at, utc=True).max()
                < pd.to_datetime(cal.prediction_at, utc=True).min()
            ):
                raise ValueError("Future residual fit")
            if (
                not pd.to_datetime(cal.available_at, utc=True).max()
                < pd.to_datetime(test.prediction_at, utc=True).min()
            ):
                raise ValueError("Future calibration outcome")
            mu = np.where(
                fit.roof.isin(["dome", "closed"]),
                fit.baseline_closed,
                fit.baseline_open,
            )
            law = HurdleEmpirical().fit(mu, fit.y, fit.position)
            quantiles = np.quantile(fit.y - mu, [0.2, 0.5, 0.8])
            c = priced(cal, law, quantiles)
            t = priced(test, law, quantiles, both=True)
            c["condition"] = c.roof.isin(["closed", "dome"]).astype(int)
            c["raw"] = np.where(c.condition.eq(1), c.get("p_closed"), c.get("p_open"))
            for method in protocol["methods"]:
                model = Calibrator(method).fit(
                    c.raw,
                    c.observed,
                    c.condition,
                    c.position,
                    c.game_id,
                    c.season.astype(str) + "-" + c.week.astype(str),
                )
                e = t.copy()
                e["method"] = method
                for roof, condition in [("open", 0), ("closed", 1)]:
                    p, lo, hi = model.predict(
                        e["p_" + roof], np.repeat(condition, len(e)), e.position
                    )
                    e["cal_" + roof] = p
                    e["lower_" + roof] = lo
                    e["upper_" + roof] = hi
                min_over = e[["lower_open", "lower_closed"]].min(axis=1)
                min_under = 1 - e[["upper_open", "upper_closed"]].max(axis=1)
                e["side"] = np.where(min_over >= min_under, "over", "under")
                e["conservative"] = np.maximum(min_over, min_under)
                e["hit"] = np.where(e.side.eq("over"), e.observed, 1 - e.observed)
                e["p"] = np.where(e.roof.eq("closed"), e.cal_closed, e.cal_open)
                e["raw_p"] = np.where(e.roof.eq("closed"), e.p_closed, e.p_open)
                e["candidate"] = (
                    e.conservative.ge(0.5)
                    & (e.cal_open - e.cal_closed).abs().le(0.05)
                    & e.width_open.le(3)
                    & e.width_closed.le(3)
                    & e.history_n.ge(3)
                )
                e["effective_calibration_games"] = model.effective_games
                e["source_class"] = "hypothetical_threshold_no_bookmaker_quote"
                outputs.append(e)
    rows = pd.concat(outputs, ignore_index=True)
    reports = []
    for (market, method), g in rows.groupby(["market", "method"]):
        raw = g.copy()
        raw["p"] = raw.raw_p
        result = {
            "market": market,
            "method": method,
            "baseline": score(raw),
            "challenger": score(g),
        }
        # Paired equal-population game-cluster evidence, Holm controlled across
        # all eighteen preregistered comparisons. No selective deployment.
        delta = (g.raw_p - g.observed) ** 2 - (g.p - g.observed) ** 2
        units = (
            pd.DataFrame({"game": g.game_id, "delta": delta})
            .groupby("game")
            .delta.agg(["sum", "count"])
        )
        rng = np.random.default_rng(4100)
        ix = rng.integers(0, len(units), size=(500, len(units)))
        boot = units["sum"].to_numpy()[ix].sum(axis=1) / units["count"].to_numpy()[
            ix
        ].sum(axis=1)
        result.update(
            brier_gain=float(delta.mean()),
            paired_low95=float(np.quantile(boot, 0.025)),
            paired_high95=float(np.quantile(boot, 0.975)),
            p=float((1 + np.sum(boot <= 0)) / 501),
            observed_open_fixtures=int(g[g.roof.eq("open")].game_id.nunique()),
            shadow_candidates=int(g.candidate.sum()),
        )
        reports.append(result)
    prior = 0.0
    for i, r in enumerate(sorted(reports, key=lambda r: r["p"])):
        prior = max(prior, min(1.0, r["p"] * (len(reports) - i)))
        r["holm_p"] = prior
        r["promotion"] = False
    selected = rows[rows.candidate].copy()
    ranking = []
    for method, g in selected.groupby("method"):
        g = g.sort_values("conservative", ascending=False).drop_duplicates(
            ["game_id", "player_id"]
        )
        for kind, keys, n in [
            ("top_picks", ["season", "week"], 12),
            ("top_two", ["game_id"], 2),
        ]:
            top = g.groupby(keys, group_keys=False).head(n)
            weeks = top.groupby(["season", "week"]).hit.mean()
            ranking.append(
                {
                    "method": method,
                    "engine": kind,
                    "n": len(top),
                    "fixtures": int(top.game_id.nunique()),
                    "hypothetical_hit_rate": float(top.hit.mean())
                    if len(top)
                    else None,
                    "weekly_sd": float(weeks.std()) if len(weeks) > 1 else None,
                    "weekly_worst": float(weeks.min()) if len(weeks) else None,
                    "roi": None,
                    "joint_probability": None,
                }
            )
    report = {
        "protocol": protocol,
        "metrics": reports,
        "shadow_rankings": ranking,
        "by_season_roof": [
            {"season": int(year), "method": method, "roof": roof, **score(g)}
            for (year, method, roof), g in rows.groupby(["season", "method", "roof"])
        ],
        "promotion": "RETAIN_ORIGINAL_ROOF_RESTRICTION",
        "new_live_selections": 0,
        "reason": "Fewer than 100 independent observed-open validation fixtures per market; inspected retrospective history; no real quotes or verified historical T60 announcements",
        "baseline_restriction_additional_selections": 0,
        "independent_final_test": False,
        "coverage_is_not_accuracy": "Shadow thresholds and donor pooling do not establish genuine sportsbook reliability or returns",
    }
    OUTPUT.mkdir(exist_ok=True, parents=True)
    rows.to_parquet(OUTPUT / "pooled_predictions.parquet", index=False)
    (OUTPUT / "pooled_report.json").write_text(encoded(report))
    (OUTPUT / "pooled_provenance.json").write_text(
        encoded(
            {
                "source_sha256": sha(SOURCE),
                "protocol_sha256": sha(PROTOCOL),
                "code_sha256": sha(__file__),
                "point_models_retrained": False,
                "outcomes": "2022-2025 only",
            }
        )
    )
    print("Completed pooled/partial comparison:", len(rows), "rows; live admissions: 0")


if __name__ == "__main__":
    run()
