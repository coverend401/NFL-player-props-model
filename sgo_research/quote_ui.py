"""Read private snapshots only. No provider calls, collection or selection writes."""

from datetime import UTC, datetime

import pandas as pd
import streamlit as st

from research_access import secret
from selection_learning.store import GitHubJournal, StorageError

from .analysis import comparisons
from .contracts import Unavailable
from .quote_cache import QuoteCache


def table(snapshots, slate, release, now):
    rows, issues = [], []
    for snapshot in snapshots:
        found, warnings = comparisons(snapshot, slate, release, now)
        rows.extend(found)
        issues.extend(warnings)
    # Preserve precise restrictions; unknown settlement rules never become EV
    # recommendations just because a probability can be computed.
    for row in rows:
        row["research_status"] = row["comparison_status"]
        row["selection_eligible"] = False
        row["estimated_EV"] = None
        if row.get("model_probability") is not None:
            row["probability_method"] = (
                "Stage 1A estimate; not a calibrated selection approval"
            )
    return rows, issues


def render(slate, release):
    st.markdown("#### Retrieved bookmaker prices")
    st.caption(
        "US reference markets; UK betting availability unverified. Prices are separate from approved selections. No provider requests occur on this screen."
    )
    repo, token = (
        secret(k)
        for k in ["NFL_SELECTION_GITHUB_REPOSITORY", "NFL_SELECTION_GITHUB_TOKEN"]
    )
    if not repo or not token:
        st.info(
            "Private quote storage is not configured. Manual bookmaker comparison remains available below."
        )
        return
    try:
        snapshots = QuoteCache(GitHubJournal(repo, token)).snapshots()
        rows, issues = table(snapshots, slate, release, datetime.now(UTC))
    except (StorageError, Unavailable, ValueError, KeyError, TypeError, OSError):
        st.warning(
            "Private quote cache unavailable or failed integrity checks. No prices substituted; manual comparison remains available."
        )
        return
    if not rows:
        st.info(
            "No permitted bookmaker prices captured in private storage for this slate yet."
        )
        return
    current = set(release.get("game_kickoffs", {}))
    rows = [r for r in rows if r.get("game_id") in current]
    if not rows:
        st.info(
            "Stored quotes do not match this certified fixture slate. No stale slate substituted."
        )
        return
    st.caption(
        f"{len(rows)} genuine quote sides. Stale, incomplete or restricted quotes remain labelled and cannot become selections here."
    )
    columns = [
        "game_id",
        "player_name",
        "bookmaker",
        "model_market",
        "side",
        "line",
        "decimal_odds",
        "projection",
        "model_probability",
        "implied_probability",
        "provider_updated_at",
        "retrieved_at",
        "research_status",
    ]
    data = pd.DataFrame(rows)
    st.dataframe(
        data[[c for c in columns if c in data]], hide_index=True, width="stretch"
    )
    st.caption(
        "Model probability is the unchanged Stage 1A estimate at the actual line. EV selection is withheld unless settlement rules, freshness, participation and validated selection criteria pass separately."
    )
    if issues:
        with st.expander("Quote matching diagnostics"):
            st.dataframe(pd.DataFrame(issues), hide_index=True)
