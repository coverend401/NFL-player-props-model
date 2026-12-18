"""Genuine admitted quotes -> existing private freeze/settlement pipeline only."""

from datetime import timedelta

from .contracts import Unavailable, utc


def freeze_verified(
    journal, records, release_id, manifest_sha, now, *, retention_terms_ack=False
):
    from selection_learning.settlement import freeze

    if not retention_terms_ack:
        raise Unavailable(
            "Provider-specific private retention policy must be acknowledged"
        )
    if not records:
        raise Unavailable("No genuine admitted propositions; no freeze")
    if any(
        not r.get("provider_response_sha256") or not r.get("settlement_source")
        for r in records
    ):
        raise Unavailable("Provider and settlement provenance missing")
    from .draftkings import CONTRACT

    native_receipt = None

    def combined(receipt):
        if native_receipt is None:
            return receipt
        return {
            "status": "separate_native_and_generic_paper_capture",
            "new_selections": native_receipt["new_selections"]
            + receipt["new_selections"],
            "native": native_receipt,
            "generic": receipt,
        }

    native_records = [r for r in records if r.get("settlement_rule") == CONTRACT]
    if native_records:
        from .draftkings_paper import freeze as freeze_native

        native_receipt = freeze_native(
            journal, native_records, release_id, manifest_sha, now=now
        )
        records = [r for r in records if r.get("settlement_rule") != CONTRACT]
        if not records:
            return native_receipt
    before, version = journal.read()
    already = {
        r["quote_id"]
        for e in before["events"]
        if e["kind"] == "freeze"
        for r in e["payload"]["records"]
    }
    records = [r for r in records if r["quote_id"] not in already]
    if not records:
        return combined({"status": "already_frozen", "new_selections": 0})
    after = freeze(
        before,
        records,
        now=now,
        release_id=release_id,
        forecast_manifest_sha256=manifest_sha,
    )
    if after == before:
        return combined({"status": "already_frozen", "new_selections": 0})
    journal.write(before, after, version)
    return combined(
        {
            "status": "privately_frozen",
            "new_selections": len(records),
            "settlement": "existing authorised full-week gate only",
        }
    )


def closing_comparison(frozen, closing):
    identity = ("game_id", "player_id", "market", "side", "bookmaker")
    if any(frozen.get(k) != closing.get(k) for k in identity):
        raise Unavailable("Closing quote identity mismatch")
    if (
        not closing.get("closing_verified")
        or not closing.get("source")
        or not closing.get("response_sha256")
    ):
        return {"status": "no_verified_closing_price", "price_clv": None}
    kick = utc(frozen["kickoff_at"])
    quoted = utc(closing["quoted_at"])
    if not kick - timedelta(minutes=10) <= quoted < kick:
        raise Unavailable("Closing quote must genuinely precede kickoff")
    if closing["line"] != frozen["line"]:
        return {
            "status": "different_threshold_line_movement_only",
            "line_movement": closing["line"] - frozen["line"],
            "price_clv": None,
        }
    a, b = float(frozen["decimal_odds"]), float(closing["decimal_odds"])
    import math

    if not math.isfinite(a) or not math.isfinite(b) or a <= 1 or b <= 1:
        raise Unavailable("Invalid genuine prices")
    return {
        "status": "same_threshold_quoted_price_clv",
        "price_clv": 1 / b - 1 / a,
        "margin_removed": False,
        "not_a_probability_gain_claim": True,
    }


def weekly_outcomes(journal, cycle):
    # Existing admission, real outcome, participation, push and private hash-chain
    # controls remain the sole settlement authority; this function fetches nothing.
    from selection_learning.settlement import reconcile_cycle

    return reconcile_cycle(journal, cycle)
