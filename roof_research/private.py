"""Optional private journal metadata/metrics; no writes without genuine selections."""

from selection_learning.engine import digest
from selection_learning.store import append, validate


def attach(record, decision, pair, *, approval=None):
    """Attach roof evidence to an otherwise eligible real freeze record.

    Owner-approved activation receipt is mandatory. Hypothetical historical
    tests and model-only scenarios can never create a private freeze record.
    """
    if not (
        approval
        and approval.get("roof_selection_promotion") is True
        and approval.get("policy") == decision.get("policy")
        and approval.get("evidence_sha256")
        and decision.get("actionable") is True
        and record.get("status") == "WATCH"
        and record.get("quote_id")
    ):
        raise ValueError("Roof selection promotion is not authorised")
    if any(record.get(k) != pair.get(k) for k in ("game_id", "player_id", "market")):
        raise ValueError("Roof pair identity mismatch")
    if record["hit_probability"] != decision["conservative_probability"]:
        raise ValueError("Frozen probability must use the conservative estimate")
    return {
        **record,
        "roof_challenger": {
            "policy": decision["policy"],
            "decision": decision,
            "scenario_forecasts": pair,
            "approval_sha256": digest(approval),
        },
    }


def performance(state):
    validate(state)
    forecasts = {}
    for event in state["events"]:
        if event["kind"] == "freeze":
            for record in event["payload"]["records"]:
                if record.get("roof_challenger"):
                    forecasts[(event["id"], record["quote_id"])] = record
    scored = []
    for event in state["events"]:
        if event["kind"] == "settlement":
            r = event["payload"]
            forecast = forecasts.get((r["freeze_id"], r["quote_id"]))
            if forecast and r.get("status") in ("win", "loss"):
                scored.append(
                    (forecast["hit_probability"], float(r["status"] == "win"))
                )
    return {
        "schema": "private_roof_performance_v1",
        "frozen": len(forecasts),
        "scored": len(scored),
        "hit_rate": sum(y for p, y in scored) / len(scored) if scored else None,
        "brier": sum((p - y) ** 2 for p, y in scored) / len(scored) if scored else None,
        "champion_retained": True,
        "joint_probability": None,
    }


class JournalOverlay:
    """Reuses existing CAS, partition checks and finality path; zero extra reads."""

    def __init__(self, journal):
        self.journal = journal

    def __getattr__(self, name):
        return getattr(self.journal, name)

    def write(self, before, after, version):
        metrics = performance(after)
        if metrics["frozen"]:
            at = after["events"][-1]["at"]
            after = append(
                after,
                "weekly_report",
                "roof-" + digest(metrics),
                at,
                {"roof_challenger": metrics, "details": "private quote evidence only"},
            )
        return self.journal.write(before, after, version)
