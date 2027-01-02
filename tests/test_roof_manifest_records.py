"""Integrity compatibility only; no outcome reads, fitting or promotion."""

import tempfile
import unittest
from pathlib import Path

from roof_research.replay import verify_files
from weekly_learning.store import sha


class ManifestRecordsTests(unittest.TestCase):
    def test_legacy_and_routine_records_validate_identical_bytes(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            p = root / "synthetic.txt"
            p.write_bytes(b"synthetic test data")
            verify_files(root, {p.name: sha(p)})
            verify_files(root, {p.name: {"sha256": sha(p), "bytes": p.stat().st_size}})

    def test_tampered_contents_and_size_fail_for_both_formats(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            p = root / "synthetic.txt"
            p.write_bytes(b"original")
            original = sha(p)
            with self.assertRaises(ValueError):
                verify_files(root, {p.name: {"sha256": original, "bytes": 1}})
            p.write_bytes(b"tampered")
            for record in [original, {"sha256": original, "bytes": 8}]:
                with self.assertRaises(ValueError):
                    verify_files(root, {p.name: record})

    def test_parent_traversal_and_symlink_are_rejected(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            p = root / "synthetic.txt"
            p.write_bytes(b"test")
            link = root / "link.txt"
            link.symlink_to(p)
            for name in ["../synthetic.txt", "link.txt"]:
                with self.assertRaises(ValueError):
                    verify_files(root, {name: sha(p)})
