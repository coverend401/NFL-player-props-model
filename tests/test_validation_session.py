"""Shared receipt ancestry must stay linear without bypassing integrity."""

import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from weekly_learning import admission
from weekly_learning.store import sha
from weekly_learning.validation_session import validated_admissions

CALLS = []


def validator(repo, path, policy, *, now=None):
    CALLS.append(path.name)
    record = json.loads(path.read_text())
    if now < admission.utc(record["created_at"]):
        raise ValueError("future admission")
    for item in record["previous_admissions"]:
        validate_receipt(repo, repo / item["path"], policy, now=now)
    return record


validate_receipt = validator


class ValidationSessionTests(unittest.TestCase):
    def setUp(self):
        CALLS.clear()
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.policy = {"operational_scope": {"season": 2026, "first_week": 11}}
        policy = self.root / "weekly_learning/policy.json"
        policy.parent.mkdir()
        policy.write_text(json.dumps(self.policy))
        source = self.root / "weekly_learning_state/sources/test"
        source.mkdir(parents=True)
        (source / "sources.json").write_text("{}")
        capture = self.root / "weekly_learning_state/captures/test"
        capture.mkdir(parents=True)
        (capture / "manifest.json").write_text('{"files": {}}')
        common = {
            "policy_sha256": sha(policy),
            "source_path": str(source.relative_to(self.root)),
            "sources_sha256": sha(source / "sources.json"),
            "capture_path": str(capture.relative_to(self.root)),
            "capture_manifest_sha256": sha(capture / "manifest.json"),
            "created_at": "2026-12-15T00:00:00Z",
        }
        self.paths = []
        for index in range(5):
            path = source / f"{index}.json"
            previous = [
                {"path": str(p.relative_to(self.root)), "sha256": sha(p)}
                for p in self.paths
            ]
            path.write_text(json.dumps({**common, "previous_admissions": previous}))
            self.paths.append(path)
        self.patch = patch.object(admission, "validate_receipt", validator)
        self.patch.start()
        self.addCleanup(self.patch.stop)
        self.gate = patch.object(admission, "time_gate")
        self.gate.start()
        self.addCleanup(self.gate.stop)

    def check(self, at="2026-12-16T00:00:00Z"):
        return admission.validate_receipt(
            self.root, self.paths[-1], self.policy, now=at
        )

    def test_shared_ancestry_once_and_restore(self):
        with validated_admissions():
            first = self.check()
            first["created_at"] = "tampered caller copy"
            self.assertNotEqual(self.check()["created_at"], first["created_at"])
        self.assertEqual(len(CALLS), 5)
        self.assertIs(admission.validate_receipt, validator)

    def test_dependency_mutation_rejected(self):
        with self.assertRaisesRegex(ValueError, "changed"), validated_admissions():
            self.check()
            self.paths[0].write_text("{}")
            self.check()
        self.assertIs(admission.validate_receipt, validator)

    def test_completion_rechecks_files(self):
        with self.assertRaisesRegex(ValueError, "changed"), validated_admissions():
            self.check()
            self.paths[0].write_text("{}")

    def test_earlier_time_cannot_reuse_success(self):
        with validated_admissions():
            self.check()
            with self.assertRaisesRegex(ValueError, "future admission"):
                self.check("2026-12-14T00:00:00Z")

    def test_temporary_receipt_can_be_cleaned_before_operation_exit(self):
        with validated_admissions(), tempfile.TemporaryDirectory() as temp:
            receipt = Path(temp) / "admission.json"
            receipt.write_text(self.paths[-1].read_text())
            admission.validate_receipt(
                self.root, receipt, self.policy, now="2026-12-16T00:00:00Z"
            )

    def test_temporary_receipt_is_fully_revalidated_on_every_call(self):
        with validated_admissions(), tempfile.TemporaryDirectory() as temp:
            receipt = Path(temp) / "admission.json"
            record = json.loads(self.paths[-1].read_text())
            receipt.write_text(json.dumps(record))
            admission.validate_receipt(
                self.root, receipt, self.policy, now="2026-12-16T00:00:00Z"
            )
            record["created_at"] = "2026-12-16T00:00:00Z"
            receipt.write_text(json.dumps(record))
            result = admission.validate_receipt(
                self.root, receipt, self.policy, now="2026-12-16T00:00:00Z"
            )
            self.assertEqual(result["created_at"], record["created_at"])
            self.assertEqual(CALLS.count("admission.json"), 2)

    def test_seal_checked_even_on_cache_hit(self):
        with validated_admissions():
            self.check()
            with (
                patch.object(admission, "time_gate", side_effect=ValueError("sealed")),
                self.assertRaisesRegex(ValueError, "sealed"),
            ):
                self.check()


class ValidationIntegrationTests(unittest.TestCase):
    def test_persistence_and_replay_each_open_validation_session(self):
        from weekly_learning.store import ROOT

        workflow = (ROOT / ".github/workflows/routine_learning.yml").read_text()
        start = workflow.index(
            "from weekly_learning.validation_session import validated_admissions"
        )
        end = workflow.index(
            "paths += [str(p) for p in Path('research_inference_releases')", start
        )
        block = workflow[start:end]
        self.assertIn("with validated_admissions():", block)
        self.assertIn("for source in (root/'sources').glob('*'):", block)
        self.assertIn("validate_receipt(Path.cwd(),receipt,policy)", block)
        helper = (ROOT / "scripts/verify_frozen_weekly_replay.py").read_text()
        self.assertIn(
            "with validated_admissions(), recorded_tie_validation(module):", helper
        )
