"""One fixed, non-promotable sensitivity-shrinkage test; never weekly retuning."""

import numpy as np


def evaluate(frame):
    """Observed-condition point diagnostic, not an unknown-roof selection backtest.

    The half-gap rule was fixed before this comparison. Annual point models
    were already fit chronologically. Repeated cumulative reads are exploratory
    monitoring, never fresh independent holdouts or permission to promote.
    """
    rows = []
    for market, d in frame.groupby("market"):
        d = d[
            d.roof.isin(["open", "closed"])
            & d.actual.notna()
            & d.outcome_status.eq("scored")
        ].copy()
        if d.empty:
            continue
        base = np.where(d.roof.eq("open"), d.enhanced_open, d.enhanced_closed)
        midpoint = (d.enhanced_open + d.enhanced_closed) / 2
        candidate = (base + midpoint) / 2
        be = abs(base - d.actual)
        ce = abs(candidate - d.actual)
        d["gain"] = be - ce
        grouped = d.groupby("game_id").gain.agg(["sum", "count"])
        rng = np.random.default_rng(4100)
        ix = rng.integers(0, len(grouped), size=(500, len(grouped)))
        boots = grouped["sum"].to_numpy()[ix].sum(axis=1) / grouped["count"].to_numpy()[
            ix
        ].sum(axis=1)
        weeks = d.game_id.str.split("_").str[:2].str.join("_").nunique()
        rows.append(
            {
                "market": market,
                "n": len(d),
                "weeks": int(weeks),
                "baseline_mae": float(be.mean()),
                "candidate_mae": float(ce.mean()),
                "relative_gain": float((be.mean() - ce.mean()) / be.mean())
                if be.mean()
                else 0.0,
                "paired_game_bootstrap_lower95": float(np.quantile(boots, 0.025)),
                "paired_game_bootstrap_upper95": float(np.quantile(boots, 0.975)),
                "p": float((1 + np.sum(boots <= 0)) / 501),
            }
        )
    adjusted = 0.0
    for i, r in enumerate(sorted(rows, key=lambda r: r["p"])):
        adjusted = max(adjusted, min(1.0, r["p"] * (len(rows) - i)))
        r["holm_p"] = adjusted
        r["statistical_gate_pass"] = bool(
            r["n"] >= 100
            and r["weeks"] >= 8
            and r["relative_gain"] >= 0.02
            and r["paired_game_bootstrap_lower95"] > 0
            and adjusted <= 0.05
        )
    return {
        "method": "half_roof_sensitivity_shrinkage_fixed_v1",
        "markets": rows,
        "promotion": "RETAIN_CHAMPION",
        "independent_final_test": False,
        "reason": "Observed-condition retrospective diagnostic only; no independently reserved prospective holdout or validated selection gain",
        "repeated_cumulative_reviews_are_not_fresh_tests": True,
    }
