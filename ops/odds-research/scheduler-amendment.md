# Proposed bookmaker scheduling — not registered or enabled

No active workflow or main pin is changed by this branch.

After credential remediation/review, exact halt-only CAS recovery and the bounded
live test pass, approve one coordinated research deployment containing the new
collector, versioned quota schema and code approvals. Keep the 81 legacy objects
and 11 records byte-for-byte; never pass a false rotation confirmation.

A proposed routine-job addition is an optional bookmaker stage after successful
forecast availability. It must use `collection_policy.json` (`enabled=false` now),
select only fixtures before T−60, and reserve the account check plus each event
attempt durably. A failure records a safe diagnostic and retains model-only
publication. It must never fail the core forecasting job because odds are absent.

Use fixture-relative T−180/T−100/T−75 windows with a per-window idempotency key;
existing fixed availability jobs alone do not cover all kickoff groups precisely.
This requires either separately approved additional trigger times or a bounded
manual workflow. No daemon or background poller is proposed.

The main registration currently pins reusable YAML SHA
`8948aa4c41997a4d6c527155d29be0be1a6e6f6c`. Adding a YAML odds stage requires a
separately reviewed replacement pin in `.github/workflows/scheduled_research.yml`.
The pin must name the final green immutable workflow commit; there is no safe
preassigned future SHA. Existing research refs remain unchanged until approval.

Actions require the same existing provider key and narrowly scoped quota token
as protected repository secrets, plus the expected quota repository and private
retention acknowledgement. Secret-list inspection is unavailable to this task;
no credential was copied or exposed. Hosted Streamlit configuration remains
unchanged. No paid resource is required.

After a future quota-v2 cutover, rollback means returning the research app to its
last certified **model-only** operation while retaining the complete v2 ledger
and halt. Do not restore an older quota.json, downgrade the mode or erase newer
attempt/history records to make old odds controls run. The legacy reader's
rejection of v2 is intentional fail-closed behaviour. Model forecasts remain
independent of that optional bookmaker reader.

## 4 December controlled-test update (supersedes the rotation-only blocker)

The existing key passed the owner-authorised diagnostic: active Amateur, 45 real
quote rows / eight markets, no credential echo, five provider-counted objects.
The diagnostic is closed and original halt retained; do not re-run its scripts.
`docs/odds-controlled-recovery-20261204.md` records the measured limits and gates.
A separately approved existing-key routine cutover is now prepared; rotation need
not be falsely asserted. Source-rule verification is still required before picks.

The proposed new `.github/workflows/bookmaker_research.yml` has no schedule and
is disabled by variable and policy. On main, add a **second job** after `research`:

```yaml
  bookmaker:
    needs: research
    if: needs.research.result == 'success' && vars.NFL_BOOKMAKER_COLLECTION_ENABLED == 'true'
    uses: coverend401/NFL-player-props-model/.github/workflows/bookmaker_research.yml@FINAL_GREEN_REVIEWED_SHA
    secrets:
      SPORTSGAMEODDS_API_KEY: ${{ secrets.SPORTSGAMEODDS_API_KEY }}
      SGO_GITHUB_QUOTA_TOKEN: ${{ secrets.SGO_GITHUB_QUOTA_TOKEN }}
      NFL_SELECTION_GITHUB_REPOSITORY: ${{ secrets.NFL_SELECTION_GITHUB_REPOSITORY }}
      NFL_SELECTION_GITHUB_TOKEN: ${{ secrets.NFL_SELECTION_GITHUB_TOKEN }}
```

`FINAL_GREEN_REVIEWED_SHA` must be the immutable green commit containing this
workflow, not a moving branch. The original forecasting pin is not silently
replaced; shadow-hook/code deployment requires its own verified research cutover.
For the normal Sunday UK winter kickoff groups, existing 16:35 and 19:35 UTC jobs
provide one useful window. Proposed additional availability-only triggers are
Sunday 15:20 and 18:25 UTC (earlier windows), Sunday 22:40/23:50 UTC (Sunday night),
Monday 22:35 and Thursday 22:30 UTC (earlier night-game windows), and Sunday
11:45/13:00 UTC only when an early international fixture exists. Treat these as
availability jobs in the existing mode expression; they do not settle results or
retrain. Outside T−180/T−60 or without admitted fixtures the odds job performs no
provider calls. Review winter/summer UTC offsets and actual kickoff changes.
No new cron is activated by this branch. Budget/window idempotency remains the
authority if extra triggers cause overlap; coverage and extra metadata consumption
must be measured in the controlled rollout rather than assumed from the planner.
