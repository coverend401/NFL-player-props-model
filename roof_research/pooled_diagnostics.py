"""Matched-count ranking diagnostics. No new fitting or retrospective selection."""

import numpy as np


def rankings(rows):
    result = []
    for method, g in rows.groupby("method"):
        pool = g[g.candidate].copy()
        pool["raw_same_side_probability"] = np.where(
            pool.side.eq("over"),
            pool[["p_open", "p_closed"]].min(axis=1),
            1 - pool[["p_open", "p_closed"]].max(axis=1),
        )
        # Compare both rankings on exactly the same player-market/threshold/side
        # pool and selection count. This conditional benchmark is not the old
        # abstaining roof policy, nor independent sportsbook validation.
        for engine, keys, n in [
            ("top_picks", ["season", "week"], 12),
            ("top_two", ["game_id"], 2),
        ]:
            versions = {}
            for name, column in [
                ("uncalibrated_same_pool", "raw_same_side_probability"),
                ("calibrated_conservative", "conservative"),
            ]:
                ranked = pool.sort_values(
                    [column, "game_id", "player_id", "market"],
                    ascending=[False, True, True, True],
                ).drop_duplicates(["game_id", "player_id"])
                chosen = ranked.groupby(keys, group_keys=False).head(n)
                versions[name] = chosen
            a, b = versions.values()
            if len(a) != len(b):
                raise ValueError("Unmatched ranking counts")
            for name, chosen in versions.items():
                rates = chosen.groupby(["season", "week"]).hit.mean()
                result.append(
                    {
                        "method": method,
                        "engine": engine,
                        "ranking": name,
                        "n": len(chosen),
                        "hypothetical_hit_rate": float(chosen.hit.mean())
                        if len(chosen)
                        else None,
                        "weekly_worst": float(rates.min()) if len(rates) else None,
                        "weekly_sd": float(rates.std()) if len(rates) > 1 else None,
                        "genuine_bookmaker_prices": False,
                        "roi": None,
                        "joint_probability": None,
                    }
                )
    return result


def matched_comparisons(rows):
    reports = []
    for method, g in rows.groupby("method"):
        pool = g[g.candidate].copy()
        pool["raw_same_side_probability"] = np.where(
            pool.side.eq("over"),
            pool[["p_open", "p_closed"]].min(axis=1),
            1 - pool[["p_open", "p_closed"]].max(axis=1),
        )
        for engine, keys, n in [
            ("top_picks", ["season", "week"], 12),
            ("top_two", ["game_id"], 2),
        ]:
            summaries = []
            for column in ("raw_same_side_probability", "conservative"):
                chosen = (
                    pool.sort_values(
                        [column, "game_id", "player_id", "market"],
                        ascending=[False, True, True, True],
                    )
                    .drop_duplicates(["game_id", "player_id"])
                    .groupby(keys, group_keys=False)
                    .head(n)
                )
                summaries.append(
                    chosen.groupby(["season", "week"]).hit.agg(["sum", "count"])
                )
            a, b = summaries
            if not a.index.equals(b.index) or not a["count"].equals(b["count"]):
                raise ValueError("Different weekly populations")
            rng = np.random.default_rng(4100)
            ix = rng.integers(0, len(a), size=(500, len(a)))
            delta = b["sum"].to_numpy() - a["sum"].to_numpy()
            counts = a["count"].to_numpy()
            sample = delta[ix].sum(axis=1) / counts[ix].sum(axis=1)
            reports.append(
                {
                    "method": method,
                    "engine": engine,
                    "n": int(counts.sum()),
                    "weeks": len(a),
                    "hit_rate_change": float(delta.sum() / counts.sum()),
                    "paired_week_low95": float(np.quantile(sample, 0.025)),
                    "paired_week_high95": float(np.quantile(sample, 0.975)),
                    "p": float((1 + np.sum(sample <= 0)) / 501),
                }
            )
    adjusted = 0.0
    for i, r in enumerate(sorted(reports, key=lambda x: x["p"])):
        adjusted = max(adjusted, min(1.0, r["p"] * (len(reports) - i)))
        r["holm_p"] = adjusted
    return reports
