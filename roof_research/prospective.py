"""Predecision pooled shadows and gate-protected cumulative weekly evaluation."""

import hashlib
import json
from datetime import UTC, datetime

import joblib
import numpy as np
import pandas as pd

from scripts.build_slate import MARKETS as LABELS
from season_intelligence.probability import HurdleEmpirical
from stage1b.data import MARKETS
from weekly_learning.store import ROOT, encoded, sha

from .pooled import Calibrator
from .pooled_experiment import OUTPUT, PROTOCOL, SOURCE, priced

ARTIFACT = OUTPUT / "prospective_calibrators.joblib"
PROOF = OUTPUT / "prospective_calibrators.json"


def build():
    if ARTIFACT.exists() or PROOF.exists():
        raise ValueError("Immutable prospective calibrators already exist")
    data = pd.read_parquet(SOURCE, filters=[("season", "<=", 2025)])
    result = {}
    metadata = {}
    for market, rows in data.groupby("market"):
        fit = rows[rows.season.lt(2025)]
        cal = rows[rows.season.eq(2025)]
        mu = np.where(
            fit.roof.isin(["closed", "dome"]), fit.baseline_closed, fit.baseline_open
        )
        law = HurdleEmpirical().fit(mu, fit.y, fit.position)
        quantiles = np.quantile(fit.y - mu, [0.2, 0.5, 0.8])
        c = priced(cal, law, quantiles)
        inside = c.roof.isin(["closed", "dome"]).astype(int)
        raw = np.where(inside, c.get("p_closed"), c.get("p_open"))
        models = {
            m: Calibrator(m).fit(
                raw,
                c.observed,
                inside,
                c.position,
                c.game_id,
                c.season.astype(str) + "-" + c.week.astype(str),
            )
            for m in ("pooled", "partial_roof")
        }
        before = pd.to_datetime(cal.available_at, utc=True).max()
        result[market] = {
            "law": law,
            "models": models,
            "quantiles": quantiles,
            "fit_before": before.isoformat(),
        }
        metadata[market] = {
            "fit_before": before.isoformat(),
            "effective_calibration_games": c.game_id.nunique(),
            "calibration_season": 2025,
        }
    joblib.dump(result, ARTIFACT)
    PROOF.write_text(
        encoded(
            {
                "artifact_sha256": sha(ARTIFACT),
                "source_sha256": sha(SOURCE),
                "protocol_sha256": sha(PROTOCOL),
                "fitted_at": datetime.now(UTC).isoformat(),
                "markets": metadata,
                "status": "failed_historical_promotion_shadow_only",
            }
        )
    )
    print(
        "Frozen nine prospective probability shadows; original nine point models unchanged"
    )


def capture(store, directory, *, now=None):
    m = json.loads((directory / "manifest.json").read_text())
    identity = m["release_id"]
    now = pd.Timestamp(now or datetime.now(UTC))
    target = store.root / "roof_probability_shadows" / identity
    if target.exists():
        store.validate(target)
        return target
    parent = store.root / "roof_shadows" / identity
    if not parent.exists():
        return None
    store.validate(parent)
    proof = json.loads(PROOF.read_text())
    if (
        sha(ARTIFACT) != proof["artifact_sha256"]
        or pd.Timestamp(proof["fitted_at"]) > now
    ):
        raise ValueError("Future or modified calibration artifact")
    verify_runtime()
    pairs = pd.read_parquet(parent / "pairs.parquet")
    models = joblib.load(ARTIFACT)
    records = []
    for r in pairs.to_dict("records"):
        market = {v: k for k, v in LABELS.items()}[r["market"]]
        bundle = models[market]
        if (
            not pd.Timestamp(bundle["fit_before"])
            < now
            < pd.Timestamp(m["game_kickoffs"][r["game_id"]]) - pd.Timedelta(minutes=60)
        ):
            raise ValueError("Future fit or late shadow capture")
        index = (
            int(
                hashlib.sha256(
                    f"{r['game_id']}/{r['player_id']}/{market}".encode()
                ).hexdigest()[:8],
                16,
            )
            % 3
        )
        line = max(
            0.5,
            float(
                np.floor(
                    (r["baseline_open"] + r["baseline_closed"]) / 2
                    + bundle["quantiles"][index]
                )
                + 0.5
            ),
        )
        raw = {
            roof: bundle["law"].price(
                r["baseline_" + roof], r["position"], MARKETS[market][3], line
            )["over"]
            for roof in ("open", "closed")
        }
        for method, calibrator in bundle["models"].items():
            item = {
                k: r[k]
                for k in ("game_id", "player_id", "team", "opponent", "position")
            }
            item.update(
                market=market,
                method=method,
                line=line,
                threshold_kind="hypothetical_not_bookmaker",
                prediction_at=now.isoformat(),
                source_prediction_at=m["prediction_at"],
            )
            for roof, state in [("open", 0), ("closed", 1)]:
                p, lo, hi = calibrator.predict([raw[roof]], [state], [r["position"]])
                item["p_" + roof] = float(p[0])
                item["lower_" + roof] = float(lo[0])
                item["upper_" + roof] = float(hi[0])
            item["conservative_over"] = min(item["lower_open"], item["lower_closed"])
            item["conservative_under"] = 1 - max(
                item["upper_open"], item["upper_closed"]
            )
            item["side"] = (
                "over"
                if item["conservative_over"] >= item["conservative_under"]
                else "under"
            )
            item["conservative_probability"] = max(
                item["conservative_over"], item["conservative_under"]
            )
            item["promoted"] = False
            records.append(item)
    return store.publish(
        "roof_probability_shadows",
        identity,
        frames={"predictions.parquet": pd.DataFrame(records)},
        documents={
            "capture.json": {
                "release_id": identity,
                "frozen_at": now.isoformat(),
                "artifact_sha256": proof["artifact_sha256"],
                "point_capture_sha256": sha(parent / "manifest.json"),
                "protocol_sha256": sha(PROTOCOL),
                "schema": "prospective_roof_probability_shadow_v1",
                "genuine_bookmaker_prices": False,
                "champion_retained": True,
                "hypothetical_thresholds_only": True,
            }
        },
    )


def review_cycle(store, cycle):
    """Never obtains outcomes until the existing operational receipt is admitted."""
    from weekly_learning.admission import validate_receipt

    store.validate(cycle)
    report = json.loads((cycle / "report.json").read_text())
    if (
        report.get("mode") != "operational"
        or report.get("status") not in ("completed", "completed_with_missing")
        or not report.get("admission_sha256")
    ):
        raise ValueError("Operational admission required")
    matches = [
        p
        for p in (store.root / "sources").glob("*/operational_admission.json")
        if sha(p) == report["admission_sha256"]
    ]
    if len(matches) != 1:
        raise ValueError("Missing or ambiguous results receipt")
    policy = json.loads((ROOT / "weekly_learning/policy.json").read_text())
    validate_receipt(ROOT, matches[0], policy)
    release_id = report["capture"]["release_id"]
    parent = store.root / "roof_probability_shadows" / release_id
    if not parent.exists():
        return {"status": "no_prospective_probability_capture", "promotion": False}
    store.validate(parent)
    data = pd.read_parquet(parent / "predictions.parquet")
    source = matches[0].parent
    # Approved outcome reader retains snap/box distinctions; no missing zero fill.
    from weekly_learning.sources import load_results

    season, week = map(int, data.game_id.iloc[0].split("_")[:2])
    players, games, _teams = load_results(source, season, week, policy)
    capture_meta = json.loads((parent / "capture.json").read_text())
    frozen_at = pd.Timestamp(capture_meta["frozen_at"])
    kickoffs = games.set_index("game_id").kickoff_at
    if (
        not data.game_id.isin(kickoffs.index).all()
        or not pd.to_datetime(data.prediction_at, utc=True).le(frozen_at).all()
        or not all(
            frozen_at < pd.Timestamp(kickoffs[game]) - pd.Timedelta(minutes=60)
            for game in data.game_id.unique()
        )
    ):
        raise ValueError("Late or inconsistent prospective shadow capture")
    observations = []
    schedule = games.set_index("game_id")
    lookup = players.set_index(["game_id", "player_id"])
    for r in data.to_dict("records"):
        key = (r["game_id"], r["player_id"])
        status = "missing_result"
        actual = None
        roof = schedule.loc[r["game_id"]].get("roof")
        if key in lookup.index:
            player = lookup.loc[key]
            value = player.get(MARKETS[r["market"]][0])
            snap = player.get("offense_pct")
            if (
                pd.notna(snap)
                and snap > 0
                and bool(player.get("stats_observed"))
                and pd.notna(value)
            ):
                actual = float(value)
                status = "scored"
        valid_result = status == "scored"
        scored = valid_result and roof in ("open", "closed")
        side = r.get("side") or (
            "over" if r["conservative_over"] >= r["conservative_under"] else "under"
        )
        lower = r.get(
            "conservative_probability",
            max(r["conservative_over"], r["conservative_under"]),
        )
        actual_hit = (
            float(actual > r["line"])
            if valid_result and side == "over"
            else (float(actual < r["line"]) if valid_result else None)
        )
        p = r.get("p_" + str(roof)) if scored else None
        y = float(actual > r["line"]) if scored else None
        observations.append(
            {
                **r,
                "actual": actual,
                "observed_roof": roof,
                "outcome_status": status,
                "brier": (p - y) ** 2 if scored else None,
                "conservative_policy_brier": (lower - actual_hit) ** 2
                if valid_result
                else None,
                "conservative_policy_hit": actual_hit,
                "conservative_probability": lower,
                "side": side,
                "actual_roof_verified": False,
                "observed_over": y,
                "roof_provenance": "postgame_source_label_not_verified_pregame",
                "promoted": False,
            }
        )
    result = pd.DataFrame(observations)
    identity = cycle.name
    target = store.root / "roof_pooling_evaluations" / identity
    if not target.exists():
        store.publish(
            "roof_pooling_evaluations",
            identity,
            frames={"scored.parquet": result},
            documents={
                "report.json": {
                    "status": "shadow_scored",
                    "receipt_sha256": sha(matches[0]),
                    "capture_manifest_sha256": sha(parent / "manifest.json"),
                    "scored": int(result.brier.notna().sum()),
                    "missing_or_unresolved_roof": int(result.brier.isna().sum()),
                    "champion_retained": True,
                    "independent_betting_results": False,
                }
            },
        )
    else:
        store.validate(target)
    return {
        "status": "shadow_scored",
        "promotion": False,
        "path": str(target.relative_to(store.root)),
    }


def cumulative(store):
    frames = []
    for path in (store.root / "roof_pooling_evaluations").glob("*/scored.parquet"):
        store.validate(path.parent)
        frames.append(pd.read_parquet(path))
    if not frames:
        return {"status": "awaiting_authorised_settlement", "promotion": False}
    data = (
        pd.concat(frames, ignore_index=True)
        .sort_values("prediction_at")
        .drop_duplicates(["game_id", "player_id", "market", "method"], keep="first")
    )
    metrics = []
    for (market, method), g in data.groupby(["market", "method"]):
        scored = g[g.brier.notna()]
        metrics.append(
            {
                "market": market,
                "method": method,
                "n": len(scored),
                "fixtures": int(scored.game_id.nunique()),
                "brier": float(scored.brier.mean()) if len(scored) else None,
                "unknown_roof_policy_scored": int(
                    g.conservative_policy_brier.notna().sum()
                ),
                "unknown_roof_policy_brier": float(g.conservative_policy_brier.mean())
                if g.conservative_policy_brier.notna().any()
                else None,
                "unknown_roof_policy_hit_rate": float(g.conservative_policy_hit.mean())
                if g.conservative_policy_hit.notna().any()
                else None,
                "open_fixtures": int(
                    scored[scored.observed_roof.eq("open")].game_id.nunique()
                ),
            }
        )
    return {
        "status": "cumulative_shadow_evidence",
        "metrics": metrics,
        "promotion": False,
        "repeated_cumulative_reports_are_not_fresh_holdouts": True,
        "genuine_prices": False,
    }


if __name__ == "__main__":
    build()


def verify_runtime():
    import importlib.metadata
    import sys

    path = OUTPUT / "prospective_runtime.json"
    proof = json.loads(path.read_text())
    if proof["python_minor"] != f"{sys.version_info.major}.{sys.version_info.minor}":
        raise ValueError("Probability shadow requires its certified Python runtime")
    if sha(ARTIFACT) != proof["artifact_sha256"]:
        raise ValueError("Probability shadow artifact changed")
    for name, version in proof["numerical_packages"].items():
        if importlib.metadata.version(name) != version:
            raise ValueError("Probability shadow numerical runtime mismatch")


def certify_runtime():
    """Legitimate independent numerical-runtime certification, no release rewrite."""
    import importlib.metadata
    import sys

    if sys.version_info[:2] != (3, 14):
        raise ValueError("Research probability target is Python 3.14")
    path = OUTPUT / "prospective_runtime.json"
    if path.exists():
        raise ValueError("Immutable numerical runtime certificate exists")
    models = joblib.load(ARTIFACT)
    tested = {
        market: {
            method: [
                float(x[0])
                for x in cal.predict(
                    [0.7],
                    [0],
                    [
                        "QB"
                        if "passing" in market
                        or market == "completions"
                        or market.startswith("qb_")
                        else "RB"
                    ],
                )
            ]
            for method, cal in bundle["models"].items()
        }
        for market, bundle in models.items()
    }
    path.write_text(
        encoded(
            {
                "artifact_sha256": sha(ARTIFACT),
                "python_minor": "3.14",
                "numerical_packages": {
                    name: importlib.metadata.version(name)
                    for name in ("numpy", "scikit-learn", "scipy", "joblib", "pyarrow")
                },
                "reload_conformance_predictions_synthetic_not_game_probabilities": tested,
                "runtime_policy": "Original app-wide compatibility checks unchanged; independent research probability shadows only",
            }
        )
    )
