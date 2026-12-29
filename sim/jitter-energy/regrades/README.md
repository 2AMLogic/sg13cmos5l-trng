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
therefore from the same commit. This rests on the build script and the
reported install digest; the reports carry no per-file model hashes.

## Band flatness

The recorded `*_band_is_white` checks used only the displayed frequencies.
**Not yet regraded over the full band**: the raw spectra were not retained and
the fleet refused or had not completed the calibration reruns (2026-12-29).
When it has capacity, run from a set-up checkout:

```
python3 -m sim.harness.regrade 20261229-041611-b5d4a45
python3 -m sim.harness.regrade 20261229-041714-b5d4a45
```

It reruns the 12 calibration decks of a record as one fleet request, checks
them byte for byte against the retained decks and writes
`regrades/<record-id>.json`.
