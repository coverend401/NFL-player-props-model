# Research hosting restoration — 3 December 2026

The owner's hosted configuration is `sportsgameodds-free-feasibility` /
`odds_value_research.py`. Both research branches were verified at f007c6a;
changing the branch name alone cannot repair that checkout. `research-serving`
is the automation checkout. The mandate update now atomically fast-forwards
both research branches, so the working hosted branch can remain unchanged.
No setting of the separate production application is changed.

The approved research serving lock already requires certifi 2026.11.20 and
checks all 69 packages. The original training lock remains at 2026.10.23.
Neither dependency lock, original model nor original training release is altered.

## Reproduced startup defect and correction

A genuinely cold process admitting the selected release took 44.30 seconds and
peaked at 1,887,204 KiB. Merely materialising the selection frame did not remove
the peak: nested release validation still reconstructed historical data.

Serving certificate schema 2 therefore materialises the *identical* frame and
fixture table only after original-runtime and Cloud-runtime exact replay agree.
Both existing certification validators still run. Web admission verifies the
same runtime, coordinated pointers, certification status, original proof,
timestamps, complete transitive artifact/source/model/admission/capture hash
bindings and frame/fixture signatures. Any changed dependency invalidates the
certificate. It does not rerun historical reconstruction inside a web worker.
The frozen-model, original training and derived validation contracts are unchanged.

Cold admission of the same 457-row comparison bundle now took 2.56 seconds,
peaking at 209,676 KiB. This establishes and fixes excessive startup resource
consumption; it does not prove the host was OOM-killed. The generic hosted error
has not supplied that evidence, and the research URL is proxy-blocked here.

`RESEARCH_STARTUP` log records now distinguish script import, authentication,
admission and completed rendering. Failures include repository-relative Python
file/line locations and exception class only, never exception text, credentials,
settings, local variables or raw payloads. Admission errors are also safely
classified in the authenticated interface.

## Current-week preparation

Existing settlement gates admitted final Week 12 results on 3 December. Missing
player observations remain missing, not zero. Champion retained; no new method
or original model was fitted. Week 13 source and fixture evidence were refreshed.
`weekly-week13-restore-20261203` contains 735 rows: 649 complete forecasts and
86 labelled roof scenarios over 14 fixtures. DET–ATL and PHI–ARI remain roof-only;
24 pipeline picks and 24 Top 2 rows cover the 12 complete fixtures. Enhanced
serving ranking and availability filtering remain the existing methods.

Both workflows passed on 7fa26f65091e8c4512c436bb68a6d7914897dcbd.
The standing-authority publication function then selected the genuine certified
Week 13 profile in forecast-only mode. Availability filtering withholds three
players (nine forecast rows); the existing enhanced ranking supplies 12 model-only
Top Picks and 24 Top 2 selections. No Week 13 outcomes were admitted. Historical releases, captures and rollback
branch `rollback/research-before-startup-20261203` are preserved.

## Hosted acceptance and automation

The fix is pushed to both research branches, so the existing deployment can
receive it without a settings change. Reload **only the research app** and sign
in. Confirm the displayed selected release, current Week 13 fixtures and both
selection workspaces. Do not change the production app or send credentials.

Do not assume Community Cloud's ordinary settings dialog offers a branch editor:
the official app-settings documentation describes URL, sharing and secrets, not
a deployment-source change. Branch migration remains a separate owner-controlled
cutover; do not delete/recreate the working deployment just to rename its branch.
Before scheduling is activated, both research refs must be equal and their
non-force atomic update must pass. The mandate update implements this; merely
creating `research-serving` would not change Cloud's saved configuration.

The default-branch scheduler PR #9 remains unmerged: its previously required
production preflight was blocked by production's separate certifi mismatch.
No schedule is claimed active. Private selection storage is also not configured;
forecast-only operation does not claim durable quoted selections or betting ROI.

No bookmaker calls, quota changes, new accounts, paid resources, production
changes or main merges were made. Hosted acceptance remains an owner check,
not something established by local tests or green CI.
