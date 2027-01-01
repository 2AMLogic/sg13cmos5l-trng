# sg13cmos5l-trng — agent instructions

Open-source canary block: a true random number generator on the IHP SG13CMOS5L PDK,
designed and verified by AI agents — a **mixed-signal** block.

- **PDK**: IHP SG13CMOS5L (open PDK).
  Digital: cocotb + Icarus, Yosys, OpenROAD. Analog: xschem + ngspice.
  Layout, DRC, and LVS go through klayout-tools (`klt`).
- **Friction protocol (the canary's job)**: every time klayout-tools is
  awkward, missing a capability, or wrong for what you need, file an issue at
  `2AMLogic/klayout-tools` describing the tool gap generically — that tracker is
  scoped to the tool, so keep design-specific detail (spec values, this repo's
  content) out of it and describe the gap, not the design.
- **Verification is the product**: no claim without a testbench. Recorded
  results are append-only evidence; a result is not superseded by deletion, it
  is superseded by a later record that says why.
- Spec changes go through `spec/` with a decision record. Agents do not relax
  the ratified spec to make a result pass.
- **Ratification is a merged PR, and the status line merges with it.**
  Open the record's PR with `status: proposed`. When ready, set
  `status: RATIFIED`. For partial ratification, identify the binding parts
  in the record and row statuses and keep the rest proposed or open.
  Push the status change in the ratifying PR before requesting any review.
  A change to a spec row or bound needs an EE review and a market review; a
  process record (no spec row or bound) needs only the EE review, and a record
  whose classification is unclear gets both. The reviewers must work in separate
  sessions, and neither may have authored the PR or the design. They follow
  centrally pinned instructions and record their reviews against that head.
  For [issue #1](https://github.com/2AMLogic/sg13cmos5l-trng/issues/1#issuecomment-8282948780),
  the EE and market reviewers approve DR-0001 without separate operator
  approval. Other decisions still require operator ratification.
  [Verify the approvals and reviewer independence](spec/README.md#verifying-dr-0001)
  and check that `2am/ratification` is green on the same SHA before merge.
  A new push restarts the applicable reviews and approvals.
  Keep reviewer files out of this repo.

- **A bitstream that looks random proves nothing.** A deterministic ring
  sampled by an unrelated clock passes simple statistics with zero entropy.
  Every entropy claim starts from simulated physical noise, with a noise-off
  control on the same deck, and then a stated model from jitter to min-entropy.
  A plain ngspice transient of this PDK's transistors contains no device noise.
  Call results estimates, and never tune a health-test cutoff to make a run pass.
- **Take the SG13G2 RTL and cells by pinned commit; do not rewrite them.** The
  health tests, conditioner and digital top live in `sg13g2-trng`. Defects are
  fixed there first.

## Harness bootstrap

Take the TRNG half from `2AMLogic/sg13g2-trng`: `sim/harness/` for ring jitter,
calibrated noise sources and the sampler window, and `verification/` for the
cocotb benches and their reference models. Take the process half from
`2AMLogic/sg13cmos5l-stdcells` (`scripts/setup-env.sh`, `sim/pdk.json`), which
sets up the PDK, the OSDI models and ngspice for `sg13_lv` devices. See issue
#2.

<!-- BEGIN LOOM ORCHESTRATION -->
This repository uses [Loom](https://github.com/2AMLogic/loom) for AI-powered development orchestration — see the Loom repository for the full guide (roles, labels, worktrees, configuration). When installed, Loom also writes a locally-substituted copy of that guide to `.loom/CLAUDE.md`.

Work is coordinated through `loom:` labels on issues and pull requests, and the same roles run either under `loom-daemon` or by hand in an attended session — daemon mode is optional. Create the labels once with `.loom/scripts/sync-labels.sh` (an install ships `.github/labels.yml` but does not create the labels on the forge). A pull request ready for review carries `loom:review-requested`; Judge reviews it and applies `loom:pr` (approved) or `loom:changes-requested`; Doctor fixes a `loom:changes-requested` pull request and returns it to `loom:review-requested`. Only a `loom:pr` pull request gets merged, and always via this repo's merge script (`.loom/scripts/merge-pr.sh`) — never a raw forge merge command such as `gh pr merge`. Full state machine: `.loom/docs/label-state-machine.md`.
<!-- END LOOM ORCHESTRATION -->

<!-- BEGIN REPO-SKILLS -->
This repository has [Repo Skills](https://github.com/2AMLogic/repo) v0.31.17 installed —
general repository hygiene and environment commands invoked as `/repo:<command>`. Run
`/repo:help` for the command list, or see `.claude/skills/repo/SKILL.md` for the full
guide. Hygiene commands apply safe, reversible fixes by default and report each
change; run with `--ask` to review first, and `--prune` to allow irreversible
removals. Managed by `install.sh` — edit outside the markers only.
<!-- END REPO-SKILLS -->
