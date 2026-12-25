"""Private CAS quote snapshots, separate from immutable performance journals.

No provider calls. Latest scoped response supersedes earlier sides/lines, including
empty/withdrawn responses. The web app independently rechecks freshness/admission.
"""

import base64
import copy
import hashlib
import json
from datetime import timedelta

from .client import redact_events
from .contracts import STAT_MARKETS, Unavailable, utc

INDEX = "research-odds/current-v1.json"
MAX_BYTES = 600_000


def encoded(value):
    return json.dumps(value, sort_keys=True, allow_nan=False).encode()


class QuoteCache:
    def __init__(self, journal):
        if journal.repository.lower() != "coverend401/nfl-props-research-selections":
            raise Unavailable("Expected isolated private selection repository")
        self.journal = journal

    def read(self, path):
        record = self.journal.call("GET", "/contents/" + path)
        if record is None:
            return None, None
        if (
            record.get("encoding") != "base64"
            or record.get("size", MAX_BYTES + 1) > MAX_BYTES
        ):
            raise Unavailable("Private quote cache exceeds bound")
        raw = base64.b64decode(record["content"])
        if len(raw) > MAX_BYTES:
            raise Unavailable("Private quote cache exceeds bound")
        return json.loads(raw), record["sha"]

    def put(self, path, value, version):
        raw = encoded(value)
        if len(raw) > MAX_BYTES:
            raise Unavailable("Private quote cache exceeds bound")
        payload = {
            "message": "Update bounded private research quote cache; no selections",
            "content": base64.b64encode(raw).decode(),
        }
        if version is not None:
            payload["sha"] = version
        self.journal.call("PUT", "/contents/" + path, payload)
        saved, _ = self.read(path)
        if saved != value:
            raise Unavailable("Private quote cache readback mismatch")

    def private(self):
        meta = self.journal.call("GET")
        if (
            meta.get("private") is not True
            or meta.get("full_name", "").lower() != self.journal.repository.lower()
        ):
            raise Unavailable("Private quote repository unverified")

    def save_snapshot(self, snapshot, game_id, release_id):
        self.private()
        if snapshot.get("authenticated_response") is not True:
            raise Unavailable("Authenticated quote evidence required")
        scope = snapshot["request_scope"]
        if (
            scope.get("leagueID") != "NFL"
            or not scope.get("eventIDs")
            or not scope.get("playerID")
        ):
            raise Unavailable("Verified event/player request scope required")
        events = redact_events(snapshot["events"], utc(snapshot["retrieved_at"]))
        players = set(scope["playerID"].split(","))
        for event in events:
            event["players"] = {
                k: v for k, v in event["players"].items() if k in players
            }
        key = hashlib.sha256(encoded(scope)).hexdigest()
        path = "research-odds/batches/" + key + ".json"
        safe = {
            k: snapshot[k]
            for k in [
                "request_scope",
                "retrieved_at",
                "raw_sha256",
                "authenticated_response",
            ]
        }
        safe.update(
            events=events,
            game_id=game_id,
            release_id=release_id,
            schema=1,
            cache_scope="research quotes; not selections or performance",
        )
        prior, version = self.read(path)
        if prior is not None and utc(prior["retrieved_at"]) > utc(safe["retrieved_at"]):
            raise Unavailable("Refusing to overwrite newer quote snapshot")
        index, index_version = self.read(INDEX)
        index = index or {"schema": 1, "batches": {}}
        if index.get("schema") != 1:
            raise Unavailable("Unknown private quote index")
        # Write and read back the shard before its index pointer. A partial write
        # makes a mismatched old pointer fail closed; it cannot revive old prices.
        self.put(path, safe, version)
        new = copy.deepcopy(index)
        cutoff = utc(safe["retrieved_at"]) - timedelta(days=1)
        new["batches"] = {
            k: v for k, v in new["batches"].items() if utc(v["captured_at"]) >= cutoff
        }
        new["batches"][key] = {
            "path": path,
            "sha256": hashlib.sha256(encoded(safe)).hexdigest(),
            "captured_at": safe["retrieved_at"],
            "game_id": game_id,
        }
        if len(new["batches"]) > 64:
            raise Unavailable(
                "Private quote index bound reached; no silent replacement"
            )
        self.put(INDEX, new, index_version)
        return {"status": "private_cache_verified", "events": len(events)}

    def snapshots(self):
        self.private()
        index, _ = self.read(INDEX)
        if index is None:
            return []
        if index.get("schema") != 1 or len(index["batches"]) > 64:
            raise Unavailable("Invalid private quote index")
        result = []
        for key, ref in index["batches"].items():
            if (
                len(key) != 64
                or ref["path"] != "research-odds/batches/" + key + ".json"
            ):
                raise Unavailable("Invalid private quote shard identity")
            snapshot, _ = self.read(ref["path"])
            if (
                snapshot is None
                or hashlib.sha256(encoded(snapshot)).hexdigest() != ref["sha256"]
            ):
                raise Unavailable("Private quote pointer integrity mismatch")
            result.append(snapshot)
        return latest_scopes(result)


def latest_scopes(snapshots):
    seen, result = set(), []
    for original in sorted(
        snapshots, key=lambda x: utc(x["retrieved_at"]), reverse=True
    ):
        snapshot = copy.deepcopy(original)
        scope = snapshot["request_scope"]
        event_id = scope["eventIDs"]
        players, books = scope["playerID"].split(","), scope["bookmakerID"].split(",")
        stats = [
            s
            for s in STAT_MARKETS
            if any(o.startswith(s + "-") for o in scope["oddID"].split(","))
        ]
        for event in snapshot["events"]:
            clean = {}
            for oid, odd in event["odds"].items():
                pid = odd.get("playerID") or odd.get("statEntityID")
                odd["byBookmaker"] = {
                    book: q
                    for book, q in odd["byBookmaker"].items()
                    if (event_id, pid, book, odd["statID"]) not in seen
                }
                if odd["byBookmaker"]:
                    clean[oid] = odd
            event["odds"] = clean
        # Cover the full request, not just returned prices: withdrawals supersede.
        seen.update((event_id, p, b, s) for p in players for b in books for s in stats)
        result.append(snapshot)
    return result
