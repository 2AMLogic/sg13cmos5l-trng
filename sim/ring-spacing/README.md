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
(
set -e
scripts/setup-env.sh
source .cache/env.sh
for size in 044 047 050 053 056; do
    python3 -m sim.harness.jitter_energy --candidate "l${size}-3s-ob" \
        --backend batch --max-workers 2 --capacity-wait-s 600
done
)
```

Run the sizes one after another as above, or start each from its own clean
checkout. A run that starts while another run's evidence bundle is still
untracked records its checkout as dirty.

## Measurement status

| Ring | Record | Status |
|---|---|---|
| `l044-3s-ob` | [20270101-181851-5e2deaf](../jitter-energy/records/20270101-181851-5e2deaf.md) | characterized |
| `l047-3s-ob` | none | not measured |
| `l050-3s-ob` | none for this screen | not measured again; DR-0002's reference record is an earlier run of the same netlist |
| `l053-3s-ob` | none | not measured |
| `l056-3s-ob` | none | not measured |

No pair is graded and no size is selected yet. The screen and the 8 MHz
comparison need all five records.

On 2027-01-01 the fleet admitted 5 of 22 launches within the 600 s capacity
wait and refused 17 (`batch_concurrency_cap` or `batch_no_capacity`). Only
the `l044-3s-ob` run got all three phases through. A refusal in a later
phase ends that run, because this bench does not resume from a finished
phase. [Issue #16](https://github.com/2AMLogic/sg13cmos5l-trng/issues/16)
lists every job and refusal.

## Comparing the five sizes with the reference

From the repository root, pass the five resulting record IDs to
`python3 -m sim.harness.ring_spacing ID_044 ID_047 ID_050 ID_053 ID_056`.
It prints Markdown tables and returns status 1 if any pair fails. The inputs
are the pooled values in each record's `evidence/jitter-energy.json`. The
report also names each record's netlist hash, checkout, fleet jobs and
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
