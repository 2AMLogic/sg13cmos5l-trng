# spec

The [row statuses](target-spec.md#row-status) distinguish the five design
decisions ratified by DR-0001 from performance targets, which remain
proposed or open. DR-0002 remains `proposed`.

- [`target-spec.md`](target-spec.md) — the **partially ratified** target
  specification (issue #1). Each of the twelve rows lists its bounds,
  units, test conditions, corners and verification method. Supporting
  sections cover the load model, entropy model, sizing law, health-test
  formulas and budgets. At the provisional qualification length the
  inherited digital partition exceeds the time-to-first-word target by
  five clocks. Area remains open. No row is claimed met.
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
- [`tests/`](tests/) — `test_spec_tables.py`: the README table is the
  spec's row table, row statuses agree with the record's status, external
  raw access stays proposed in §12, the row status and the port table, each
  DR-0001 approval check asks for evidence on the current head, the index
  links to the spec and both decisions, and the DR-0001 script runs clean.
  `python -m pytest spec/tests` from the repository root.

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
calls the approval gate `2am/ratification`. The EE and market reviewer Apps
approve this decision without a separate operator approval. Loom
[retired the standalone commit status](../.loom/docs/ratification-lane.md#the-gate)
and reports the gate through `loom-daemon ratification-lane status <PR>`.

Loom opens the PR and posts both reviews under
[one fleet identity](../.loom/docs/ratification-lane.md#trust-model). The
comment author therefore cannot show that the reviewers are distinct or that
neither authored the PR. Before merge, check each point on its own evidence:

| Check | Evidence |
|---|---|
| Both roles approved the current head | The report's reviewed SHA is the PR head and it prints `GATE: PASS`. The two linked comments carry `RATIFY-KEY` markers for that SHA, one with `reviewer=ratification-ee` and one with `reviewer=ratification-market`. Any published `2am/ratification` status on that SHA is green. |
| The reviews came from separate, non-author sessions | Loom's [independence rule](../.loom/docs/ratification-lane.md#independence-rule) requires this, but the markers do not name a session. Link the session ID of each review of the current head from the dispatching host's records. The two must differ from each other and from every Builder and Doctor session in the lease comments on #1 and the PR. |
| The reviewers are distinct Apps, as #1 words it | **Open.** The installed lane has no App per reviewer, so neither the gate nor the markers can show this. Link approvals of the current head posted by two different App accounts, or an operator statement on #1 that separate reviewer sessions under the fleet identity satisfy the ruling. |

`GATE: PASS` closes only the first check. A new push requires both reviews
again and restarts all three checks. Every approval, marker and session
record used as evidence must name the new head SHA, and one that names an
earlier head no longer counts. Only an operator statement on #1 about
reviewer identity carries over, because it does not approve a head.
