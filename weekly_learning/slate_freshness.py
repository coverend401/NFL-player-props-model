"""Operational freshness is separate from immutable historical certification."""

import pandas as pd


def require_upcoming(manifest, *, now=None):
    at = pd.Timestamp(now) if now is not None else pd.Timestamp.now(tz="UTC")
    if at.tzinfo is None:
        raise ValueError("Freshness timestamp must be timezone-aware")
    games = manifest.get("game_kickoffs", {})
    if not games:
        raise ValueError("Selected research release has no verified fixtures")
    times = pd.to_datetime(list(games.values()), utc=True, errors="raise")
    if times.isna().any() or not (times - pd.Timedelta(minutes=60) > at).any():
        raise ValueError(
            "Selected research slate is stale: no fixture remains before T-60; forecast rollover required"
        )
    return int((times - pd.Timedelta(minutes=60) > at).sum())
