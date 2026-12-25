"""Operation-scoped admission DAG validation; original validator stays immutable.

Every unique node executes all original checks. Shared ancestry is reused only
at an equal/later validation time, with unchanged policy and immutable files.
All dependency hashes are checked again before the operation can complete.
"""

import copy
import hashlib
import json
from contextlib import contextmanager
from pathlib import Path
from types import FunctionType

from .store import sha


def _stamp(path):
    s = path.stat()
    return s.st_dev, s.st_ino, s.st_size, s.st_mtime_ns, s.st_ctime_ns


@contextmanager
def validated_admissions():
    from . import admission

    original = admission.validate_receipt
    entries, tracked, active = {}, {}, set()

    def track(path, digest):
        path = Path(path).resolve()
        if path in tracked:
            prior, stamp = tracked[path]
            if prior != digest or _stamp(path) != stamp:
                raise ValueError("Admission dependency changed during operation")
        else:
            before = _stamp(path)
            if sha(path) != digest or _stamp(path) != before:
                raise ValueError("Admission dependency integrity changed")
            tracked[path] = (digest, before)
        return path

    def dependencies(repo, path, record, policy_key, receipt_digest):
        files = {track(path, receipt_digest)}
        files.add(track(repo / "weekly_learning/policy.json", record["policy_sha256"]))
        source = (repo / record["source_path"]).resolve()
        source.relative_to(repo / "weekly_learning_state/sources")
        index = source / "sources.json"
        files.add(track(index, record["sources_sha256"]))
        for name, item in json.loads(index.read_text()).items():
            files.add(track(source / (name + ".parquet"), item["sha256"]))
        capture = (repo / record["capture_path"]).resolve()
        capture.relative_to(repo / "weekly_learning_state/captures")
        manifest = capture / "manifest.json"
        files.add(track(manifest, record["capture_manifest_sha256"]))
        for name, digest in json.loads(manifest.read_text())["files"].items():
            file = (capture / name).resolve()
            file.relative_to(capture)
            files.add(track(file, digest))
        for previous in record["previous_admissions"]:
            file = (repo / previous["path"]).resolve()
            files.add(track(file, previous["sha256"]))
            child = entries[(repo, file, policy_key)]
            files.update(child["files"])
        return files

    def validate(repo, path, policy, *, now=None):
        # Enforce the seal before reading either cache or receipt contents.
        at = admission.utc(now or admission.datetime.now(admission.UTC))
        admission.time_gate(
            policy,
            policy["operational_scope"]["season"],
            policy["operational_scope"]["first_week"],
            now=at,
        )
        repo, path = Path(repo).resolve(), Path(path).resolve()
        if not path.is_relative_to(repo):
            # Builder receipts are transient: validate fully on every call and
            # do not retain their paths after the builder cleans up its inputs.
            return cloned(repo, path, policy, now=at)
        key_policy = hashlib.sha256(
            json.dumps(policy, sort_keys=True).encode()
        ).hexdigest()
        key = repo, path, key_policy
        cached = entries.get(key)
        if cached and at >= cached["at"]:
            for file in cached["files"]:
                if _stamp(file) != tracked[file][1]:
                    raise ValueError("Admission dependency changed during operation")
            return copy.deepcopy(cached["record"])
        if key in active:
            raise ValueError("Admission ancestry cycle")
        active.add(key)
        try:
            receipt_digest = sha(path)
            track(path, receipt_digest)
            record = cloned(repo, path, policy, now=at)
            files = dependencies(repo, path, record, key_policy, receipt_digest)
            entries[key] = {"at": at, "record": copy.deepcopy(record), "files": files}
            return record
        finally:
            active.remove(key)

    cloned = FunctionType(
        original.__code__,
        {**original.__globals__, "validate_receipt": validate},
        original.__name__,
        original.__defaults__,
    )
    cloned.__kwdefaults__ = original.__kwdefaults__
    admission.validate_receipt = validate
    try:
        yield
        for file, (digest, stamp) in tracked.items():
            if _stamp(file) != stamp or sha(file) != digest:
                raise ValueError("Admission dependency changed before completion")
    finally:
        admission.validate_receipt = original
