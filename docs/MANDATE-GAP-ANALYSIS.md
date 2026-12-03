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

1. **Private recording:** repository creation was attempted using the existing
   GitHub integration but GitHub rejected `POST /user/repos` with HTTP 403
   (`Resource not accessible by integration`). No repository or token was created.
   In GitHub, click **+ → New repository**, name it
   `nfl-props-research-selections`, select **Private**, enable README, then
   **Create repository** under `coverend401` (free, README only).
   Create a fine-grained GitHub token limited to that repo,
   Contents read/write (**Settings → Developer settings → Personal access
   tokens → Fine-grained tokens → Generate new token → Only select repositories**). Set `NFL_SELECTION_GITHUB_REPOSITORY` and
   `NFL_SELECTION_GITHUB_TOKEN` in **research Streamlit Secrets and model-repo
   Actions secrets**. Never put the token in chat or GitHub files. Existing
   quota and production repositories are explicitly forbidden as journal stores.
   In Streamlit, add these as top-level TOML entries before any `[table]`, keeping
   all existing secrets (**Manage app → Settings → Secrets**). In the model
   repository, use **Settings → Secrets and variables → Actions → New repository
   secret** for each value. In GitHub Actions, use plain secret values without TOML
   quotes. Optional: add the same two Codex environment secrets to permit a
   zero-selection CAS/readback probe here. No token should be pasted into chat.

   Research Streamlit top-level TOML (replace the placeholder privately):

   ```toml
   NFL_SELECTION_GITHUB_REPOSITORY = "coverend401/nfl-props-research-selections"
   NFL_SELECTION_GITHUB_TOKEN = "<your fine-grained token>"
   ```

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
3. **Authenticated verification:** optionally configure a separate Actions secret
   `NFL_RESEARCH_APP_PASSWORD` with the existing research password. It is used
   only for the approved research URL in an ephemeral browser; no traces or
   screenshots are uploaded. Its value is the existing `RESEARCH_PREVIEW_PASSWORD`,
   copied securely to the differently named Actions secret; do not change the
   research or production password. Without this, hosted acceptance remains manual.
   This task also receives a proxy CONNECT 403 for the hosted research domain,
   so it cannot independently verify your signed-in browser session.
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
