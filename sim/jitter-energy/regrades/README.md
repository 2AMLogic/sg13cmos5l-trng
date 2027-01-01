# Addenda to retained records (PR #12 review)

The records are append-only and are not edited. These notes qualify
`20261229-041611-b5d4a45` and `20261229-041714-b5d4a45`.

## Edge digests

The `edges_sha256` values in those records were taken from unrounded edge
times, and the files hold rounded ones: 9 of 48 cannot be reproduced from
the bundle. `edge-digests.sha256` digests the committed files themselves
(`sha256sum -c sim/jitter-energy/regrades/edge-digests.sha256`, from the
repository root). All 48 are distinct within their record. These digests
fix the files as committed; they do not prove the recorded digests.
Records written from now on hash the file itself.

## Worker models

All six fleet reports name variant `ihp-sg13cmos5l`, PDK revision
`f7bca32694fe3d58be0cc7d9df4b9f5db7161a14` and install sha256
`2be84a2b05f0cdea1a2e517268118604f5c231a84fbd8190b805e76201a9ebd7`. That is the
artifact 2AMLogic/2am pinned for this PDK (commit `f0e8d4cd6`), built by
`infra/aws/build-ihp-pdk-artifact.py` from the tarball `sim/pdk.json` pins,
with every link into `ihp-sg13g2` replaced by a copy. The sibling models are
therefore from the same commit. All six reports identify the executed models
with `stamp_scope: executed` and `models_staged: false`. The harness now
requires both fields before accepting the install digest.

## Band flatness

The new grades use all 170 samples in the 100 MHz to 5 GHz band for each
pull-up and pull-down calibration. Both cells pass all six checks at the
original max/min limit of 1.5.

| Cell | Full-band results |
|---|---|
| `l050-3s-ob` | [20261229-041611-b5d4a45.json](20261229-041611-b5d4a45.json) |
| Five-stage | [20261229-041714-b5d4a45.json](20261229-041714-b5d4a45.json) |

The regrade reads the manifest digest from the record. It loads
`testbench/bench-<sha256>.json` when present and otherwise uses
`testbench/bench.json`. Before changing the bench, keep the exact previous
bytes beside it under that digest if a retained record uses them. Both
DR-0002 records use the [pre-sizing manifest](../testbench/bench-e35ec573fe07a1f999e90cd77b0710d03736ef8674194697293c9df41eeec9c6.json).

The regrade checks the manifest hash against the record, each deck against the
retained deck and the original fleet report, and the included `frozen/cell.sp`
against the retained fragment. It performs these checks before submitting the
decks. At each operating point the rerun target density must agree with the
recorded target to within 0.1% of the recorded value. This tolerance covers
numerical differences in the deterministic calibration and is independent of
the bench's tolerance for transient noise injection. All six target densities
matched at the saved precision.

The calibration reruns used the repository's pinned CMOS5L and SG13G2 model
trees and ngspice 47 via `klt sim --backend local`, with one process at a time.
Each JSON contains the input hashes, PDK provenance and per-state results.
The original transient measurements remain in their respective records.

Run a new addendum with `python3 -m sim.harness.regrade <record-id>`. The
default backend is batch. Supply `--backend local` to use the pinned local
installation. To replay an existing addendum from a checkout with the tools
set up, call `sim.harness.regrade.regrade(record_id, backend="local")` from
Python and inspect the returned result.
