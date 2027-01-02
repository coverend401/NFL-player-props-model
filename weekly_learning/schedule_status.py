"""Read public scheduler metadata once per operation, never poll on app startup."""

import ast
import base64
from datetime import UTC, datetime, timedelta

import requests

REPO = "https://api.github.com/repos/coverend401/NFL-player-props-model"
FILE = ".github/workflows/scheduled_research.yml"


def scheduled_crons(raw):
    """Read the reviewed block-form scheduler subset without a new YAML dependency.

    Other YAML constructs are unsupported, never guessed or executed.
    """
    in_on, in_schedule, crons = False, False, []
    for line in raw.decode("utf-8").splitlines():
        if not line.strip() or line.lstrip().startswith("#"):
            continue
        if "\t" in line:
            raise ValueError("Unsupported scheduler indentation")
        indent = len(line) - len(line.lstrip())
        if not in_on:
            if line in {"on:", "'on':", '"on":'}:
                in_on = True
            continue
        if indent == 0:
            break
        if not in_schedule:
            if indent == 2 and line.strip() == "schedule:":
                in_schedule = True
            continue
        if indent <= 2:
            break
        if indent != 4 or not line.strip().startswith("- cron:"):
            raise ValueError("Unsupported scheduler item")
        value = ast.literal_eval(line.strip().split(":", 1)[1].strip())
        if not isinstance(value, str) or len(value) > 128:
            raise ValueError("Invalid cron scalar")
        crons.append(value)
    return crons


def next_window(crons, now):
    windows = []
    for cron in crons:
        parts = cron.split()
        if (
            len(parts) != 5
            or parts[2:4] != ["*", "*"]
            or not all(p.isdigit() for p in [parts[0], parts[1], parts[4]])
        ):
            raise ValueError("Unsupported scheduler expression; no invented next time")
        minute, hour, weekday = map(int, [parts[0], parts[1], parts[4]])
        if minute > 59 or hour > 23 or weekday > 6:
            raise ValueError("Invalid scheduler expression")
        for day in range(8):
            at = (now + timedelta(days=day)).replace(
                hour=hour, minute=minute, second=0, microsecond=0
            )
            if (at.weekday() + 1) % 7 == weekday and at > now:
                windows.append(at)
    return min(windows).isoformat() if windows else None


def inspect(*, get=None, now=None):
    get = get or requests.get
    now = now or datetime.now(UTC)
    try:
        data = []
        for suffix in [
            "/actions/workflows/scheduled_research.yml",
            "/contents/" + FILE + "?ref=main",
        ]:
            r = get(REPO + suffix, timeout=(5, 10), allow_redirects=False)
            if r.status_code == 404:
                return {
                    "status": "not_registered_on_main",
                    "checked_at": now.isoformat(),
                    "next_window_utc": None,
                }
            if r.status_code != 200 or len(r.content) > 256_000:
                raise ValueError("Scheduler metadata unavailable")
            data.append(r.json())
        workflow, file = data
        raw = base64.b64decode(file["content"])
        if len(raw) > 64_000:
            raise ValueError("Scheduler file oversized")
        crons = scheduled_crons(raw)
        if workflow.get("state") != "active" or not crons:
            return {
                "status": "disabled_or_unscheduled",
                "checked_at": now.isoformat(),
                "next_window_utc": None,
            }
        return {
            "status": "registered_active",
            "checked_at": now.isoformat(),
            "next_window_utc": next_window(crons, now),
            "cron_utc": crons,
            "timing": "GitHub schedule windows are best effort, not guaranteed start times",
        }
    except (requests.RequestException, ValueError, KeyError, TypeError, SyntaxError):
        return {
            "status": "unverified",
            "checked_at": now.isoformat(),
            "next_window_utc": None,
        }
