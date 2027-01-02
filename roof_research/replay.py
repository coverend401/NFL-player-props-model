"""Labelled roof replay over the unchanged, hash-checked frozen inference builder."""

import json
import tempfile
from pathlib import Path

import pandas as pd

from release_utils import MODEL_NAMES
from research_platform.inference_builder import build_inference
from research_platform.weekly_frame import _build
from weekly_learning.store import ROOT, sha

KEYS = ["game_id", "player_id", "market"]


def verify_files(directory, records):
    """Verify both legacy checksum maps and routine-v2 checksum/size records."""
    directory = Path(directory)
    for name, record in records.items():
        digest = record.get("sha256") if isinstance(record, dict) else record
        path = directory / name
        if (
            Path(name).name != name
            or path.is_symlink()
            or not isinstance(digest, str)
            or sha(path) != digest
            or isinstance(record, dict)
            and (
                type(record.get("bytes")) is not int
                or path.stat().st_size != record["bytes"]
            )
        ):
            raise ValueError("Frozen inference input integrity mismatch")


def replay(directory, profile):
    directory, profile = Path(directory), Path(profile)
    m = json.loads((directory / "manifest.json").read_text())
    parent = ROOT / m["model_parent"]["path"]
    if set(m["models"]) != set(MODEL_NAMES):
        raise ValueError("All nine model provenance records are required")
    if sha(parent / "manifest.json") != m["model_parent"]["manifest_sha256"]:
        raise ValueError("Original model manifest changed")
    verify_files(directory, m["files"])
    for market, proof in m["models"].items():
        if sha(parent / "data" / f"model_{market}.joblib") != proof["sha256"]:
            raise ValueError("Frozen model hash mismatch")
    original = pd.read_parquet(directory / "slate.parquet")
    unknown = original[original.projection_status.eq("roof_scenarios_only")].copy()
    features = pd.read_parquet(directory / "features.parquet")
    schedule = pd.read_parquet(directory / "schedule.parquet")
    starters = json.loads((directory / "qb_starters.json").read_text())
    eligibility = json.loads((directory / "eligibility.json").read_text())
    pairs = unknown[
        KEYS
        + [
            "player",
            "team",
            "opponent",
            "position",
            "roof_scenario_low",
            "roof_scenario_high",
        ]
    ].copy()
    for roof in ("open", "closed"):
        hypothetical = schedule.copy()
        hypothetical.loc[hypothetical.game_id.isin(unknown.game_id), "roof"] = roof
        result = build_inference(
            features,
            hypothetical,
            m["prediction_at"],
            m["feature_data_cutoff"],
            starters["starters"],
            starters["as_of"],
            eligibility,
            parent / "data",
        )
        labeled = result[result.game_id.isin(unknown.game_id)]
        pairs = pairs.merge(
            labeled[KEYS + ["projection"]].rename(
                columns={"projection": "baseline_" + roof}
            ),
            on=KEYS,
            validate="one_to_one",
        )
        # Isolated inputs for the existing enhanced forecaster. Hypothetical
        # schedule/manifest never become a certified release or active pointer.
        with tempfile.TemporaryDirectory(prefix="roof-shadow-") as temp:
            path = Path(temp)
            for name in ("features.parquet", "manifest.json"):
                (path / name).symlink_to((directory / name).resolve())
            hypothetical.to_parquet(path / "schedule.parquet", index=False)
            result.to_parquet(path / "slate.parquet", index=False)
            enhanced, _fixtures = _build(path, profile)
        from scripts.build_slate import MARKETS

        enhanced = enhanced.copy()
        enhanced["market"] = enhanced.market.map(MARKETS)
        pairs = pairs.merge(
            enhanced[KEYS + ["enhanced_projection"]].rename(
                columns={"enhanced_projection": "enhanced_" + roof}
            ),
            on=KEYS,
            validate="one_to_one",
        )
    if len(pairs) != len(unknown):
        raise ValueError("Scenario replay lost an eligible forecast")
    if not (
        pairs[["baseline_open", "baseline_closed"]]
        .min(axis=1)
        .round(1)
        .eq(pairs.roof_scenario_low)
        & pairs[["baseline_open", "baseline_closed"]]
        .max(axis=1)
        .round(1)
        .eq(pairs.roof_scenario_high)
    ).all():
        raise ValueError("Labelled replay does not match immutable certified endpoints")
    for market, proof in m["models"].items():
        if sha(parent / "data" / f"model_{market}.joblib") != proof["sha256"]:
            raise ValueError("Model changed during replay")
    pairs["status"] = "model_only_shadow_not_priced"
    pairs["scenario_probability_open"] = None
    pairs["scenario_probability_closed"] = None
    pairs["conservative_probability"] = None
    pairs["source_release"] = m["release_id"]
    pairs["model_manifest_sha256"] = sha(parent / "manifest.json")
    pairs["prediction_at"] = m["prediction_at"]
    pairs["feature_data_cutoff"] = m["feature_data_cutoff"]
    return pairs
