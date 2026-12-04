# Delivery priorities — 3 December 2026

The owner confirms the hosted research application now works. Commit 2e3d97a
passed both workflows. Preserve that deployment and the Week 13 release.

| Priority | Existing evidence/capability | Missing or partial | Implementation / decision |
|---|---|---|---|
| 1: performance baseline | Genuine Week 11/12 forecast captures, admitted results, error components; frozen chronological model and threshold comparisons | Refreshes/retries overlap; no unified non-duplicated cumulative baseline; quoted hit rate cannot be inferred | Add deterministic earliest-predecision baseline, weekly/cohort errors and cumulative evidence inventory; preserve all underlying records |
| 1: selection reliability | Line-specific WATCH qualification, calibrated research bands, workload evidence, manual/bulk import; probability and EV distinct | Top Picks/Top 2 share ordering; no genuine quote history demonstrating a better alternative | Preserve champion; evaluate separate objectives and price/threshold/count-matched challengers prospectively; abstain from commercial claims |
| 1: failure diagnosis | Observed workload/team-volume/efficiency decompositions and explicitly non-causal hypotheses | Recurrence, small-sample status and competing hypotheses not consolidated | Produce finite versioned hypothesis registry, week-level uncertainty, minimum evidence gates; connect existing prospective correction families rather than refitting rejected experiments |
| 2: weekly operation | Finality-gated settlement, frozen inference admission, runtime certificates, atomic research publication, rollback records; manual workflow | PR #9 unregistered; deployed branch differs from routine destination; authenticated host verification unavailable to CI | Prepare atomic dual-research-branch publication and optional bounded authenticated verifier; update exact scheduler proposal only after green code checks; main merge remains owner approval |
| 2: recovery | Last certified release retained on preparation failure; historical views labelled; startup ~205 MiB cold admission | Hosted deployment acceptance, notification and runtime drift still need explicit operational evidence | Verify exact release and all fixtures; safe failure report; bounded retry only; fail closed and retain rollback. Do not treat HTTP health as authenticated acceptance |
| 3: genuine prices/storage | Free Amateur adapter, durable quota CAS; private weekly selection journals and settlement; CSV import | SGO ambiguous historical credential-echo halt; separate private selection repository/secrets absent; no genuine quoted performance baseline | One owner checklist: free replacement key or authoritative incident resolution, private repository/PAT and secrets. No provider requests or quota recovery without security evidence |
| 3: accumulators | Dependence flags, defensible bounds, real ticket quote requirements, no unsupported joint EV | No frozen genuine ticket history, no validated cross-player joint model | Report unavailable; do not backfill winning tickets or multiply singles prices into quoted accumulator odds |
| 4: continuous improvement | Fixed prospective bias/workload and probability-calibration shadows; chronological challenger gates | Insufficient prospective weeks; automatic promotion policy not authorised | Reuse finite methods, monitor their evidence, retain champion; require selection/calibration/price evidence and owner approval for material promotion |
| 5: dashboard | Existing Weekly Learning workspace and read-only result reports | Commercial evidence gaps and cumulative baseline not prominent | Add concise baseline and objective-specific measured performance within existing workspace; no redesign |

## One consolidated owner checklist

1. **Private recording:** the repository has been created and the Actions secrets
   are configured. The 4 December live probe verified the exact repository
   setting and authenticated the supplied token (HTTP 200), but GitHub returned
   HTTP 404 for the private repository. No health-file, selection or settlement
   write occurred. The hosted app also detects its storage configuration but
   reports `READ_FAILED`.
   In **GitHub Settings → Developer settings → Personal access tokens →
   Fine-grained tokens**, edit the token backing `NFL_SELECTION_GITHUB_TOKEN`
   (not the quota token): resource owner **coverend401**, **Only select
   repositories → nfl-props-research-selections**, **Contents: read/write**,
   then save. Editing access need not change the token value. If replacing the
   token, update its existing Actions and research Streamlit secret values.
   Confirm both existing app secrets refer to the correct repository and the
   same working selection token; do not create duplicate entries or expose keys.
   Keep Streamlit entries at top level, before any `[table]`:

   ```toml
   NFL_SELECTION_GITHUB_REPOSITORY = "coverend401/nfl-props-research-selections"
   NFL_SELECTION_GITHUB_TOKEN = "<your fine-grained token>"
   ```

   Rerun **Research weekly learning cycle → Run workflow → branch
   sportsgameodds-free-feasibility → mode verify-storage-host** after access
   is fixed, or confirm here for Codex to run it. The health probe performs two
   private health-file writes, four readbacks and one stale-SHA rejection test;
   the real weekly journal must remain byte/version-identical.
2. **Automatic scheduling:** approve the final exact one-file main registration,
   pinned to green research code, with research-only writes. The exact proposal is
   [ops/proposed-main-registration-20261203.yml](../ops/proposed-main-registration-20261203.yml):
   Tuesday 12:00/14:00, Thursday/Friday 10:00 and Sunday 07:00 UTC full
   refreshes; Wednesday 16:00, Saturday 14:00, Sunday 16:35/19:35 and
   Monday/Thursday 23:35 UTC availability-only updates. All windows are
   best effort; no provider polling or bookmaker requests. The only new optional
   forwarded secret is the existing research-app password for hosted verification. The previous
   production preflight remains blocked by production's separate certifi issue.
   Either approve research scheduler registration despite that documented,
   unchanged baseline failure, or separately authorise a coordinated production
   runtime correction. No production correction or main merge is implied here.
   Any main commit may be observed by Community Cloud; the proposal contains no
   reboot command, but cannot promise that Cloud ignores a main-branch commit.
3. **Authenticated verification: resolved.** The configured Actions password
   successfully authenticated to the real research app on 4 December at
   10:09:26 UK time. Verified hosted source commit `8948aa4`, Week 13 release
   `weekly-week13-restore-20261203`, all nine workspaces and all 14 fixture
   headings at 390px. Cloud embeds the app in a same-origin iframe; the verifier
   now uses that trusted frame and refuses different-origin authentication.
   No password change, disclosure, app recreation or branch change is needed.
   Actual evidence: `weekly_learning_state/operational_checks/verify-47313019960-1/report.json`.
4. **Bookmaker security:** obtain a replacement free SportsGameOdds key, or
   authoritative evidence resolving the historical possible credential echo and
   retention conditions. Until then preserve the halt, 81 reservations and 11
   records; use permitted timestamped bulk CSV quotes. No paid alternative.

There are currently no grounds to claim that either engine meets its hit-rate,
ROI or seasonal accumulator ambitions. Improving point accuracy alone cannot
establish those claims. Automatic champion promotion remains unapproved.

## Implemented against this audit

- Cumulative, versioned Week 11/12 baseline: 1,219 unique eligible forecasts,
  1,023 observed outcomes, 159 genuine zeros and 196 unresolved observations.
  Retries/refreshes cannot inflate the sample or select the smallest error.
  Errors are reported within market units, not pooled across yards and counts.
- Existing enhanced versus original forecasts are compared on 979 identical
  scored player-markets, with explicit inspected-period and population caveats.
  No forecast, probability model or active selection policy is changed.
- Fixed prospective Top Picks and Top 2 ranking shadows freeze alongside genuine
  quotes; same market/side, price/probability bands and counts. First slate
  snapshots are fixed without outcomes. Versions are evaluated separately;
  eight prospective weeks, 100 paired legs, simultaneous uncertainty, weekly
  lower-quartile, calibration and paper-return gates precede review eligibility.
  Review eligibility never authorises automatic promotion.
- Private weekly/season performance reports include pending counts, genuine
  price bands, calibration, four/eight-week windows, completed-week extremes
  and losing-paper-week frequency. Incomplete weeks cannot manufacture good
  consistency. Quote updates cannot manufacture independent wins or best prices.
- Genuine combined-price paper tickets are privately frozen and settled by the
  existing admitted-results loop. Push/void repricing remains unresolved; no
  multiplied singles prices, unvalidated joint EV or invented actual returns.
- Existing bias/workload shadows are frozen for Week 13 without changing the
  champion. Future v2 captures retain exact training evidence, deterministic
  revision ordering and replay; original v1 predictions are not overwritten.
- Both research writers use one operational concurrency group and atomic
  fast-forward updates to both research refs. The pinned optional authenticated
  verifier checks all workspaces/fixtures, retries timeouts once, records safe
  acceptance evidence and distinguishes runtime/admission/authentication errors.
- Automatic data-only rollback requires the same approved code, verified prior
  hosted acceptance, intact prior admission and unchanged current pointers.
  Code changes, authentication problems and unknown infrastructure errors cannot
  trigger a misleading rollback. Failed candidates are not silently reused.
- Material champion promotion now requires an immutable owner approval tied to
  the evaluated release, protocol and baseline, in addition to existing gates.

The public scheduler is confirmed absent from main. Protected production files
are unchanged (non-interference PASS); production's separate certifi compatibility
check still fails under the observed Cloud runtime. No main merge was made.
The app remains usable in forecast-only mode while private storage is absent.
Roof-only fixtures remain excluded from actionable pricing. Scenario-robust
eligibility requires separately validated cross-scenario probabilities; no
reliable genuine quote sample currently justifies changing that safeguard.

Current standing model/admission authority covers the remaining 2026 regular
season only. Season rollover and any new automatic model-promotion policy require
explicit scope validation; neither is silently assumed authorised.

## Cost and security audit

No paid service, subscription, new account or billing facility was introduced.
Existing public-repository Linux Actions jobs, Community Cloud and private GitHub
file storage remain the service architecture. The pinned open-source browser is
installed only in an ephemeral Actions directory when its separate research
password secret exists; it does not change the app's 69-package serving lock.
It submits credentials only to the existing research origin, records no traces
or screenshots and cannot persist localhost tests as hosted acceptance.

Private journals retain their 900,000-byte per-week fail-closed cap. Calibration
still reads at most four earlier weeks; season performance separately reads at
most 17 earlier weekly files, each independently validated, with no merged writes.
The model repository's Actions jobs refuse private-runner/repository execution.
No Supabase, authentication, bankroll or production dependency changes were made.

SportsGameOdds remains halted: a GET-only private-ledger review confirmed 81
reserved objects and 11 records. No recovery, reset, refund or provider request
occurred. The documented 2,500-object free allowance is not a claim to know the
account's live remaining usage. Manual/bulk imports require permitted retention.
Account billing balances and Codex usage balances are not available; no paid
compute or account upgrade was requested or provisioned.

## Release evidence

Operational code `de55f3cec5b2bdce745ca3da284ef669233309d1` passed
`cycle`, `regression (3.12)` and `regression (3.14)` on GitHub, including
artifact replay and the separately certified Cloud-runtime entrypoint checks.
Local target-runtime integration passed 79 tests. The actual authenticated
localhost browser journey passed all nine workspaces and 14 fixture headings at
390px; its localhost report is not stored as hosted evidence. Both research refs
advance atomically. The owner confirmed the previous hosted version works, but
this task cannot verify the new hosted commit through its proxy.

## 4 December operational verification

The former hosted-verification blocker is conclusively resolved. The initial
blank top-level document was the Cloud wrapper, not proof of a failed model.
Browser setup now uses an ephemeral npm cache and the preinstalled free runner
browser (or the existing pinned Playwright browser), without system package
upgrades. Passwords are submitted only to the exact approved app origin.

Week 13 remains 735 frozen rows: 649 complete, 86 roof scenarios, 14 fixtures,
12 complete fixtures. Thursday's KC–LA is now historical; DET–ATL and PHI–ARI
remain roof-only and cannot enter actionable quoted recommendations. No original
forecasts, trained models, probabilities or ranking methods changed.

Private persistence remains blocked by repository visibility, not by token
parsing or missing Actions credentials. Synthetic freeze/settlement/ticket tests
passed in Actions; no synthetic record was written into the private performance
journal. Real settlement remains subject to admitted results and the Week 13
seal. The existing routine settlement loop calls the private reconciliation and
cumulative reporting functions independently of forecast publication.

The original production contract still rejects certifi 2026.11.20 against its
2026.10.23 pin; the other 68 package pins match the validated Cloud runtime.
Every protected production file and its pointer match unchanged main
`ad6b545`. This is a reproduction of that separate production contract, not an
authenticated production-health check. PR #9 remains one workflow file only.
Main merge requires the explicit scheduling decision in step 2; no production
lock, manifest, model, setting, Supabase data or reboot was changed.

Verification-only result bundles were retained from each run. Their initial
persistence omitted the generated global audit append; this is corrected, and
the existing immutable bundles have been registered by new audit entries with
current registration timestamps. Original verification results/timestamps and
all historical audit entries remain unchanged. Manual verification jobs have a
separate skipped-cycle name so they cannot shadow the required CI `cycle` check.

Only existing free services were used. No SportsGameOdds calls, quota changes,
real selections, real settlements, paid storage or account upgrades occurred.

### Final operational source approval — 4 December

Source `8948aa4c41997a4d6c527155d29be0be1a6e6f6c` passed the learning
cycle, Python 3.12 regression and Python 3.14 regression/replay/Cloud-serving
checks. The same source passed authenticated hosted verification at 10:09:26
UK time, all nine workspaces and 14 fixture headings at 390px, including its
actual deployed Git revision. The approved-code fingerprint is persisted so
routine data-only commits do not require new code approval each week.

PR #9 head `93805750f577dd97a9d4953cec21ee8c9601005a` passes both Python
checks and changes exactly one main-branch file. It is pinned to that approved
operational source. The old updater remains manually disabled; main is still
`ad6b545e2a0e132d336806aa56a99fbee0e9cd04`. No recurring schedule is active.

After reviewing the exact one-file proposal, the owner can authorise:

> I authorise merging PR #9's one-file research scheduler registration, pinned
> to 8948aa4. I acknowledge the documented, unchanged production certifi
> compatibility baseline and approve research-only scheduling independently.
> Keep production code, dependencies, models, data and settings unchanged; do
> not force a production reboot.

This is a new explicit decision because the earlier scheduler approval was
conditional on production health. It does not waive any model, runtime,
source-integrity, finality or publication validation. Cloud may observe any main
commit; the workflow itself contains no production reboot/deployment command.
If the owner instead requires production compatibility corrected first, that
requires a separately approved coordinated serving certification; do not simply
edit the original training lock or release manifest.

Once authorised, merge only PR #9, verify scheduler registration and dispatch one
`refresh` through its existing manual entrypoint (the Friday 10:00 UTC window has
already passed). The recurring routine uses the existing standing data-only
publication authority, preserves the champion on failed experiments and retains
the last certified release on refresh failure. No separate PR #8 merge is needed.

Private recording is not yet proven live: the valid Actions token still cannot
see the specified private repo, and the hosted app reports READ_FAILED. The CAS
health test stops before writing. Existing selection counts are unknown, not
assumed zero. Synthetic unit tests are isolated from the real private journal;
no genuine selection or settlement is fabricated to fill this evidence gap.
