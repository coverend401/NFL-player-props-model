"""Rollback only a proven data-only regression to an authenticated known-good release."""

import json
import re

from .store import ROOT, encoded, safe_id, sha


def recover(store, publication_id, report):
    safe_id(publication_id)
    if report.get("status") != "FAIL" or report.get("code") != "APP_EXCEPTION":
        return {
            "status": "not_eligible",
            "reason": "Authentication, deployment lag and infrastructure failures do not justify pointer rollback",
        }
    target = store.root / "routine_publications" / publication_id
    store.validate(target)
    entry = json.loads((target / "publication.json").read_text())
    rollback = json.loads((target / "rollback.json").read_text())
    from research_platform.weekly_serving import ACTIVE, OPERATIONAL, admit

    from .publication import CATALOG

    before = {p: json.loads(p.read_text()) for p in [ACTIVE, OPERATIONAL, CATALOG]}
    active = before[ACTIVE]
    old_active, old_operational = rollback["active"], rollback["operational"]
    if (
        not old_active
        or not old_operational
        or active.get("release_id") != entry["release_id"]
        or report.get("release_id") != entry["release_id"]
    ):
        return {
            "status": "blocked",
            "reason": "Selected release changed or no previous selection",
        }
    if active != {k: entry[k] for k in ["release_id", "profile", "certificate_sha256"]}:
        raise ValueError("Failed release pointer changed")
    old_entry = rollback["catalog"]["releases"].get(old_active["profile"])
    if (
        old_entry is None
        or not re.fullmatch(r"[a-f0-9]{40}", str(entry.get("code_revision", "")))
        or old_entry.get("code_revision") != entry.get("code_revision")
    ):
        return {
            "status": "blocked",
            "reason": "Code changed; data-only rollback cannot establish a repair",
        }
    verified = False
    for p in (store.root / "deployment_verifications").glob("*/report.json"):
        store.validate(p.parent)
        proof = json.loads(p.read_text())
        verified |= (
            proof.get("status") == "PASS"
            and proof.get("release_id") == old_entry["release_id"]
            and proof.get("selected_manifest_sha256") == old_entry["manifest_sha256"]
            and proof.get("host") == "https://nfl-props-research.streamlit.app"
            and proof.get("code") == "AUTHENTICATED_RELEASE_VERIFIED"
            and proof.get("workspaces") == 9
        )
    if not verified:
        return {
            "status": "blocked",
            "reason": "Previous release lacks authenticated known-good evidence",
        }
    old_profile, old_directory = ROOT / old_entry["profile"], ROOT / old_entry["path"]
    old_profile.resolve().relative_to(ROOT / "research_runtime_profiles")
    old_directory.resolve().relative_to(ROOT / "research_inference_releases")
    _, _, old = admit(old_profile, old_directory)
    if (
        old["release_id"] != old_entry["release_id"]
        or sha(old_directory / "manifest.json") != old_entry["manifest_sha256"]
        or sha(old_profile / "certificate.json") != old_active["certificate_sha256"]
    ):
        raise ValueError("Rollback provenance changed")
    if before[CATALOG]["releases"].get(old_active["profile"]) != old_entry:
        raise ValueError("Rollback catalogue changed concurrently")
    result = {
        "status": "rolled_back",
        "failed_release_id": entry["release_id"],
        "restored_release_id": old["release_id"],
        "code_revision": entry["code_revision"],
        "historical_forecasts_retained": True,
        "freshness": "Original dates retained; expired fixtures remain historical, never relabelled current",
    }
    with store.transaction():
        if any(json.loads(p.read_text()) != value for p, value in before.items()):
            raise ValueError("Concurrent publication prevents rollback")
        store.publish(
            "automatic_recoveries", publication_id, documents={"report.json": result}
        )
        ACTIVE.write_text(encoded(old_active))
        OPERATIONAL.write_text(encoded(old_operational))
        store.audit("data_only_research_rollback", result)
    return result
