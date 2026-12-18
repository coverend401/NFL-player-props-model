"""Persist whitelisted hosted acceptance evidence; never read passwords or tokens."""

import json
import sys
from datetime import UTC, datetime

from .store import ROOT, Store, safe_id, sha

HOST = "https://nfl-props-research.streamlit.app"
CODES = {
    "PASSWORD_NOT_CONFIGURED",
    "AUTHENTICATED_RELEASE_VERIFIED",
    "UNEXPECTED_AUTH_REDIRECT",
    "WRONG_RELEASE",
    "APP_EXCEPTION",
    "AUTHENTICATION_REJECTED",
    "HOST_RENDER_TIMEOUT",
    "HOST_CHECK_FAILED",
    "BROWSER_START_FAILED",
    "RELEASE_ADMISSION_BLOCKED",
    "RUNTIME_COMPATIBILITY_BLOCKED",
}


def record(store, report, run_id):
    safe_id(run_id)
    pointer = json.loads(
        (ROOT / "weekly_learning_state/selected_research.json").read_text()
    )
    manifest = json.loads((ROOT / pointer["path"] / "manifest.json").read_text())
    if (
        report.get("host") != HOST
        or report.get("release_id") != manifest["release_id"]
        or report.get("status") not in {"PASS", "FAIL", "UNVERIFIED"}
        or report.get("code") not in CODES
        or type(report.get("attempts")) is not int
        or not 0 <= report["attempts"] <= 2
    ):
        raise ValueError("Invalid hosted verification evidence")
    at = datetime.fromisoformat(report["checked_at"])
    if at.tzinfo is None or at > datetime.now(UTC):
        raise ValueError("Invalid hosted verification time")
    if report["status"] == "PASS" and (
        report["code"] != "AUTHENTICATED_RELEASE_VERIFIED"
        or report.get("fixtures") != len(manifest["game_kickoffs"])
        or report.get("workspaces") != 9
        or not report["attempts"]
    ):
        raise ValueError("Incomplete authenticated hosted evidence")
    allowed = {
        k: report[k]
        for k in ["host", "release_id", "status", "code", "attempts", "checked_at"]
    }
    if report["status"] == "PASS":
        allowed.update(fixtures=report["fixtures"], workspaces=report["workspaces"])
    allowed["selected_manifest_sha256"] = sha(ROOT / pointer["path"] / "manifest.json")
    with store.transaction():
        target = store.publish(
            "deployment_verifications", run_id, documents={"report.json": allowed}
        )
    return target


if __name__ == "__main__":
    with open(sys.argv[1]) as file:
        report = json.load(file)
    store = Store(ROOT / "weekly_learning_state")
    print(record(store, report, sys.argv[2]).name)
    if report["status"] == "FAIL" and report["code"] == "APP_EXCEPTION":
        from .recovery import recover

        print(
            json.dumps(
                recover(store, sys.argv[2].replace("host-", "routine-", 1), report)
            )
        )
