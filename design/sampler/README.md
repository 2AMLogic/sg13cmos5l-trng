# Sampler cell (imported)

[` sampler.sp`](sampler.sp) and this description are taken from
[`2AMLogic/sg13g2-trng` `design/sampler/`](https://github.com/2AMLogic/sg13g2-trng/tree/ef5495feb9416ab2bfa5562f9a6094fd8bbd57d1/design/sampler)
at commit `ef5495feb9416ab2bfa5562f9a6094fd8bbd57d1` (issue #4); the netlist is
unchanged. Defects are fixed there first. The text below keeps that repo's
issue and record numbers. Its `DR-0001` was the starting point for this
repo's [target specification](../../spec/target-spec.md) (issue #1).

Candidate per-ring sampler for the XOR-combined starved-ring array,
committed as a hand-written SPICE netlist so the paired setup/hold aperture
bench ([`sim/sampler-aperture/`](../../sim/sampler-aperture/)) has a cell to
measure on this process. It is a **characterization target, not a ratified
design**: no xschem schematic, no layout and no spec row stands behind it.

What this repo adds to the bench (issue #4): the ring it drives is this
repo's buffered three-stage candidate (`design/starved-ring/candidates/l050-3s-ob.sp`,
the cell [DR-0002](../../spec/decision-records/DR-0002-ring-cell-and-count.md)
proposes), the offset sweep is checked against half the ring's period and
against the neighbouring edge as the sampler sees it, and a jitter phase
measures the ring's period jitter bare and with the sampler attached. The
records are under `sim/sampler-aperture/records/` of sg13g2-trng; the bench accepts nothing.

The netlist defines one subcircuit, `sampler d clk q vdd PARAMS:
mm_ok=1`: a transmission-gate master-slave D flip-flop with its own data
input buffer, clock input buffer and output buffer, 28 `sg13_lv` devices, the
only device family [`DR-0001` §9](https://github.com/2AMLogic/sg13g2-trng/blob/ef5495feb9416ab2bfa5562f9a6094fd8bbd57d1/spec/decision-records/DR-0001-target-spec.md)
allows. One raw sample is taken per rising edge of `clk`; `q` is the sampled
bit. `mm_ok` (default 1, the PDK's own) reaches every device: under a
`*_mismatch` model section 1 lets each device draw its local-mismatch values
and 0 holds them at nominal, which is how the bench's mismatch mode
([below](#what-the-bench-measures)) draws this cell and not the ring.

## Why a custom cell, and why this one

- **The spec asks for one.** The sizing law's second constraint,
  `T₀ ≥ 2 · A_s · margin`, takes `A_s` from "the chosen sampler cell", and
  the baseline "uses a custom sampler" (`DR-0001` §3). Whether the library
  flip-flop `sg13g2_dfrbp_1` would serve "remains open pending equivalent
  paired timing evidence"; swapping it in would not answer the spec's open
  item 2, so it is not evaluated here.
- **A static latch, not a dynamic one.** The sample clock is 8.0 MHz, so a
  captured value is held for 125 ns between edges at up to 125 °C. A dynamic
  or true-single-phase-clock stage would hold that value on leakage; two
  static transmission-gate latches hold it through a feedback gate. The
  price is two devices per gate and both clock phases, which the clock
  buffer below provides.
- **An input buffer in front of the latch.** The ring node it samples is a
  series-starved inverter output that slews for 0.3–0.7 ns (10–90 %), and
  the starved cell drives it weakly. A minimum-size inverter is the smallest
  load that still isolates the latch: the ring sees one gate, the same as
  one ring stage sees, and no latch charge flows back into the ring through
  a transmission gate. Its gain also sharpens the slow edge before the
  latch's input gate sees it.

## Stages and device sizes

All lengths are 0.15 µm; a width is nMOS / pMOS.

| Stage | Devices | Size | What it does, and why this size |
|---|---|---|---|
| Data input buffer | 1 inverter | 0.15 / 0.30 µm | `di = NOT d`. Minimum size: it is the whole load the cell puts on the ring node, and its own delay is part of the setup time, so nothing is gained by making it larger. |
| Clock buffer, stage 1 | 1 inverter | 0.15 / 0.30 µm | `ca = NOT clk`. Minimum size so the CLK pin presents one gate to the clock tree; the spec allows an input at most 5 fF, and every ring has its own sampler on that tree. |
| Clock buffer, stage 2 | 1 inverter | 0.30 / 0.60 µm | `c0 = NOT ca`, the buffered clock with the pin's polarity. Double width: it drives four transmission-gate gates and stage 3, and turns the pin's 1 ns input slew into an edge of about 0.1 ns. |
| Clock buffer, stage 3 | 1 inverter | 0.30 / 0.60 µm | `c1 = NOT c0`, the complement, re-timed from `c0` so both phases leave a full-size stage with the same edge rate. It lags `c0` by one inverter delay; taking the complement from stage 1 instead would leave one phase with the pin's slow ramp. |
| Master latch | 2 transmission gates, 2 inverters | gates 0.15 / 0.30 µm, inverters 0.15 / 0.30 µm | Tracks `di` while `c0` is low through the input gate, holds through the feedback gate while `c0` is high. Minimum size throughout: the aperture is set by the hand-over between the two gates, not by drive, and minimum gates are the smallest load on the clock buffer. |
| Slave latch | 2 transmission gates, 2 inverters | as the master | Takes the master's output while `c0` is high, holds while `c0` is low. The slave's storage node `sa` carries the captured bit; the bench reads it as the cell's clock-to-Q. |
| Output buffer, stage 1 | 1 inverter | 0.30 / 0.60 µm | `q1 = NOT sc`. Its gate is the only load the buffer puts on the slave latch. |
| Output buffer, stage 2 | 1 inverter | 0.60 / 1.20 µm | `q = NOT q1 = sc`, the captured bit. Four times the minimum width to drive the spec's 50 fF output load in about 0.35 ns at the nominal tuple. |

Captured-bit path: `di = NOT d`, `ma = di`, `mb = NOT ma` (so `mb = d`),
`mc = NOT mb`, `sa = mb = d`, `sb = NOT sa`, `sc = NOT sb = d`,
`q = sc = d`. The master's input gate is on while `c1` is high and `c0`
low; its feedback gate, and the slave's input gate, are on while `c0` is
high; the slave's feedback gate is on while `c0` is low.

## Loading presented to the ring

The data pin is one minimum-size inverter gate and nothing else: no
transmission-gate junctions sit on the ring node, and no latch charge flows
back through the gate. What does change with the clock phase is the load
behind that gate, since the master's input gate connects the buffer's output
to the master while the clock is low and disconnects it while high, and with
it the ring edge's timing by a few picoseconds. The bench measures that shift
at every swept offset and bounds it (5 ps; the largest seen in
`sim/sampler-aperture/records/` of sg13g2-trng is 4.2 ps, at the fast cold tuple). The
pin's load is measured three ways at each tuple: the ring's period with the
cell attached against the bare ring's, the charge the data source delivers
per full-swing transition when the pin is driven at the loaded ring node's
edge rates, and the power the cell draws from its own supply while its
master tracks the ring with the clock parked.

## What the bench measures

`sim/sampler-aperture/` drives this repo's buffered three-stage ring
`l050-3s-ob` (`design/starved-ring/`) into the cell, sweeps the ring edge's
arrival against one clock edge for a rising and a falling data edge, and
extracts, per fixed PVT tuple, the paired setup and hold times, the
resolution window `A_s` and the loaded ring period `T₀`, then compares `T₀`
with `2 · A_s · margin`. Its append-only records go under
`sim/sampler-aperture/records/`.

The first baseline record here is
[20261230-234739-01ce971](../../sim/sampler-aperture/records/20261230-234739-01ce971.md),
status **`fail`**. Both data directions are bracketed at all three tuples
(union `A_s` 53.95 ps nominal, 83.02 ps slow hot, 34.90 ps fast cold), and
`T₀ / (2 · A_s)` is 5.95, 6.90 and 5.76 against the margin 1.5. The loaded /
bare period-jitter ratios are 1.038, 1.012 and 1.120, and each ratio's
interval includes 1. One check fails: `plateau_delay_stable_down` at
`fast_cold_high` (`down`, a falling data edge). Its setup-plateau clock-to-Q
spans 159.5 to 208.8 ps, a spread of 0.305 against a limit of 0.1; the
longest delay is at the sweep's -100 ps end. The record does not establish
why. These are circuit-characterization estimates from schematic netlists,
without local mismatch; they accept no spec row.

The clock pin is driven at the spec's slowest allowed input slew (1 ns,
10–90 %). That slew is why the clock buffer has three stages: it is the
worst case the boundary allows, and the cell has to work at it.

The bench's **mismatch mode** (issue #68, `--mismatch`) measures how the
local mismatch of these 28 minimum-size devices moves the window: seeded draws
under the corner's `mos_*_mismatch` section, with the ring held at `mm_ok = 0`
so the spread is the cell's alone, each window found by a bracketing search
instead of the full sweep, against a mismatch-off control that must reproduce
the baseline and an `mm_ok = 0` negative control.

The current campaign here is
[20261231-045706-684f813](../../sim/sampler-aperture/records/20261231-045706-684f813.md),
status **`characterized`**, with the same 20 seeds per tuple as the first
one. It sets the search limit on each side of the sampler's delay
separately. All 120 draw searches resolved, none reached the limit, the
mismatch-off control reproduces the baseline's windows and every check
passes. The 91 windows the first campaign resolved come back within the
search step with the same draw-set digests.

| Tuple | `up` centre, min to max (ps) | `up` sigma (ps) | `down` centre, min to max (ps) | `down` sigma (ps) | Widest union window (ps) | Smallest `T₀ / (2 · A_s)` |
|---|---|---|---|---|---|---|
| nominal | 56.4 to 126.4 | 20.6 | -1.5 to 72.5 | 19.8 | 66 | 4.86 |
| slow hot | 104.5 to 192.5 | 26.1 | 13.5 to 109.0 | 24.8 | 103 | 5.56 |
| fast cold | 12.4 to 69.4 | 16.3 | -24.5 to 36.5 | 15.7 | 43 | 4.67 |

Each window is 1 to 2 ps wide; mismatch moves its position, not its width.
The smallest margin is against the sizing law's 1.5. These are
circuit-characterization estimates from schematic netlists, 20 draws per
tuple with the ring held nominal; they accept no spec row.

#### The first campaign (superseded)

The first campaign was
[20261231-020643-21a605d](../../sim/sampler-aperture/records/20261231-020643-21a605d.md),
status **`fail`**. It ran 20 draws per tuple, seeds 68001 to 68020, against
the baseline above.

**Record erratum.** The archived `l050-3s-ob` ring has three four-device
delay stages and a two-device output inverter (14 ring devices). The
noise-free reference phase measured the loaded ring period, and six
noise-free search rounds measured the sampler aperture. The loaded-ring
jitter measurements are in the baseline record above.

Draw searches per tuple and direction are summarized below.

| Tuple | Direction | Resolved draws | Unresolved draws | At the limit (subset of unresolved) | Mismatch-off control against the baseline |
|---|---|---|---|---|---|
| nominal | `up` | 4 | 16 | 16 | **not reproduced** (at the limit, 81 ps; baseline 105.94 / 106.94 ps) |
| nominal | `down` | 20 | 0 | 0 | reproduced |
| slow hot | `up` | 16 | 4 | 4 | reproduced |
| slow hot | `down` | 20 | 0 | 0 | reproduced |
| fast cold | `up` | 11 | 9 | 9 | reproduced |
| fast cold | `down` | 20 | 0 | 0 | reproduced |

In the retained JSON, `n_unresolved` counts draw searches that ended
unresolved for reasons other than reaching the limit. The unresolved draw
totals above add `n_at_limit` to that field.
[Retained evidence](../../sim/sampler-aperture/corners/20261231-020643-21a605d/evidence/sampler-aperture-mismatch.json)

Across the campaign, searches reached the limit only on the hold side of
the `up` direction.

| Search type | At the search limit |
|---|---|
| Main draws | 29 |
| Mismatch-off control | 1 |
| Negative controls | 8 |
| Repeats | 3 |
| Total | 41 |

The two failed checks are `control_matches_record_nominal` and
`negative_control_no_spread_nominal`, both because of that `up` control (the
`down` windows of all eight `mm_ok = 0` seeds equal the control's). The
harness takes the sampler's delay (the baseline's first clean hold,
longest for `up`) off **both** sides of a symmetric search range, which at
nominal puts the limit below the baseline window itself. So the `up` results
are censored by the search range: its fitted spreads describe only the
resolved draws, which lie toward the low side, and its sizing-law minima cover
only draws with both windows. The `down` results have no censoring: the fitted
position sigma is 19.8, 24.8 and 15.7 ps (nominal, slow hot, fast cold), with
widths of 1 to 2 ps. These are circuit-characterization estimates from
schematic netlists; they accept no spec row. The current campaign above
removes this censoring
([issue #26](https://github.com/2AMLogic/sg13cmos5l-trng/issues/26)).

## Not decided here

The final sizing against local mismatch. The rest of this section reports
sg13g2-trng's runs, on its process and ring, not this repo's (those are
[above](#what-the-bench-measures)). The mismatch mode's first
campaign
([record 20261224-195437-57690b9](https://github.com/2AMLogic/sg13g2-trng/blob/ef5495feb9416ab2bfa5562f9a6094fd8bbd57d1/sim/sampler-aperture/records/20261224-195437-57690b9.md),
20 seeded draws per tuple, the ring held nominal) separates the two things
it was built to measure. The window's **width barely moves**: every resolved
search is 1 ps wide, 2 ps in a few, against 1 to 2 ps nominal. Its
**position moves a lot**: between draws the centre of the window shifts by
tens of picoseconds at every tuple (nominal: the `up` centre from -7 ps to
61 ps around a nominal 24.5 ps, the `down` centre from -2 ps to 56 ps around
35.5 ps; the slow hot tuple: the `up` centre from -35 ps to 38 ps around
4 ps). That shift is an offset between samplers on one ring, not a wider
aperture. The widest union window of one draw is 21 ps, 58 ps and 19 ps at
the three tuples, and the sizing law holds at each: `T₀ / (2 · A_s)` is
26.9, 17.2 and 19.1 against the margin 1.5. Nine of the 120 draw searches
did not bracket: their windows moved beyond the 40 ps the search reaches
past the nominal record's boundaries (seeds 68013 and 68015 at more than one
tuple), so the record's status is `fail` on `searches_resolved` and the
reach of the shift is known only up to that grid.

How those draws are followed is now decided in the bench
([issue #104](https://github.com/2AMLogic/sg13g2-trng/issues/104),
[`https://github.com/2AMLogic/sg13g2-trng/blob/ef5495feb9416ab2bfa5562f9a6094fd8bbd57d1/sim/harness/README.md`](https://github.com/2AMLogic/sg13g2-trng/blob/ef5495feb9416ab2bfa5562f9a6094fd8bbd57d1/sim/harness/README.md)): a search whose grid
holds no clean capture or no clean hold widens in that direction until it
brackets or reaches the last admissible point. The limit leaves one
opposite-edge slew between the clock and the nearer neighbouring crossing
on the reference trace, and keeps the intended crossing inside the probe's
export window. The record counts each search that reaches the limit. Only
resolved windows contribute a centre and width to the fit and tail check.

The same 20 seeds run again with that search
([record 20261228-054700-9dd76f9](https://github.com/2AMLogic/sg13g2-trng/blob/ef5495feb9416ab2bfa5562f9a6094fd8bbd57d1/sim/sampler-aperture/records/20261228-054700-9dd76f9.md),
`characterized`) resolve all 120 draw searches: none reached the limit and
none ended any other way. Each of the nine was found by one widening round,
40 ps past the coarse grid (18 ps where the limit cut it short), and its
window lies a few to 31 ps beyond the edge of the grid the first campaign
searched: nominal
seeds 68013 `up` [-22.0 ps, -21.0 ps] and 68015 `up` [-21.0 ps, -20.0 ps],
`down` [-21.0 ps, -20.0 ps]; slow hot seeds 68009 `up` [62.1 ps, 63.1 ps],
68013 `up` [-68.0 ps, -67.0 ps], 68014 `down` [1.0 ps, 3.0 ps] and 68015
`up` [-46.0 ps, -44.0 ps], `down` [-23.0 ps, -22.0 ps]; fast cold seed
68015 `down` [-37.0 ps, -35.0 ps]. The 111 windows the first campaign
resolved give the same window within the search step and the same draw-set
digest again, the two repeated seeds give their draws' windows again, and
the `mm_ok = 0` control shows no spread. With every draw in, the width is
still 1 ps (2 ps in a few) and the centre spans, around the nominal
24.5 ps / 35.5 ps: nominal `up` -21 ps to 61 ps, `down` -21 ps to 56 ps;
slow hot `up` -67 ps to 63 ps, `down` -23 ps to 76 ps; fast cold `up` -29 ps
to 32 ps, `down` -36 ps to 26 ps. A normal fit to each direction's centre
gives a sigma of 22.7 ps and 20.1 ps (nominal; 95 % intervals 17 to 33 ps
and 15 to 29 ps), 31.0 ps and 25.4 ps (slow hot; 24 to 45 ps and 19 to
37 ps) and 17.2 ps and 16.0 ps (fast cold; 13 to 25 ps and 12 to 23 ps),
and its tail check (largest |z| 2.38, up to two draws beyond two sigma
against an expected 0.9, none beyond three, Lilliefors) does not
reject normality at 20 draws. The widest union window of one draw is now
33 ps, 85 ps and 19 ps, and the smallest `T₀ / (2 · A_s)` over the draws is
17.1, 11.7 and 19.1 against the margin 1.5, each at its own loaded period.
The 85 ps is the slow hot seed 68013, whose `up` and `down` windows sit
83 ps apart while each is 1 ps wide: an offset between the two directions'
samplers, not a wider aperture. The search limit, 49 ps to 668 ps from the
data edge depending on tuple and direction, was not reached by any draw.

The 200-draw campaign has not run: the batch fleet's shared vCPU budget
refused it during #104 (`batch_no_capacity` after the capacity wait) and
the 20-draw re-run above took two hours of fleet time at four shards in
flight. A campaign of 20 or 200 draws does not
replace the 1000-draw Monte Carlo the `CORNERS` row requires.
Also not decided: the layout, the comparison with the library flip-flop, the
clock tree that fans `clk` out to N samplers, and `N` itself. The bench
characterizes the cell; it accepts nothing.
