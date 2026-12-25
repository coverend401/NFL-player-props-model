"""Immutable, cumulative roof shadow evidence attached to existing weekly gates.

No quotes or private ticket details are written to public learning bundles.
Actual quote decisions belong to the existing private journal after promotion.
"""

import json
from datetime import UTC, datetime

import numpy as np
import pandas as pd

from weekly_learning.store import ROOT, sha

from .engine import POLICY

KEYS = ["game_id", "player_id", "market"]


def confirmation(record, kickoff, *, decision_at):
    required = {
        "game_id",
        "roof",
        "source",
        "evidence_at",
        "retrieved_at",
        "available_at",
    }
    if (
        not required <= set(record)
        or record["roof"] not in ("open", "closed")
        or not record["source"]
    ):
        raise ValueError("Incomplete roof evidence")
    evidence, retrieved, available = (
        pd.Timestamp(record[k]) for k in ("evidence_at", "retrieved_at", "available_at")
    )
    decision, kickoff = pd.Timestamp(decision_at), pd.Timestamp(kickoff)
    if any(
        t.tzinfo is None for t in (evidence, retrieved, available, decision, kickoff)
    ):
        raise ValueError("Roof evidence requires timezone-aware timestamps")
    if evidence > retrieved or available < evidence or available > retrieved:
        raise ValueError("Invalid roof evidence chronology")
    before = max(available, retrieved) <= decision < kickoff - pd.Timedelta(minutes=60)
    return {
        **record,
        "predecision_verified": bool(before),
        "usage": "eligibility_reassessment"
        if before
        else "settlement_only_no_retroactive_selection",
    }


def capture(store, directory, *, now=None):
    """Runs with routine capture once this branch is approved, never selects picks."""
    from .replay import replay

    m = json.loads((directory / "manifest.json").read_text())
    identity = m["release_id"]
    existing = store.root / "roof_shadows" / identity
    if existing.exists():
        store.validate(existing)
        return existing
    slate = pd.read_parquet(directory / "slate.parquet")
    unknown = slate[slate.projection_status.eq("roof_scenarios_only")]
    if unknown.empty:
        return None
    now = pd.Timestamp(now or datetime.now(UTC))
    if not all(
        now < pd.Timestamp(m["game_kickoffs"][g]) - pd.Timedelta(minutes=60)
        for g in unknown.game_id.unique()
    ):
        raise ValueError("Roof capture cannot be backdated past T-60")
    # prepare() captures before the serving profile exists. Reuse the immutable
    # profile timestamp schema in an isolated directory, never create an approval.
    import tempfile
    from pathlib import Path

    with tempfile.TemporaryDirectory(prefix="roof-selection-build-") as temp:
        profile = Path(temp)
        (profile / "selection_build.json").write_text(
            json.dumps({"built_at": now.isoformat()})
        )
        pairs = replay(directory, profile)
    proof = {
        "policy": POLICY,
        "release_id": identity,
        "frozen_at": now.isoformat(),
        "capture_tier": "genuine_predecision_shadow_capture",
        "source_manifest_sha256": sha(directory / "manifest.json"),
        "slate_sha256": sha(directory / "slate.parquet"),
        "game_kickoffs": {g: m["game_kickoffs"][g] for g in unknown.game_id.unique()},
        "methodology": "paired points only; no fabricated quotes or selection records",
        "code_sha256": sha(__file__),
    }
    return store.publish(
        "roof_shadows",
        identity,
        frames={"pairs.parquet": pairs},
        documents={"capture.json": proof},
    )


def settle(store, directory, players, games, source, policy):
    """Invoked only with the already-admitted full-week results snapshot.

    validate_receipt and the original forecast/result gate remain authoritative.
    Never opens an outcome file before checking the supplied admission receipt.
    """
    from scripts.build_slate import MARKETS as LABELS
    from stage1b.data import MARKETS
    from weekly_learning.admission import validate_receipt

    validate_receipt(ROOT, source / "operational_admission.json", policy)
    m = json.loads((directory / "manifest.json").read_text())
    parent = store.root / "roof_shadows" / m["release_id"]
    if not parent.exists():
        return None
    store.validate(parent)
    proof = json.loads((parent / "capture.json").read_text())
    if proof["source_manifest_sha256"] != sha(directory / "manifest.json"):
        raise ValueError("Roof capture source changed")
    pairs = pd.read_parquet(parent / "pairs.parquet")
    pairs["market"] = pairs.market.map({v: k for k, v in LABELS.items()})
    if not pairs.game_id.isin(games.game_id).all():
        raise ValueError("Missing roof game finality")
    rows = []
    for r in pairs.to_dict("records"):
        observed = players[
            players.game_id.eq(r["game_id"]) & players.player_id.eq(r["player_id"])
        ]
        # Do not invent a zero from an absent box or unverified participation.
        if len(observed) != 1:
            actual = None
            status = "missing_player_result"
        else:
            player = observed.iloc[0]
            target = MARKETS[r["market"]][0]
            actual = player.get(target)
            participation = (
                pd.notna(player.get("offense_pct"))
                and player.get("offense_pct") > 0
                and bool(player.get("stats_observed", False))
            )
            if not bool(participation) or actual is None or pd.isna(actual):
                actual = None
                status = "missing_or_unverified_participation"
            else:
                actual = float(actual)
                status = "scored"
        rows.append({**r, "actual": actual, "outcome_status": status})
    result = pd.DataFrame(rows)
    identity = m["release_id"] + "-" + sha(source / "operational_admission.json")[:16]
    path = store.root / "roof_evaluations" / identity
    if path.exists():
        store.validate(path)
        return path
    # Schedule roof is a retrospective label unless a separate dated roof report
    # exists. Retain it as such; do not imply pre-kickoff verification.
    evidence = (
        pd.read_parquet(source / "schedule.parquet", columns=["game_id", "roof"])
        if (source / "schedule.parquet").exists()
        else pd.DataFrame(columns=["game_id", "roof"])
    )
    result = result.merge(evidence, on="game_id", how="left", validate="many_to_one")
    result["roof_evidence_timing"] = "retrospective_unverified_predecision"
    return store.publish(
        "roof_evaluations",
        identity,
        frames={"observed.parquet": result},
        documents={
            "report.json": monitor(result),
            "receipt.json": {
                "admission_sha256": sha(source / "operational_admission.json"),
                "source_capture_sha256": sha(parent / "manifest.json"),
                "champion_retained": True,
            },
        },
    )


def monitor(frame):
    """Aggregate scored rows; missing results remain missing. No counterfactual wins."""
    f = frame.copy()
    f["sensitivity"] = abs(f.enhanced_open - f.enhanced_closed)
    actual = pd.to_numeric(f.actual, errors="coerce")
    measured = (
        f.roof.isin(["open", "closed"]) & actual.notna() & f.outcome_status.eq("scored")
    )
    f["observed_prediction"] = np.where(
        f.roof.eq("open"), f.enhanced_open, f.enhanced_closed
    )
    f["observed_error"] = (f.observed_prediction - actual).where(measured)
    groups = []
    for keys in [["market"], ["market", "team"], ["market", "player_id"]]:
        for key, d in f.groupby(keys, dropna=False):
            key = key if isinstance(key, tuple) else (key,)
            scored = d.observed_error.dropna()
            groups.append(
                {
                    **dict(zip(keys, key)),
                    "n": len(d),
                    "scored": len(scored),
                    "mae": float(abs(scored).mean()) if len(scored) else None,
                    "bias": float(scored.mean()) if len(scored) else None,
                    "mean_sensitivity": float(d.sensitivity.mean()),
                }
            )
    from .challengers import evaluate as test_challenger

    return {
        "targeted_challenger": test_challenger(f),
        "schema": "roof_monitor_v1",
        "cohorts": groups,
        "champion_retained": True,
        "selection_accuracy": None,
        "joint_probability": None,
        "limitations": "No selection result without a genuine private frozen quote decision; no inferred counterfactual outcome",
        "targeted_challengers": ["half_roof_sensitivity_shrinkage"]
        if measured.sum() >= 100
        else [],
        "promotion": "not_authorised",
    }


def cumulative(store):
    rows = []
    for p in sorted((store.root / "roof_evaluations").glob("*/observed.parquet")):
        store.validate(p.parent)
        d = pd.read_parquet(p)
        d["evaluation_id"] = p.parent.name
        rows.append(d)
    if not rows:
        return {"schema": "roof_monitor_v1", "cycles": 0, "champion_retained": True}
    f = pd.concat(rows, ignore_index=True)
    # Repeated releases are not repeated independent evidence. Latest valid
    # immutable evaluation wins per original release/player/market.
    f = f.sort_values(["prediction_at", "evaluation_id"]).drop_duplicates(
        KEYS, keep="first"
    )
    return {
        **monitor(f),
        "cycles": len(rows),
        "independent_player_market_games": len(f.drop_duplicates(KEYS)),
    }
