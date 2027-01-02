# DraftKings native settlement — research only, 18 December 2026

## What is supported

The retained official DraftKings football, general and market rules were retrieved
on 11 December. Their exact source URLs, version identifiers, retrieval time,
SHA-256 digests and relevant excerpts are in
`research_inputs/settlement/draftkings-20261211/evidence.json`. The general rules
explicitly identify West Virginia. This is **not evidence that an unidentified
DraftKings API quote has WV settlement terms**, nor that it is executable in the UK.

The native adapter covers the nine existing full-game player count/yardage markets:
passing yards, attempts and completions; rushing yards and attempts (including the
separate QB cohorts); receiving yards and receptions. It handles any-play
participation, including defensive/special-teams plays, overtime, genuine zero
production, straight-wager pushes and nonparticipation refunds. Missing participation
or missing statistics remain pending, never zero. Integer-line **pricing admission
remains excluded**, although the grader can settle an evidenced push.

For normal pregame non-Under NFL player wagers, the injury concession requires
no second-half participation (including overtime), injury/illness, and official
team/league confirmation within two hours after the game. A wager already
unconditionally determined is an exception; this requires explicit evidence,
not an assumed false value. Under wagers are excluded from this concession.
Purchased Early Exit+ protection is not assumed. Interrupted, abandoned or postponed
fixtures remain pending unless an exact, verified official bookmaker disposition
is available; no blanket cancellation rule is inferred. No same-game or combined
wager refund/EV assumptions are introduced.

## Why current priced selections remain withheld

The existing frozen distributions condition on **offensive participation**. Native
any-play probabilities would need to cover nonparticipants and special-teams-only
participants, as well as settlement outcomes. Over wagers additionally require a
validated joint injury/production distribution. A guessed independent injury rate
is not a substitute. API quotes also lack jurisdiction confirmation.

The new adapter requires trusted, exact-line/side native probability and calibration
provenance in the forecast artifact, the existing probability-band/sample/workload
criteria, and a verified quote jurisdiction. It cannot accept these fields from
bookmaker text or manual quote entry. Unsupported probabilities and EV remain
blank. Consequently zero native priced Top Picks and Top 2 qualify with the current
champion; models, thresholds and probability methods are unchanged. Generic manual
and bulk entries cannot relabel a DraftKings proposition under the generic contract.

For a compatible future validated artifact, probability mass is explicitly WIN,
LOSS, PUSH and VOID, summing to one. Unit-stake EV is P(WIN)*(decimal odds-1)-P(LOSS).
Fair decimal odds are 1+P(LOSS)/P(WIN); refunds contribute zero profit. Nonrefund hit
probability and four-outcome calibration are reported separately.

## Permanent paper evidence and weekly learning

Native records use independent weekly hash chains under `draftkings-paper/` in the
**existing private selection repository**, with the existing conditional GitHub
writes. No provider key, quote or private record is committed publicly. Empty or
withheld collections create no fictional freezes. Only genuine admitted records
are frozen, before T−60 and before quote expiry; original rankings are reused.
The native workspace displays only fresh freezes for the exact selected release
and player/game/market identities, with dependence warnings for paired game picks.

The weekly routine calls native reconciliation separately from generic settlement.
Existing outcome admission and full-week seals apply before outcome reads. Current
standard result rows lack sufficient verified native injury/any-play adjudication
facts; those cases remain pending. Cumulative reporting validates each weekly chain
without rebasing it, preserving WIN/LOSS/PUSH/VOID, market/book/jurisdiction/band,
Top Picks and Top 2 weekly evidence, binary and multiclass calibration, expected
versus paper return and refund accounting. Actual-bet ROI is never inferred.

Only a genuinely verified same-line pre-kickoff closing quote can produce quoted
price CLV; changed lines are movement only. The current T−60 collector does not
provide T−10 closing observations, so closing evidence remains unavailable. No
additional collection is activated. No automatic model promotion is introduced.

## UK coverage and deployment

The previous bounded request included William Hill and Unibet, but only FanDuel,
DraftKings and BetMGM were observed among the matched six fixtures. This establishes
US research coverage, **not** UK unavailability across the subscription. No new
SportsGameOdds request was needed for this task, and no UK actionable prices are
verified. Existing quota accounting, 2,000-object operating cap, six-per-minute
limit and roof restrictions remain intact.

Serving source bindings include the adapter, paper grader, UI and rule evidence.
All legacy and weekly serving certificates must be regenerated through the existing
original-runtime baseline and genuine Cloud-runtime exact-replay certification.
Old certificate bytes are archived under
`research_inputs/settlement/serving-before-draftkings-20261218/`; baseline model and
forecast artifacts are unchanged. Roll back the paired research refs to the recorded
pre-change commit f309df2181b68c8958514e8860d726edd3f56626 if necessary by preparing
a new coordinated revert publication, not force-rewinding branch history. Retain
the necessary Python 3.14.10 archive-CI pin, subsequent scheduled data and all private
journal history. Revalidate and atomically publish both research refs. Never reset
the private ledger.
The active main scheduler and production are unchanged; its existing reusable
workflow resolves the research source. No scheduler pin amendment is required.

## Next accuracy work

Before priced admission, validate the required any-play and settlement population
chronologically using pre-decision evidence. Do not treat an injury-grading adapter
as a new predictive model. Use the existing weekly error report to select the next
accuracy experiment, retaining the current champion until independently justified.

The latest admitted partial Week 14 report (completed 17 December 15:44 UTC,
`settle-de6ad71286d7ff51-4b3a687484cb8d01`) shows passing-yards bias −13.5 and
MAE 47.03 across only three QB observations; receiving-yards MAE 15.55 across
30 observations. These unequal units and small partial-slate samples cannot rank
model quality or justify a promotion. The next evidence-led accuracy check should
aggregate disjoint prospective QB volume/efficiency errors across admitted weeks,
then preregister a chronological bias/workload challenger. No adjustment is fitted
or activated here. Settlement-compatible calibration is still required independently.
