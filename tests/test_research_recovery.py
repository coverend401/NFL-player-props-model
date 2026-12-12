import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from weekly_learning import publication, recovery
from weekly_learning.store import Store, encoded, sha


class RecoveryTests(unittest.TestCase):
    def test_authentication_or_timeout_never_rolls_back(self):
        for code in ["AUTHENTICATION_REJECTED", "HOST_RENDER_TIMEOUT", "WRONG_RELEASE"]:
            self.assertEqual(
                recovery.recover(None, "run", {"status": "FAIL", "code": code})[
                    "status"
                ],
                "not_eligible",
            )

    def scenario(self, root, *, changed_code=False, verified=True):
        from research_platform import weekly_serving

        state = root / "weekly_learning_state"
        store = Store(state)
        profile = root / "research_runtime_profiles/old"
        directory = root / "research_inference_releases/old"
        profile.mkdir(parents=True)
        directory.mkdir(parents=True)
        (profile / "certificate.json").write_text("{}")
        (directory / "manifest.json").write_text('{"release_id":"old"}')
        old_entry = {
            "release_id": "old",
            "profile": "research_runtime_profiles/old",
            "path": "research_inference_releases/old",
            "manifest_sha256": sha(directory / "manifest.json"),
            "code_revision": "b" * 40 if changed_code else "a" * 40,
        }
        old_active = {
            "release_id": "old",
            "profile": old_entry["profile"],
            "certificate_sha256": sha(profile / "certificate.json"),
        }
        old_operational = {"release_id": "old", "path": old_entry["path"]}
        new = {
            "release_id": "new",
            "profile": "research_runtime_profiles/new",
            "certificate_sha256": "new",
            "code_revision": "a" * 40,
        }
        active = root / "active.json"
        op = state / "selected.json"
        cat = state / "catalog.json"
        active.write_text(encoded({k: new[k] for k in old_active}))
        op.write_text(encoded({"release_id": "new"}))
        catalog = {
            "schema": 1,
            "releases": {old_entry["profile"]: old_entry, new["profile"]: new},
        }
        cat.write_text(encoded(catalog))
        with store.transaction():
            store.publish(
                "routine_publications",
                "run",
                documents={
                    "publication.json": new,
                    "rollback.json": {
                        "active": old_active,
                        "operational": old_operational,
                        "catalog": catalog,
                    },
                },
            )
            if verified:
                store.publish(
                    "deployment_verifications",
                    "old",
                    documents={
                        "report.json": {
                            "status": "PASS",
                            "host": "https://nfl-props-research.streamlit.app",
                            "code": "AUTHENTICATED_RELEASE_VERIFIED",
                            "workspaces": 9,
                            "release_id": "old",
                            "selected_manifest_sha256": old_entry["manifest_sha256"],
                        }
                    },
                )
        with (
            patch.object(recovery, "ROOT", root),
            patch.object(weekly_serving, "ACTIVE", active),
            patch.object(weekly_serving, "OPERATIONAL", op),
            patch.object(publication, "CATALOG", cat),
            patch.object(
                weekly_serving,
                "admit",
                return_value=(None, None, {"release_id": "old"}),
            ),
        ):
            result = recovery.recover(
                store,
                "run",
                {"status": "FAIL", "code": "APP_EXCEPTION", "release_id": "new"},
            )
        return result, json.loads(active.read_text()), json.loads(cat.read_text())

    def test_data_only_rollback_requires_authenticated_prior_and_retains_catalog(self):
        with tempfile.TemporaryDirectory() as tmp:
            result, selected, catalog = self.scenario(Path(tmp))
        self.assertEqual(result["status"], "rolled_back")
        self.assertEqual(selected["release_id"], "old")
        self.assertEqual(len(catalog["releases"]), 2)

    def test_unknown_prior_or_changed_code_fails_closed(self):
        for options in [{"changed_code": True}, {"verified": False}]:
            with tempfile.TemporaryDirectory() as tmp:
                result, selected, _ = self.scenario(Path(tmp), **options)
            self.assertEqual(result["status"], "blocked")
            self.assertEqual(selected["release_id"], "new")


if __name__ == "__main__":
    unittest.main()
