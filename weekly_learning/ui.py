"""Read-only weekly status; never starts a job or modifies a release."""

import json

import pandas as pd
import streamlit as st

from .store import ROOT, Store


def render():
    st.markdown("### Weekly Learning")
    from sgo_research.draftkings_ui import render as native_bookmaker

    native_bookmaker(None, {}, mode="learning")
    from .performance import latest, selection_performance

    with st.expander("Measured performance and recurring weaknesses", expanded=True):
        try:
            baseline = latest(Store(ROOT / "weekly_learning_state"))
            if baseline:
                st.caption(
                    "Original frozen Stage 1A champion: non-duplicated pregame forecasts. Enhanced research is compared separately below; forecast errors are not sportsbook win rates."
                )
                st.write(baseline["overall"])
                st.dataframe(
                    pd.DataFrame(baseline["by"].get("market", [])), hide_index=True
                )
                st.dataframe(
                    pd.DataFrame(baseline["by"].get("week", [])), hide_index=True
                )
                comparison = baseline.get("research_comparison", {})
                if comparison.get("by_market"):
                    st.caption(comparison["scope"])
                    st.dataframe(pd.DataFrame(comparison["by_market"]), hide_index=True)
                st.caption(
                    "Recurring-bias hypotheses: future shadow tests only; no automatic promotion. Four weeks and adequate player-game samples are required before a pattern is considered testable."
                )
                st.dataframe(
                    pd.DataFrame(
                        [
                            {
                                k: h[k]
                                for k in ["market", "n", "weeks", "bias", "status"]
                            }
                            for h in baseline["hypotheses"]
                        ]
                    ),
                    hide_index=True,
                )
            else:
                st.info(
                    "Cumulative baseline will appear after the next admitted learning cycle."
                )
            from research_access import secret

            if (
                secret("NFL_SELECTION_GITHUB_REPOSITORY")
                and secret("NFL_SELECTION_GITHUB_TOKEN")
                and st.session_state.get("line_week")
                and st.button("Load season-to-date private performance")
            ):
                from selection_learning.ui import backend

                journal = backend()
                current, _ = journal.read()
                st.session_state["private_performance_states"] = [
                    *journal.performance_states(),
                    current,
                ]
                st.session_state["private_performance_week"] = st.session_state[
                    "line_week"
                ]
            private = st.session_state.get("line_journal")
            if st.session_state.get("private_performance_week") == st.session_state.get(
                "line_week"
            ):
                private = st.session_state.get("private_performance_states", private)
            if private is not None:
                st.json(selection_performance(private))
            else:
                st.info(
                    "Quoted Top Picks/Top 2 hit rates, returns and accumulator wins are unestablished: no private journal loaded. Forecast-only rankings are not settled bookmaker selections."
                )
        except (OSError, ValueError, KeyError, TypeError):
            st.error(
                "Cumulative performance evidence failed validation; forecasts remain independently available."
            )
    from selection_learning.settlement import performance

    journal = st.session_state.get("line_journal")
    with st.expander("Frozen quoted-selection performance", expanded=True):
        if journal is None:
            st.info(
                "Load the private selection journal from Top Picks to view measured quoted-selection results. No prices or outcomes are inferred from forecast-only rankings."
            )
        else:
            st.json(performance(journal))
    root = ROOT / "weekly_learning_state"
    with st.expander(
        "Routine operation and prospective challenger status", expanded=True
    ):
        plans = list((root / "routine_plans").glob("*/plan.json"))
        if plans:
            p = max(plans, key=lambda p: json.loads(p.read_text())["prepared_at"])
            Store(root).validate(p.parent)
            plan = json.loads(p.read_text())
            st.caption(
                "Scheduler: "
                + plan.get("scheduler", {}).get("status", "not verified by this run")
            )
            if plan.get("scheduler", {}).get("next_window_utc"):
                st.caption(
                    "Next scheduled window (UTC, best effort): "
                    + plan["scheduler"]["next_window_utc"]
                )
        checks = list((root / "deployment_verifications").glob("*/report.json"))
        if checks:
            p = max(checks, key=lambda p: json.loads(p.read_text())["checked_at"])
            Store(root).validate(p.parent)
            checked = json.loads(p.read_text())
            st.caption(
                "Last hosted check: "
                + checked["status"]
                + " · "
                + checked["code"]
                + " · "
                + checked["checked_at"]
            )
        else:
            st.caption(
                "No automated authenticated deployment check recorded. Owner-confirmed availability is separate from machine verification."
            )
        active = root / "selected_research.json"
        if active.exists():
            selected = json.loads(active.read_text())
            st.caption("Current research forecast: " + selected["release_id"])
        publications = list((root / "routine_publications").glob("*/publication.json"))
        if publications:
            latest_publication = max(
                publications, key=lambda p: json.loads(p.read_text())["published_at"]
            )
            Store(root).validate(latest_publication.parent)
            record = json.loads(latest_publication.read_text())
            st.caption(
                "Routine publication: "
                + record["published_at"]
                + " · "
                + record["storage"]["mode"]
            )
        else:
            st.caption(
                "No routine publication recorded yet; last certified release remains available."
            )
        shadows = sorted((root / "learning_shadows").glob("*/protocol.json"))
        if shadows:
            latest_shadow = max(
                shadows, key=lambda p: json.loads(p.read_text())["frozen_at"]
            )
            Store(root).validate(latest_shadow.parent)
            protocol = json.loads(latest_shadow.read_text())
            st.write(
                "Prospective challengers: shrunk market bias and player-workload residual correction. Champion unchanged."
            )
            st.dataframe(pd.DataFrame(protocol["details"]), hide_index=True)
        failures = list((root / "routine_failures").glob("*/failure.json"))
        if failures:
            last = max(failures, key=lambda p: json.loads(p.read_text())["at"])
            Store(root).validate(last.parent)
            failure = json.loads(last.read_text())
            st.caption(
                "Last failed attempt: "
                + failure["at"]
                + " · "
                + failure["reason"]
                + " · last certified release preserved"
            )
    reports = sorted((root / "cycles").glob("*/report.json"))
    if not reports:
        st.info(
            "No completed learning cycles. The certified forecast remains the champion."
        )
        return
    try:
        ordered = sorted(
            reports, key=lambda p: json.loads(p.read_text())["completed_at"]
        )
        attempt = ordered[-1]
        Store(root).validate(attempt.parent)
        attempt_report = json.loads(attempt.read_text())
        completed = [
            p
            for p in ordered
            if json.loads(p.read_text()).get("status")
            in [None, "completed", "completed_with_missing"]
        ]
        latest = completed[-1] if completed else attempt
        Store(root).validate(latest.parent)
        report = json.loads(latest.read_text())
    except (OSError, ValueError, KeyError):
        st.error(
            "Learning report failed integrity checks; certified forecasts unchanged."
        )
        return
    from .operations import preflight

    status = {}
    try:
        selected_pointer = root / "selected_research.json"
        if selected_pointer.exists():
            from .admission import time_gate

            selected_meta = json.loads(selected_pointer.read_text())
            cap = root / "captures" / selected_meta["release_id"]
            Store(root).validate(cap)
            captured = json.loads((cap / "capture.json").read_text())
            year, week = map(int, next(iter(captured["game_kickoffs"])).split("_")[:2])
            try:
                time_gate(
                    json.loads((ROOT / "weekly_learning/policy.json").read_text()),
                    year,
                    week,
                    capture=captured,
                )
                status = {"time_gate_open": True}
            except ValueError as error:
                status = {
                    "time_gate_open": False,
                    "status": "waiting_for_settlement",
                    "reason": str(error),
                }
        else:
            status = preflight(Store(root), record_capture=False)
        if not status.get("time_gate_open"):
            st.info(status.get("reason", status["status"]))
        else:
            st.caption(
                "Settlement time gate open; independent finality/source checks still required."
            )
    except (OSError, ValueError, KeyError, TypeError, AssertionError):
        st.caption(
            "Operational preflight unavailable; last certified learning report retained."
        )
    if attempt_report.get("status") in [
        "waiting_for_settlement",
        "blocked_results_integrity",
    ]:
        st.warning(
            "Latest prospective attempt: "
            + attempt_report.get("reason", attempt_report["status"])
        )
    readiness = root / "readiness" / report["cycle_id"]
    if readiness.exists():
        try:
            Store(root).validate(readiness)
            report["next_slate"] = json.loads(
                (readiness / "readiness.json").read_text()
            )
        except (OSError, ValueError, KeyError):
            st.warning(
                "Forecast readiness record failed integrity validation; no readiness claim."
            )
    st.caption(f"Last cycle: {report['cycle_id']} · {report['completed_at']}")
    st.write(
        "Champion: "
        + report.get(
            "champion_release",
            report.get("capture", {}).get("release_id", "unchanged certified Stage 1A"),
        )
    )
    if report["mode"] == "historical_dry_run":
        st.warning(
            "Historical replay, not genuinely captured pregame performance. Previously inspected development data cannot justify promotion."
        )
    if report.get("status") == "blocked_before_results_access":
        st.warning(report["reason"])
        return
    metrics = report.get("metrics", [])
    st.dataframe(
        pd.DataFrame([r for r in metrics if r["group"] == "market"]),
        hide_index=True,
        width="stretch",
    )
    if report.get("game_script_brier") is not None:
        st.caption(
            f"Experimental final-margin category Brier: {report['game_script_brier']:.4f}; not in-game lead/trail accuracy."
        )
    candidate = report.get("candidate", {})
    st.write(
        "Candidate decision: " + candidate.get("decision", "no candidate decision")
    )
    for reason in candidate.get("reasons", []):
        st.caption(reason)
    readiness = report.get("next_slate", {})
    if readiness.get("status") in {
        "certified_candidate_ready_for_selection",
        "operational_candidate_certified_not_selected",
    }:
        try:
            selected = ROOT / "weekly_learning_state/selected_research.json"
            active = json.loads(
                (
                    selected
                    if selected.exists()
                    else ROOT / "research_active_inference.json"
                ).read_text()
            )
            if active.get("manifest_sha256") == readiness.get("manifest_sha256"):
                readiness = {
                    **readiness,
                    "status": "certified_research_forecast_selected",
                }
        except (OSError, ValueError):
            pass
    source = readiness.get("source_path", readiness.get("path"))
    if source:
        try:
            manifest = json.loads((ROOT / source / "manifest.json").read_text())
            if not any(
                pd.Timestamp.now(tz="UTC") < pd.Timestamp(t) - pd.Timedelta(minutes=60)
                for t in manifest["game_kickoffs"].values()
            ):
                readiness = {
                    **readiness,
                    "status": "expired_readiness_from_previous_cycle",
                }
                st.warning(
                    "The prior readiness report has expired. No current slate certification is claimed."
                )
        except (OSError, ValueError, KeyError):
            readiness = {"status": "readiness_source_unavailable"}
    st.write("Next slate: " + readiness.get("status", "unknown"))
    if report.get("week12_readiness") and not status.get("capture_valid"):
        st.warning(
            "Week 12: " + report["week12_readiness"].get("reason", "not yet ready")
        )
    with st.expander("Recurring errors and evidence limits"):
        try:
            observations = pd.read_parquet(latest.parent / "reconciled.parquet")
            labels = observations.hypotheses.map(json.loads).explode().dropna()
            counts = (
                labels.value_counts()
                .rename_axis("Observed diagnostic / hypothesis")
                .reset_index(name="Player-market records")
            )
            st.dataframe(counts.head(6), hide_index=True, width="stretch")
            st.caption(
                "Counts overlap across props and players; they are not independent causal cases."
            )
        except (OSError, ValueError, KeyError):
            st.caption(
                "Detailed diagnostic observations are unavailable for this cycle."
            )
        st.dataframe(
            pd.DataFrame([r for r in metrics if r["group"] in ["team", "position"]]),
            hide_index=True,
            width="stretch",
        )
        for note in report.get("data_gaps", []):
            st.caption(note)
        st.caption(
            "Positive bias means overprediction. Attributions are associative evidence, not proven injury or coaching causes. Forecasts and results are stored separately; no betting profit is inferred."
        )
    with st.expander("Candidate comparison and provenance"):
        st.json(
            {
                "status_counts": report.get("status_counts"),
                "candidate": candidate,
                "source_manifest_sha256": report.get("source_manifest_sha256"),
                "next_slate": report.get("next_slate"),
            }
        )

    from script_adjustment.ui import render_weekly_status

    render_weekly_status(root)
