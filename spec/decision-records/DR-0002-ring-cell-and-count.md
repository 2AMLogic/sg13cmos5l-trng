---
dr: DR-0002-ring-cell-and-count
title: Choose the entropy-source ring cell and ring count from jitter measured on the SG13CMOS5L pin
status: proposed
date: 2026-12-29
deciders: Ratification route per CLAUDE.md. Drafted by the Builder agent on issue #3.
supersedes: n/a
superseded_by: n/a
related: "issue #3 (this measurement), #1 (target spec and DR-0001, partially ratified), #2 (PDK connection), #4 (sampler window and load); sg13g2-trng design/starved-ring and DR-0002 at ef5495f"
---

# DR-0002: ring cell `l050-3s-ob`, N = 5

## Status

`proposed`. [DR-0001 §12](DR-0001-target-spec.md#12-ratified-scope) ratifies
only the topology within `ENT-SRC`. The cell, ring count, sizing assumptions
and sample-clock window below remain proposals. Every number below is a
**simulation estimate**. Only silicon can prove entropy.

## Decision

- **Cell:** `l050-3s-ob`, three series-starved stages and an unstarved output
  inverter (`design/starved-ring/candidates/l050-3s-ob.sp`).
- **Ring count:** **N = 5**.
- **Sample rate:** `f_s` = 8.0 MHz raw. The estimated ceiling for five rings,
  `f_s,max`, is 9.3 MHz, set by the slow tuple.
- **Ring power:** 59 µW typical, 26 µW slow, 125 µW fast, for five rings
  without samplers.

The choice is conditional on issue #4 showing that the sampler can use this
cell on this pin (see "Risks").

## Measurements

Pin: IHP-Open-PDK `f7bca326`, ngspice 47. Eight transient-noise trials per
point, one noise-off control, noise calibrated against `.noise`. `a` is the
jitter-energy constant with its 95 % Student-t interval. `E_cycle`, period and
power are per ring.

| Cell | Tuple | `a` [95 %] | `E_cycle` | period | `sigma_1` | power |
|---|---|---|---|---|---|---|
| five-stage | tt, 25 °C, 1.20 V | 11.76 [10.62, 12.89] | 11.300 fJ | 1010.97 ps | 2.092 ps | 11.18 µW |
| five-stage | ss, 125 °C, 1.08 V | 10.53 [8.85, 12.21] | 8.824 fJ | 1789.86 ps | 4.584 ps | 4.93 µW |
| five-stage | ff, −40 °C, 1.32 V | 11.44 [9.62, 13.25] | 14.597 fJ | 643.94 ps | 1.023 ps | 22.67 µW |
| `l050-3s-ob` | tt, 25 °C, 1.20 V | 16.97 [14.52, 19.42] | 7.770 fJ | 658.29 ps | 1.974 ps | 11.80 µW |
| `l050-3s-ob` | ss, 125 °C, 1.08 V | 14.27 [12.63, 15.91] | 6.088 fJ | 1170.54 ps | 4.202 ps | 5.20 µW |
| `l050-3s-ob` | ff, −40 °C, 1.32 V | 17.83 [16.12, 19.54] | 10.326 fJ | 414.05 ps | 0.976 ps | 24.94 µW |

Records (`sim/jitter-energy/records/`):

- `20261229-041714-b5d4a45`, five-stage, all three tuples, `characterized`.
- `20261229-041611-b5d4a45`, `l050-3s-ob`, all three tuples, `characterized`.
- `20261229-031938-7445c66` and `20261229-031942-7445c66` are the first
  grading of the same two runs. They say `fail` although every bench check in
  them passes: the harness counted the eight trials at one PVT point as
  duplicate results. The fix is in `sim/harness/report.py`. The records above
  supersede them by grading the same retained fleet outputs again; nothing was
  simulated again.

The full-band calibration replays used the same pinned models and verified the
decks and included stimulus against the retained inputs. Both cells pass all
six flatness checks across 170 samples per calibration state and operating
point. The largest max/min ratio is 1.395, below the 1.5 limit, and the
replayed target densities match the recorded values at the saved precision.
The regrade supports retaining the proposed cell and ring count.
[Five-stage regrade](../../sim/jitter-energy/regrades/20261229-041714-b5d4a45.json)
· [`l050-3s-ob` regrade](../../sim/jitter-energy/regrades/20261229-041611-b5d4a45.json)

## Sizing

The law and constants are DR-0001's proposed ones: `Q_H0` = 3.96 × 10⁻³
(H = 0.50 bit per raw sample), margin `M` = 1.5, `T_s` = 125 ns (the 8.0 MHz
floor):

```
N = ceil( M · Q_H0 · E_cycle · T0 / (a · k_B · T · T_s) )
```

| Cell | Tuple | rings at mean `a` (unrounded) | over the `a` interval | `f_s,max` at N = 5 |
|---|---|---|---|---|
| five-stage | tt | 12 (11.22) | 11 to 13 | n/a |
| five-stage | ss | 13 (12.97) | 12 to 16 | n/a |
| five-stage | ff | 13 (12.13) | 11 to 15 | n/a |
| `l050-3s-ob` | tt | 4 (3.48) | 4 to 5 | 11.5 MHz |
| `l050-3s-ob` | ss | 5 (4.32) | 4 to 5 | 9.3 MHz |
| `l050-3s-ob` | ff | 4 (3.54) | 4 | 11.3 MHz |

- The five-stage cell needs 13 rings. DR-0001 bounds N at 6, so it cannot be
  used.
- `l050-3s-ob` needs 5 rings at the slow tuple, and 5 also covers the low end
  of every `a` interval. N = 4 would miss the slow tuple.
- The margin at the slow tuple is small: 4.32 rings needed against 5. At the
  low end of the interval it is 4.88.
- Five rings draw 59.0, 26.0 and 124.7 µW. Thirteen five-stage rings would
  draw 145, 64 and 295 µW. DR-0001's 1.0 mW `PWR` row covers the whole block,
  so this is only the ring part of it.
- DR-0001's 40 MHz **stretch** rate is not reachable with five of these rings.
  The floor is.

## Differences from SG13G2

SG13G2 values are from sg13g2-trng at `ef5495f`: record
`20261219-023203-028e888` (five-stage) and `20261228-002950`, `-002948`,
`-002954-843c4a1` (`l050-3s-ob`), on PDK release 0.3.0.

| Cell, tuple | `a`, SG13G2 → here | `E_cycle`, SG13G2 → here | period, SG13G2 → here | rings |
|---|---|---|---|---|
| five-stage, tt | 11.11 → 11.76 (+6 %) | 11.301 → 11.300 fJ | 1011.01 → 1010.97 ps | 12 → 12 |
| five-stage, ss | 11.53 → 10.53 (−9 %) | 8.822 → 8.824 fJ | 1789.72 → 1789.86 ps | 12 → 13 |
| five-stage, ff | 11.23 → 11.44 (+2 %) | 14.597 → 14.597 fJ | 643.98 → 643.94 ps | 13 → 13 |
| `l050-3s-ob`, tt | 13.47 → 16.97 (+26 %) | 7.771 → 7.770 fJ | 658.32 → 658.29 ps | 5 → 4 |
| `l050-3s-ob`, ss | 14.24 → 14.27 (+0.2 %) | 6.089 → 6.088 fJ | 1170.77 → 1170.54 ps | 5 → 5 |
| `l050-3s-ob`, ff | 16.03 → 17.83 (+11 %) | 10.326 → 10.326 fJ | 414.03 → 414.05 ps | 4 → 4 |

- **`E_cycle`, period, power: explained.** They agree to within 0.03 %. The
  model changes after v0.3.0 do not reach these decks. The `mm_ok` default is
  overridden by the cells, which pass `mm_ok` explicitly, and it acts only in
  the `*_mismatch` sections, which the bench does not load. The effect of the
  other changes (a `gauss()` edit and the PSP Verilog-A sources) on these
  quantities is at most the difference seen.
- **Noise target: the same.** The `.noise` calibration target at the typical
  tuple is 6.974 × 10⁻²⁵ A²/Hz on both.
- **`a`: partly unexplained.** `trnoise` takes no seed, so `a` scatters from
  run to run, and five of the six pairs of intervals overlap. The sixth,
  `l050-3s-ob` at typical, does not: [14.52, 19.42] here against
  [12.58, 14.36] on SG13G2. With the deterministic results and
  the noise target equal, run-to-run scatter wider than the eight-trial
  interval is the likely cause, but no repeat run shows it. **Unexplained.**
  It does not set N: the slow tuple does, and there the two agree.

## What the estimates leave out

- The output inverter's own device noise is not modelled. Its swing, period
  and jitter are read at its output.
- Flicker noise is excluded.
- `E_cycle` and ring power are measured with `out` unloaded. The sampler's pin
  adds energy, which raises N. At the slow tuple the margin allows about 16 %
  more `E_cycle · T0 / a` before N = 5 is no longer enough.
- The `Q` sum over XOR-combined rings assumes the rings are independent.
  Coupling and injection locking are not simulated.
- The five rings need deliberately non-integer frequency ratios. Those sizes
  are not designed here.
- The interval on `a` covers trial scatter only, not calibration error.

## Risks and follow-ups

- **Sampler (#4).** On SG13G2 the sampler reached its rails with this cell, but
  its falling-edge window was not bracketed at typical and neither window was
  at the fast tuple. If #4 finds the same here, this choice must be revisited
  by a later record.
- **Not measured here:** the unbuffered three-stage cells. `l050-3s` and
  `l050-3s-puw030` are in the bench as candidates. On SG13G2 they needed 3 to
  4 rings but could not drive the sampler to its rails at every tuple.
- **Repeat runs** of `l050-3s-ob` would show the true scatter of `a`.

## Alternatives

- **Five-stage cell:** rejected, needs 13 rings, above the bound of 6.
- **N = 6:** more margin for the sampler load and the interval, at 20 % more
  ring power and area and at the top of DR-0001's bound. Worth taking if #4
  shows a large pin load.
