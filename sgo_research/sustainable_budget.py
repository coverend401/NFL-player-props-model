"""Proposed additive quota accounting. No live ledger migration or counter reset."""

import copy
from datetime import timedelta
from math import ceil

from .contracts import Unavailable, utc

CAP = 2000


def monthly_projection(fixtures=16, windows=2, batches=2, weeks=5):
    if any(type(x) is not int or x < 1 for x in (fixtures, windows, batches, weeks)):
        raise ValueError("Positive integer bounds required")
    # Eight metadata events per page; one fresh charged usage check per page/
    # price call. Empty, failed and ambiguous calls retain their full bounds.
    pages = ceil(fixtures / 8)
    prices = fixtures * windows * batches
    return {
        "weeks": weeks,
        "requests": weeks * (2 * pages + 2 * prices),
        "reserved_objects": weeks * (fixtures + pages + 2 * prices),
        "automatic_retries": 0,
        "within_2000_before_existing_or_external_usage": weeks
        * (fixtures + pages + 2 * prices)
        <= CAP,
    }


def scheduled_projection(fixtures=16, windows=2, batches=2, kickoff_groups=7, weeks=5):
    """Stateless scheduled-run bound; do not assume cross-run catalogue cache.

    One metadata page per window, bounded by known fixture count. More than
    eight simultaneous fixtures deliberately produces partial coverage.
    """
    if (
        any(
            type(x) is not int or x < 1
            for x in (fixtures, windows, batches, kickoff_groups, weeks)
        )
        or kickoff_groups > fixtures
    ):
        raise ValueError("Positive bounded schedule dimensions required")
    prices = fixtures * windows * batches
    discoveries = kickoff_groups * windows
    return {
        "requests": weeks * (2 * prices + 2 * discoveries),
        "reserved_objects": weeks * (2 * prices + fixtures * windows + discoveries),
        "assumes_cross_run_cache": False,
        "kickoff_groups": kickoff_groups,
        "automatic_retries": 0,
        "weeks": weeks,
    }


def initial_extension(state):
    s = copy.deepcopy(state)
    if s.get("halt") or s.get("conditional_updates_verified") is not True:
        raise Unavailable("Halt or unverified CAS prohibits accounting activation")
    if sum(r["objects"] for r in s["reservations"]) != s["reserved_objects"]:
        raise Unavailable("Historical reservation mismatch")
    # Existing lifetime counters and all eleven records are kept verbatim.
    s.setdefault(
        "accounting_v2",
        {
            "schema": 2,
            "attempts": [],
            "observations": [],
            "archives": [],
            "legacy_objects": s["reserved_objects"],
            "legacy_records": len(s["reservations"]),
            "period_policy": "32_day_envelope_plus_reported_provider_usage_no_reset_assumption",
        },
    )
    return s


def reserve(state, path, objects, now, *, attempt_id):
    if state.get("halt") or state.get("conditional_updates_verified") is not True:
        raise Unavailable("Persisted halt or missing CAS proof")
    if (
        path not in ("/account/usage", "/events")
        or type(objects) is not int
        or not 1 <= objects <= 16
    ):
        raise Unavailable("Invalid bounded operation")
    s = initial_extension(state)
    extra = s["accounting_v2"]
    now = utc(now)
    if any(a.get("status") == "inflight" for a in extra["attempts"]):
        raise Unavailable("Unresolved in-flight attempt; no concurrent request")
    if any(a["id"] == attempt_id for a in extra["attempts"]):
        raise Unavailable("Attempt identity cannot be reused")
    calls = [utc(t) for t in s["calls"]] + [utc(a["at"]) for a in extra["attempts"]]
    if any(t > now + timedelta(seconds=5) for t in calls):
        raise Unavailable("Quota clock ahead")
    if sum(t > now - timedelta(seconds=60) for t in calls) >= 6:
        raise Unavailable("Six request rolling limit")
    # All historical reservations persist. A 32-day envelope bounds either a
    # calendar month or <=31-day rolling interval; no specific reset is invented.
    legacy = sum(
        r["objects"]
        for r in s["reservations"]
        if utc(r["at"]) > now - timedelta(days=32)
    )
    minimum_legacy_calls = sum(
        t > now - timedelta(days=32) for t in map(utc, s["calls"])
    )
    pending = sum(
        a["objects"]
        for a in extra["attempts"]
        if utc(a["at"]) > now - timedelta(days=32)
    )
    observations = extra["observations"]
    provider = observations[-1]["used_entities"] if observations else 0
    if provider + legacy + minimum_legacy_calls + pending + objects > CAP:
        raise Unavailable("2000 object budget exhausted")
    if path == "/events":
        if not observations or not timedelta(0) <= now - utc(
            observations[-1]["at"]
        ) <= timedelta(seconds=30):
            raise Unavailable("Fresh active Amateur account usage required")
        limit = observations[-1]
        if (
            limit["max_entities"] < 2500
            or limit["used_entities"] + objects > limit["max_entities"]
        ):
            raise Unavailable("Provider remaining allowance insufficient")
    if observations:
        for name, seconds in [
            ("per-minute", 60),
            ("per-hour", 3600),
            ("per-day", 86400),
            ("per-month", 31 * 86400),
        ]:
            rule = observations[-1].get("limits", {}).get(name, {})
            if type(rule.get("max_requests")) is int:
                used = rule.get("used_requests")
                if (
                    type(used) is not int
                    or used
                    + sum(t > now - timedelta(seconds=seconds) for t in calls)
                    + 1
                    > rule["max_requests"]
                ):
                    raise Unavailable("Provider request interval exhausted or unknown")
            if type(rule.get("max_entities")) is int:
                used = rule.get("used_entities")
                if type(used) is not int or used + objects > rule["max_entities"]:
                    raise Unavailable("Provider object interval exhausted or unknown")
    extra["attempts"].append(
        {
            "id": attempt_id,
            "at": now.isoformat(),
            "path": path,
            "objects": objects,
            "status": "inflight",
        }
    )
    return s


def observe(state, limits, now):
    s = initial_extension(state)
    month = limits["per-month"]
    minute = limits.get("per-minute", {})
    if (
        type(month.get("used_entities")) is not int
        or type(month.get("max_entities")) is not int
        or month["max_entities"] != 2500
    ):
        raise Unavailable("Exact free object allowance not established")
    if minute.get("max_requests") != 10:
        raise Unavailable("Reviewed ten-request free limit not established")
    s["accounting_v2"]["observations"].append(
        {
            "at": utc(now).isoformat(),
            "used_entities": month["used_entities"],
            "max_entities": month["max_entities"],
            "limits": copy.deepcopy(limits),
            "used_requests": month.get("used_requests"),
            "reset_at": month.get("end"),
            "reset_verified": bool(month.get("end")),
        }
    )
    return s


class AtomicBudget:
    """Proposed v2 CAS adapter. Never activates/migrates itself in __init__."""

    MODE = "period_accounting_v2"

    def __init__(self, repository, api):
        if repository != "coverend401/nfl-props-research-quota":
            raise Unavailable("Expected isolated private quota repository required")
        self.repository, self.api = repository, api
        from .github_quota import GitHubAPI

        if isinstance(api, GitHubAPI):
            # Read our acknowledged writes at their immutable commit. A foreign
            # ledger write still causes the server-side conditional PUT to fail;
            # no stale snapshot can overwrite it or authorise an unreserved call.
            api.commit_scoped_reads = True

    def read(self):
        import base64
        import json

        meta = self.api("GET", "repos/" + self.repository)
        if not meta or meta.get("private") is not True:
            raise Unavailable("Private quota repository unverified")
        record = self.api("GET", f"repos/{self.repository}/contents/quota.json")
        state = json.loads(base64.b64decode(record["content"]))
        if state.get("mode") not in ("lifetime_no_reset_v1", self.MODE):
            raise Unavailable("Unsupported quota mode")
        if (
            sum(r["objects"] for r in state["reservations"])
            != state["reserved_objects"]
        ):
            raise Unavailable("Historical records changed")
        validate_accounting(state)
        return state, record["sha"]

    def commit(self, before, desired, version):
        import base64
        import json

        # Never overwrite another writer or relax/erase a halt implicitly.
        current, sha = self.read()
        if sha != version or current != before:
            raise Unavailable("CAS state conflict; no retry")
        if before.get("halt") and desired.get("halt") != before["halt"]:
            raise Unavailable("Recovery is a separate reviewed procedure")
        if (
            desired["reservations"] != before["reservations"]
            or desired["reserved_objects"] != before["reserved_objects"]
        ):
            raise Unavailable("Legacy reservation history must remain unchanged")
        payload = {
            "sha": sha,
            "message": "Account bounded research attempts; historical quota preserved",
            "content": base64.b64encode(
                json.dumps(desired, sort_keys=True, allow_nan=False).encode()
            ).decode(),
        }
        if not self.api("PUT", f"repos/{self.repository}/contents/quota.json", payload):
            raise Unavailable("CAS write conflict; no retry")
        actual, _ = self.read()
        if actual != desired:
            raise Unavailable("CAS readback failed; no provider call")

    def wait_seconds(self, now):
        state, _ = self.read()
        now = utc(now)
        if state.get("halt") or state.get("mode") != self.MODE:
            raise Unavailable("Collector halt/accounting admission blocks collection")
        times = [utc(t) for t in state["calls"]] + [
            utc(a["at"]) for a in state["accounting_v2"]["attempts"]
        ]
        recent = sorted(t for t in times if t > now - timedelta(seconds=60))
        if len(recent) < 5:
            return 0.0
        # A normal task requires two HTTP calls; wait for two free slots rather
        # than consume a usage check when the subsequent price call cannot fit.
        index = max(0, len(recent) - 5)
        return max(0.0, (recent[index] + timedelta(seconds=60.1) - now).total_seconds())

    def before_http(self, path, objects, now):
        import uuid

        before, version = self.read()
        # Migration must already be explicitly approved and committed. The
        # deployed v1 reader rejects mode v2, preventing mixed untracked writers.
        if before.get("halt"):
            raise Unavailable("Collector halted; manual review required")
        if before["mode"] != self.MODE:
            raise Unavailable(
                "Reviewed v2 accounting migration required; no automatic migration"
            )
        if len(__import__("json").dumps(before)) > 650000:
            before, version = self.archive_inactive(before, version, now)
        self.attempt_id = uuid.uuid4().hex
        desired = reserve(before, path, objects, now, attempt_id=self.attempt_id)
        self.commit(before, desired, version)

    def archive_inactive(self, before, version, now):
        import base64
        import hashlib
        import json

        desired, archive = archive_proposal(before, now)
        if archive is None:
            raise Unavailable(
                "Recent quota ledger reached safety size; no history dropped"
            )
        raw = json.dumps(archive, sort_keys=True, allow_nan=False).encode()
        digest = hashlib.sha256(raw).hexdigest()
        path = "quota-history/v2-" + digest + ".json"
        payload = {
            "message": "Preserve immutable inactive research quota history",
            "content": base64.b64encode(raw).decode(),
        }
        if not self.api("PUT", f"repos/{self.repository}/contents/{path}", payload):
            raise Unavailable("History creation conflict; no retry or quota update")
        saved = self.api("GET", f"repos/{self.repository}/contents/{path}")
        if hashlib.sha256(base64.b64decode(saved["content"])).hexdigest() != digest:
            raise Unavailable("History readback failed; original quota remains intact")
        desired["accounting_v2"].setdefault("archives", []).append(
            {
                "path": path,
                "sha256": digest,
                "attempts": len(archive["attempts"]),
                "objects": sum(a["objects"] for a in archive["attempts"]),
                "observations": len(archive["observations"]),
            }
        )
        self.commit(before, desired, version)
        return self.read()

    def complete_attempt(self, status):
        before, version = self.read()
        desired = copy.deepcopy(before)
        matches = [
            a
            for a in desired["accounting_v2"]["attempts"]
            if a["id"] == getattr(self, "attempt_id", None)
        ]
        if len(matches) != 1 or matches[0]["status"] != "inflight":
            raise Unavailable("Attempt completion identity mismatch")
        matches[0]["status"] = status
        self.commit(before, desired, version)

    def observe(self, limits, now):
        before, version = self.read()
        self.commit(before, observe(before, limits, now), version)

    def response_size_failure(self, metadata):
        # The unscanned tail is unknown, never certified clean. Retain the full
        # charge, stop this transport, and require an explicitly narrower task.
        # Size alone does not create a new indefinite credential-security halt.
        before, version = self.read()
        desired = copy.deepcopy(before)
        matches = [
            a
            for a in desired["accounting_v2"]["attempts"]
            if a["id"] == getattr(self, "attempt_id", None)
        ]
        if len(matches) != 1 or matches[0]["status"] != "inflight":
            raise Unavailable("Size rejection identity mismatch")
        matches[0]["status"] = "response_size_limit_reservation_retained"
        desired.setdefault("response_diagnostics", []).append(
            {
                "code": "RESPONSE_SIZE_LIMIT",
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
        self.commit(before, desired, version)

    def stop(self, code, metadata):
        before, version = self.read()
        desired = copy.deepcopy(before)
        desired["halt"] = "manual_review_required"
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
        self.commit(before, desired, version)


def migration_proposal(state, *, expected_sha256, now=None):
    """Pure review artefact. Caller must separately approve/execute its one CAS."""
    import hashlib
    import json
    from datetime import UTC, datetime

    reviewed_at = utc(now or datetime.now(UTC))
    if any(utc(t) > reviewed_at - timedelta(seconds=60) for t in state["calls"]):
        raise Unavailable("Quiesce the old collector before reviewed migration")
    actual = hashlib.sha256(json.dumps(state, sort_keys=True).encode()).hexdigest()
    if actual != expected_sha256:
        raise Unavailable("Migration expected state changed")
    if state.get("mode") != "lifetime_no_reset_v1":
        raise Unavailable("Only reviewed v1 migration supported")
    desired = initial_extension(state)
    desired["legacy_mode"] = state["mode"]
    desired["mode"] = AtomicBudget.MODE
    assert (
        desired["reservations"] == state["reservations"]
        and desired["reserved_objects"] == state["reserved_objects"]
    )
    return desired


def archive_proposal(state, now):
    """Move only inactive v2 evidence into a write-once shard; no record deletion.

    Archive is verified before the header CAS. A conflict leaves the original
    complete state intact; an unreferenced write-once shard is harmless.
    """
    if state.get("halt"):
        raise Unavailable("Cannot compact a halted ledger")
    desired = copy.deepcopy(state)
    extra = desired["accounting_v2"]
    cutoff = utc(now) - timedelta(days=32)
    old = [
        a
        for a in extra["attempts"]
        if utc(a["at"]) < cutoff and a.get("status") != "inflight"
    ]
    observations = [o for o in extra["observations"][:-1] if utc(o["at"]) < cutoff]
    if not old and not observations:
        return desired, None
    archive = {
        "schema": "immutable_quota_history_v2",
        "attempts": old,
        "observations": observations,
    }
    old_ids = {a["id"] for a in old}
    extra["attempts"] = [a for a in extra["attempts"] if a["id"] not in old_ids]
    extra["observations"] = [o for o in extra["observations"] if o not in observations]
    return desired, archive


def validate_accounting(state):
    """Fail closed on corrupt charges, clocks, duplicate attempts or archive refs."""
    import re

    if (
        state.get("schema") != 1
        or type(state.get("reserved_objects")) is not int
        or state["reserved_objects"] < 0
    ):
        raise Unavailable("Invalid legacy accounting schema")
    for r in state.get("reservations", []):
        if type(r.get("objects")) is not int or not 1 <= r["objects"] <= 16:
            raise Unavailable("Invalid historical charge")
        utc(r["at"])
    for t in state.get("calls", []):
        utc(t)
    ext = state.get("accounting_v2")
    if ext is None:
        if state.get("mode") == "period_accounting_v2":
            raise Unavailable("Missing v2 accounting")
        return
    if (
        ext.get("schema") != 2
        or ext.get("legacy_objects") != state["reserved_objects"]
        or ext.get("legacy_records") != len(state["reservations"])
    ):
        raise Unavailable("Legacy accounting changed during v2 operation")
    ids = set()
    for a in ext["attempts"]:
        if (
            not isinstance(a.get("id"), str)
            or not a["id"]
            or a["id"] in ids
            or type(a.get("objects")) is not int
            or not 1 <= a["objects"] <= 16
            or a.get("path") not in ("/events", "/account/usage")
        ):
            raise Unavailable("Invalid or duplicated attempt charge")
        utc(a["at"])
        ids.add(a["id"])
    for observation in ext["observations"]:
        utc(observation["at"])
        if (
            type(observation.get("used_entities")) is not int
            or observation["used_entities"] < 0
        ):
            raise Unavailable("Invalid provider observation")
    for ref in ext.get("archives", []):
        if (
            not re.fullmatch(r"quota-history/v2-[a-f0-9]{64}\.json", ref["path"])
            or ref["sha256"] not in ref["path"]
        ):
            raise Unavailable("Invalid immutable history reference")
