# Work Plan

Backlog snapshot from current GitHub label state, maintained by the Guide role.

The generated timestamp dates the snapshot. Check the live GitHub labels for changes since then.

<!-- Maintained automatically by the Guide triage agent. -->

<!-- guide:plan-body:start -->
_Generated: 2026-12-31T06:14:20Z (snapshot; compare against live labels)_
## Operator Attention: Merge-Risk-Hold Pileup

Judge-approved PRs under a hold (`loom:blocked` or `loom:operator`) — a human merge decision, or the prerequisite shown, is missing.

_None._

## Very Important

`loom:very-important` (one counts per workspace); every stage takes these first.

_None._

## Important

`loom:important`; taken before unlabelled work.

- **#1**: Ratify the draft target specification through EE and market review *(held)*
- **#16**: Size the five rings so their frequencies do not lock together *(held)*
- **#26**: Sampler mismatch search limit excludes up-direction windows

## Ready

Human-approved issues (`loom:issue`) ready for implementation — excluding held (`loom:blocked`/`loom:operator`/`loom:frozen`), `loom:building`, and issues with an open linked PR (native admission `OPEN_PR`; listed under Issues with Open PRs).

_None._

## Issues with Open PRs (Not Dispatchable)

`loom:issue` issues an open linked PR already holds — native admission would refuse them (`OPEN_PR`); listed with the PR and its stage, not counted above.

_None._

## In Progress

Issues currently being built (`loom:building`).

- **#26**: Sampler mismatch search limit excludes up-direction windows

## PRs Awaiting Review

PRs waiting on Judge (`loom:review-requested`).

_None._

## Approved (Awaiting Merge)

PRs that passed review (`loom:pr`); unmarked PRs are queued for Champion auto-merge, PRs marked `*(held …)*` are not (the hold decides), and PRs marked `*(draft: not queued)*` are drafts the Champion queue skips.

_None._

## Proposed

Issues carrying `loom:curated`.

- **#1**: Ratify the draft target specification through EE and market review *(curated)* *(held)*
- **#16**: Size the five rings so their frequencies do not lock together *(curated)* *(held)*
- **#26**: Sampler mismatch search limit excludes up-direction windows *(curated)*

## Proposed (Architect / Hermit)

- **#11**: Remove the unused Loom Node workspace stub *(hermit)* *(held)*
- **#22**: Remove three uncalled functions from the imported sim harness *(hermit)* *(held)*
- **#23**: Share sampler run setup across baseline and mismatch modes *(hermit)* *(held)*

## Epics

_None._

## Backlog Balance

| Bucket | Count |
|------|-------|
| Operator merge-risk holds | 0 |
| Very important | 0 |
| Important | 3 |
| Ready (`loom:issue`, net of holds/building/open-linked-PRs) | 0 |
| In Progress (`loom:building`) | 1 |
| Held, no other bucket | 0 |
| PRs awaiting review | 0 |
| Approved PRs awaiting merge | 0 |
| Curated | 3 |
| Architect / Hermit proposals | 3 |
| Active epics | 0 |
<!-- guide:plan-body:end -->
