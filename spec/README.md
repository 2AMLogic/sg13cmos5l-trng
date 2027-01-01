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
  — **RATIFIED** only for the operating box, ring topology, never-gated
  raw tap, conditioner function and health-test structure and failure
  policy listed in [§12](decision-records/DR-0001-target-spec.md#12-ratified-scope).
  The sizing and entropy assumptions remain provisional. CI runs the
  reproduction script to check the arithmetic.
- [`decision-records/DR-0002-ring-cell-and-count.md`](decision-records/DR-0002-ring-cell-and-count.md)
  — the proposed ring cell and count (issue #3), with the simulated jitter
  and energy estimates and the sampler follow-up.
- [`tests/`](tests/) — `test_spec_tables.py`: the README table is the
  spec's row table, row statuses agree with the record's status, the index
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

Before merge, match the report's reviewed SHA to the current PR head.
Open both linked reviews and verify that two distinct Apps approved that
SHA and neither authored the PR or the design. Require a green gate
(`GATE: PASS`) and check that any published `2am/ratification` status
on that SHA is green too. A new push requires both reviews again.
