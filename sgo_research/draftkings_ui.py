"""Native settlement diagnostics in the existing research workspaces; no API calls."""

from datetime import UTC, datetime

import pandas as pd
import streamlit as st

from research_access import secret
from selection_learning.engine import dependency, rankings
from selection_learning.store import GitHubJournal, validate

from .contracts import Unavailable
from .draftkings import CONTRACT, assess, evidence, quote_input
from .draftkings_paper import metrics, native
from .quote_cache import QuoteCache


def decisions(rows, forecasts, *, now):
    output = []
    for row in rows:
        if row.get("bookmaker") != "draftkings":
            continue
        q = quote_input(row)
        found = forecasts[
            forecasts.game_id.eq(q["game_id"])
            & forecasts.player_id.eq(q["player_id"])
            & forecasts.market.eq(q["market"])
        ]
        if len(found) != 1:
            result = {
                "status": "withheld",
                "reasons": ["forecast_identity_or_eligibility_unavailable"],
                "model_probability": None,
                "estimated_EV": None,
            }
        else:
            result = assess(q, found.iloc[0].to_dict(), now=now)
        output.append(
            {
                **q,
                **result,
                "player": row.get("player_name"),
                "quote_jurisdiction": q.get("jurisdiction") or "UNVERIFIED",
                "restriction": "; ".join(result.get("reasons", [])),
            }
        )
    return output


def frozen_rankings(state, release_id, forecasts, *, now):
    """Only immutable native freezes for this exact admitted slate may rank."""
    validate(state)
    identities = set(zip(forecasts.game_id, forecasts.player_id, forecasts.market))
    records = [
        r
        for event in state["events"]
        if event["kind"] == "freeze" and event["payload"]["release_id"] == release_id
        for r in event["payload"]["records"]
        if (r["game_id"], r["player_id"], r["market"]) in identities
        and r.get("settlement_rule") == CONTRACT
    ]
    return rankings(records, now=now)


def show_native(records):
    for r in records:
        st.write(
            f"**{r.get('player', r['player_id'])} · {r['game_id']} · "
            f"{r['market']} {r['side']} {r['line']:g} @ {r['decimal_odds']:g} · DraftKings US-WV**"
        )
        st.caption(
            f"WATCH · privately frozen paper research · non-refund hit probability "
            f"{r['hit_probability']:.1%} · estimated EV {r['expected_profit_per_unit']:+.3f}/unit. "
            f"Quote: {r['quoted_at']} · expires: {r['expires_at']}."
        )
        st.json({"settlement_probabilities": r["settlement_mass"], "rule": CONTRACT})


def render(forecasts, release, *, mode="top"):
    with st.expander(
        "DraftKings native settlement · US-WV paper research", expanded=False
    ):
        st.caption(
            "Any-play participation; overtime included; no paid Early Exit+ option. Injury-void rules differ for Over and Under. US reference prices are not UK-executable bets."
        )
        st.caption(
            "The current frozen probabilities condition on offensive participation. They are not relabelled as any-play probabilities. Unknown jurisdiction, native calibration or injury-void probability keeps a proposition withheld."
        )
        if mode == "learning":
            repo, token = (
                secret(x)
                for x in [
                    "NFL_SELECTION_GITHUB_REPOSITORY",
                    "NFL_SELECTION_GITHUB_TOKEN",
                ]
            )
            if repo and token and st.session_state.get("line_week"):
                try:
                    j = native(
                        GitHubJournal(repo, token, week=st.session_state["line_week"])
                    )
                    state, _ = j.read()
                    reports = [
                        e["payload"]["cumulative_native_performance"]
                        for e in state["events"]
                        if e["kind"] == "weekly_report"
                        and "cumulative_native_performance" in e["payload"]
                    ]
                    st.json(reports[-1] if reports else metrics(state))
                except (ValueError, OSError, KeyError, TypeError, Unavailable):
                    st.warning(
                        "Native private paper evidence unavailable; no results inferred."
                    )
            return
        repo, token = (
            secret(x)
            for x in ["NFL_SELECTION_GITHUB_REPOSITORY", "NFL_SELECTION_GITHUB_TOKEN"]
        )
        if not repo or not token:
            st.info(
                "Private quote storage is unavailable; no bookmaker selection inferred."
            )
            return
        from research_platform.weekly_serving import OPERATIONAL, ROOT

        from .analysis import comparisons

        try:
            import json

            pointer = json.loads(OPERATIONAL.read_text())
            if pointer["release_id"] != release["release_id"]:
                raise ValueError("Unselected preview")
            slate = pd.read_parquet(ROOT / pointer["path"] / "slate.parquet")
            snapshots = QuoteCache(GitHubJournal(repo, token)).snapshots()
            rows = []
            for snapshot in snapshots:
                rows.extend(comparisons(snapshot, slate, release, datetime.now(UTC))[0])
            records = decisions(rows, forecasts, now=datetime.now(UTC))
        except (ValueError, OSError, KeyError, TypeError, Unavailable):
            st.warning(
                "Native quote comparison unavailable or failed provenance checks. No selections inferred."
            )
            return
        scope = release.get("fixture_slate", {})
        week = f"{scope['season']}-{scope['week']:02d}" if scope else None
        if week:
            try:
                journal = native(GitHubJournal(repo, token, week=week))
                state, _ = journal.read()
                top, games = frozen_rankings(
                    state, release["release_id"], forecasts, now=datetime.now(UTC)
                )
                if mode == "games":
                    for game, picks in games.items():
                        st.write(f"**{game} · native paper Top 2**")
                        show_native(picks)
                        if len(picks) == 2:
                            st.caption(dependency(*picks))
                else:
                    show_native(top)
                if not top:
                    st.info(
                        "No fresh, privately frozen native DraftKings selections qualify. Model-only forecasts remain separate."
                    )
            except (ValueError, OSError, KeyError, TypeError, Unavailable):
                st.warning(
                    "Native private selection readback unavailable; no selections inferred."
                )
        supported = [r for r in records if r["status"] == "WATCH"]
        st.caption(
            f"{len(records)} genuine DraftKings quote sides examined · {len(supported)} native paper selections admitted."
        )
        if records:
            st.dataframe(
                pd.DataFrame(records)[
                    [
                        "player",
                        "game_id",
                        "market",
                        "side",
                        "line",
                        "decimal_odds",
                        "quote_jurisdiction",
                        "quoted_at",
                        "model_probability",
                        "estimated_EV",
                        "restriction",
                    ]
                ],
                hide_index=True,
                width="stretch",
            )
        else:
            st.info(
                "No retained DraftKings prices match this slate. No live request was made."
            )
        st.caption(
            f"Rule contract: {CONTRACT} · Evidence: {evidence()['retrieved_at']}. Integer-line admission and unverified exceptional-fixture grading remain restricted."
        )
