"""Cumulative measured evidence. No fitting, outcome retrieval or champion changes."""

import json
from pathlib import Path

import numpy as np
import pandas as pd
from scipy.stats import ttest_1samp

from .store import ROOT, encoded, sha

PROTOCOL = Path(__file__).with_name("performance_protocol.json")
KEYS = ["game_id", "player_id", "market"]


def point_metrics(frame):
    valid = frame[frame.status.eq("scored")].copy()
    if valid.empty:
        return {
            "n": 0,
            "eligible_n": len(frame),
            "missing_n": len(frame),
            "mae": None,
            "rmse": None,
            "bias": None,
        }
    if not np.isfinite(valid[["actual", "projection"]].to_numpy()).all():
        raise ValueError("Scored forecast has missing/non-finite outcome")
    if valid.market.nunique() > 1:
        return {
            "n": len(valid),
            "eligible_n": len(frame),
            "missing_n": len(frame) - len(valid),
            "mae": None,
            "rmse": None,
            "bias": None,
            "zero_outcomes": int(valid.actual.eq(0).sum()),
            "weeks": int(valid[["season", "week"]].drop_duplicates().shape[0]),
            "scope": "Different market units: use market-specific errors, never pooled yardage/count MAE",
        }
    e = valid.projection - valid.actual
    return {
        "n": len(valid),
        "eligible_n": len(frame),
        "missing_n": len(frame) - len(valid),
        "mae": float(e.abs().mean()),
        "rmse": float(np.sqrt((e**2).mean())),
        "bias": float(e.mean()),
        "zero_outcomes": int(valid.actual.eq(0).sum()),
        "weeks": int(valid[["season", "week"]].drop_duplicates().shape[0]),
    }


def observations(store):
    """Admit receipts before opening outcomes; do not count refreshes as new games."""
    from .admission import validate_receipt

    policy = json.loads((ROOT / "weekly_learning/policy.json").read_text())
    receipts = {
        sha(p): p for p in (store.root / "sources").glob("*/operational_admission.json")
    }
    latest = {}
    for p in (store.root / "cycles").glob("*/report.json"):
        r = json.loads(p.read_text())
        if r.get("mode") != "operational" or r.get("status") not in {
            "completed",
            "completed_with_missing",
        }:
            continue
        store.validate(p.parent)
        identity = r["capture"]["release_id"]
        if (
            identity not in latest
            or r["completed_at"] > latest[identity][1]["completed_at"]
        ):
            latest[identity] = (p, r)
    frames, inputs = [], {}
    admitted = {}
    for identity, (p, report) in sorted(latest.items()):
        receipt_path = receipts.get(report["admission_sha256"])
        if receipt_path is None:
            raise ValueError("Cumulative evidence lacks operational admission")
        if receipt_path not in admitted:
            admitted[receipt_path] = validate_receipt(ROOT, receipt_path, policy)
        receipt = admitted[receipt_path]
        # Physical predicate: do not materialise outcomes outside the admitted games.
        frame = pd.read_parquet(
            p.parent / "reconciled.parquet",
            filters=[
                ("game_id", "in", [g["game_id"] for g in receipt["allowed_games"]])
            ],
        )
        if frame.empty:
            raise ValueError("Operational report has no admitted observations")
        frame["capture_frozen_at"] = report["capture"]["frozen_at"]
        if (
            not pd.to_datetime(frame.prediction_at, utc=True)
            .le(pd.Timestamp(frame.capture_frozen_at.iloc[0]))
            .all()
        ):
            raise ValueError("Forecast postdates its immutable capture")
        frames.append(frame)
        inputs[str(p.parent.relative_to(ROOT))] = sha(p.parent / "manifest.json")
    if not frames:
        return pd.DataFrame(), inputs
    all_rows = pd.concat(frames, ignore_index=True)
    return canonical(all_rows), inputs


def canonical(frame):
    """Prospectively fixed earliest-capture policy, independent of forecast error."""
    return (
        frame.assign(
            _prediction_sort=pd.to_datetime(frame.prediction_at, utc=True),
            _capture_sort=pd.to_datetime(frame.capture_frozen_at, utc=True),
        )
        .sort_values(["_prediction_sort", "_capture_sort", "release_id"], kind="stable")
        .drop_duplicates(KEYS, keep="first")
        .drop(columns=["_prediction_sort", "_capture_sort"])
        .reset_index(drop=True)
    )


def patterns(frame, policy):
    """Week-clustered bias tests, Holm correction; finite existing shadow families."""
    found = []
    if frame.empty:
        return found
    for market, g in frame[frame.status.eq("scored")].groupby("market"):
        errors = (
            g.assign(error=g.projection - g.actual)
            .groupby(["season", "week"])
            .error.mean()
        )
        n_games = len(g[["game_id", "player_id"]].drop_duplicates())
        enough = (
            len(g) >= policy["minimum_pattern_rows"]
            and len(errors) >= policy["minimum_pattern_weeks"]
            and n_games >= policy["minimum_pattern_player_games"]
        )
        p = float(ttest_1samp(errors, 0).pvalue) if enough and errors.std() > 0 else 1.0
        rng = np.random.default_rng(policy["seed"])
        interval = (
            np.quantile(
                rng.choice(
                    errors.to_numpy(),
                    (policy["bootstrap_replicates"], len(errors)),
                    replace=True,
                ).mean(axis=1),
                [0.025, 0.975],
            ).tolist()
            if enough
            else None
        )
        components = {}
        for column in [
            "opportunity_component_actual_minus_forecast",
            "efficiency_component_actual_minus_forecast",
            "team_volume_component_actual_minus_forecast",
            "player_share_component_actual_minus_forecast",
        ]:
            if column in g:
                values = pd.to_numeric(g[column], errors="coerce").dropna()
                components[column] = {
                    "n": len(values),
                    "mean_absolute_component": float(values.abs().mean())
                    if len(values)
                    else None,
                }
        found.append(
            {
                "market": market,
                "n": len(g),
                "player_games": n_games,
                "weeks": len(errors),
                "bias": float((g.projection - g.actual).mean()),
                "equal_week_bias": float(errors.mean()),
                "week_bootstrap95": interval,
                "p_value": p,
                "enough_evidence": enough,
                "components": components,
            }
        )
    continuing = True
    for rank, row in enumerate(
        sorted(found, key=lambda r: (r["p_value"], r["market"]))
    ):
        reject = continuing and row["p_value"] <= policy["familywise_alpha"] / (
            len(found) - rank
        )
        continuing = bool(reject)
        interval = row["week_bootstrap95"]
        credible = (
            row["enough_evidence"] and reject and (interval[0] > 0 or interval[1] < 0)
        )
        row.update(
            holm_reject=bool(reject),
            status="eligible_existing_shadow_test"
            if credible
            else "monitor_insufficient_or_inconclusive",
            hypothesis="Recurring pregame forecast bias may warrant the existing shrunk-market-bias shadow; workload/efficiency components do not establish a cause",
            challenger="shrunk_market_bias",
            promotion="NOT_AUTHORISED",
            next_review="Next admitted weekly result; methods unchanged; future frozen weeks only",
        )
    return sorted(found, key=lambda r: r["market"])


def matched_replay(actuals, candidates):
    paired = actuals.loc[
        actuals.status.eq("scored"), KEYS + ["projection", "actual", "season", "week"]
    ].merge(
        candidates[KEYS + ["baseline", "enhanced_projection"]],
        on=KEYS,
        how="inner",
        validate="one_to_one",
    )
    same = np.isclose(paired.projection, paired.baseline, atol=1e-9, rtol=0)
    return paired[same].copy(), int((~same).sum())


def consolidate(store):
    frame, inputs = observations(store)
    policy = json.loads(PROTOCOL.read_text())
    groups = {}
    if not frame.empty:
        for columns, label in [
            (["market"], "market"),
            (["season", "week", "market"], "week"),
            (["market", "position"], "position"),
            (["market", "team"], "team"),
            (["market", "player_id"], "player"),
        ]:
            groups[label] = [
                {
                    **dict(
                        zip(
                            columns,
                            key if isinstance(key, tuple) else [key],
                            strict=True,
                        )
                    ),
                    **point_metrics(g),
                }
                for key, g in frame.groupby(columns, dropna=False)
            ]
    report = {
        "version": policy["version"],
        "scope": "Original frozen Stage 1A champion predecision forecasts; enhanced research is a separate matched comparison. NOT bookmaker propositions or betting returns",
        "protocol_sha256": sha(PROTOCOL),
        "implementation_sha256": sha(Path(__file__)),
        "inputs": inputs,
        "population_policy": policy["forecast_population"],
        "forecast_rows": len(frame),
        "status_counts": frame.status.value_counts().to_dict() if len(frame) else {},
        "overall": point_metrics(frame) if len(frame) else {"n": 0},
        "by": groups,
        "research_comparison": research_comparison(frame),
        "hypotheses": patterns(frame, policy),
        "commercial": {
            "status": "PRIVATE_JOURNAL_REQUIRED",
            "hit_rate": None,
            "roi": None,
            "accumulator_wins": None,
        },
        "promotion": "RETAIN_CHAMPION; no automatic methodology promotion authorised",
    }
    import hashlib

    identity = hashlib.sha256(encoded(report).encode()).hexdigest()[:24]
    target = store.root / "performance_baselines" / identity
    if not target.exists():
        with store.transaction():
            store.publish(
                "performance_baselines", identity, documents={"report.json": report}
            )
            store.audit(
                "cumulative_performance_updated",
                {
                    "baseline_id": identity,
                    "forecast_rows": len(frame),
                    "scored_rows": report["overall"].get("n", 0),
                    "champion_changed": False,
                },
            )
    else:
        store.validate(target)
    pointer = store.root / "performance_current.json"
    body = {
        "path": str(target.relative_to(store.root)),
        "manifest_sha256": sha(target / "manifest.json"),
    }
    with store.transaction():
        temp = store.root / ".performance.next.json"
        temp.write_text(encoded(body))
        temp.replace(pointer)
    return target, report


def research_comparison(actuals):
    """Paired replay of existing methods, not a new fit or fresh final holdout."""
    import importlib.metadata
    import sys

    if (
        actuals.empty
        or sys.version_info[:2] != (3, 14)
        or importlib.metadata.version("certifi") != "2026.11.20"
    ):
        return {
            "status": "target_serving_runtime_required",
            "scope": "Original champion metrics remain available; enhanced comparison runs in the existing Cloud publication stage",
        }
    from research_platform.cloud_runtime import admit as legacy_admit
    from research_platform.weekly_serving import admit, signature

    permitted = set(zip(actuals.season, actuals.week, strict=True))
    frames, sources = [], {}
    # The legacy serving certificate verifies the original immutable enhanced
    # frame. Weekly profiles use the same exact-signature snapshot admission.
    legacy = (
        ROOT
        / "research_selection_releases/enhanced-sunday-20261121-v1/forecasts.parquet"
    )
    if (2026, 11) in permitted:
        legacy_admit()
        frames.append(pd.read_parquet(legacy))
        sources[str(legacy.relative_to(ROOT))] = sha(legacy)
    for profile in sorted((ROOT / "research_runtime_profiles").glob("*")):
        if not (profile / "served_frame.parquet").exists():
            continue
        certificate = json.loads((profile / "certificate.json").read_text())
        directory = ROOT / "research_inference_releases" / certificate["release_id"]
        manifest = json.loads((directory / "manifest.json").read_text())
        if (
            manifest["fixture_slate"]["season"],
            manifest["fixture_slate"]["week"],
        ) not in permitted:
            continue  # Never materialise a future evaluation population.
        f, _, _ = admit(profile, directory)
        if signature(f) != certificate["checks"]["frame_signature"]:
            raise ValueError("Enhanced comparison frame changed")
        frames.append(f)
        for name in ["served_frame.parquet", "certificate.json", "baseline.json"]:
            p = profile / name
            sources[str(p.relative_to(ROOT))] = sha(p)
    if not frames:
        return {"status": "no_admitted_enhanced_frames"}
    f = pd.concat(frames, ignore_index=True)
    f["comparison_at"] = pd.to_datetime(
        f.get("selection_built_at", f.prediction_at).fillna(f.prediction_at), utc=True
    )
    f = f.sort_values("comparison_at", kind="stable").drop_duplicates(KEYS)
    paired, excluded = matched_replay(actuals, f)
    results = []
    for market, g in paired.groupby("market"):
        base = g.projection - g.actual
        enhanced = g.enhanced_projection - g.actual
        results.append(
            {
                "market": market,
                "n": len(g),
                "weeks": len(g[["season", "week"]].drop_duplicates()),
                "baseline_mae": float(base.abs().mean()),
                "enhanced_mae": float(enhanced.abs().mean()),
                "mae_change_pct": float(
                    100 * (enhanced.abs().mean() / base.abs().mean() - 1)
                )
                if base.abs().mean()
                else None,
                "baseline_bias": float(base.mean()),
                "enhanced_bias": float(enhanced.mean()),
            }
        )
    return {
        "status": "paired_existing_method_replay",
        "n": len(paired),
        "different_baseline_excluded": excluded,
        "by_market": results,
        "inputs": sources,
        "scope": "Retrospective replay of previously certified pregame enhanced frames on identical matched outcomes; two inspected weeks, not an untouched holdout or line-specific betting evaluation",
        "promotion": "RETAIN_CHAMPION; no new method selection, quantified commercial gain or probability-calibration claim",
    }


def latest(store):
    pointer = store.root / "performance_current.json"
    if not pointer.exists():
        return None
    p = json.loads(pointer.read_text())
    directory = (store.root / p["path"]).resolve()
    directory.relative_to(store.root / "performance_baselines")
    if (
        directory.is_symlink()
        or sha(directory / "manifest.json") != p["manifest_sha256"]
    ):
        raise ValueError("Cumulative baseline pointer integrity mismatch")
    store.validate(directory)
    report = json.loads((directory / "report.json").read_text())
    if report["protocol_sha256"] != sha(PROTOCOL):
        raise ValueError("Cumulative baseline protocol changed; rebuild evidence")
    if report["implementation_sha256"] != sha(Path(__file__)):
        raise ValueError("Cumulative baseline implementation changed; rebuild evidence")
    for name, expected in report["inputs"].items():
        source = (ROOT / name).resolve()
        source.relative_to(ROOT / "weekly_learning_state/cycles")
        if sha(source / "manifest.json") != expected:
            raise ValueError("Cumulative baseline source changed")
        store.validate(source)
    for name, expected in (
        report.get("research_comparison", {}).get("inputs", {}).items()
    ):
        path = (ROOT / name).resolve()
        path.relative_to(ROOT)
        if sha(path) != expected:
            raise ValueError("Paired research comparison evidence changed")
    return report


def selection_performance(state):
    """Private-session only. Genuine frozen selection identities, not reranked winners."""
    from selection_learning.store import validate

    states = state if isinstance(state, list) else [state]
    for item in states:
        validate(item)
    frozen, groups, outcomes = {}, {"top_picks": set(), "top2": set()}, {}
    for event in [e for item in states for e in item["events"]]:
        p = event["payload"]
        if event["kind"] == "freeze":
            for r in p["records"]:
                frozen[event["id"], r["quote_id"]] = {**r, "decision_at": event["at"]}
            groups["top_picks"].update((event["id"], q) for q in p["top_picks"])
            groups["top2"].update(
                (event["id"], q) for ids in p["top2"].values() for q in ids
            )
        elif event["kind"] == "settlement":
            key = (p["freeze_id"], p["quote_id"])
            if key in outcomes:
                raise ValueError("Duplicate selection settlement identity")
            outcomes[key] = p
    if set(outcomes) - set(frozen):
        raise ValueError("Settlement has no frozen quoted selection")
    report = {
        "scope": "Genuine frozen quoted selections; earliest decision per player/game/market/side/line across quote updates; fixed one-unit paper accounting, NOT actual betting returns",
        "version": "quoted-objective-performance-v1",
        "implementation_sha256": sha(Path(__file__)),
        "protocol_sha256": sha(PROTOCOL),
        "actual_roi": None,
        "accumulator": {
            "status": "NO_VERIFIED_FROZEN_TICKET_SETTLEMENTS",
            "seasonal_success_probability": None,
        },
    }
    from selection_learning.ranking_research import evaluate
    from selection_learning.tickets import performance as ticket_performance

    report["ranking_challengers"] = evaluate(state)
    report["accumulator"] = ticket_performance(states)
    for group, keys in groups.items():
        primary, seen = [], set()
        for key in sorted(
            keys, key=lambda k: (pd.Timestamp(frozen[k]["decision_at"]), k)
        ):
            identity = tuple(frozen[key][c] for c in [*KEYS, "side", "line"])
            if identity not in seen:
                primary.append(key)
                seen.add(identity)
        rows = [
            {
                **frozen[k],
                **outcomes[k],
                "slate": "_".join(frozen[k]["game_id"].split("_")[:2]),
            }
            for k in primary
            if k in outcomes
        ]
        expected_weeks = {}
        for key in primary:
            week = "_".join(frozen[key]["game_id"].split("_")[:2])
            expected_weeks[week] = expected_weeks.get(week, 0) + 1
        table = pd.DataFrame(rows)
        if not primary:
            report[group] = {
                "frozen_n": len(keys),
                "unique_opportunities": len(primary),
                "pending_n": len(primary),
                "settled_n": 0,
                "hit_rate": None,
                "weekly": [],
                "weekly_summary": None,
                "paper_roi": None,
            }
            continue
        if table.empty:
            table = pd.DataFrame(
                columns=[
                    "status",
                    "line",
                    "decimal_odds",
                    "hit_probability",
                    "slate",
                    "game_id",
                    "player_id",
                ]
            )
        if not table.status.isin(["win", "loss", "push"]).all():
            raise ValueError("Unsupported selection settlement status")
        weekly = [
            {
                "slate": week,
                "frozen_n": n,
                "pending_n": n - int(table.slate.eq(week).sum()),
                **selection_metrics(table[table.slate.eq(week)]),
            }
            for week, n in sorted(expected_weeks.items())
        ]
        complete = [w for w in weekly if w["pending_n"] == 0]
        rates = np.array([w["hit_rate"] for w in complete if w["hit_rate"] is not None])
        sliced = {}
        for column in ["market", "position", "team", "player_id", "side", "game_id"]:
            if column in table:
                sliced[column] = [
                    {column: str(value), **selection_metrics(g)}
                    for value, g in table.groupby(column, dropna=False)
                ]
        table["odds_band"] = pd.cut(
            table.decimal_odds, [1, 1.25, 1.5, 1.75, 2, 2.5, 3, np.inf], right=False
        ).astype(str)
        sliced["odds"] = [
            {"band": band, **selection_metrics(g)}
            for band, g in table.groupby("odds_band")
        ]
        report[group] = {
            "frozen_n": len(keys),
            "unique_opportunities": len(primary),
            "quote_updates_excluded": len(keys) - len(primary),
            "pending_n": len(primary) - len(rows),
            "independent_player_games": len(
                table[["game_id", "player_id"]].drop_duplicates()
            ),
            **selection_metrics(table),
            "weekly": weekly,
            "weekly_summary": {
                "weeks": len(rates),
                "incomplete_weeks": len(weekly) - len(complete),
                "best": float(rates.max()) if len(rates) else None,
                "worst": float(rates.min()) if len(rates) else None,
                "median": float(np.median(rates)) if len(rates) else None,
                "lower_quartile": float(np.quantile(rates, 0.25))
                if len(rates)
                else None,
                "losing_paper_week_fraction": sum(
                    w["paper_profit_units"] < 0 for w in complete
                )
                / len(complete)
                if complete
                else None,
                "scope": "Completed weeks only; partial/missing weeks remain listed, never treated as wins or losses",
            },
            "rolling4": rolling_metrics(table, expected_weeks, 4),
            "rolling8": rolling_metrics(table, expected_weeks, 8),
            "by": sliced,
        }
    return report


def selection_metrics(table):
    if table.empty:
        return {
            "settled_n": 0,
            "binary_n": 0,
            "pushes": 0,
            "hit_rate": None,
            "wilson95": None,
            "paper_profit_units": 0.0,
            "paper_roi": None,
            "calibration_n": 0,
            "brier": None,
            "log_loss": None,
            "ece": None,
            "probability_bands": [],
        }
    binary = table[table.status.isin(["win", "loss"])]
    n, wins = len(binary), int(binary.status.eq("win").sum())
    p = wins / n if n else None
    interval = None
    if n:
        denominator = 1 + 1.96**2 / n
        middle = (p + 1.96**2 / (2 * n)) / denominator
        radius = 1.96 * np.sqrt(p * (1 - p) / n + 1.96**2 / (4 * n**2)) / denominator
        interval = [float(middle - radius), float(middle + radius)]
    # Integer-line pushes need their captured probability mass. Do not score an
    # unconditional win probability against the push-excluded binary population.
    calibrated = (
        binary[binary.line.mod(1).ne(0) & binary.hit_probability.notna()]
        if "hit_probability" in binary
        else binary.iloc[:0]
    )
    if len(calibrated) and not calibrated.hit_probability.between(0, 1).all():
        raise ValueError("Invalid recorded selection probability")
    probability = (
        calibrated.hit_probability.to_numpy() if len(calibrated) else np.array([])
    )
    actual = calibrated.status.eq("win").to_numpy()
    bands = []
    for index in range(10):
        low = index / 10
        mask = (probability >= low) & (
            (probability < (index + 1) / 10) if index < 9 else (probability <= 1)
        )
        if mask.any():
            bands.append(
                {
                    "lower": round(float(low), 1),
                    "n": int(mask.sum()),
                    "probability": float(probability[mask].mean()),
                    "hit_rate": float(actual[mask].mean()),
                }
            )
    profits = table.status.map({"push": 0.0, "loss": -1.0}).where(
        ~table.status.eq("win"), table.decimal_odds - 1
    )
    return {
        "settled_n": len(table),
        "binary_n": n,
        "pushes": int(table.status.eq("push").sum()),
        "hit_rate": p,
        "wilson95": interval,
        "paper_profit_units": float(profits.sum()),
        "paper_roi": float(profits.mean()) if len(table) else None,
        "calibration_n": len(calibrated),
        "brier": float(np.mean((probability - actual) ** 2))
        if len(calibrated)
        else None,
        "log_loss": float(
            -np.mean(
                actual * np.log(np.clip(probability, 1e-15, 1))
                + (1 - actual) * np.log(np.clip(1 - probability, 1e-15, 1))
            )
        )
        if len(calibrated)
        else None,
        "ece": sum(b["n"] * abs(b["probability"] - b["hit_rate"]) for b in bands)
        / len(calibrated)
        if len(calibrated)
        else None,
        "probability_bands": bands,
        "uncertainty_note": "Wilson interval describes marginal legs; shared players/games/weeks are dependent. Two weeks cannot establish stable weekly accuracy.",
    }


def rolling_metrics(table, expected_weeks, count):
    weeks = sorted(expected_weeks)[-count:]
    observed = table[table.slate.isin(weeks)]
    return {
        **selection_metrics(observed),
        "frozen_n": sum(expected_weeks[w] for w in weeks),
        "pending_n": sum(expected_weeks[w] for w in weeks) - len(observed),
        "scope": "Observed outcomes within last calendar NFL slates including pending weeks; no substitution of older complete weeks",
    }


if __name__ == "__main__":
    from .store import Store

    path, result = consolidate(Store(ROOT / "weekly_learning_state"))
    print(
        encoded(
            {
                "path": str(path.relative_to(ROOT)),
                "forecast_rows": result["forecast_rows"],
                "overall": result["overall"],
                "commercial": result["commercial"],
            }
        )
    )
