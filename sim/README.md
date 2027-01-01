# sim

Testbenches and PVT corner results (ngspice). `harness/` is the runner (see
[harness/README.md](harness/README.md)).

## Setup

```bash
scripts/setup-env.sh && source .cache/env.sh
```

This installs `ihp-sg13cmos5l/` and `ihp-sg13g2/` from the one IHP-Open-PDK
commit pinned in [pdk.json](pdk.json) into `pdks/ihp-open-pdk/`, uses the
ngspice on `PATH` if it is 44 or later (else builds ngspice 47 in `.cache/`),
and compiles the six OSDI models from that tree with a pinned `openvaf-r`
(linux x86-64). `TRNG_PDK_ROOT=<dir>` shares one install between checkouts.

`PDK_ROOT`, if set, wins over `pdks/`. A recorded run is refused when the
resolved install is not at the pinned commit in **both** trees
([toolchain.json](toolchain.json)); for example a PDK store whose
`ihp-sg13g2` is release 0.3.0.

## Smoke run

```bash
python3 -m sim.harness.cli run sim/ring-smoke --subset-reason "<why>"
python3 -m sim.harness.cli control sim/ring-smoke   # wrong section names must fail
```

`ring-smoke` is one point (`tt`, 27 °C, 1.2 V) of a 5-stage `sg13_lv` ring. It
shows the PDK is connected. It supports no entropy, jitter or specification
claim.

Corner grids go through `klt sim` (the Spot batch fleet), not through many local
ngspice jobs. The harness runs ngspice locally, so use it here for single points.

## Jitter and energy (issue #3)

```bash
python3 -m sim.harness.jitter_energy --candidate l050-3s-ob --tuples nominal
```

`--candidate` names a cell of `jitter-energy/testbench/bench.json`. Each phase
of two or more decks goes to the batch fleet as one `klt sim` request; one
record per run is written under `jitter-energy/records/`. All results are
**estimates** from simulation with calibrated noise.

The [five-ring spacing screen](ring-spacing/README.md) uses the same bench
to compare buffered ring sizes at the three operating points.

## Sampler aperture and its load

```bash
python3 -m sim.harness.sampler_aperture                     # the bench, recorded
python3 -m sim.harness.sampler_aperture --no-write --skip-jitter --tuples nominal  # explore
```

`sampler-aperture` is imported from sg13g2-trng `sim/sampler-aperture/` at the
commit `design/sampler/README.md` records, bound to this repo's PDK pin. It
drives the candidate sampler cell ([`design/sampler/`](../design/sampler/README.md))
from the buffered three-stage ring ([DR-0002](../spec/decision-records/DR-0002-ring-cell-and-count.md))
and records, at the three tuples of `jitter-energy`:

- the paired setup and hold window for a rising and a falling data edge, as
  `t_data - t_clk` at the clock pin (10-90 % slew 1 ns, the slowest edge
  sg13g2-trng's boundary allows); a tuple or direction the sweep does not
  bracket is recorded as **not resolved**, never as zero;
- the ring's period bare and with the sampler attached, the loaded output
  slews, the cell's data-pin load, its tracking and static power and the
  energy of one sampling pulse;
- the ring's period jitter bare and loaded, with the `jitter-energy` bench's
  calibrated noise sources on (`jitter.trials` fresh runs and a noise-off
  control each), so the change the sampler's load makes to the jitter is
  measured on the same decks;
- that the offset sweep stays inside half the loaded ring's period
  (`sweep_inside_half_period`) and above the neighbouring opposite edge as
  the sampler sees it (`sweep_clear_of_neighbouring_edge_<dir>`): the latch
  closes some delay past the clock pin's crossing, so probes near `-T_0 / 2`
  are decided by the next edge, which is why the grid ends at -100 ps. The
  check estimates that delay as the first clean hold `h`; this is a screen, not
  a proof, and an unbracketed window is still reported as not resolved.

Recorded baseline:
[20261230-234739-01ce971](sampler-aperture/records/20261230-234739-01ce971.md),
status **`fail`** (`plateau_delay_stable_down` at `fast_cold_high`; the other
checks pass and every window is bracketed). Circuit characterization only.

The mismatch mode (`--mismatch`, sg13g2-trng issue #68) is configured in
`bench.json`'s `mismatch` section: 20 seeded draws per tuple (seed 68000 + k)
of the sampler's 28 devices under the corner's `mos_*_mismatch` section, the
ring held nominal, each window found by a bracketing search that starts at the
baseline record's windows.

```bash
python3 -m sim.harness.sampler_aperture --mismatch --backend batch \
    --timeout-s 120 --max-units-per-job 28 --max-concurrent-jobs 6 \
    --max-workers 2 --capacity-wait-s 1800
```

The fleet refuses a job whose decks' timeouts sum past its one-hour ceiling,
so the default 900 s deck timeout does not fit 28 decks to a job.

Recorded campaign:
[20261231-045706-684f813](sampler-aperture/records/20261231-045706-684f813.md),
status **`characterized`**: all 120 draw searches resolved and none reached
the search limit
([per tuple and direction](../design/sampler/README.md#what-the-bench-measures)).
Circuit characterization only. It supersedes
[20261231-020643-21a605d](sampler-aperture/records/20261231-020643-21a605d.md),
status **`fail`**, whose symmetric search range cut off 29 `up` searches.
The limit is now set on each side of the sampler's delay.

Multi-deck phases go to the fleet as `klt sim` requests; pass
`--max-workers 2` and let `--capacity-wait-s` (600 s by default) wait out a
capacity refusal. The tests that need neither ngspice nor the PDK are in
`test_sampler_aperture.py` and `test_sampler_mismatch.py`.

## Tests

```bash
python3 -m pytest sim/tests -rs
```

The tests in `test_smoke.py` skip, saying why, without the pinned toolchain; CI
runs the rest.
