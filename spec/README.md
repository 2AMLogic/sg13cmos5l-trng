# spec

The [row statuses](target-spec.md#row-status) distinguish the five design
decisions ratified by DR-0001 from performance targets, which remain
proposed or open. DR-0002 remains `proposed`.

- [`target-spec.md`](target-spec.md) — the **partially ratified** target
  specification (issue #1). Each of the twelve rows lists its bounds,
  units, test conditions, corners and verification method. Supporting
  sections cover the load model, entropy model, sizing law, health-test
  formulas and budgets. At L = 1076 the imported netlist took 1205
  clocks to deliver the first word. The [TTFV budget](target-spec.md#ttfv-budget)
  excludes pre-enable and settling samples. It projects 1207 clocks for
  the digital core and 1208 with the candidate sampler, eight over budget
  even with zero settling clocks.
  [Open item 9](target-spec.md#open-items) tracks the upstream fix.
  Area remains open. No row is claimed met.
  The digital partition has [synthesis](../flow/records/20261228-214144-2063363/record.md)
  and [routing](../flow/par/records/20261229-021601-6ac3c36/record.md) records
  for provisional parameters. The entropy-source schematic and composed
  layout are pending. CI checks that the README's target table matches the row
  table.
- [`decision-records/DR-0001-target-spec.md`](decision-records/DR-0001-target-spec.md)
  — **RATIFIED** only for the operating box, ring topology, internal
  never-gated raw tap, conditioner function and health-test structure and
  failure policy listed in [§12](decision-records/DR-0001-target-spec.md#12-ratified-scope).
  The sizing and entropy assumptions remain provisional. CI runs the
  reproduction script to check the arithmetic.
- [`decision-records/DR-0002-ring-cell-and-count.md`](decision-records/DR-0002-ring-cell-and-count.md)
  — the proposed ring cell and count (issue #3), with the simulated jitter
  and energy estimates and the sampler follow-up.
- [`tests/`](tests/) — Run `python -m pytest spec/tests` from the repository
  root to check the index links, README table, ratified scope, approval
  procedure and DR-0001 reproduction script.

## Decision records

- One file per record, `decision-records/DR-NNNN-<slug>.md`, numbered from
  `0001`. `NNNN` is the next unused number at merge time; re-check the
  directory immediately before opening a PR and after any rebase.
- `DR-NNNN` is the record's permanent identifier. Cite it from issues and
  from `sim/` evidence records by that id, never by its title.
- Start with `status: proposed`. Push `status: RATIFIED` and the matching
  row statuses in the ratifying PR before requesting review. For partial
  ratification, name the binding parts of each row and mark the rest
  proposed or open. Ratification takes effect when the reviewed head merges.
- Follow the [ratification procedure](../CLAUDE.md) and the specific
  [review instructions for DR-0001](#verifying-dr-0001) below.
- Append-only. A ratified record that is wrong or outdated gets a **new**
  record whose Context says what it revises. Update only the old record's
  status (`superseded by DR-NNNN`) and `superseded_by` pointer.
- A record that changes a spec row or bound needs both the EE review and the
  market review; a process record needs only the EE review. The reviewers
  must be distinct, and neither may have authored the PR or the design.
- No later result relaxes a row to make itself pass. Any bound change
  requires a superseding record that argues it on evidence.

## Verifying DR-0001

The [ruling for #1](https://github.com/2AMLogic/sg13cmos5l-trng/issues/1#issuecomment-8282948780)
assigns approval to the EE and market reviewers. No separate operator
approval is required. The ruling calls the gate `2am/ratification`. Loom
[retired the standalone commit status](../.loom/docs/ratification-lane.md#the-gate)
and reports the gate through `loom-daemon ratification-lane status <PR>`.

Under the [operator-approved posting rules](https://github.com/2AMLogic/loom/issues/17858),
trusted comment markers are the default. This repo uses that default.
Loom posts both reviews under [one fleet identity](../.loom/docs/ratification-lane.md#trust-model).
The [independence rule](../.loom/docs/ratification-lane.md#independence-rule)
applies to the sessions behind those reviews. If per-reviewer Apps are
enabled, follow the configured mode. An App review must come from the
account assigned to that role, cover the current head and remain undismissed.
App-only mode requires such a review for each role.

| Check | Evidence |
|---|---|
| Both roles approved the current head | The report must name the PR head SHA and print `GATE: PASS`. Verify the linked `RATIFY-KEY` approvals for that SHA from `reviewer=ratification-ee` and `reviewer=ratification-market`. Any published `2am/ratification` status on that SHA must be green. |
| Separate non-author sessions reviewed the current head | On the dispatching host, match the SHA and verdict text to each run in `.loom/logs/role-ratification-ee.log` and `.loom/logs/role-ratification-market.log`. Link each review to its `session id:` on the PR. Verify the sessions differ from each other and from all Builder and Doctor sessions identified by the leases on #1 and the PR. |

`GATE: PASS` covers only the first check. A push restarts both checks.
Obtain fresh reviews and link both approvals, markers and session IDs to
the new head SHA before merge. Evidence from an earlier head no longer counts.
