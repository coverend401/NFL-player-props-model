"""Explicit official roof statements only; venue type never confirms actual state."""

import hashlib
import re
from urllib.parse import urlsplit

import pandas as pd

# A documented authoritative source is still required for each statement.
AUTHORITIES = {
    "www.mercedesbenzstadium.com": 3,
    "mercedesbenzstadium.com": 3,
    "www.lucasoilstadium.com": 3,
    "lucasoilstadium.com": 3,
    "www.statefarmstadium.com": 3,
    "statefarmstadium.com": 3,
    "www.nrgpark.com": 3,
    "www.attstadium.com": 3,
    "www.atlantafalcons.com": 2,
    "www.colts.com": 2,
    "www.azcardinals.com": 2,
    "www.houstontexans.com": 2,
    "www.dallascowboys.com": 2,
    "www.nfl.com": 1,
}


def validate(record, fixture, now):
    required = {
        "url",
        "game_id",
        "kickoff_at",
        "published_at",
        "retrieved_at",
        "statement",
        "home_token",
        "away_token",
        "game_date",
    }
    if not required <= set(record):
        raise ValueError("Dated fixture-specific roof evidence required")
    url = urlsplit(record["url"])
    if (
        url.scheme != "https"
        or url.hostname not in AUTHORITIES
        or url.query
        or url.fragment
        or url.username
        or url.password
        or url.port not in (None, 443)
    ):
        raise ValueError("Unapproved roof source")
    now = pd.Timestamp(now)
    published = pd.Timestamp(record["published_at"])
    retrieved = pd.Timestamp(record["retrieved_at"])
    kick = pd.Timestamp(fixture["kickoff_at"])
    if any(x.tzinfo is None for x in (now, published, retrieved, kick)):
        raise ValueError("Timezone-aware roof evidence required")
    if (
        record["game_id"] != fixture["game_id"]
        or pd.Timestamp(record["kickoff_at"]) != kick
    ):
        raise ValueError("Wrong fixture or kickoff")
    if not published <= retrieved <= now or kick - published > pd.Timedelta(days=7):
        raise ValueError("Future/stale roof announcement")
    text = re.sub(r"\s+", " ", record["statement"].strip())
    if not all(
        t and t.casefold() in text.casefold()
        for t in (record["home_token"], record["away_token"], record["game_date"])
    ):
        raise ValueError("Announcement does not explicitly identify fixture/date")
    # Tokens must come from the admitted fixture, never caller-invented aliases.
    if (
        record["home_token"] not in fixture["home_tokens"]
        or record["away_token"] not in fixture["away_tokens"]
        or record["game_date"] not in fixture["date_tokens"]
    ):
        raise ValueError("Unverified announcement identity tokens")
    if re.search(
        r"\b(may|might|could|expected|tentative|not|unless|pending|likely|warmups|practice|weather.permitting|subject to)\b",
        text,
        re.IGNORECASE,
    ):
        raise ValueError("Conditional/negated roof statement is not confirmation")
    states = set(
        re.findall(
            r"\broof\b[^.!?\n]{0,45}?\b(?:will be|is|to be)\s+(open|closed)\b",
            text,
            re.IGNORECASE,
        )
    )
    states = {x.lower() for x in states}
    if len(states) != 1:
        raise ValueError("No unique explicit roof state")
    roof = states.pop()
    cutoff = kick - pd.Timedelta(minutes=60)
    return {
        "game_id": record["game_id"],
        "roof": roof,
        "source": record["url"],
        "source_precedence": AUTHORITIES[url.hostname],
        "evidence_at": published.isoformat(),
        "available_at": retrieved.isoformat(),
        "retrieved_at": retrieved.isoformat(),
        "predecision_verified": bool(retrieved < cutoff),
        "statement_sha256": hashlib.sha256(text.encode()).hexdigest(),
        "statement": text,
        "usage": "eligibility_reassessment"
        if retrieved < cutoff
        else "settlement_only",
    }


def resolve(records, fixture, now):
    accepted = []
    rejected = 0
    for record in records:
        try:
            accepted.append(validate(record, fixture, now))
        except ValueError:
            rejected += 1
    timely = [r for r in accepted if r["predecision_verified"]]
    if not timely:
        return {
            "status": "unconfirmed",
            "records": accepted,
            "rejected": rejected,
            "actionable": False,
        }
    if len({r["roof"] for r in timely}) > 1:
        return {
            "status": "conflicting_official_announcements",
            "records": accepted,
            "rejected": rejected,
            "actionable": False,
        }
    best = max(timely, key=lambda r: (r["source_precedence"], r["evidence_at"]))
    return {
        "status": "confirmed",
        "roof": best["roof"],
        "evidence": best,
        "records": accepted,
        "rejected": rejected,
        "actionable": pd.Timestamp(now)
        < pd.Timestamp(fixture["kickoff_at"]) - pd.Timedelta(minutes=60),
    }


def apply_confirmations(schedule, resolutions, prediction_at):
    """Pure future-slate adapter; caller must rebuild/certify the new bundle.

    Never flips a certified forecast's status, edits an old bundle, or labels an
    unconfirmed scenario as complete. Adds exact dated source fields for replay.
    """
    updated = schedule.copy()
    provenance = []
    at = pd.Timestamp(prediction_at)
    for game, result in resolutions.items():
        if result.get("status") != "confirmed" or not result.get("actionable"):
            continue
        e = result["evidence"]
        rows = updated[updated.game_id.eq(game)]
        if len(rows) != 1:
            raise ValueError("Ambiguous confirmation fixture")
        kickoff = pd.Timestamp(rows.iloc[0]["kickoff_at"])
        if (
            not pd.Timestamp(e["retrieved_at"])
            <= at
            < kickoff - pd.Timedelta(minutes=60)
        ):
            continue
        ix = rows.index
        updated.loc[ix, "roof"] = result["roof"]
        updated.loc[ix, "roof_evidence_available_at"] = e["retrieved_at"]
        updated.loc[ix, "roof_evidence_source"] = e["source"]
        updated.loc[ix, "roof_evidence_sha256"] = e["statement_sha256"]
        provenance.append(e)
    return updated, provenance


def collect_feeds(fixtures, feeds, *, get=None, now=None):
    """Bounded public RSS adapter; never downloads linked articles or outcomes.

    Only fixture-specific explicit roof statements are admitted. Source URLs
    remain unactivated until official feed format/access has been verified.
    """
    import xml.etree.ElementTree as ET
    from email.utils import parsedate_to_datetime
    from html import unescape

    import requests

    now = pd.Timestamp(now or pd.Timestamp.now(tz="UTC"))
    get = get or requests.get
    if len(feeds) > 5:
        raise ValueError("At most five official roof feeds")
    records = []
    diagnostics = []
    for url in feeds:
        parts = urlsplit(url)
        if (
            parts.scheme != "https"
            or parts.hostname not in AUTHORITIES
            or parts.query
            or parts.username
            or parts.password
        ):
            raise ValueError("Unapproved public roof feed")
        try:
            response = get(url, stream=True, timeout=(5, 15), allow_redirects=False)
            with response:
                if response.status_code != 200:
                    diagnostics.append(
                        {
                            "source": url,
                            "status": "unavailable",
                            "http_status": response.status_code,
                        }
                    )
                    continue
                body = bytearray()
                for block in response.iter_content(65536):
                    body.extend(block)
                    if len(body) > 2 * 1024 * 1024:
                        raise ValueError("Roof feed size limit")
            if b"<!ENTITY" in body or b"<!DOCTYPE" in body:
                raise ValueError("Unsafe XML")
            tree = ET.fromstring(body)
            for item in tree.findall(".//item"):
                title = item.findtext("title", "")
                description = item.findtext("description", "")
                # Never retain general news. Only explicit roof-phrase evidence
                # is used, never player statistics, injuries or game results.
                if "roof" not in (title + " " + description).lower():
                    continue
                statement = unescape(re.sub("<[^>]*>", " ", title + " " + description))
                published = parsedate_to_datetime(item.findtext("pubDate", ""))
                link = item.findtext("link", "")
                for fixture in fixtures:
                    if pd.Timestamp(fixture["kickoff_at"]) <= now:
                        continue
                    for home in fixture["home_tokens"]:
                        for away in fixture["away_tokens"]:
                            for day in fixture["date_tokens"]:
                                raw = {
                                    "url": link,
                                    "game_id": fixture["game_id"],
                                    "kickoff_at": fixture["kickoff_at"],
                                    "published_at": published.isoformat(),
                                    "retrieved_at": now.isoformat(),
                                    "statement": statement,
                                    "home_token": home,
                                    "away_token": away,
                                    "game_date": day,
                                }
                                try:
                                    validate(raw, fixture, now)
                                except ValueError:
                                    continue
                                records.append(raw)
            diagnostics.append(
                {"source": url, "status": "parsed_no_assumed_confirmation"}
            )
        except (requests.RequestException, ValueError, ET.ParseError, TypeError):
            diagnostics.append(
                {
                    "source": url,
                    "status": "unavailable_or_unverified",
                    "roof_assumed": False,
                }
            )
    resolved = {
        f["game_id"]: resolve(
            [r for r in records if r["game_id"] == f["game_id"]], f, now
        )
        for f in fixtures
    }
    return resolved, diagnostics
