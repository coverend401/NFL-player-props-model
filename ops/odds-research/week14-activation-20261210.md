# Week 14 operational correction — 10 December 2026

The owner authorised current-slate collection and price visibility even when no
proposition passes selection admission. Model methodology and settlement gates
are unchanged. Main, production and the active scheduler YAML are unchanged.

The earlier code had two delivery defects: unknown settlement rules stopped all
reference-price collection, and the weekly Market Intelligence screen never read
the runner's ephemeral odds cache. The correction stores bounded, sanitised
provider snapshots only in the existing private selections repository, separately
from immutable weekly selection/performance journals. There are no public quotes,
new secrets, accounts or services. The provider's account-termination deletion
requirements apply to this cache AND its Git history/backups, as documented in
season-rollover.md; 24-hour index pruning is not deletion or a perpetual licence.

Every read verifies the private repository, index/shard identity and SHA-256.
Every write uses GitHub Contents SHA CAS and readback. Concurrent/partial writes
fail closed. Newer requested scopes, including empty/withdrawn responses,
supersede older prices, preventing old sides/lines being revived. Display still
rechecks fixture identity, player identity, original forecast availability,
provider/retrieval freshness and roof restrictions. Unknown rules never admit a
selection. US prices are reference markets, not asserted UK bets.

The explicit research-branch `collect-preview` dispatch is a foreground owner
operation, not a new schedule: one metadata page, at most eight upcoming eligible
fixtures, six players per fixture, one batch each, no retries/cursor following.
It preserves T−60, 900-second collection duration, atomic quota reservations,
six calls per rolling minute and the 2,000-object operating cap. Maximum 19 calls
and 26 reserved objects (eight metadata + ten account + eight price objects),
including the final account observation; actual requests may be fewer. This
manual bounded partial coverage is not asserted to cover the whole slate.
Routine scheduled windows retain T−180 through T−60 and existing deduplication.
The policy enabled switch implements the existing owner approval. A direct fetch
of remote main at 330eb9f confirms its previously approved second bookmaker job
already pins eea1b9830cc51714c36314a7d0587d311b37157b, maps the four protected
secrets and includes the approved additional pre-match availability triggers.
The initial missing-registration diagnosis used a stale origin/main tracking ref
(b63572d); it was incorrect and is superseded by this verified remote-file check.
No main edit, scheduler amendment or new registration approval is required.
The immutable pinned bookmaker wrapper checks out the current research-serving
code and requires its green code fingerprint before execution. Private selection
storage and model publication remain independent of missing bookmaker rules.


Original model hashes, forecasts, original-runtime numerical replay and Cloud
numerical replay must remain identical. Updated UI provenance is certified by
scripts.certify_weekly_serving; certificate hashes/pointers/catalogue must be
published together. Rollback is the previous complete research Git revision and
its matching certificates; never mix old certificates with changed UI code.


## First actual preview receipt and bounded correction

Run 48597840333 recognised the enable variable and passed operational code
admission. Its optional stage returned a generic blocked receipt. A direct PAT
read of the private ledger established two saved real-fixture window claims,
22 unchanged v2 provider attempts, no halt, and unchanged 81 legacy objects / 11
records. Thus it stopped during quota-window claiming, before provider HTTP;
this was not an API key, subscription, payload-size or provider-usage rejection.
The retained generic receipt cannot distinguish a state/write conflict from a
post-write readback mismatch. No more specific historical cause is asserted.

The correction makes authenticated quota requests explicitly uncached, retains
all conditional SHA comparisons and readback equality checks, and adds exact
allowlisted diagnostics plus the failing stage/fixture. It introduces no retries,
no altered counters, no clearing of saved window claims and no relaxed admission.
A synthetic stale-intermediary regression verifies consecutive claims and still
rejects a server-side write conflict. The next explicit preview skips the two
already-claimed fixtures; their separate normal pre-match windows remain valid.


Authenticated hosting check 48599660660 independently passed the real private
PAT probe: two health writes, four readbacks, rejection of a stale SHA, unchanged
journal history and zero selection/settlement records created. Browser acceptance
stopped before credentials at the Community Cloud sleeping screen, identified by
page_state=STREAMLIT_SLEEPING and stage=password_field. This was not an observed
runtime/certificate rejection. The existing verifier now clicks the exact sleep
wake control on the approved research origin once, waits at most three minutes
for cold-start readiness and never submits credentials to another origin. No
production app is woken/restarted. Regression tests cover the wake and one-click
limit as well as the existing cross-origin credential prohibitions.


## 11 December continuation — acknowledged commit-scoped quota reads

The published environment now enforces all eight saved domains. Both existing
bindings remain present. FanDuel's origin returns an access-denied HTTP 403;
DraftKings returns a help shell without the actual rule body in static HTML.
Neither response is treated as verified settlement rules.

The next live run reached metadata/account HTTP but stopped before a price HTTP.
A pure local replay of its reservation arithmetic passes. The generic retained
per-task error did not identify the exact historical CAS branch; do not invent
one. The v2 GitHub adapter now reads its own acknowledged quota writes at the
immutable commit returned by GitHub, using the documented Contents `ref` query.
It verifies the returned Git blob SHA against the exact bytes written. Conditional
PUTs still use the expected content SHA against the CURRENT server branch; a
foreign ledger update rejects the write and prevents any provider request. There
is no retry, no force write, no counter refund/reset, and no deleted claim/history.
Other callers retain the original adapter mode. A regression simulates lagging
branch reads and verifies consecutive acknowledged commits, then introduces a
real foreign update and checks that it is preserved and our update is rejected.

Per-task failures now use the same exact safe diagnostic mapper as preflight.
The new day's explicit preview uses its own dated window normally; old window
claims are not cleared or resumed. New code still requires all three green CI
checks before research publication. No modelling, release data, main or scheduler
change is included in this correction.
