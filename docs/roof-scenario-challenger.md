# Roof-scenario challenger — 4 December 2026

**Decision: retain the current roof restriction for priced selections.** This branch is research-only; it does not activate the challenger, alter the active scheduler, change the serving release or modify production. Increased coverage is not evidence of improved prediction.

## Evidence and measurable impact

- 48,926 historical player-market games, 1,087 fixtures, 2022–2025; all nine markets. Outcomes were physically filtered before parquet materialisation. No 2026 outcome file was opened for this historical analysis.
- 7,581 observations had an observed open/closed label at a venue established as retractable using earlier seasons only: 6,687 closed and 894 open. Labels are retrospective, not verified T−60 announcements. Open/closed samples are confounded by venue, weather and team; they do not identify a causal roof effect.
- Replayed annual point models were trained strictly before their evaluation years. Rebuilt actual-roof forecasts matched the existing chronological baseline exactly (maximum absolute difference 0).
- Residual-distribution fitting, calibration and evaluation occupy disjoint annual periods. Calibration uses only the immediately preceding season, with residual laws fitted on still-earlier OOF seasons. Four receiving-yard/reception evaluation cells were feasible in 2024–2025: 2,233 player-market games. Seven markets had insufficient earlier open-roof residual data; no fallback was silently substituted.
- Observed-condition Brier score 0.2099 and log loss 0.6097 (aggregate calibration gap 1.88 percentage points). These are exploratory hypothetical-threshold diagnostics, not sportsbook results or improvement against an abstaining baseline. Stratified season/roof/market diagnostics and interval coverage/width are in report.json.
- **Zero robust selections passed.** The largest minimum of the two scenario calibration-cell samples was 21 against the fixed requirement of 100 player-games and eight weeks. No threshold was relaxed. Top Picks coverage gain: 0; Top 2 coverage gain: 0. Weekly consistency, selected-leg reliability and accumulator success cannot be estimated from an empty selected pool. The existing restriction has no hit-rate denominator; treating abstention as a zero hit rate would be misleading.
- **Important source limitation:** the retained retractable-venue cohort has explicit open labels only in 2022 (417 rows) and 2023 (477); all retained 2024–2025 labels are closed. Consequently, all 2,233 probability-evaluation observations are closed-roof, and 2025 has no preceding-year open-roof calibration observations. This cannot validate open-roof reliability. It does not establish that every real roof was closed; no absent open status was inferred.
- Historical data were previously inspected; this is not a new untouched final test. Current research method selection was reused, not independently rediscovered. Genuine historical quotes, prices and dated roof announcements are absent. No ROI, bookmaker hit rate or historical ticket claim is made.

## Current certified slate sensitivity

Both labels were recovered through the unchanged frozen inference builder, not guessed from sorted endpoints. All 86 rows across DET–ATL and PHI–ARI exactly reproduce their certified low/high values. Model hashes were verified before and after replay. **81/86 enhanced projections are identical across roof states.** Existing enhanced point methods have no roof input; their forecasts were actually replayed, not adjusted by an invented roof multiplier.

| Market | Rows | Original mean roof range | Original maximum | Enhanced maximum |
|---|---:|---:|---:|---:|
| Completions | 3 | 0.000 | 0.000 | 0.000 |
| Passing Attempts | 3 | 0.000 | 0.000 | 0.000 |
| Passing Yards | 3 | 0.000 | 0.000 | 0.000 |
| QB Rushing Attempts | 3 | 0.067 | 0.100 | 0.100 |
| QB Rushing Yards | 3 | 0.100 | 0.100 | 0.100 |
| Receiving Yards | 26 | 1.623 | 1.700 | 0.000 |
| Receptions | 27 | 0.085 | 0.100 | 0.000 |
| Rushing Attempts | 9 | 0.033 | 0.100 | 0.000 |
| Rushing Yards | 9 | 0.656 | 0.700 | 0.000 |

The largest original sensitivity is 1.7 receiving yards (including DeVonta Smith and Sam LaPorta). Small/invariant point differences justify further investigation of the blanket rule, but do not establish conditional probability calibration or pregame availability. No new genuine quotes were obtained, no scenario probabilities were fabricated for the current slate, and no player was newly admitted to pricing.

## Implemented rule

`roof_research.engine` prices the **same player, fixture, market, direction, threshold, price, bookmaker and observation timestamp** through the unchanged quote and selection engine separately for each labelled scenario. It retains participation/availability controls, genuine quote admission, freshness, T−60, positive noninteger lines, supported probability domains and the existing WATCH criteria. Unsupported integer-line pushes remain excluded.

Both scenarios also require 100 calibration player-games, eight weeks, calibration gap ≤5 points, relative 90% interval width ≤3 and probability disagreement ≤5 points. The conservative probability is the minimum of both model probabilities, both one-sided 97.5% Wilson lower bounds and both game-cluster bootstrap lower bounds (500 resamples, fixed seed). Calibration cells use one deterministic, pregame-derived **hypothetical** threshold per player-market game, not three correlated thresholds counted as independent observations. Genuine prices are required for EV. No averaging creates an eligible selection. The lower bound is not a complete model, selected-subset or joint-ticket uncertainty guarantee.

The original protocol was saved before historical evaluation. The game-cluster safeguard was added after the initial zero-eligibility diagnostic; its amendment is explicit in protocol.json and initial_protocol.json. Numerical eligibility thresholds were not retuned. This is retrospective research, not an untouched preregistered trial.

## Weekly learning and private journal

On this branch, the existing routine prepare stage captures both labelled scenario points in immutable hashed `roof_shadows` bundles before T−60. Original forecasts and journal records remain unchanged. Late captures fail closed; optional shadow failure is reported and cannot interrupt the champion publication.

After the existing full-week finality/admission gate, the routine settlement hook reconciles scored outcomes, preserving observed zeros and missing boxes separately. It retains retrospective eventual roof labels as such, reports scenario sensitivity and observed-condition errors by market, team and player, and accumulates evidence across cycles. Only the observed roof condition is scored as factual; the other scenario is not a second observed outcome. Duplicate releases are not treated as independent player-game evidence.

A fixed half-sensitivity shrinkage challenger is also tested automatically as a paired, game-cluster diagnostic (Holm across markets; ≥2% MAE gain, ≥100 rows, ≥8 weeks, positive paired lower bound required). Historical gains were negligible: passing attempts +0.0239%, passing yards +0.0176%, QB rushing attempts −0.1936%, QB rushing yards −0.2712%, other markets 0%. **No market passed.** Repeated cumulative monitoring is explicitly not a new independent holdout and cannot authorise promotion.

The private journal overlay reuses existing conditional writes and hash chains; empty/unrelated journals are passed through unchanged, with no extra reads or synthetic freeze/settlement entries. Genuine future roof selections must carry both scenario forecasts and the conservative decision, plus an owner-approved activation receipt. Actual quoted selection monitoring remains private. No private repository was accessed or changed by this experiment.

Dated roof confirmation overlays support source/evidence/retrieval/availability timestamps and automatic reassessment during the existing availability job. Confirmation received after T−60 is settlement-only and cannot backdate selections. **The current injury endpoint supplies no roof reports.** Therefore no automatic roof confirmation is invented: without trustworthy ingested reports the state remains unconfirmed. Initial integration is shadow-only, and current fixtures still require separate conditional-calibration evidence before scenario-robust pricing can be promoted.

## Application, activation and rollback

The embeddable Streamlit panel distinguishes confirmed reports, robust shadow candidates and restricted/unconfirmed scenarios; it shows both labelled forecasts and scenario probabilities only when supplied by validated pricing. It is tested locally but deliberately not inserted into the certified live UI or hosted separately. Model-only forecasts stay distinct from genuinely priced propositions.

This branch must not be merged into main or pushed over the working research branches without approval. Current selected release `weekly-routine-47318273888-1`, its runtime certificates and all nine original models remain unchanged.

The main scheduler currently pins reusable workflow SHA `8948aa4c41997a4d6c527155d29be0be1a6e6f6c`, which checks out `research-serving`. Its persistence step already includes new `weekly_learning_state` namespaces. **No scheduler-file change is technically required for these Python hooks** once approved code is integrated into the research-serving branch. Any pin replacement is a separate owner-approved one-line main change; none was made here. New Python/policy files are included in the approved-code fingerprint, so old code approval cannot authorise the challenger implicitly. UI activation would require legitimate serving recertification. Neither action is approved by this study.

Rollback is to keep the current research refs and selected pointer (which this branch never changed). After a future approved shadow integration, reverting these hooks and returning to the prior approved code disables new roof shadow collection without deleting cumulative immutable evidence or altering frozen selections.

## Reproduction

Use the existing pinned Python 3.14/PyArrow 24 training environment (original certifi version for original release resolution). No fitting of the nine champion models occurs. `python -m roof_research.experiment --verify` replays the immutable historical study and compares points and decisions exactly. `roof_research.replay.replay(directory, profile)` produces labelled current-state pairs through the existing frozen models. No network calls are made by either command. Research artefact hashes and model/source provenance are retained with the experiment.

£0 incremental services and £0 ongoing service cost were introduced. No API/provider requests, quota changes, new accounts, dependencies or scheduled workloads were activated. Existing GitHub/Streamlit free-tier limits still apply to any future approved execution.
