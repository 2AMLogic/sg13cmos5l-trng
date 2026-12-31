# spec

The target specification (issue #1) and its decision records. Each record
carries its own status. Both records below are `proposed`.

- [`target-spec.md`](target-spec.md) — the **proposed** target specification
  (issue #1): twelve rows, one per README parameter, each with its minimum,
  typical and maximum, units, test condition, load, corners and verification
  method; the external boundary and load model; the PVT and statistical
  corner matrix; the physical entropy model and sizing law; the health-test
  formulas with the assumptions every cutoff traces to; the time-to-first-word
  budget (which finds the draft bound missed by five clocks at the provisional
  qualification length); and the area budgets. No row is met. The imported
  digital partition has [synthesis](../flow/records/20261228-214144-2063363/record.md)
  and [routing](../flow/par/records/20261229-021601-6ac3c36/record.md) records
  for provisional parameters. The entropy-source schematic and composed
  layout are pending. CI checks that the README's target table matches the row
  table.
- [`decision-records/DR-0001-target-spec.md`](decision-records/DR-0001-target-spec.md)
  — the first decision record (`proposed`): the basis for N, the raw entropy
  assumption and the per-ring liveness assumption behind every health-test
  cutoff, the entropy-source topology, the conditioner, the PDK device and
  metal choices at the pinned commit, the corner matrix, and what carries
  over from the SG13G2 sibling and what waits on measurement here. Its
  reproduction script recomputes every derived number; CI runs it.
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
- Status: `proposed` (drafted, not binding), `ratified` (binding),
  `superseded by DR-NNNN`. Ratification is a merged PR: a record opens with
  `Status: proposed`; when ready, the status is changed to `RATIFIED` — or
  only the ratified rows are marked, for a partial ratification — in the
  ratifying PR before any review is requested, and the independent EE and
  market reviews plus the operator's ratification attach to that head.
- Append-only. A ratified record that is wrong or outdated gets a **new**
  record whose Context says what it revises; the old one is never rewritten
  beyond its status and `superseded_by` pointer.
- A record that changes a spec row or bound needs both the EE review and the
  market review; a process record needs only the EE review. The reviewers
  must be distinct, and neither may have authored the PR or the design.
- No later result relaxes a ratified row to make itself pass. A row that
  cannot be met moves by a superseding record that argues it on evidence.
