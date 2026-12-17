# Research rollover incident — 16 December 2026

The selected Week 14 release was valid historically but entirely past T−60.
Green availability-only scheduler runs did not generate or publish forecasts.
Refresh run 49726070346 stopped on the unchanged 32 MiB source-download guard;
its retained evidence does not identify the offending asset. No guard increase
or broad retry is justified. Subsequent run 49738996487 obtained a valid source
snapshot and built/froze Week 15, but GitHub explicitly cancelled preparation
at the existing 20-minute job deadline, before Cloud certification/publication.

The measured bottleneck was repeated admission ancestry: learning-history
validation expanded 37 receipt checks into 2,059 recursive validations and did
not finish within a bounded 60-second profile. Operation-scoped DAG reuse reduced
the same operation to 2.57 seconds and returned 2,247 scored observations.
Every unique receipt still runs the original immutable validator; policy, clocks,
seals, chronology, sources, captures and all transitive hashes remain checked.
Cache reuse requires unchanged dependency identities; operation completion
rehashes dependencies. Cache contents do not persist between operations.

Availability refresh now rejects a selected slate with no remaining T−60 fixture.
The real hosted verifier also refuses to certify such a slate as current.
Original historical-release admission and historical UI access remain intact.

Recovery resumes only the genuinely frozen, unpublished Week 15 candidate
`weekly-routine-49738996487-1`, retaining its 16 December prediction timestamp,
original source snapshot, nine model hashes and outcome restrictions. Explicit
resume still requires exact replay, the existing 48-hour source limit and every
fixture remaining predecision. No historical forecast is backfilled.

The approved schedule labels December 18–22 as **Week 15**, not Week 16.
Its 16 fixtures comprise 14 with complete projections and two roof-only fixtures.
No Week 15 outcome evaluation is valid before finality/settlement gates open.
Existing immutable Week 14 completed reports are reused, not rewritten.

No main workflow, scheduler pin, production dependency, model or quota changes.
The existing pinned routine workflow checks out operational Python from
`research-serving`, so the preparation fix takes effect without a main commit.
Its persistence step is embedded in the pinned workflow itself and needs the
same operation-scoped validation. The research workflow and CI replay helper
are updated accordingly; activating the embedded persistence fix requires a
separate, one-line main scheduler pin update, pending explicit owner approval.
No main change is made here. The first CI run was superseded to cover this
additional validation path, rather than accept a partial timeout correction.
Existing scheduler windows remain best effort; next refresh is December 17,
10:00 UTC. Bookmaker collection retains its separate budget, T−180/T−60 window,
private storage and settlement-rule gates; stale December 11 quotes cannot be
presented as current prices or used to manufacture eligible priced selections.
