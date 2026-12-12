"""Embeddable challenger panel; not wired into the active certified dashboard."""


def render(pairs, *, decisions=None, confirmed=None):
    import streamlit as st

    confirmed = confirmed or {}
    st.subheader("Roof scenario research — challenger only")
    st.caption(
        "The working selections are unchanged. Model-only forecasts are not verified bookmaker value."
    )
    for game, d in pairs.groupby("game_id", sort=True):
        st.markdown(f"**{game}**")
        status = confirmed.get(game)
        if status and status.get("predecision_verified"):
            st.write(
                "Confirmed roof: "
                + status["roof"]
                + " — dated evidence available before the decision cutoff."
            )
        else:
            robust = decisions is not None and any(
                x.get("game_id") == game and x.get("statistical_pass")
                for x in decisions
            )
            st.write(
                "Unconfirmed roof — scenario-robust shadow candidates"
                if robust
                else "Unconfirmed roof — pricing restricted; scenario disagreement or calibration evidence insufficient"
            )
        st.dataframe(
            d[
                [
                    "player",
                    "market",
                    "baseline_open",
                    "baseline_closed",
                    "enhanced_open",
                    "enhanced_closed",
                ]
            ],
            hide_index=True,
            width="stretch",
        )
        for decision in decisions or []:
            if decision.get("game_id") == game:
                st.write(
                    {
                        "scenario_probabilities": decision.get(
                            "scenario_probabilities"
                        ),
                        "conservative_probability": decision.get(
                            "conservative_probability"
                        ),
                        "status": decision["status"],
                    }
                )
        with st.expander("Detailed model analysis"):
            st.caption(
                "Open and closed are separate hypothetical forecasts. The eventual outcome can validate only the observed roof condition. No joint accumulator probability is established."
            )
            st.write("No actionable eligibility is granted by this challenger panel.")
