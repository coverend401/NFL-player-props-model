"""Prepared only: one usage, one metadata event, one player's prices; no recovery."""

from datetime import timedelta

from .client import redact_events
from .contracts import Unavailable
from .sustainable_collection import Collector, discovery_parameters


class OneShot(Collector):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.calls = 0
        self.used_discovery = False
        self.used_prices = False
        self.account_cache = None
        self.account_at = None
        self.account_key = None
        request = self.transport.request

        def bounded(path, params=None, *, objects=1):
            if self.calls >= 3 or objects != 1:
                raise Unavailable("Three-call/three-object diagnostic bound")
            self.calls += 1
            return request(path, params, objects=1)

        self.transport.request = bounded

    def account(self):
        if self.account_cache is not None:
            if (
                not timedelta(0)
                <= self.clock() - self.account_at
                <= timedelta(seconds=30)
                or self.account_key != self.transport._key
            ):
                raise Unavailable(
                    "Diagnostic account expired/credential changed; no replacement request"
                )
            return self.account_cache
        self.account_cache = super().account()
        self.account_at = self.clock()
        self.account_key = self.transport._key
        return self.account_cache

    def discover_one(self, after, before, books):
        if self.used_discovery:
            raise Unavailable("One metadata discovery only")
        self.used_discovery = True
        self.account()
        params = discovery_parameters(after, before, books)
        params["limit"] = 1
        body, proof = self.transport.request("/events", params, objects=1)
        data = body.get("data")
        if not isinstance(data, list) or len(data) > 1:
            raise Unavailable("Single-event discovery response bound")
        events = redact_events(data, self.clock())
        for event in events:
            event["odds"] = {}
            event["catalogue_response_sha256"] = proof["raw_sha256"]
        return {
            "events": events,
            "retrieved_at": self.clock().isoformat(),
            "authenticated_response": True,
            "bounded_partial": bool(body.get("nextCursor")),
            "price_quotes": 0,
        }

    def price_one(self, spec, player, books):
        if self.used_prices or not self.used_discovery:
            raise Unavailable("One discovered fixture price operation only")
        self.used_prices = True
        return super().prices(spec, [player], books)
