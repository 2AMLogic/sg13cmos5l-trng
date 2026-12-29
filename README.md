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

## Target specification (DRAFT — engineering to ratify, see issue #1)

| Parameter | Target | Stretch | Source, and what must be re-derived here |
|---|---|---|---|
| Supply (`VDD`) and temperature | 1.2 V ± 10 % (1.08–1.32 V), −40 to 125 °C, `sg13_lv` devices | — | [sg13g2-trng](https://github.com/2AMLogic/sg13g2-trng) `VDD` row; same nominal supply as the PDK cell library |
| Entropy source | N free-running starved ring oscillators, each with its own sampler, sampled bits XOR-combined | — | sg13g2-trng `ENT-SRC` row. N is OPEN here and there. |
| Raw min-entropy | ≥ 0.50 bit per sample at the rated clock, worst corner and mismatch | ≥ 0.75 | sg13g2-trng proposed target. Re-derive from noise simulated on this process. |
| Raw tap | Raw bit always available, never gated; sample clock ≥ 8.0 MHz | — | sg13g2-trng `RAW-TAP` row. The upper clock limit is OPEN. |
| Conditioner | CRC-32, 128 raw bits in, one 32-bit word out | 256 in | sg13g2-trng `COND` row; independent of process |
| Conditioned min-entropy | ≥ 0.99 bit per bit | — | sg13g2-trng proposed target; follows the raw row |
| Health tests | RCT and APT of [NIST SP 800-90B](https://csrc.nist.gov/pubs/sp/800/90/b/final) §4.4 on the raw bits, window 1024, plus a stopped-ring test per ring; sticky fault flag | — | sg13g2-trng `HT` row. Cutoffs follow from the raw entropy and N, so they are re-derived. |
| Time to first valid word | ≤ 150 µs at 8.0 MHz | — | sg13g2-trng proposed target. Check it: with that repo's current stopped-ring cutoff (1076) the count alone is 1204 samples, 150.5 µs. |
| Conditioned rate | ≥ 2.0 Mbit/s at 8.0 MHz | ≥ 10 Mbit/s | sg13g2-trng proposed target; 8.0 MHz × 32/128 |
| Supply ripple | With ±30 mV ripple, 10 kHz to 200 MHz, the raw entropy row holds or output is gated within 2048 samples | — | sg13g2-trng proposed target |
| Active power (`tt`, 25 °C, 1.2 V) | ≤ 1.0 mW | ≤ 0.4 mW | sg13g2-trng proposed target; re-derive with N |
| Area | OPEN | — | sg13g2-trng proposes ≤ 0.04 mm², but its routed digital part alone has a 0.047 mm² die at N = 3. Set after issue #5. |

Every row is a draft. `OPEN` means no number is proposed yet. A value taken from
a sibling block is a starting point, not a result for this process.

Issue #1 takes this target spec through review. A separate EE reviewer and a
separate market reviewer, neither the author of the PR or of the design, read centrally pinned
instructions and record their reviews against the PR's current head; the
operator then ratifies, and the `2am/ratification` status turns green. The
review instructions are not stored in this repo, and a new push to the PR
starts the reviews over.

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
