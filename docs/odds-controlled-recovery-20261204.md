# Existing-key recovery — measured results and research deployment proposal

The owner's 4 December authorisation supersedes the rotation prerequisite **for
one scoped diagnostic exercise**. It does not prove the old incident harmless or
authorise routine deployment. This report supersedes the *current blocker*
conclusion in the earlier report; the earlier forensic findings remain intact.

## Actual live results

The first `/v2/account/usage` response authenticated successfully: HTTP 200,
645 bytes, active Amateur tier, ten requests/minute and 2,500 objects/month.
The account reported 25 used before discovery and 30 at the final observation:
**five additional provider-reported objects; 2,470 remaining**. No interval reset
date was returned. Hour/day request and object counters and every observed
security result are retained in `experiments/odds_recovery/20261204/` without
account identity, API key or raw account response.

The isolated diagnostic used **12 HTTP calls and twelve conservative object
reservations**, zero retries, one metadata event/page and four single-event
price requests. Seven account checks consumed no additional objects in these
observations; they still retain their conservative charges. The provider counted
five event requests/objects. Maximum internal rolling-60-second attempts was five,
below the six-call cap. This does not establish an account-endpoint billing
exemption for future periods.

Verified event `ESA0vOgMX581K3TPLTcO` is **GB at NO, 6 December 18:00 UTC**.
A provider player catalogue was matched to the certified complete forecasts.
The initial single-player, single-market FanDuel response was 7,420 bytes.
Expanded one-player responses were 17,226 and 16,162 bytes; the metadata response
was 22,446 bytes. Every response was HTTP 200, completely scanned, with no
credential echo or size breach. No authentication, subscription or rate error
was observed. No other fixtures, UK books or ninth-market availability is claimed.

The broader probes returned 45 normalised quote rows for two players, 42 with
matching opposite-side lines. At the actual capture times, benchmark replay
admitted eight player-market groups. **Fully paired bookmaker coverage**:

| Market | FanDuel | DraftKings | BetMGM |
|---|---|---|---|
| Passing yards | Yes | Yes | Yes |
| Passing attempts | Yes | Yes | No paired line |
| Completions | Yes | Yes | Yes |
| QB rushing yards | Yes | Yes | No paired line |
| QB rushing attempts | Not returned | Not returned | Not returned |
| Rushing yards | Yes | Yes | Yes |
| Rushing attempts | Yes | Yes | No paired line |
| Receiving yards | Yes | Yes | Yes |
| Receptions | Yes | Yes | Yes |

Some unpaired quotes were returned by BetMGM. They do not create usable paired
propositions. Prices and individual threshold details are kept outside the public
repository. These are timestamped diagnostic captures, not current offered bets.
No quote, outcome, selected ticket or profitability was fabricated.

## The actual contract defects corrected

1. The provider returns `nextCursor` even on the limit-one exact-event request.
   The old collector rejected it before fixture/player validation. The collector
   now accepts only the single verified event and records bounded/partial status;
   it never follows that cursor or claims exhaustive coverage.
2. The bookmaker payload omits `isMainLine`. The existing normaliser already
   records the documented `includeAltLines=false` scope; comparison checks now
   use that evidence when the field is absent. Explicit `isMainLine=false` remains
   excluded. This does not relabel an alternate quote or drop its source fields.
3. Price requests now support a validated subset of the seven provider stat
   families mapping to the nine model markets, allowing the initial one-market
   diagnostic without removing player/event/book filters.
4. Oversize and credential echo now have distinct outcomes. Size rejection
   retains the charge and stops the transport, records an incomplete scan as
   unknown, and does not create a new indefinite credential halt by itself.
   Credential echo and other security failures remain terminating conditions.

The original HTTP-200 UNSAFE incident is still ambiguous. Today's clean response
cannot prove no historical echo occurred. It *does* establish that the existing
key currently authenticates and can retrieve small genuine player-prop responses.
There is no evidential basis to call the key invalid, revoked or compromised.
A replacement is not a technical prerequisite for this explicitly accepted-risk
route; ongoing use requires the separate deployment/routine-risk decision below.

## Quota history and recovery controls

The original **81 objects, eleven records and existing call timestamps are
unchanged**. No reservation was refunded. The live mode remains
`lifetime_no_reset_v1` and the original `manual_review_required` halt remains.
An additive, SHA-conditioned one-hour permit allowed only this diagnostic,
limited to twelve one-object attempts. It is now **completed** and cannot renew
itself or authorise the normal collector. Original incident resolution is false.

Every HTTP call followed a durable CAS reservation/readback. Conflict, expiry,
unresolved inflight operation or rate/object exhaustion fails closed. Separate
credential/network/HTTP/size diagnostics never retain a body or arbitrary error
message. The existing rotation-based recovery method was not modified or falsely
called with a rotation confirmation.

`ControlledBudget.approved_routine_cutover` prepares the *separate future
approval*: expected full state digest + GitHub SHA, completed clean diagnostic,
quiescent client, receipt hash and explicit owner acceptance for routine use.
It atomically clears halt **and changes mode to quota v2**, retaining all history
and original-incident uncertainty. This prevents the old reader from running in
a gap between recovery and migration. It has **not been executed**. Ordinary
weekly jobs cannot invoke it; rollback retains v2/history and returns to model-only.

The final conservative local exposure is 147 objects, including reported usage,
legacy reservations/call minimums and all twelve new charges: **1,853 headroom**
under 2,000. This intentionally double-counts uncertain attribution rather than
refund historical evidence. Provider remaining and local operating headroom are
different quantities.

## Sustainable operation and remaining blockers

The previous **730 normal / 1,530 worst-case** estimates assume catalogue reuse
and just two metadata pages per week. They are conditional scenarios, **not the
bound for stateless scheduled runners**. The revised implementation reserves only
`min(8, eligible fixture count)` for one discovery page per collection window;
it never blindly reserves eight objects for a single-fixture window or follows
an automatic discovery cursor. A larger group can remain partially covered.

With seven distinct kickoff groups, sixteen fixtures, five weeks, two windows/two
player batches, the stateless projection is **870 reserved objects / 780 requests**.
Three windows/three batches projects **1,785 objects / 1,650 requests**. Adding the
current conservative exposure gives 1,017 / 1,932, respectively. The normal policy
uses two player batches; three needs a reviewed policy change. If all sixteen
fixtures have different kickoff times, those object bounds rise to 960 / 1,920;
1,920 plus existing exposure exceeds 2,000, so collection must stop early rather
than promise full coverage. Further cache misses, failed calls and external usage
also consume headroom. Actual observed five-event billing supports the small-event
charge, but no account-endpoint exemption is assumed and no reset is inferred.
The conservative 32-day envelope plus fresh provider usage remains authoritative.

`python -m sgo_research.automated` is the disabled, bounded integration entrypoint.
It admits only the current certified serving frame, pre-T−60 fixtures, verified
provider player names, documented rules and existing private journal. Durable
per-fixture window claims survive a release-ID change and stop duplicate retries.
It prioritises fixture coverage before extra player batches. One foreground
window has at most 48 price tasks / 900 seconds; rate/cap checks can stop earlier.
Price-task attempts each need a fresh account observation. There is no daemon,
background poll, automatic retry or provider call on dashboard page load.

The existing pricing and private-recording bridge feeds actual thresholds into
the unchanged research probability/ranking methodology, then the private freeze,
Top Picks/Top 2, accumulator pool, gated settlement, calibration/ranking challengers
and weekly reports. Joint ticket EV is still withheld without defensible joint
probability and a genuine combined price. A paired benchmark is not a recommended
bet. No experimental roof probability or point model was promoted.

**Bookmaker settlement rules are not yet verified.** Official FanDuel and
DraftKings rule pages were proxy-blocked (`www.fanduel.com`,
`sportsbook.draftkings.com`). The provider supplies odds, not proof of void,
participation or injury concessions. `settlement_rules.json` is deliberately empty;
automated selection admission fails closed. Obtain the relevant official source
text (or permit those domains), preserve its hash/date and verify the supported
full-game participation/refund/push semantics market by market. Do not fill a
universal rule by assumption. Three missing opposite-side pairs and the absent
QB carry market remain unavailable regardless of rules.

## Research deployment / scheduling approval bundle

1. Review PR #10 at `6105612c13d64b68cd19705fb5ac1911e53969cb` and PR #11's final
   green head. Retain roof restrictions and 172 prospective shadows; no further
   retrospective roof experiment is proposed. Weekly capture/evaluation hooks
   remain gated by finality and continue to preserve cumulative evidence.
2. Integrate approved **code** onto the latest `research-serving` / existing app
   branch, preserving all newer routine forecast data, selected pointers and
   serving certificates. Do not overwrite a newer release with this branch's
   older checkpoint. Require code approval, serving admission, deterministic replay
   and authenticated hosted verification before enabling collection. Do not merge
   PR #8 into main or change the Streamlit entrypoint/dependencies.
3. After rules/retention verification, explicitly approve the reviewed existing-key
   routine risk and atomic v2 cutover. No further replacement credential is assumed.
   Verify the exact latest ledger SHA/digest at execution; a concurrent change stops.
4. Enable the disabled collection policy and GitHub variable
   `NFL_BOOKMAKER_COLLECTION_ENABLED=true` only in that approved cutover. Confirm
   existing protected Actions secrets `SPORTSGAMEODDS_API_KEY`,
   `SGO_GITHUB_QUOTA_TOKEN`, `NFL_SELECTION_GITHUB_REPOSITORY` and
   `NFL_SELECTION_GITHUB_TOKEN`; never paste keys into issues/chat. The latter two
   already support the working private-selection flow. This task does not copy or
   replace protected credentials.
5. Approve the **single main registration-file amendment only**, as a separate
   change. Keep the original forecast job; add the optional, independently failing
   bookmaker workflow pinned to this PR's final green code SHA. See
   `ops/odds-research/scheduler-amendment.md`. Useful trigger times are proposed,
   not activated. Failures leave model-only forecasts and current app accessible.
6. Respect provider-data retention: no unconditional permanent raw-odds licence is
   asserted. Private source-derived selections need the termination/backup inventory
   already documented in `season-rollover.md`; retain independently owned forecasts
   and permitted non-reconstructive aggregates. No history was deleted in this task.

There is no additional service, account, subscription, paid runner or billing
activation. The new workflow uses existing public-repository standard Linux Actions
and private GitHub CAS storage. Incremental cost **£0**. No main/production/scheduler,
model, method, dependency, frozen forecast or private selection history changed.
