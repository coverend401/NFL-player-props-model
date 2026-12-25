"""Research weekly hooks; failures preserve champion publication and are recorded."""

import json
from pathlib import Path

from weekly_learning.store import ROOT

from . import learning


def capture(store, directory):
    try:
        path = learning.capture(store, Path(directory))
        return {
            "status": "captured_shadow_only" if path else "no_unknown_roof_rows",
            "path": str(path.relative_to(store.root)) if path else None,
            "selection_promotion": False,
        }
    except (OSError, ValueError, KeyError, TypeError) as error:
        # Safe code only: paths, third-party error strings and credentials never
        # enter the dashboard. A failure cannot turn into selection approval.
        return {
            "status": "roof_shadow_capture_blocked",
            "error_type": type(error).__name__,
            "selection_promotion": False,
        }


def settle(store, capture_meta, players, games, source, policy):
    directory = (ROOT / capture_meta["source_path"]).resolve()
    directory.relative_to(ROOT / "research_inference_releases")
    try:
        path = learning.settle(store, directory, players, games, source, policy)
        return {
            "status": "evaluated_shadow_only"
            if path
            else "no_predecision_roof_capture",
            "path": str(path.relative_to(store.root)) if path else None,
            "selection_promotion": False,
        }
    except (OSError, ValueError, KeyError, TypeError) as error:
        return {
            "status": "roof_shadow_settlement_blocked",
            "error_type": type(error).__name__,
            "selection_promotion": False,
        }


def refresh_confirmations(store, run_id, records, kickoffs, *, decision_at):
    """Called by availability updates with genuinely dated source evidence.

    No guessed status is produced when the current source has no roof report.
    This immutable overlay never rewrites old captures or changes champion picks.
    """
    admitted = [
        learning.confirmation(r, kickoffs[r["game_id"]], decision_at=decision_at)
        for r in records
    ]
    name = run_id + "-" + sha_bytes(admitted)[:16]
    existing = store.root / "roof_confirmations" / name
    if existing.exists():
        store.validate(existing)
        return existing
    return store.publish(
        "roof_confirmations",
        name,
        documents={
            "evidence.json": {
                "schema": "roof_confirmation_overlay_v1",
                "records": admitted,
                "reassess_games": sorted(
                    {r["game_id"] for r in admitted if r["predecision_verified"]}
                ),
                "selection_promotion": False,
            }
        },
    )


def sha_bytes(value):
    import hashlib

    return hashlib.sha256(json.dumps(value, sort_keys=True).encode()).hexdigest()


def reassess(store, release_id, *, now=None):
    """Availability-job overlay: reuse dated evidence without provider polling.

    Confirmations must already have been admitted by refresh_confirmations.
    With no trustworthy roof report, retain the restriction automatically.
    """
    import pandas as pd

    now = pd.Timestamp(now or pd.Timestamp.now(tz="UTC"))
    folder = store.root / "roof_shadows" / release_id
    if not folder.exists():
        return {"status": "no_roof_shadow_capture", "selection_promotion": False}
    store.validate(folder)
    capture_meta = json.loads((folder / "capture.json").read_text())
    states = {
        game: {"status": "unconfirmed_scenarios_restricted"}
        for game in capture_meta["game_kickoffs"]
    }
    for path in sorted((store.root / "roof_confirmations").glob("*/evidence.json")):
        store.validate(path.parent)
        for record in json.loads(path.read_text())["records"]:
            game = record["game_id"]
            if game not in states or pd.Timestamp(record["retrieved_at"]) > now:
                continue
            if record["predecision_verified"] and now < pd.Timestamp(
                capture_meta["game_kickoffs"][game]
            ) - pd.Timedelta(minutes=60):
                prior = states[game].get("retrieved_at")
                if prior is None or pd.Timestamp(prior) < pd.Timestamp(
                    record["retrieved_at"]
                ):
                    states[game] = {
                        "status": "confirmed_shadow_reassessed",
                        "roof": record["roof"],
                        "retrieved_at": record["retrieved_at"],
                    }
    return {
        "status": "roof_eligibility_reassessed_shadow_only",
        "fixtures": states,
        "selection_promotion": False,
        "automatic_source_limitation": "Current injury endpoint has no roof reports; no roof assumption is inferred",
    }
