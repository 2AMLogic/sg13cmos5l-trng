# Free-running frequency spacing of five buffered rings

## Cell and load

Use the three-stage, output-buffered cell proposed in [DR-0002](../../spec/decision-records/DR-0002-ring-cell-and-count.md).
The [sampler baseline](../sampler-aperture/records/20261230-234739-01ce971.md)
bracketed both the rising and falling windows at all three tuples. With its
clock parked, the loaded periods were 641.82, 1145.21 and 401.84 ps (tt, ss, ff).
Each period divided by twice the union aperture was above the proposed 1.5 margin (5.95, 6.90, 5.76). Loaded period jitter was
1.913, 4.331 and 1.008 ps. Each loaded/bare jitter interval included one.

This supports keeping the buffer for the sizing experiment. The baseline
still grades **fail**. At ff, falling-edge setup-plateau clock-to-Q varied
from 159.5 to 208.8 ps (relative spread 0.305, limit 0.1). Bracketing
addresses DR-0002's cell-reconsideration trigger, but the plateau leaves
fast-corner sampling unresolved. Those apertures and load shifts apply to
the baseline size only.

A later [sampler mismatch campaign](../sampler-aperture/records/20261231-045706-684f813.md)
drew the sampler's own local mismatch 20 times per tuple against the same
baseline ring. All 120 searches bracketed a window, and the smallest period
over twice the union aperture was 4.86, 5.56 and 4.67 (tt, ss, ff). It did
not repeat the plateau check, so the baseline's fast-corner failure stands.

Use an unloaded output for every spacing and power measurement, as in
DR-0002's reference. Each ring drives its own output inverter. Measure the
period at that inverter's output and count the inverter's supply current.
The sizing screen covers isolated schematic rings at three fixed PVT tuples.
Sampler timing for the resized rings, mismatch, parasitics and coupling
would require separate measurements.

## Spacing rule fixed before simulation

For each unordered pair use the faster frequency over the slower,
`r = max(T_i,T_j) / min(T_i,T_j)`, where each period is the jitter-energy
bench mean over eight calibrated noise-on trials at the **same** tuple.
Screen every reduced fraction `s = p/q` with `1 ≤ q ≤ p ≤ 5`:
1/1, 5/4, 4/3, 3/2, 5/3, 2/1, 5/2, 3/1, 4/1 and 5/1.
The nearest fraction minimizes the relative detuning `d = abs(r/s - 1)`.
Pass a pair if its smallest `d ≥ 0.020`, using unrounded values. Require
all ten pairs to pass at tt (25 °C, 1.20 V), ss (125 °C, 1.08 V) and
ff (−40 °C, 1.32 V). Two percent is a design guard band for low-order
harmonics, several times the reference single-period relative jitter
(0.24–0.36%). A physical locking range would depend on coupling strength.

## Device dimensions

Only the common gate length of the nMOS and pMOS starves (XMSN, XMSP)
varies, in each of the three delay cells. The initial lengths are 440,
470, 500, 530 and 560 nm. Both starves are 150 nm wide. The switching and
output nMOS devices are 150/150 nm (W/L), and their pMOS counterparts
are 300/150 nm. Each device has one finger and multiplier one.
All widths and lengths are integer multiples of the 5 nm drawing grid
applicable to Activ and GatPoly. [SG13CMOS5L off-grid rule §3.1 at the simulation pin](https://github.com/IHP-GmbH/IHP-Open-PDK/blob/f7bca32694fe3d58be0cc7d9df4b9f5db7161a14/ihp-sg13cmos5l/libs.tech/klayout/tech/drc/rule_decks/geometry/3_1_offgrid.drc#L28-L55)
`sim/tests/test_ring_spacing.py` checks every width and length in the five
netlists against that grid.

The standalone [candidate netlists](../../design/starved-ring/candidates/)
use the same delay-cell subcircuit for noise calibration and oscillation.
Run each size through the [jitter-energy bench](../jitter-energy/testbench/bench.json)
from the repository root on a fleet submit host with its KLT provisioner and
`batch-runner-submit` profile configured.

```bash
scripts/setup-env.sh && source .cache/env.sh
python3 -m sim.harness.jitter_energy --candidate l047-3s-ob \
    --backend batch --max-workers 2 --capacity-wait-s 3600
```

Run the sizes one after another, or start each from its own clean checkout.
A run that starts while another run's evidence bundle is still untracked
records its checkout as dirty, so sizes that run at the same time need one
checkout each. Wait until one checkout has reserved its `corners/<id>` before
starting the next in a later UTC second. The bench combines the start second
and short commit and reserves that ID only within its own checkout. If IDs
collide, preserve the second checkout's `records/<id>.md` and `corners/<id>/`
together under `archive/<id>-<candidate>/` here. Keep both intact and link
the archive before discarding the checkout. Never mix files from the two.

## Measurement status

| Ring | Record | Capacity wait (s) | Status |
|---|---|---|---|
| `l044-3s-ob` | [20270101-181851-5e2deaf](../jitter-energy/records/20270101-181851-5e2deaf.md) | 600 | characterized |
| `l047-3s-ob` | [20270101-214921-dfc68d2](../jitter-energy/records/20270101-214921-dfc68d2.md) | 3600 | characterized |
| `l050-3s-ob` | [20270101-214429-dfc68d2](../jitter-energy/records/20270101-214429-dfc68d2.md) | 3600 | characterized; a repeat of the reference netlist |
| `l053-3s-ob` | [20270101-210953-dfc68d2](../jitter-energy/records/20270101-210953-dfc68d2.md) | 1800 | characterized |
| `l056-3s-ob` | [20270101-214611-dfc68d2](../jitter-energy/records/20270101-214611-dfc68d2.md) | 3600 | characterized |

All five records grade `characterized`: every bench check passes at the
three tuples, with eight noise-on trials per tuple and a noise-off control
beside them. The fleet workers reported IHP-Open-PDK `f7bca326` and
ngspice 47 for every phase. `l050-3s-ob` is the second run of the netlist
behind [DR-0002's reference record](../jitter-energy/records/20261229-041611-b5d4a45.md):
period and energy per cycle agree within 0.02 % at every tuple, while `a`
came out at 15.36 against 16.97 at the typical tuple with overlapping 95 %
intervals, the run-to-run scatter DR-0002 had no repeat run to show.

From 21:09 to 23:22 UTC on 2027-01-01 the fleet admitted 16 of 74 launch
attempts and refused 58 for fleet capacity, a shared budget pinned by
reservations up to 92 hours old. The 1800 s wait ran out twice, for the `cal`
launch of the first `l050-3s-ob` run and the `sense-a` launch of the first
`l047-3s-ob` run; that bench does not resume from a finished phase, so both
sizes were run again with a 3600 s wait. [Issue #16](https://github.com/2AMLogic/sg13cmos5l-trng/issues/16)
lists every job and refusal.

The [first 560 nm run](archive/20270101-210953-dfc68d2-l056-3s-ob/README.md)
shared the ID `20270101-210953-dfc68d2` with the 530 nm run. Its results were
collected later from the same fleet jobs as record
[20270102-002102-6ab8883](../jitter-energy/records/20270102-002102-6ab8883.md).
The screen uses the separate 560 nm repeat listed above. With the first run in
its place, [all 30 pairs also pass](records/20270102-first-l056-run.md).

## Result

[The report](records/20270101-five-sized-rings.md) grades all 30 pairs
**pass**, so the five sizes 440, 470, 500, 530 and 560 nm are the selected
set. Periods span 614.211 to 700.018 ps at tt, 1086.384 to 1250.308 ps at
ss and 388.317 to 438.083 ps at ff. Adjacent sizes stay 2.76 % to 3.92 %
apart at every tuple, and the smallest distance from a screened ratio is
2.763 % (`l053-3s-ob` against `l056-3s-ob` at ff). Most pairs are nearest
1/1; the widest are nearer 5/4.

At 8 MHz the five sizes sum to 59.210, 26.100 and 125.017 µW, which is
7.401, 3.263 and 15.627 pJ per 125 ns sample, against 59.015, 26.005 and
124.693 µW for five copies of the reference ring. The planning `Q` sum is
0.0081719, 0.0072492 and 0.0081400 cycles², which is 1.376, 1.220 and 1.370
times `M × Q_H₀`, against 1.437, 1.158 and 1.412 for the reference array.
Both arrays clear `M × Q_H₀` at every tuple, with the least room at ss.
The planning `H` is 0.5765, 0.5608 and 0.5760 bit per sample (reference
0.5826, 0.5544, 0.5802). These are model-based planning estimates for
isolated rings: the `Q` sum assumes independent white phase increments,
and no coupling, locking or raw-bit entropy was measured.

## Comparing the five sizes with the reference

From the repository root, pass the five record IDs to
`python3 -m sim.harness.ring_spacing 20270101-181851-5e2deaf 20270101-214921-dfc68d2 20270101-214429-dfc68d2 20270101-210953-dfc68d2 20270101-214611-dfc68d2`.
It prints Markdown tables and returns status 1 if any pair fails. The inputs
are the pooled values in each record's `evidence/jitter-energy.json`. The
loader checks the finalized bundle, snapshot digest, candidate and fleet job
IDs. The pair grade uses the exact decimal periods before display rounding.
The report also names each record's netlist hash, checkout, fleet jobs and
capacity wait, and the PDK and ngspice versions the fleet workers reported.
Keep each report under `records/` as it was printed, including a failing one.
Period jitter is the RMS across eight trials of the one-period jitter fitted
to accumulated edge-time variance at spans of 1, 2, 4 and 8 periods.

At 8 MHz the common sample interval is 125 ns. Sum the five measured mean
ring powers and multiply by that interval to get ring energy per sample.
For the reference, count five copies of the [DR-0002 unloaded measurement](../jitter-energy/records/20261229-041611-b5d4a45.md).
Under the DR's independent white phase-increment assumption, compute
`Q = Σ σ₁ᵢ² × 125 ns / Tᵢ³` using seconds throughout. Compare this sum with
`M × Q_H₀ = 1.5 × 0.00396`. Use the same planning estimate for both arrays,
`H_plan = 1 − 4 exp(−4π²Q)/(π² ln 2)`. It gives about 0.415 bit/sample even
at zero jitter, which limits its interpretation to comparing modeled designs.
DR-0002 uses the variance sum as a planning model for the sampled XOR.
Coupled behavior and conditional min-entropy of the raw bits remain unmeasured. [Planning model underlying DR-0002, §2–3](https://github.com/2AMLogic/sg13g2-trng/blob/ef5495feb9416ab2bfa5562f9a6094fd8bbd57d1/spec/decision-records/DR-0001-target-spec.md#2-physical-entropy-model)
