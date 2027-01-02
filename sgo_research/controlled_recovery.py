"""Owner-authorised, expiring diagnostic exception; original halt remains intact.

This never asserts key rotation, resolves the old incident, migrates live quota
mode or enables the legacy collector. Every diagnostic HTTP attempt is reserved
under the same private SHA-conditioned ledger. No automatic renewal/retries.
"""

import copy
import hashlib
import json
from datetime import timedelta

from .contracts import Unavailable, utc
from .sustainable_budget import AtomicBudget, observe, reserve

AUTHORITY = "owner-existing-key-controlled-diagnostic-20261204"


def state_digest(state):
    return hashlib.sha256(json.dumps(state, sort_keys=True).encode()).hexdigest()


class ControlledBudget(AtomicBudget):
    def __init__(self, repository, api, *, diagnostic_id, clock):
        super().__init__(repository, api)
        self.diagnostic_id, self.clock = diagnostic_id, clock

    def grant(self, *, expected_sha, expected_digest, maximum_calls=12):
        before, version = self.read()
        if version != expected_sha or state_digest(before) != expected_digest:
            raise Unavailable("Reviewed diagnostic state changed; no retry")
        if (
            before.get("mode") != "lifetime_no_reset_v1"
            or before.get("halt") != "manual_review_required"
            or before.get("conditional_updates_verified") is not True
            or before.get("reserved_objects") != 81
            or len(before.get("reservations", [])) != 11
            or before.get("controlled_diagnostic") is not None
            or type(maximum_calls) is not int
            or not 1 <= maximum_calls <= 12
        ):
            raise Unavailable("Diagnostic authority/state prerequisites not met")
        now = utc(self.clock())
        if any(utc(t) > now - timedelta(seconds=60) for t in before["calls"]):
            raise Unavailable("Legacy client not quiescent")
        desired = copy.deepcopy(before)
        desired["controlled_diagnostic"] = {
            "id": self.diagnostic_id,
            "authority": AUTHORITY,
            "original_incident_resolved": False,
            "existing_key_risk_accepted_for_diagnostic_only": True,
            "original_state_sha256": expected_digest,
            "created_at": now.isoformat(),
            "expires_at": (now + timedelta(hours=1)).isoformat(),
            "maximum_calls": maximum_calls,
            "maximum_objects": maximum_calls,
            "status": "active",
        }
        self.commit(before, desired, version)

    def permitted(self, state):
        permit = state.get("controlled_diagnostic", {})
        now = utc(self.clock())
        if (
            state.get("mode") != "lifetime_no_reset_v1"
            or state.get("halt") != "manual_review_required"
            or permit.get("id") != self.diagnostic_id
            or permit.get("authority") != AUTHORITY
            or permit.get("status") != "active"
            or not utc(permit["created_at"]) <= now < utc(permit["expires_at"])
        ):
            raise Unavailable("No active owner-authorised diagnostic exception")
        return permit

    @staticmethod
    def working(state):
        draft = copy.deepcopy(state)
        draft["halt"] = None
        return draft

    def before_http(self, path, objects, now):
        import uuid

        before, version = self.read()
        permit = self.permitted(before)
        attempts = before.get("accounting_v2", {}).get("attempts", [])
        if (
            objects != 1
            or len(attempts) >= permit["maximum_calls"]
            or sum(a["objects"] for a in attempts) + objects > permit["maximum_objects"]
            or not attempts
            and path != "/account/usage"
        ):
            raise Unavailable("Diagnostic call/object/scope bound")
        self.attempt_id = uuid.uuid4().hex
        desired = reserve(
            self.working(before), path, objects, now, attempt_id=self.attempt_id
        )
        desired["halt"] = before["halt"]
        self.commit(before, desired, version)

    def observe(self, limits, now):
        before, version = self.read()
        self.permitted(before)
        desired = observe(self.working(before), limits, now)
        desired["halt"] = before["halt"]
        self.commit(before, desired, version)

    def stop(self, code, metadata):
        # Any new credential/auth/rate/subscription/integrity failure terminates
        # this exception; it cannot be automatically reopened with the same ID.
        before, version = self.read()
        desired = copy.deepcopy(before)
        desired["controlled_diagnostic"]["status"] = "terminated"
        desired["controlled_diagnostic"]["termination_code"] = code
        desired.setdefault("incident_diagnostics", []).append(
            {
                "code": code,
                "metadata": {
                    k: metadata.get(k)
                    for k in (
                        "http_status",
                        "response_bytes_observed",
                        "size_exceeded",
                        "credential_echo",
                        "credential_scan_complete",
                    )
                },
            }
        )
        for attempt in desired.get("accounting_v2", {}).get("attempts", []):
            if attempt["id"] == getattr(self, "attempt_id", None):
                attempt["status"] = "rejected_" + code
        self.commit(before, desired, version)

    def close(self):
        before, version = self.read()
        desired = copy.deepcopy(before)
        permit = desired.get("controlled_diagnostic", {})
        if permit.get("id") != self.diagnostic_id:
            raise Unavailable("Diagnostic close identity mismatch")
        if permit["status"] == "active":
            permit["status"] = "completed"
        permit["closed_at"] = utc(self.clock()).isoformat()
        self.commit(before, desired, version)

    def approved_routine_cutover(
        self,
        *,
        expected_sha,
        expected_digest,
        diagnostic_receipt_sha256,
        owner_approved=False,
    ):
        """Separate future approval only. Never invoked by diagnostic/weekly jobs.

        Atomically clear the original halt *and* admit v2 accounting so the old
        collector cannot resume in the interval between two separate writes.
        Historical incident uncertainty and every charge remain on the ledger.
        """
        import base64
        import re

        from .sustainable_budget import AtomicBudget

        before, version = self.read()
        permit = before.get("controlled_diagnostic", {})
        attempts = before.get("accounting_v2", {}).get("attempts", [])
        if (
            owner_approved is not True
            or version != expected_sha
            or state_digest(before) != expected_digest
            or before.get("halt") != "manual_review_required"
            or before.get("mode") != "lifetime_no_reset_v1"
            or permit.get("id") != self.diagnostic_id
            or permit.get("status") != "completed"
            or not re.fullmatch(r"[a-f0-9]{64}", diagnostic_receipt_sha256 or "")
            or not attempts
            or any(a["status"] != "accepted" for a in attempts)
            or before.get("incident_diagnostics")
        ):
            raise Unavailable("Separate reviewed routine cutover conditions not met")
        observation = before["accounting_v2"]["observations"][-1]
        if (
            observation["max_entities"] != 2500
            or observation["limits"]["per-minute"]["max_requests"] != 10
        ):
            raise Unavailable("Diagnostic free account evidence incomplete")
        # No concurrent recent HTTP attempt may be overwritten or forgotten.
        if any(
            utc(a["at"]) > utc(self.clock()) - timedelta(seconds=60) for a in attempts
        ):
            raise Unavailable("Diagnostic collector must be quiescent before cutover")
        desired = copy.deepcopy(before)
        desired.update(halt=None, mode=AtomicBudget.MODE, legacy_mode=before["mode"])
        desired["routine_existing_key_review"] = {
            "at": utc(self.clock()).isoformat(),
            "diagnostic_receipt_sha256": diagnostic_receipt_sha256,
            "existing_key_routine_risk_explicitly_accepted": True,
            "original_incident_resolved": False,
            "rollback": "model-only; preserve v2 ledger and all charges",
        }
        # One reviewed CAS. Unlike normal accounting, this separately authorised
        # administrator operation may change halt/mode; no retry/rebase.
        current, sha = self.read()
        if sha != version or current != before:
            raise Unavailable("Routine cutover CAS state conflict")
        payload = {
            "sha": version,
            "message": "Owner-approved existing-key v2 research cutover; history preserved",
            "content": base64.b64encode(
                json.dumps(desired, sort_keys=True).encode()
            ).decode(),
        }
        if not self.api("PUT", f"repos/{self.repository}/contents/quota.json", payload):
            raise Unavailable("Routine cutover write conflict; no retry")
        actual, _ = self.read()
        if actual != desired:
            raise Unavailable("Routine cutover readback failed; no provider call")
        return {
            "status": "reviewed_routine_v2_cutover",
            "historical_records_preserved": True,
        }
