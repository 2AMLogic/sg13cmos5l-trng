# Work Plan

Backlog snapshot from current GitHub label state, maintained by the Guide role.

The generated timestamp dates the snapshot. Check the live GitHub labels for changes since then.

<!-- Maintained automatically by the Guide triage agent. -->

<!-- guide:plan-body:start -->
_Generated: 2026-12-29T13:06:15Z (snapshot; compare against live labels)_
## Operator Attention: Merge-Risk-Hold Pileup

Judge-approved PRs under a hold (`loom:blocked` or `loom:operator`) — a human merge decision, or the prerequisite shown, is missing.

- **#8**: Propose the target specification and DR-0001 (#1) *(held: champion ratification hold)*
- **#13**: Import the sampler cell and aperture bench, and measure its load on the ring (#4) *(held: champion merge-risk hold: human evidence gate)*

## Very Important

`loom:very-important` (one counts per workspace); every stage takes these first.

_None._

## Important

`loom:important`; taken before unlabelled work.

- **#1**: Ratify the draft target specification through EE and market review
- **#3**: Measure ring jitter on this process and choose the ring cell and ring count

## Ready

Human-approved issues (`loom:issue`) ready for implementation — excluding held (`loom:blocked`/`loom:operator`/`loom:frozen`), `loom:building`, and issues with an open linked PR (native admission `OPEN_PR`; listed under Issues with Open PRs).

_None._

## Issues with Open PRs (Not Dispatchable)

`loom:issue` issues an open linked PR already holds — native admission would refuse them (`OPEN_PR`); listed with the PR and its stage, not counted above.

_None._

## In Progress

Issues currently being built (`loom:building`).

- **#1**: Ratify the draft target specification through EE and market review
- **#3**: Measure ring jitter on this process and choose the ring cell and ring count
- **#4**: Measure the sampler window and its load on the ring

## PRs Awaiting Review

PRs waiting on Judge (`loom:review-requested`).

_None._

## Approved (Awaiting Merge)

PRs that passed review (`loom:pr`); unmarked PRs are queued for Champion auto-merge, PRs marked `*(held …)*` are not (the hold decides), and PRs marked `*(draft: not queued)*` are drafts the Champion queue skips.

- **#8**: Propose the target specification and DR-0001 (#1) *(held: champion ratification hold)*
- **#13**: Import the sampler cell and aperture bench, and measure its load on the ring (#4) *(held: champion merge-risk hold: human evidence gate)*

## Proposed

Issues carrying `loom:curated`.

- **#1**: Ratify the draft target specification through EE and market review *(curated)*
- **#3**: Measure ring jitter on this process and choose the ring cell and ring count *(curated)*
- **#4**: Measure the sampler window and its load on the ring *(curated)*

## Proposed (Architect / Hermit)

- **#11**: Remove the unused Loom Node workspace stub *(hermit)*

## Epics

_None._

## Backlog Balance

| Bucket | Count |
|------|-------|
| Operator merge-risk holds | 2 |
| Very important | 0 |
| Important | 2 |
| Ready (`loom:issue`, net of holds/building/open-linked-PRs) | 0 |
| In Progress (`loom:building`) | 3 |
| Held, no other bucket | 0 |
| PRs awaiting review | 0 |
| Approved PRs awaiting merge | 2 |
| Curated | 3 |
| Architect / Hermit proposals | 1 |
| Active epics | 0 |
<!-- guide:plan-body:end -->
