"""Bounded real health-file CAS proof; never writes a selection or settlement."""

import json
import os

import requests

from selection_learning.probe import FILE, probe
from selection_learning.store import GitHubJournal, StorageError
from sgo_research.github_quota import QuotaBearerAuth


def verify(journal):
    before, version = journal.read()
    first = probe(journal)
    stale = journal.call("GET", "/contents/" + FILE)
    second = probe(journal)
    current = journal.call("GET", "/contents/" + FILE)
    if stale["sha"] == current["sha"]:
        raise ValueError("Health-file version did not advance")
    rejected = False
    try:
        journal.call(
            "PUT",
            "/contents/" + FILE,
            {
                "message": "Verify stale health-file CAS is rejected",
                "sha": stale["sha"],
                "content": stale["content"],
            },
        )
    except StorageError as error:
        rejected = str(error) in {
            "Private selection storage: concurrent update; reload before retry",
            "Private selection storage: update rejected; reload before retry",
        }
        if not rejected:
            raise
    if not rejected:
        raise ValueError("Stale health-file update was not rejected")
    final = journal.call("GET", "/contents/" + FILE)
    after, after_version = journal.read()
    if final["sha"] != current["sha"] or (before, version) != (after, after_version):
        raise ValueError("Concurrent storage or journal modification; fail closed")
    return {
        "status": "PASS",
        "private_repository_verified": True,
        "explicit_selection_pat": True,
        "successful_health_writes": 2,
        "verified_readbacks": first["read_backs"] + second["read_backs"],
        "stale_sha_rejected": True,
        "journal_history_unchanged": True,
        "selection_records_created": 0,
        "settlement_records_created": 0,
        "checked_at": second["checked_at"],
    }


def main():
    expected = "coverend401/nfl-props-research-selections"
    configured = os.environ.get("NFL_SELECTION_GITHUB_REPOSITORY", "")
    matches = configured.lower() == expected
    if not matches:
        result = {
            "status": "FAIL",
            "code": "PRIVATE_REPOSITORY_SETTING_MISMATCH",
            "repository_matches_expected": False,
        }
        with open(os.environ["NFL_STORAGE_PROBE_REPORT"], "w") as file:
            json.dump(result, file, sort_keys=True)
        print(json.dumps(result))
        return 1
    try:
        result = verify(
            GitHubJournal(
                os.environ.get("NFL_SELECTION_GITHUB_REPOSITORY"),
                os.environ.get("NFL_SELECTION_GITHUB_TOKEN"),
                week="2026-13",
            )
        )
    except (OSError, ValueError, KeyError, TypeError) as error:
        codes = {
            "Private selection storage: token rejected": "PRIVATE_TOKEN_REJECTED",
            "Private selection storage: permission denied": "PRIVATE_REPOSITORY_PERMISSION_DENIED",
            "Private selection storage: repository unavailable": "PRIVATE_REPOSITORY_UNAVAILABLE",
            "Private selection token missing or malformed": "PRIVATE_TOKEN_MISSING_OR_MALFORMED",
            "Selection repository is not the expected private repository": "PRIVATE_REPOSITORY_IDENTITY_REJECTED",
        }
        result = {
            "status": "FAIL",
            "code": codes.get(str(error), "PRIVATE_STORAGE_VERIFICATION_FAILED"),
        }
        if result["code"] == "PRIVATE_REPOSITORY_UNAVAILABLE":
            # Diagnostic status only: do not consume/log the authenticated user's
            # response body, account identity, headers or token. No managed auth.
            try:
                with requests.get(
                    "https://api.github.com/user",
                    auth=QuotaBearerAuth(os.environ["NFL_SELECTION_GITHUB_TOKEN"]),
                    headers={
                        "Accept": "application/vnd.github+json",
                        "X-GitHub-Api-Version": "2022-11-28",
                    },
                    timeout=(5, 15),
                    allow_redirects=False,
                    stream=True,
                ) as response:
                    status = response.status_code
                result["pat_authentication_status_http"] = status
                if status == 200:
                    result["code"] = "PAT_AUTHENTICATED_REPOSITORY_NOT_VISIBLE"
            except (requests.RequestException, KeyError):
                result["pat_authentication_status_http"] = None
    result["repository_matches_expected"] = matches
    # Never log exception text, tokens, repository payloads or journal contents.
    output = os.environ["NFL_STORAGE_PROBE_REPORT"]
    with open(output, "w") as file:
        json.dump(result, file, sort_keys=True)
    print(json.dumps(result))
    return 0 if result["status"] == "PASS" else 1


if __name__ == "__main__":
    raise SystemExit(main())
