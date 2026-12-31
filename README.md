# sg13cmos5l-trng

A true random number generator on the [IHP SG13CMOS5L](https://github.com/IHP-GmbH/IHP-Open-PDK/tree/dev/ihp-sg13cmos5l) open PDK,
designed by AI agents driving
[klayout-tools](https://github.com/2AMLogic/klayout-tools) and the open-source
flow — cocotb + Icarus and Yosys/OpenROAD on the digital side, xschem + ngspice
on the analog side.

It turns the random timing noise of free-running ring oscillators into random
bits, checks the raw bits continuously with the NIST SP 800-90B health tests, and
delivers conditioned 32-bit words. It is an entropy source: a chip that needs a
random number generator for cryptography adds its own generator and seeds it from
this block.

## Status

```
Area (measured, post-layout): not yet measured
Design stage: spec
```

<!-- The two fields above are correct as they stand for a repo where nothing is
     built yet, so there is nothing to fill in here — only to keep current. They
     are a fixed-location summary a chip-level integrator reads without parsing
     the prose below, so the keys, their spelling, and their order do not change.

     Area (measured, post-layout): the as-built area of a DRC-clean,
     LVS-matched layout, as a number with units (e.g. 1.059 mm²), taken from
     this repo's own committed measurement. Never a target, a plan, or an
     estimate — the ratified bound is the AREA row of the target-specification
     table below. Until a layout exists, the literal "not yet measured".

     Design stage: exactly one token, from this ladder, in order —
     spec | schematic-sim | layout-DRC-LVS-clean | extracted-verified | silicon
     — describing what this repo has produced and recorded evidence for, never
     what it is aiming at. One token; not a range, not a hedge, not prose. -->

**Just opened, specification phase.** Only the digital section has a layout,
with bench parameters. Nothing has been taped out or measured on silicon. Ring
jitter has been estimated in simulation, and a ring cell and count are proposed
([DR-0002](spec/decision-records/DR-0002-ring-cell-and-count.md)).

**Not being built yet:**

- **The analog design.** There is no analog schematic or layout here. `sim/` is
  connected to the PDK and holds a smoke ring and a ring jitter bench
  ([sim/README.md](sim/README.md)), whose results are estimates. The digital RTL
  is imported from sg13g2-trng, synthesized, and placed and routed on its own
  ([flow/README.md](flow/README.md)).
- **A cryptographic generator (DRBG).** The integrator supplies it.
- **Protection against side-channel or fault attacks**, beyond the health tests.

**What simulation cannot show.** Simulated noise is an estimate. No entropy
figure from this repo is a measurement until there is silicon.

**Digital cells.** The digital part needs flip-flops.
[sg13cmos5l-stdcells](https://github.com/2AMLogic/sg13cmos5l-stdcells) offers 40
combinational cells and no flip-flop today, so the first netlist uses the PDK's
own `sg13cmos5l_stdcell` library.

## Built agent-native

Every specification, decision record, testbench, and line of documentation in
this repo is produced by AI agents working from a ratified spec and an
append-only evidence trail — not human-authored work that agents merely
assisted with. Verification is the product: every claim traces to a recorded
result. Where the agents hit friction with the open-source tooling — most often
[klayout-tools](https://github.com/2AMLogic/klayout-tools) — that friction gets
filed as a public issue against the tool itself, so the fix benefits everyone
using IHP SG13CMOS5L, not just this repo.

## Target specification (PROPOSED, not ratified — [`spec/target-spec.md`](spec/target-spec.md), issue #1)

Every row below is a **proposed target; none is ratified and none is met.**
The canonical specification — test conditions, the external load model, the
corner matrix, the entropy model and sizing law, the health-test formulas and
their assumptions, the time-to-first-word budget and the area budgets — is
[`spec/target-spec.md`](spec/target-spec.md), argued by
[`spec/decision-records/DR-0001-target-spec.md`](spec/decision-records/DR-0001-target-spec.md);
this table is kept identical to it row for row. `OPEN` means no number is
proposed yet. A value taken from a sibling block is a starting point, not a
result for this process, and every pre-silicon entropy figure is an estimate.

| ID | Parameter | Target | Stretch | Source | Status |
|---|---|---|---|---|---|
| `VDD` | Supply (`VDD`, `sg13_lv` CMOS) and temperature | 1.2 V ± 10 % (1.08–1.32 V) across −40 °C to +125 °C on `sg13_lv` devices | — | (P) Liberty corners, process spec, model card; (S) sibling `VDD` | PROPOSED (target), unmeasured |
| `ENT-SRC` | Entropy source | N free-running starved ring oscillators in `sg13_lv`, each with its own sampler, the sampled bits XOR-combined; N set by the sizing law at the entropy-binding corner. Final N is **OPEN** pending loaded-array qualification | metastability hybrid as a secondary tap on the ring core | (S) sibling `ENT-SRC` topology; (L) Sunar–Martin–Stinson for N ≥ 2; (E) N ≤ 6 | PROPOSED (target), unmeasured |
| `H-RAW` | Raw min-entropy (`H_min` per raw bit, stochastic noise model) | ≥ 0.50 bit/sample at the rated sample clock, worst-case PVT and mismatch | ≥ 0.75 bit/sample | (S) sibling proposed target; (L) Baudet et al. for the planning expression; (E) M = 1.5 | PROPOSED (target), unmeasured |
| `RAW-TAP` | Raw tap and sample-clock window | Unconditioned, un-gated raw-bit tap at the sampler output, always available. Fixed sample clock `f_s`: 8.0 MHz ≤ `f_s` ≤ `f_s,max`, where `f_s,max` is the ceiling the sizing law sets at the entropy-binding corner. The final ceiling is **OPEN** pending loaded-array qualification | — | (S) sibling `RAW-TAP`; (E) the 8.0 MHz floor is the RATE floor × K | PROPOSED (target), unmeasured |
| `COND` | Conditioner | CRC-32 LFSR compressor, polynomial `0xEDB88320`, state cleared per block, K = 4 (128 raw bits in, one 32-bit word out) | K = 8 (256 in); a vetted conditioner | (S) sibling `COND`, process-independent; (R) known-answer vector reproduced in DR-0001 | PROPOSED (target), unmeasured |
| `H-COND` | Conditioned output min-entropy | ≥ 0.99 bit/bit, credited per SP 800-90B §3.1.5.2 for a non-vetted conditioner; raw bypass tap preserved for SP 800-90B testing | full-entropy credit through a vetted conditioner | (L) SP 800-90B §3.1.5.2; (S) sibling `H-COND` | PROPOSED (target), unmeasured |
| `HT` | Health tests (NIST SP 800-90B §4.4) | Hardware RCT and APT on the raw stream, window W = 1024, false-alarm rate α ≤ 2⁻³⁰ per evaluation per test (per-test design point 2⁻⁴³, so that all N + 1 per-sample tests and the APT stay inside a 2⁻⁴⁰ block budget for N ≤ 6), plus a per-ring liveness RCT on each ring's own sampled bit, start-up qualification, and a sticky fault flag. Cutoffs at the provisional design point: C_RCT = 87, C_APT = 828, C_LIVE = 1076 per ring | — | (L) SP 800-90B §4.3, §4.4; (S) sibling `HT`; (E) α design point, H₀ = 0.5, H_ring = 0.04 | PROPOSED (target), unmeasured |
| `TTFV` | Time to first valid word | ≤ 150 µs from the enable edge to the first accepted word at `f_s` = 8.0 MHz with `data_ready` high | — | (S) sibling proposed target and its 1205-clock bench record; (E) the inherited design point | PROPOSED (target), unmeasured |
| `RATE` | Conditioned throughput | ≥ 2.0 Mbit/s sustained at the conditioned port (`tt`, 1.2 V, 27 °C analog, `f_s` = 8.0 MHz, `data_ready` high) | ≥ 10 Mbit/s (`f_s` = 40 MHz, inside `f_s,max`) | (S) sibling proposed target; (E) the operator's floor, kept | PROPOSED (target), unmeasured |
| `INJ` | Supply-ripple resilience | With ±30 mV sinusoidal `VDD` ripple from 10 kHz to 200 MHz, the H-RAW floor holds or the first health-test trip gates conditioned output within 2048 samples | — | (S) sibling proposed target; (L) Markettos–Moore for the threat | PROPOSED (target), unmeasured |
| `PWR` | Active power (`tt`, 27 °C analog, 1.2 V) | ≤ 1.0 mW with `enable` high, rings running, 50 fF loads, conditioned stream flowing | ≤ 0.4 mW | (S) sibling proposed target; (E) planning split | PROPOSED (target), unmeasured |
| `AREA` | Area (block bounding box) | **OPEN.** Set from final digital, analog and integration area evidence under "Area budgets" | — | (P) gate-equivalent size; (S) sibling proposal as comparison data only | PROPOSED (target), unmeasured; **no number** |

Source classes: (P) the PDK at the pinned commit; (S) a pinned sibling
repository's record or spec; (L) a public standard or paper ([NIST SP 800-90B](https://csrc.nist.gov/pubs/sp/800/90/b/final)
among them); (E) an engineering target chosen in DR-0001; (R) a record in
this repository.

Two findings the rows carry. **Time to first valid word:** the inherited
digital partition alone takes 1205 clocks at 8.0 MHz (150.6 µs) at the
provisional qualification length — five clocks over the draft's 150 µs before
any ring settling; the bound is attainable only if the measured per-ring
entropy shortens the qualification. **Area:** the sibling proposes
≤ 0.04 mm² while its own routed digital partition is 0.0469 mm² at N = 3.
Issues #5 and #6 record synthesized cell area and routed core and die area
for a provisional digital configuration. The block area remains open
pending area evidence for the final design.

Ratification is a merged PR. A separate EE reviewer and a separate market
reviewer, neither the author of the PR or of the design, read centrally pinned
instructions and record their reviews against the PR's current head; the
operator then ratifies, and the `2am/ratification` status turns green. The
review instructions are not stored in this repo, and a new push to the PR
starts the reviews over. Until then design work proceeds against the proposed
rows; a row that a measurement shows cannot be met moves by a superseding
decision record, never by an edit.

## Repo layout

```
design/        schematics (xschem)
flow/          synthesis + place-and-route (Yosys, OpenROAD)
layout/        physical verification (DRC/LVS) + its tooling; artifact locations set by the adopted flow
measurements/  silicon characterization (empty until tape-out)
rtl/           Verilog sources
sim/           analog testbenches + PVT corner results
spec/          ratified spec + decision records
verification/  cocotb testbenches
```

## License

Apache License 2.0 — see [LICENSE](LICENSE).
