# Free-running frequency spacing of five buffered rings

## Cell and load

Use the three-stage, output-buffered cell proposed in [DR-0002](../../spec/decision-records/DR-0002-ring-cell-and-count.md).
The [sampler baseline](../sampler-aperture/records/20261230-234739-01ce971.md)
bracketed both the rising and falling windows at all three tuples. With its
clock parked, the sampler drove the baseline loaded periods to 641.82, 1145.21
and 401.84 ps (tt, ss, ff). Each period divided by twice the union aperture
was above the proposed 1.5 margin (5.95, 6.90, 5.76). Loaded period jitter was
1.913, 4.331 and 1.008 ps. Each loaded/bare jitter interval included one.

This supports keeping the buffer for the sizing experiment. The baseline
still grades **fail**. At ff, falling-edge setup-plateau clock-to-Q varied
from 159.5 to 208.8 ps (relative spread 0.305, limit 0.1). Bracketing
addresses DR-0002's cell-reconsideration trigger, but the plateau leaves
fast-corner sampling unresolved. Those apertures and load shifts apply to
the baseline size only.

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

The standalone [candidate netlists](../../design/starved-ring/candidates/)
use the same delay-cell subcircuit for noise calibration and oscillation.
Run each size through the [jitter-energy bench](../jitter-energy/testbench/bench.json)
from the repository root:

```bash
scripts/setup-env.sh && source .cache/env.sh
for size in 044 047 050 053 056; do
    python3 -m sim.harness.jitter_energy --candidate "l${size}-3s-ob" \
        --backend batch --max-workers 2 --capacity-wait-s 1800 || break
done
```
