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

## Tests

```bash
python3 -m pytest sim/tests -rs
```

The tests in `test_smoke.py` skip, saying why, without the pinned toolchain; CI
runs the rest.
