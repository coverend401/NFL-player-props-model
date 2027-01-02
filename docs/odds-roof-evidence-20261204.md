# Bookmaker recovery and roof evidence — 4 December 2026

**Operational decision:** keep the working application and approved probabilities unchanged. Neither roof challenger passes promotion. The original bookmaker safety halt remains active; no authenticated provider request, key change, halt recovery or quota migration was performed.

## 1. Bookmaker incident: confirmed facts and missing evidence

The r7 `Client._request` checked HTTP status before its combined rejection. A recorded `UNSAFE` therefore means an **HTTP 200** response tripped `len(body)>8MiB OR exact_full_key_bytes_in_body`. The first branch short-circuited the second. There is no retained body, byte count, branch flag, complete credential scan or endpoint-specific incident receipt. The old private halt stored only `manual_review_required`.

HTTP 401, 403 and 429 follow different earlier branches, so they did not directly cause that particular `UNSAFE`. A subscription/error notice inside an HTTP-200 body cannot be excluded without its content. The event request was unnecessarily broad: up to 16 events with all markets and bookmaker odds, without a player/market filter. Excessive size is plausible, **not proved**. There is no basis to declare the existing key invalid, revoked or compromised; equally, missing evidence does not clear the unresolved echo condition.

The fixed approved HTTPS destination, header-only key, disabled redirects and rejection before parsing/caching substantially limited application disclosure. Echo by the provider would not itself establish third-party compromise. These containment controls were already considered in the prior security review, however; they are not new forensic evidence that satisfies its release conditions. The reviewed recovery method still requires owner-confirmed credential rotation. This branch does not remove that requirement or pass a false confirmation.

Read-only access using the explicit quota PAT verified **81 reserved objects, eleven reservations, matching sum, verified conditional updates and the active halt**. Those are internal reservations, not provider consumption. No objects were refunded, no records removed and no halt cleared. The old key is configured but its current account status, usage, remaining allowance and reset time remain **unverified**. The original account-only helper was not used to bypass the halt.

**Shortest safe release route:** provide reliable original incident evidence proving a complete clean credential scan/size-only rejection for a new review, or obtain a provider-issued replacement and update the existing secret securely. If self-rotation is unavailable, provider assistance is necessary for the replacement route. Do not paste keys or raw rejected bodies into chat. Historical success and correct key entry alone cannot resolve the retained ambiguity.

## 2. Implemented collector and sustainable accounting (disabled)

Official documentation was retrieved successfully: [rate limits](https://sportsgameodds.com/docs/info/rate-limiting), [OpenAPI](https://sportsgameodds.com/openapi.json), [Terms](https://sportsgameodds.com/terms). Amateur is documented as 10 requests/minute and 2,500 objects/month; **every response counts at least one object**. Existing accounts can differ, so live usage verification remains mandatory. The public usage schema contains limits/current consumption but no reset timestamp fields. No reset time is invented.

New independent modules provide:

- Streaming, 8MiB-bounded reads; across-chunk and decoded-JSON credential detection; separate size, echo, authentication, subscription, HTTP429 and network codes. A truncated size scan reports credential echo as **unknown**, not clean. Only safe numeric/boolean diagnostics are retained. No redirect, credential-in-query, retry or automatic paid fallback.
- Atomic pre-HTTP reservations for **all** attempts, including `/v2/account/usage`, empty responses, errors and pages. Six requests per rolling 60 seconds, 2,000-object operating ceiling, conservative provider/internal reconciliation, fresh active-Amateur checks and unresolved-inflight protection. Unconfirmed consumption is not refunded or falsely attributed to the provider.
- A proposed v2 quota extension preserving the legacy 81 objects and eleven records verbatim. Its different mode makes old readers fail closed. Migration is a separate reviewed CAS, not automatic. Concurrent/stale updates stop without rebasing. Inactive **v2** evidence can be preserved in verified write-once history shards before a header CAS; original historical records never move or reset. Conservative local accounting uses a 32-day envelope plus provider usage, not a guessed reset date; uncertainty/external usage can stop collection early.
- Documented NFL event/market/player/bookmaker filters, two bounded metadata pages, one event per price call, up to six verified players per batch and all seven provider stats mapping to nine model markets (including QB rushing). Overlong filters fail rather than silently dropping restrictions.
- Cache reuse, fixture/player identity and T−60 checks, round-robin fixture coverage before extra batches, bounded foreground pacing and explicit partial-coverage reporting. No background polling. The proposed optional stage runs after model publication and cannot disable valid model-only forecasts.
- A prepared **one-usage + one-event discovery + one-player price** diagnostic, at most **three HTTP calls and three reserved minimum objects**, without retries/pagination. The extra account object corrects the old two-object estimate; no live diagnostic was executed.
- A bridge into existing actual-line pricing, Top Picks/Top 2 ranking, accumulator candidate records, private freezes and authorised settlement. It does not fabricate bookmaker rules or assume US prices are available to UK users. US benchmark quotes remain explicitly labelled. Missing genuine settlement evidence, integer pushes, stale quotes or unsupported probabilities prevent selection. Repeated quote identities do not create duplicate freezes.
- CLV only for genuine verified pre-kickoff closing evidence at the same threshold; a changed threshold is line movement, and an old last-seen price is not silently called a close. No current closing prices or betting returns exist from this work.

| Configured five-week envelope | Fixture windows | Player batches/fixture | HTTP calls | Reserved objects |
|---|---:|---:|---:|---:|
| Normal, up to 16 fixtures/week | 2 | 2 | 660 | 730 |
| Worst planned, up to 16 fixtures/week | 3 | 3 | 1,460 | 1,530 |

These include two metadata pages/week and a charged account check per page/price operation, with zero automatic retries. They are **plans, not actual consumption or guaranteed coverage**. Existing reservations, provider/external use and conservative unconfirmed accounting reduce safe capacity; the 2,000 ceiling can stop a window early. Actual provider usage and remaining allowance are unknown. Current bookmaker/market coverage has not been reverified; the configured US candidates are FanDuel, DraftKings and BetMGM.

The Terms do not grant unconditional permanent retention after termination: the inspected text requires deletion of Provider Data within 30 days of termination/expiration, subject to exceptions, and separately addresses fully transformed non-reconstructive aggregates. Proposed provider quote retention must remain private, licensed and inventory-controlled. No provider quote was fetched/archived here, and no existing manual record was altered.

## 3. Roof source audit and controlled alternatives

A fresh NFLverse download exactly matches the frozen parent/certified roof counts: **no explicit `open` labels anywhere in 2024 or 2025**, not merely in our eligible cohort. The local builder maps `open/outdoors→0`, `closed/dome→1`, leaving unknown values missing; no local unknown-to-closed imputation was found. The publisher's public release workflow copies/upserts its input data; it does not assign a default roof state there. Whether the upstream values reflect actual all-closed games or a coding/maintenance default remains unverified.

Five venue IDs have explicit prior open/closed evidence: ATL97, DAL00, HOU00, IND00, PHO00. Permanently enclosed venues were not turned into open/closed cases. Stadium identity alone never supplied an actual historical roof label. Missing roof cells are zero in this source, but semantic completeness is not proved. All 41 explicitly open games at those venues in the inspected 2018–2025 metadata lack temperature/wind observations. Weather cannot recover their states, and was not filled with zeros or used as a retrospective pregame predictor.

Independent free-source checks: the source-identified 2024 PIT–IND ESPN event returned no explicit roof/weather fields; it therefore adds no roof confirmation. PFR and the probed official Colts/Cardinals/Falcons RSS hosts were blocked by the environment proxy. No labels were changed or recovered on that basis. Source receipts, hashes, coverage and the bounded independent check are retained.

The current forecast feature audit remains important: five admitted enhanced point methods have no direct roof input, and the original models do not explicitly model wind/temperature. **81/86 identical enhanced points do not prove roof/weather irrelevance.** All original hashes and current forecasts remain unchanged.

### Pooled/partially pooled chronological experiment

A new fixed protocol was recorded before this comparison. It holds the immutable annual Stage1A point backbone constant, uses only 2022–2025, and separates residual-law fitting, calibration and later evaluation. The 2023 fold uses early/late 2022 periods; subsequent folds use disjoint annual periods. No 2026 outcome was read. Two predefined methods compare market/position pooling with stronger-shrunk roof deviations, using observed environment donors, **at least 100 independent calibration fixtures and eight weeks**, game-cluster uncertainty and Holm control across 18 comparisons. No minimum was lowered to make a method pass.

There are **11,540 evaluated probability rows** (5,770 observations × two methods) across all nine markets. Historical data were previously inspected; this is chronological research, not a fresh independent final test. Donor exchangeability is a hypothesis requiring conditional validation. All nine markets have only eleven observed-open evaluation fixtures, below the retained 100-fixture promotion requirement.

| Market | Uncalibrated Brier | Pooled Brier | Partial-roof Brier |
|---|---:|---:|---:|
| Completions | 0.1975 | 0.1992 | 0.1992 |
| Passing attempts | 0.1841 | 0.1860 | 0.1861 |
| Passing yards | 0.1799 | 0.1878 | 0.1876 |
| QB rushing attempts | 0.1793 | 0.1824 | 0.1821 |
| QB rushing yards | 0.2008 | 0.2070 | 0.2069 |
| Receiving yards | 0.2053 | 0.2071 | 0.2071 |
| Receptions | 0.2078 | 0.2075 | 0.2075 |
| Rushing attempts | 0.2099 | 0.2106 | 0.2105 |
| Rushing yards | 0.1946 | 0.1976 | 0.1974 |

Lower is better. No improvement survives multiple-testing control. Season/condition calibration, log loss, game-cluster uncertainty and effective samples are in `pooled_report.json`.

On matched candidate pools, lines, directions and selection counts, pooled ranking changes hypothetical Top Picks hit rate by **−1.10 points** (634 propositions; week-bootstrap 95% interval −3.15 to +0.95 points), and Top 2 by **+0.39 points** (254 propositions; −3.54 to +3.13 points). Partial pooling changes those by −1.42 and −0.39 points. All adjusted p-values are 1.0. These are illustrative pregame thresholds, not bookmaker odds, commercial hit rates or accumulator wins. Equal counts do not establish comparable commercial prices when no historical odds exist.

**Decision:** no promotion, zero additional live eligible fixtures/selections, no point-forecast change, no proven weekly-consistency or accumulator improvement. Greater hypothetical availability is not a sufficient benefit.

## 4. Source resolution and cumulative learning

The new official-statement adapter supports source precedence, explicit fixture/date identity, publication/retrieval times, bounded RSS parsing, conflict rejection and late-evidence separation. Tentative/negated statements and venue type cannot confirm a roof. The pure future-slate adapter adds dated provenance; it never edits an old certified forecast or flips its eligibility flag in place. A genuinely confirmed roof requires a newly generated/replayed certified data-only bundle before publication.

Official feeds are candidates, not verified live feeds. The three probed domains currently need network access (`www.colts.com`, `www.azcardinals.com`, `www.atlantafalcons.com`) before their live formats/announcements can be verified. Unavailable/conflicting sources leave status unknown; no source or roof confirmation was fabricated.

Two frozen probability challengers now have **172 genuine pre-kickoff model-only shadow rows** alongside the 86 existing point pairs. Their numerical runtime, fit cutoffs, source/model hashes and capture times are recorded; no bookmaker odds, EV or recommended selections were invented. Original certified projections and model timestamps are untouched.

The proposed weekly hooks capture further shadows and evaluate only after the existing operational receipt/full-week finality gate. They keep missing boxes separate from real zero outcomes, deduplicate repeated releases, retain all-season evidence and keep the champion. A conservative policy can be evaluated against realised player statistics even where actual roof state remains unknown; conditional scenario-error diagnostics remain separately labelled by roof-evidence quality. Repeated cumulative reviews are not new independent holdouts. Genuine prices/frozen selections follow the existing private journal/settlement process once collection is safely restored. No real outcomes were accessed for this new forward capture, and no real selections were created.

## 5. Exact approval/configuration checklist

1. **Security release evidence or replacement:** resolve the ambiguous original incident as described above. The old halt cannot be bypassed for an account-only request.
2. **After remediation, approve the coordinated quota/collector cutover:** strict halt-only CAS, quiescent old client, separately reviewed v2 migration preserving legacy records, then the three-call/three-object diagnostic. Do not execute full-slate collection until actual event/player/market/price/rule coverage is verified.
3. **Roof sources:** allow the tested official source domains and verify the feeds/explicit statements. This enables further source testing, not automatic assumption of open or closed roofs. PFR is not a proposed bulk scraper or substitute paid dependency.
4. **Research integration only:** review this stacked PR and PR #10 for transport/shadow/source retention; do not enable failed probability challengers. Add the verified-source adapter before future-slate generation and a certified rebuild on a changed roof report. Use the existing private freeze and approved settlement path for genuinely admitted quotes.
5. **Automatic collection requires a separate scheduler amendment:** the proposal is in `ops/odds-research/scheduler-amendment.md`. Source-controlled code approvals must include the new Python/policy/model hashes. A YAML odds-stage change requires a reviewed replacement for the main reusable-workflow pin `8948aa4c41997a4d6c527155d29be0be1a6e6f6c`. No main pin or active workflow changed here. Verify required Actions secret names once; this task cannot list repository secrets (403), and copied no credentials. No weekly manual data entry is proposed after a validated activation.
6. **Rollover/retention:** review the existing 2026-only operational admission/source constants before a new season, retain independent private weekly chains and cumulative aggregates, and implement the provider-termination retention inventory. Details are in `ops/odds-research/season-rollover.md`; no history or scope was silently reset.

The working hosted app passed authenticated verification on 4 December at 18:51 UTC: release `weekly-routine-47318273888-1`, source commit `99bdfdf`, all nine workspaces, 13 fixtures and private storage `READ_AVAILABLE`. The existing verifier wrote only its normal safe receipt on the working research refs; it did not publish a forecast or challenger. The new branch was also locally checked through the actual entrypoint/Cloud runtime. No new hosted deployment is claimed.

**Cost audit:** no new service/account, paid plan, billing exposure, package dependency or hosting was introduced. Public documentation/metadata reads and existing free GitHub verification were used. Authenticated SportsGameOdds calls: **0**. The 81/11 ledger and halt remain unchanged. Production/main, all nine original models, frozen benchmark/release evidence, the selected forecast and active scheduler remain unchanged.
