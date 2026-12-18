"""Bounded credential-safe transport for the proposed collector; no halt recovery."""

import hashlib
import json
from datetime import UTC, datetime
from urllib.parse import quote

import requests

from .contracts import Unavailable

BASE = "https://api.sportsgameodds.com/v2"
MAX_BYTES = 8 * 1024 * 1024


class ApiFailure(Unavailable):
    def __init__(self, code, metadata=None):
        self.code = code
        self.metadata = metadata or {}
        super().__init__(code)


class ProviderAuth(requests.auth.AuthBase):
    def __init__(self, key):
        self._key = key

    def __call__(self, request):
        request.headers.pop("Authorization", None)
        request.headers["x-api-key"] = self._key
        return request


def read_checked(response, key, *, maximum=MAX_BYTES):
    """On a size abort, an unscanned echo is UNKNOWN, never a false clean result."""
    body = bytearray()
    tail = b""
    patterns = {
        key.encode(),
        json.dumps(key)[1:-1].encode(),
        quote(key, safe="").encode(),
    }
    overlap = max(map(len, patterns)) - 1
    meta = {
        "response_bytes_observed": 0,
        "size_exceeded": False,
        "credential_echo": None,
        "credential_scan_complete": False,
        "http_status": response.status_code,
    }
    try:
        for block in response.iter_content(65536):
            meta["response_bytes_observed"] += len(block)
            meta["size_exceeded"] = meta["response_bytes_observed"] > maximum
            if any(p in tail + block for p in patterns):
                meta["credential_echo"] = True
                raise ApiFailure("CREDENTIAL_ECHO", meta)
            if meta["response_bytes_observed"] > maximum:
                meta["size_exceeded"] = True
                raise ApiFailure("RESPONSE_SIZE_LIMIT", meta)
            body.extend(block)
            tail = (tail + block)[-overlap:] if overlap else b""
        meta.update(credential_echo=False, credential_scan_complete=True)
        return bytes(body), meta
    finally:
        response.close()


class Transport:
    def __init__(self, key, quota, *, get=None, clock=None):
        self._key = key
        self.quota = quota
        self.get = get or requests.get
        self.clock = clock or (lambda: datetime.now(UTC))
        self.failed = False

    def request(self, path, params=None, *, objects=1):
        if self.failed:
            raise ApiFailure("LOCAL_TRANSPORT_HALTED")
        if path not in ("/account/usage", "/events"):
            raise ApiFailure("ENDPOINT_NOT_APPROVED")
        if (
            not isinstance(self._key, str)
            or len(self._key.strip()) < 12
            or not all(33 <= ord(c) <= 126 for c in self._key)
        ):
            raise ApiFailure("KEY_FORMAT")
        # This is the only path to the network. It must commit a durable CAS
        # reservation covering this attempt, including account/error minimums.
        self.quota.before_http(path, objects, self.clock())
        try:
            response = self.get(
                BASE + path,
                headers={"Accept": "application/json"},
                auth=ProviderAuth(self._key),
                params=params,
                timeout=(5, 25),
                stream=True,
                allow_redirects=False,
            )
            raw, meta = read_checked(response, self._key)
        except ApiFailure as error:
            self.failed = True
            if error.code == "RESPONSE_SIZE_LIMIT":
                self.quota.response_size_failure(error.metadata)
            else:
                self.quota.stop(error.code, error.metadata)
            raise
        except requests.RequestException:
            self.quota.complete_attempt("network_error_reservation_retained")
            raise ApiFailure("PROVIDER_NETWORK") from None
        try:
            body = json.loads(raw)
        except (ValueError, UnicodeError, RecursionError):
            body = None
        if body is not None:
            stack = [body]
            while stack:
                item = stack.pop()
                if isinstance(item, str) and self._key in item:
                    self.failed = True
                    meta["credential_echo"] = True
                    self.quota.stop("CREDENTIAL_ECHO", meta)
                    raise ApiFailure("CREDENTIAL_ECHO", meta)
                if isinstance(item, dict):
                    stack.extend(item.values())
                    stack.extend(item.keys())
                elif isinstance(item, list):
                    stack.extend(item)
        status = meta["http_status"]
        if status != 200:
            self.failed = True
            code = {
                401: "PROVIDER_AUTH_INVALID",
                403: "PROVIDER_AUTH_FORBIDDEN",
                429: "PROVIDER_RATE_LIMIT",
            }.get(status, "PROVIDER_HTTP")
            message = (
                str(body.get("error", "")).lower() if isinstance(body, dict) else ""
            )
            if status == 403 and any(
                t in message
                for t in ("subscription", "plan required", "tier required", "upgrade")
            ):
                code = "PROVIDER_SUBSCRIPTION_RESTRICTION"
            self.quota.stop(code, meta)
            raise ApiFailure(code, meta)
        if not isinstance(body, dict):
            self.failed = True
            self.quota.stop("PROVIDER_JSON", meta)
            raise ApiFailure("PROVIDER_JSON", meta)
        if body.get("success") is False:
            error = str(body.get("error", "")).lower()
            code = (
                "PROVIDER_SUBSCRIPTION_RESTRICTION"
                if any(
                    x in error
                    for x in (
                        "subscription",
                        "upgrade",
                        "plan required",
                        "tier required",
                    )
                )
                else "PROVIDER_ERROR_ENVELOPE"
            )
            self.quota.stop(code, meta)
            raise ApiFailure(code, meta)
        self.quota.complete_attempt("accepted")
        return body, {**meta, "raw_sha256": hashlib.sha256(raw).hexdigest()}
