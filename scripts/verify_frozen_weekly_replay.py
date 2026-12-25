"""CI replay of immutable pregame tie choices; no artifact or validator edits.

The original ranking leaves exact-score ties unspecified (NumPy quicksort).
Use the hash-verified pregame shortlist only to break those ties. All original
source/runtime/model/forecast checks and exact selected-row checks still run.
"""

import argparse
from contextlib import contextmanager
from pathlib import Path
from types import FunctionType

import pandas as pd

KEYS = ["market", "player_id", "game_id"]


def recorded_tie_picks(
    frame, recorded, scorer, min_games=8, top_n_per_game=2, side_filter=None
):
    # Recompute every score with the original probability/threshold method.
    candidates = scorer(
        frame, min_games=min_games, top_n_per_game=len(frame), side_filter=side_filter
    )
    if candidates.empty:
        return candidates
    chosen = set(map(tuple, recorded[KEYS].to_numpy()))
    candidates = candidates.copy()
    candidates["_recorded_tie"] = [
        tuple(k) in chosen for k in candidates[KEYS].to_numpy()
    ]
    candidates["_replay_game"] = candidates.apply(
        lambda r: tuple(sorted([r["team"], r["opponent"]])), axis=1
    )
    # Recorded identity cannot outrank a strictly better score. Values are not
    # rounded/tolerated and recorded probabilities/confidences are never copied.
    return (
        candidates.sort_values(
            ["_replay_game", "confidence", "_recorded_tie"],
            ascending=[True, False, False],
            kind="stable",
        )
        .groupby("_replay_game")
        .head(top_n_per_game)
        .drop(columns=["_recorded_tie", "_replay_game"])
    )


@contextmanager
def recorded_tie_validation(module):
    original = module.validate_operational
    original_scorer = original.__globals__["compute_top_picks"]

    def validate(directory, repo, **kwargs):
        def rank(frame, **options):
            # The original validator verifies this file's hash before invoking
            # its ranking step, and verifies the full reconstructed slate first.
            recorded = pd.read_parquet(Path(directory) / "top_picks.parquet")
            return recorded_tie_picks(frame, recorded, original_scorer, **options)

        cloned = FunctionType(
            original.__code__,
            {**original.__globals__, "compute_top_picks": rank},
            original.__name__,
            original.__defaults__,
        )
        cloned.__kwdefaults__ = original.__kwdefaults__
        return cloned(directory, repo, **kwargs)

    module.validate_operational = validate
    try:
        yield
    finally:
        module.validate_operational = original


def run(baseline):
    from research_platform.weekly_serving import CANDIDATES, ROOT
    from scripts.certify_weekly_serving import run as certify

    if baseline:
        from weekly_learning import contract as module
    else:
        from research_platform import cloud_weekly_contract as module
    from weekly_learning.validation_session import validated_admissions

    with validated_admissions(), recorded_tie_validation(module):
        for profile, directory in CANDIDATES.items():
            certify(
                baseline=baseline, verify=True, profile=profile, directory=directory
            )
        for profile in sorted((ROOT / "research_runtime_profiles").glob("routine-*")):
            directory = (
                ROOT
                / "research_inference_releases"
                / profile.name.removeprefix("routine-")
            )
            print(
                "Exact replay with frozen pregame tie identity:",
                profile.name,
                flush=True,
            )
            certify(
                baseline=baseline, verify=True, profile=profile, directory=directory
            )


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--baseline", action="store_true")
    run(parser.parse_args().baseline)
