# Target specification — sg13cmos5l-trng (IHP SG13CMOS5L, 1.2 V `sg13_lv` CMOS)

- **RATIFIED in part.** [DR-0001 §12](decision-records/DR-0001-target-spec.md#12-ratified-scope)
  limits ratification to the operating box, ring topology, internal raw tap,
  conditioner function and health-test structure and failure policy.
  [Row status](#row-status) identifies the binding parts. All performance
  targets remain proposed or open. **No row is claimed met.**
- **Effective on merge.** Under the
  [ruling for #1](https://github.com/2AMLogic/sg13cmos5l-trng/issues/1#issuecomment-8282948780),
  the EE and market reviewers must approve the head containing the status
  change in separate sessions. Neither may have authored the PR or design.
  [Verify both approvals and reviewer independence](README.md#verifying-dr-0001)
  and check that `2am/ratification` is green on that SHA before merge.
  Any push requires fresh reviews and evidence of independence.
  No separate operator approval is required for #1.
- **Evidence.** The
  [PDK-connection smoke run](../sim/ring-smoke/records/20261228-200404-ffe5017.md)
  checks simulator setup. The
  [digital synthesis](../flow/records/20261228-214144-2063363/record.md) and
  [routing](../flow/par/records/20261229-021601-6ac3c36/record.md) records
  cover provisional parameters. The entropy-source schematic and composed
  layout are pending. Design work may proceed against proposed targets.
  Compliance requires an append-only evidence record.
- **Date**: 2026-12-28 (drafted, issue #1).
- **Written by**: Builder agent, issue #1.
- **Block kind**: **mixed-signal**. The partition boundary is stated in
  "External boundary" below.
- **Replaces** the README's draft target table; the README table is kept
  identical to the row table here, row for row.
- **Rule for this document**: no number is presented as measured. Every bound
  is labelled by where it comes from — (P) the PDK at the pinned commit, read
  directly; (S) a pinned sibling repository's committed record or spec;
  (L) a public standard or public literature; (E) an engineering target chosen
  here; (R) a committed evidence record in this repository. No record
  establishes compliance with a row yet. A figure marked **estimate** is a
  pre-silicon figure and is never a measurement.

## Source classes, and what each figure is worth

| Class | What it is | What a figure of that class is worth here |
|---|---|---|
| (P) | IHP-Open-PDK `dev` commit `f7bca32694fe3d58be0cc7d9df4b9f5db7161a14` (the pin in [`sim/pdk.json`](../sim/pdk.json) and [`sim/toolchain.json`](../sim/toolchain.json)), `ihp-sg13cmos5l/` | Process-specification values are process-control **min / target / max** figures, not guaranteed limits ("a design shall rely only on pass/fail parameters", process spec Rev. 0.2 §1.5). Liberty corners are **characterized** fast/typical/slow decks, not guaranteed. Model-card noise and mismatch coefficients are the models' values; the IHP specifications publish no MOS matching coefficient and no noise level (S, `2AMLogic/pdks`, `pdks/ihp-sg13cmos5l/README.md`). |
| (S) | `2AMLogic/sg13g2-trng` at `ef5495feb9416ab2bfa5562f9a6094fd8bbd57d1`; `2AMLogic/gf180-trng` at `5dccfbd65f28e0524044b5d8aa70be3cf03fb911` | **Comparison data.** This process's `sg13_lv` model files are symlinks into SG13G2's, but three of them changed after release v0.3.0. [DR-0002](decision-records/DR-0002-ring-cell-and-count.md) records the local simulation estimates on this pin. |
| (L) | [NIST SP 800-90B](https://csrc.nist.gov/pubs/sp/800/90/b/final) (January 2018); the public papers listed in DR-0001 | Requirements taken from the standard are cited by section. |
| (E) | An engineering target chosen in DR-0001 | A planning value. It carries no evidence until a record under `sim/`, `verification/` or `measurements/` stands behind it. |
| (R) | A committed evidence record in this repository | Evidence for the stated configuration and conditions. An entropy figure is an **estimate** even with calibrated noise, and a measurement only on silicon. A plain ngspice transient of these transistors contains no device noise. |

No target relies on a commercial datasheet figure. DR-0001 derives a
[cold-start comparison](decision-records/DR-0001-target-spec.md#cold-start-comparison)
from TI's public SDK settings. It applies only to that configuration.

## How to read a row

**Status** applies only to the named part of a row. `RATIFIED` fixes that
design decision. Every other target, including every stretch target,
remains `PROPOSED` unless marked `OPEN`. A later characterization report
gives each row a separate verdict (`met`, `missed`, `unmeasured`) against
the stated bound. Any bound change requires a superseding decision record.

**Kind** (verification method):

- **Det** — deterministic. Apply the row's stated operating-point, timing,
  functional or layout check in [Test conditions](#test-conditions).
- **Stat** — statistical: the bound is a distribution quantity (noise,
  mismatch). A **corner** sweep is evidence of its deterministic part only;
  it needs **Monte Carlo** evidence with recorded mismatch seeds, a sample
  count and a negative control, alongside transient-noise evidence and the
  process corners — that is, **both**.

**Partition** — `analog` (ring array, starve bias, samplers, combiner),
`digital` (everything from the synchronized raw bit onward), or `both`.

**Flags**: `GATE` — the row cannot be sized or verified until a named
measurement exists on this PDK; `HIGH-RISK` — the evidence available today
puts the row's attainability in doubt; `OPEN` — no number is proposed.

## External boundary, components and load model

Stated once; every row's test condition refers to it. A testbench that
departs from it must state the departure beside its own recorded number, and
such a number is not comparable to the row.

**Block boundary.** The block is the entropy source: ring array, samplers,
combiner, health tests, conditioner, register/streaming interface. It
contains no DRBG and defines no seeding semantics; an integrator that needs a
DRBG supplies it and treats this block as its seed source. Pad ring, I/O
cells, the sample-clock source and any off-chip filtering are **outside** the
boundary and are not counted in AREA or power.

**Partition boundary.** *Analog*: the N ring oscillators and their starve
bias, the N per-ring sampler cells, and the XOR that combines the sampled
ring bits. *Digital*: from the `clk`-synchronized `raw_bit` register onward —
synchronizer, per-ring liveness, RCT, APT, conditioner, FIFO, status and the
streaming handshakes. The partition is crossed by **N + 1 bits per sample
clock**: the XOR-combined `raw_bit` and each ring's own sampled bit
`ring_bit[i]` (internal signals, not ports), every one through its own
two-flop synchronizer on `clk`. The digital partition is taken by pinned
commit from `sg13g2-trng` (`rtl/`, `verification/`) and is not rewritten
here; defects are fixed there first.

**External components**: none required.

- **Supplies**: one `VDD` and one `VSS`, from ideal voltage sources at the
  block pins (zero source impedance). No external decoupling is assumed; any
  on-block decoupling is inside the boundary and counted. The INJ row adds a
  sinusoidal source in series with `VDD` and nothing else.
- **Sample clock**: a fixed-frequency external clock on `clk`, from a
  crystal-referenced source. Its frequency is the raw sample rate `f_s`. The
  block has no oscillator other than the entropy rings and no clock divider.
  The entropy model credits clock jitter with nothing.
- **Loads**: every output is loaded with 50 fF to `VSS`; every input is
  driven rail-to-rail from 0 V to `VDD` with a 10–90 % slew of at most 1 ns
  and presents at most 5 fF.

**Ports** (all `sg13_lv` levels), inherited unchanged with the RTL:

| Port | Dir | Meaning |
|---|---|---|
| `VDD`, `VSS` | in | 1.2 V supply and ground |
| `clk` | in | sample clock; one raw sample per rising edge while enabled |
| `enable` | in | 1 = operating; when 0, the rings stop and both valid signals are low |
| `clear_fault` | in | sampled on a rising `clk` edge; clears `fault` and `fault_src` and requests fresh qualification |
| `test_req` | in | pulse: re-runs the start-up test on demand |
| `raw_bit`, `raw_valid` | out | the digital core's unconditioned raw tap; **never gated** while enabled. Access from outside the block is **PROPOSED**: see [Raw validation access](#raw-validation-access) |
| `data[31:0]`, `data_valid` | out | conditioned 32-bit words |
| `data_ready` | in | consumer ready for the oldest queued word |
| `fault` | out | sticky: a health test latched a failure |
| `fault_src[2:0]` | out | sticky source bits: RCT, APT, ring liveness |
| `trip_count[15:0]` | out | saturating count of first trips since initialization |

The sibling's "External boundary" and "Block fault acceptance trace" at
the import pin specify diagnostic initialization, the conditioned-stream
handshake, two-word FIFO admission and restart-edge transfer suppression.
The imported [cycle model](../verification/digital_model.py) is normative
except for sample validity during settling and pipeline fill. The
[qualification rule](#qualification-length-and-failure-policy) below
takes precedence over the model and its start-up trace.

### Raw validation access

**PROPOSED; the method is undecided.** Only the internal tap is ratified:
the digital core keeps the unconditioned bit available to the health tests
and fault diagnostics in every enabled state. How that bit leaves the block
is not.

[SP 800-90B](https://doi.org/10.6028/NIST.SP.800-90B) §3.2.1 item 5 requires
raw access during validation testing. If the interface stays active in
normal operation, no sample it outputs may be conditioned into normal
output. The imported core does not separate the two. While it collects a
block, `raw_bit` carries the same bit the conditioner admits, and
`raw_valid` follows `enable`. An integrator must not treat these core
outputs as a compliant external interface.

A later decision record must choose the method before external access can be
ratified. That record must show that:

1. In normal operation, external raw access is disabled, or every exposed
   sample is withheld from the conditioner.
2. Entering or leaving validation discards any partial block and queued
   word. Normal output resumes only after a fresh start-up test, from
   samples that were never exposed.
3. `fault`, `fault_src` and `trip_count` stay visible in both modes.
4. The access method is documented, and a bench covers normal operation,
   validation and both mode changes.

## Operating box and verification corners

**Analog SPICE rows** (ngspice, `cornerMOSlv.lib` sections at the pinned
PDK revision — (P); the CMOS5L `mos_*`, `res_*` and `cap_*` libraries are
symlinks into `ihp-sg13g2/libs.tech/ngspice/models/` of the same commit):

| Axis | Set | Source |
|---|---|---|
| MOS process | `mos_tt`, `mos_ff`, `mos_ss`, `mos_sf`, `mos_fs` | (P) `cornerMOSlv.lib` `.LIB` sections |
| Temperature | −40, 27, 125 °C | (P) process spec Rev. 0.2 §1.5: coefficients "extracted for the temperature range −40 °C < T < 125 °C", T₀ = 27 °C; (P) `sg13g2_moslv_parm.lib` line 54: TNOM 27 °C |
| Supply | 1.08, 1.20, 1.32 V (±10 %) | VDD row |
| Passives | `res_typ`/`res_bcs`/`res_wcs` for an instantiated resistor family | (P) `cornerRES.lib`; swept only for a family the schematic instantiates, as a full factorial with the axes above |

The five MOS sections, three temperatures and three supplies give **45 PVT
points**. The nominal tuple is `mos_tt` / 27 °C / 1.20 V. The temperature
axis is 27 °C, not the 25 °C the SG13G2 sibling chose: this repository's
harness mandates (−40, 27, 125) °C in its recording gate
([`sim/harness/corners.py`](../sim/harness/corners.py)
`DEFAULT_TEMPERATURES_C`), the PDK card's extraction temperature is 27 °C,
and the committed smoke record is at 27 °C (DR-0001, "Alternatives").

**Capacitors on this process.** SG13CMOS5L has no MIM capacitor: `cmim` and
`rfcmim` need the forbidden MIM layer ((P) `cornerCAP.lib` line 21). The
two MoM devices, `cap_cmomi` and `cap_cmomf`, have **no characterised
process-corner or mismatch spread**: every `cap_*` section, mismatch
included, maps to the same nominal models ((P) `cornerCAP.lib` lines 29–36).
A capacitor axis therefore adds no information, and a capacitor-dominated
design would need silicon. The starved-ring cell and the sampler cell
inherited from the sibling instantiate no passive, so the first grids are
the 45 MOS/temperature/supply tuples with `n_grid = 45`; a resistor family
makes `n_grid = 45 × 3 = 135`. A missing tuple makes a sweep incomplete.

**Mismatch trap at this pin.** The default of `mm_ok` on the `sg13_lv`
wrappers under the `*_mismatch` sections is **0** at this commit ((P)
`sg13g2_moslv_mod_mismatch.lib` line 67 and the pMOS wrapper), where it was 1
in release v0.3.0. `mm_ok = 0` draws nothing. Every mismatch run must pass
`mm_ok = 1` explicitly, and a run that omits it silently simulates no
mismatch; the per-model control below is what catches that.

**Digital rows** (Yosys/OpenROAD and cocotb against `sg13cmos5l_stdcell`):
the three 1.2 V-class Liberty corners IHP ships are **paired**, not a cross
product (P, `libs.ref/sg13cmos5l_stdcell/lib/`): `sg13cmos5l_stdcell_typ_1p20V_25C`,
`sg13cmos5l_stdcell_fast_1p32V_m40C`,
`sg13cmos5l_stdcell_slow_1p08V_125C` — 1.20 V/25 °C, 1.32 V/−40 °C,
1.08 V/125 °C. STA uses exactly these three. The 1.5 V-class decks in the
same directory (typ 1.50 V, fast 1.65 V, slow 1.35 V) are outside the
operating box and are not used. The digital nominal is 25 °C, the library's
typical corner — 2 °C below the analog nominal, inside the characterized
range; the rows that quote both partitions state both temperatures.

**Mismatch corner selection (H-RAW).** With mismatch off, screen all
`n_grid` analog tuples. Rank them by increasing entropy margin
`Q_array / Q_H₀` from their jitter statistics, retaining the passive
sections in the tuple ID. Break exact ties in the axis and setting order
listed above. Select the three lowest margins. Record the screening
uncertainty interval for each margin. Include the fourth tuple if its
interval overlaps or touches the third's. Add the fixed tuples `mos_tt` /
27 °C / 1.20 V, `mos_ss` / 125 °C / 1.08 V and `mos_ff` / −40 °C / 1.32 V,
each with typical settings for every instantiated passive family. Take the
union by complete tuple ID. For every draw, load the matching mismatch
section (`mos_*_mismatch`, `res_*_mismatch`) with `mm_ok = 1` on every
mismatch-capable device, and record the seed, the tuple ID and the loaded
sections for every draw. At each selected tuple, verify local mismatch
separately for each instantiated mismatch-capable model: hold geometry,
bias, process sections, temperature and supply fixed, disable transient
noise and all other devices' mismatch, apply at least two distinct recorded
seeds with `mm_ok = 1` on the device under test, then replay the same seeds
with only its `mm_ok` set to 0, and require seed-to-seed spread above a
stated numerical tolerance when enabled and agreement within tolerance when
disabled. A missing or failed model check leaves the tuple unverified. Use
≥ 1000 draws per selected tuple; at 1000 draws, accept ≤ 4 failures (yield
≥ 99 % at 95 % one-sided confidence, Clopper–Pearson); for larger samples
require a one-sided 95 % Clopper–Pearson upper limit on the failure
fraction below 1 %. The pointwise yield applies only to that tuple's tested
population; report the selected IDs, the distinct count `n_covered` and the
`n_grid − n_covered` omitted tuples.

**Transient noise.** At each binding analog tuple for a statistical row,
run ≥ 8 fresh ngspice processes for characterization with the per-run
records of the sibling's trial protocol (S, `sg13g2-trng`
`spec/target-spec.md` "Transient-noise trials"): run ID, design revision,
deck hash, PDK revision, complete tuple, sample clock, simulator build,
runner version, noise-source settings, waveform and jitter statistics, and
the simulator log. `trnoise` takes no seed, so runs do not repeat exactly
(S, gf180-trng DR-0031); cross-run independence remains unverified and is
reported beside any aggregate.

**Binding corner.** For a swept bound, report the worst result over the
tuples **assigned to that row** and identify the tuple that produced it.
The expected corner in the row table guides the bench. A nominal bound is
evaluated at nominal. A functional or structural check records its vectors
or routed revision.

## Row table

Target and Stretch are reproduced verbatim in the repository `README.md`;
the two tables are kept identical row for row. Min / Typ / Max give the
applicable bound with its unit; "—" marks an inapplicable field and "OPEN"
an unresolved value.

| ID | Parameter | Target | Stretch | Min | Typ | Max | Kind | Partition | Source | Binding corner (expected, unverified) |
|---|---|---|---|---|---|---|---|---|---|---|
| `VDD` | Supply (`VDD`, `sg13_lv` CMOS) and temperature | 1.2 V ± 10 % (1.08–1.32 V) across −40 °C to +125 °C on `sg13_lv` devices | — | 1.08 V; −40 °C | 1.20 V; 27 °C | 1.32 V; 125 °C | Det | both | (P) Liberty corners, process spec, model card; (S) sibling `VDD` | the rails and temperature ends themselves |
| `ENT-SRC` | Entropy source | N free-running starved ring oscillators in `sg13_lv`, each with its own sampler, the sampled bits XOR-combined; N set by the sizing law at the entropy-binding corner. Final N is **OPEN** pending loaded-array qualification | metastability hybrid as a secondary tap on the ring core | N = 2 (injection tolerance) | N: **OPEN** | N = 6 (false-alarm budget) | Stat | analog | (S) sibling `ENT-SRC` topology; (L) Sunar–Martin–Stinson for N ≥ 2; (E) N ≤ 6 | entropy-binding corner |
| `H-RAW` | Raw min-entropy (`H_min` per raw bit, stochastic noise model) | ≥ 0.50 bit/sample at the rated sample clock, worst-case PVT and mismatch | ≥ 0.75 bit/sample | 0.50 bit/sample | — | — | Stat (corner and Monte Carlo) | analog | (S) sibling proposed target; (L) Baudet et al. for the planning expression; (E) M = 1.5 | `mos_ss` / 125 °C / 1.08 V |
| `RAW-TAP` | Raw tap and sample-clock window | Unconditioned, un-gated raw-bit tap at the sampler output, always available. Fixed sample clock `f_s`: 8.0 MHz ≤ `f_s` ≤ `f_s,max`, where `f_s,max` is the ceiling the sizing law sets at the entropy-binding corner. The final ceiling is **OPEN** pending loaded-array qualification | — | 8.0 MHz | — | `f_s,max`: **OPEN** | Det (never gated) + Stat (`f_s,max`) | both | (S) sibling `RAW-TAP`; (E) the 8.0 MHz floor is the RATE floor × K | entropy-binding corner for `f_s,max` |
| `COND` | Conditioner | CRC-32 LFSR compressor, polynomial `0xEDB88320`, state cleared per block, K = 4 (128 raw bits in, one 32-bit word out) | K = 8 (256 in); a vetted conditioner | 128 bits in | 128 : 32 | 32 bits out | Det | digital | (S) sibling `COND`, process-independent; (R) known-answer vector reproduced in DR-0001 | — |
| `H-COND` | Conditioned output min-entropy | ≥ 0.99 bit/bit, credited per SP 800-90B §3.1.5.2 for a non-vetted conditioner; raw bypass tap preserved for SP 800-90B testing | full-entropy credit through a vetted conditioner | 0.99 bit/bit | — | 0.999 bit/bit (the non-vetted cap) | Stat | digital | (L) SP 800-90B §3.1.5.2; (S) sibling `H-COND` | follows H-RAW |
| `HT` | Health tests (NIST SP 800-90B §4.4) | Hardware RCT and APT on the raw stream, window W = 1024, false-alarm rate α ≤ 2⁻³⁰ per evaluation per test (per-test design point 2⁻⁴³, so that all N + 1 per-sample tests and the APT stay inside a 2⁻⁴⁰ block budget for N ≤ 6), plus a per-ring liveness RCT on each ring's own sampled bit, start-up qualification, and a sticky fault flag. Cutoffs at the provisional design point: C_RCT = 87, C_APT = 828, C_LIVE = 1076 per ring | — | W = 1024 samples | α_test = 2⁻⁴³ | α = 2⁻³⁰ per evaluation | Det (cutoffs) + Stat (rate check) | digital | (L) SP 800-90B §4.3, §4.4; (S) sibling `HT`; (E) α design point, H₀ = 0.5, H_ring = 0.04 | — |
| `TTFV` | Time to first valid word | ≤ 150 µs from the enable edge to the first accepted word at `f_s` = 8.0 MHz with `data_ready` high | — | — | — | 150 µs (1200 clocks) | Det (cycle count) + corner (ring start-up) | both | (S) sibling proposed target and its 1205-clock bench record; (E) the inherited design point | worst ring start-up at 8.0 MHz |
| `RATE` | Conditioned throughput | ≥ 2.0 Mbit/s sustained at the conditioned port (`tt`, 1.2 V, 27 °C analog, `f_s` = 8.0 MHz, `data_ready` high) | ≥ 10 Mbit/s (`f_s` = 40 MHz, inside `f_s,max`) | 2.0 Mbit/s | 2.0 Mbit/s at 8.0 MHz | — | Det (count) + corner (`f_s,max`) | both | (S) sibling proposed target; (E) the operator's floor, kept | nominal for throughput; entropy-binding tuple for the clock ceiling |
| `INJ` | Supply-ripple resilience | With ±30 mV sinusoidal `VDD` ripple from 10 kHz to 200 MHz, the H-RAW floor holds or the first health-test trip gates conditioned output within 2048 samples | — | −30 mV; 10 kHz | — | +30 mV; 200 MHz; 2048 samples | Stat (corner and Monte Carlo) | analog | (S) sibling proposed target; (L) Markettos–Moore for the threat | entropy-binding corner |
| `PWR` | Active power (`tt`, 27 °C analog, 1.2 V) | ≤ 1.0 mW with `enable` high, rings running, 50 fF loads, conditioned stream flowing | ≤ 0.4 mW | — | — | 1.0 mW | Det (at nominal; corner envelope reported, not bounded) | both | (S) sibling proposed target; (E) planning split | nominal point (as stated) |
| `AREA` | Area (block bounding box) | **OPEN.** Set from final digital, analog and integration area evidence under "Area budgets" | — | — | — | **OPEN** | Det | both | (P) gate-equivalent size; (S) sibling proposal as comparison data only | — |

## Row status

| ID | Status | Scope (what the row fixes) / performance (what it bounds) | What stays open |
|---|---|---|---|
| `VDD` | RATIFIED (operating box and corner axes) | scope: supply and temperature range on `sg13_lv` | evidence of operation across the PVT grid |
| `ENT-SRC` | RATIFIED (topology only). Non-integer nominal frequency ratios and one supply branch per ring PROPOSED. N **OPEN** | scope: sample each free-running starved ring, then XOR the samples. The sizing law and N range remain proposed | final N, ring cell, stage count and period (#3), sampler load (#4) |
| `H-RAW` | PROPOSED (target), unmeasured | performance: the 0.50 floor | the acceptance model (open items 1, 2, 5), `a` and `E_cycle` on this pin (#3) |
| `RAW-TAP` | RATIFIED (internal never-gated tap only). External raw access and clock window PROPOSED, ceiling **OPEN** | scope: keep the unconditioned bit available inside the block in every enabled state, including `fault`. The 8.0 MHz floor remains proposed | [external raw access](#raw-validation-access) (open item 8); `f_s,max` (#3, #4) |
| `COND` | RATIFIED (bit-exact CRC-32 128:32 function only) | scope: K = 4, state cleared per block, serial model in DR-0001 §5 | implementation evidence and separate H-COND assessment |
| `H-COND` | PROPOSED (target), unmeasured | performance: 0.99 bit/bit | the joint block bound and `h′` (open item 4) |
| `HT` | RATIFIED (test structure, W = 1024, qualification rule and failure policy). α, cutoff formulas and values, and L = 1076 PROPOSED | Raw RCT and APT (W = 1024), per-ring liveness RCT. Start-up and requalification require `L = max(W, C_RCT, max_i C_LIVE[i])` consecutive trip-free valid samples. A sample counts toward `L` or any test history only if its sampler captured it after the first `n_settle` clocks of the current enabled interval and it has passed both synchronizer stages. Gate and flush on first trip, requalify and latch on retrip | track sample validity from the sampler in the imported RTL, model and start-up trace ([open item 9](#open-items)), settling delay, final cutoffs and L, `H_ring` (#3), conditional restart bounds (open item 5) |
| `TTFV` | PROPOSED (target), unmeasured | performance: 150 µs | `H_ring` through L, ring settling (#3, #4); see "TTFV budget" |
| `RATE` | PROPOSED (target), unmeasured | performance: 2.0 Mbit/s | `f_s,max` (#3) |
| `INJ` | PROPOSED (target), unmeasured | performance: ±30 mV, 10 kHz–200 MHz, 2048 samples | swept-point entropy, locked-state coverage (open item 5) |
| `PWR` | PROPOSED (target), unmeasured | performance: 1.0 mW | N (#3), digital activity (#5, #6) |
| `AREA` | PROPOSED (budget), **OPEN** (no number) | — | final analog, digital and integration budgets |

## Bounded claims

What this specification does and does not guarantee, so that no row reads
stronger than its argument. Each item is inherited from the sibling's
bounded claims at the import pin and re-stated for this process.

- **Entropy credit.** Nothing in this document establishes a min-entropy
  bound for the sampled-XOR output. Until open items 2 and 5 close, H-RAW is
  an *unmeasured target*, simulated jitter is an **estimate** of
  unquantified error, and the credited conditioned entropy is the SP
  800-90B §3.1.5.2 minimum `min(Output_Entropy, 0.999·n_out, h′·n_out)`,
  where `h′` is the **measured** entropy-per-bit estimate of the conditioned
  stream. Multiplying a per-sample figure by 128 requires a joint bound over
  the 128 samples under serial dependence; absent it, no `h_in = H·128`
  credit is claimed.
- **Liveness and false alarms.** The false-alarm intervals under "Health-test
  parameters" apply under the healthy-source assumptions stated there. The
  retrip interval also needs conditional probability bounds after a first
  trip; those bounds and the per-ring cutoff remain open (open item 5).
- **Injection.** The INJ target applies at the swept points and uses the
  first health-test trip, which gates the conditioned output, for the
  2048-sample deadline. A balanced, periodic lock can pass RCT, APT and
  liveness; the bench records that negative control's response. A
  continuous-band claim needs evidence covering the gaps between sweep
  points.
- **Start-up margin.** At 8.0 MHz the proposed 150 µs allows 1200 clocks.
  At the provisional L = 1076 the imported netlist took 1205 clocks.
  Counting only valid samples raises the projection to 1207 clocks for the
  digital core alone and 1208 behind the candidate sampler, eight over
  before ring settling. The [TTFV budget](#ttfv-budget) requires
  `L + n_settle ≤ 1068` with that sampler.
- **Throughput.** The RATE floor requires one word every 128 samples with
  `data_ready` high *and* an `f_s,max` above 8.0 MHz. The digital cadence is
  inherited and bench-verified on the sibling. DR-0002 estimates a ceiling
  for the unloaded ring candidate. The final ceiling requires evidence for
  the loaded array.
- **Power, area, supply.** `PWR` is recorded as loaded supply current with
  the digital activity stated; `AREA` is read from the *composed* GDS; the
  power grid is closed by LVS and ERC on routed supplies and body ties, not
  by a P&R response alone.

## Test conditions

What each row is measured on, with what, and what would count as evidence.
"Pre-silicon" evidence is an append-only record under `sim/` or
`verification/`; "silicon" evidence is a record under `measurements/`. A row
whose only evidence can be silicon says so and is not claimed earlier.

| ID | Test condition and external model | Pre-silicon evidence (an estimate) | Silicon evidence | Flag |
|---|---|---|---|---|
| `VDD` | Verify the analog operating box across the full analog grid with the specified ideal supply; check digital timing at the three paired Liberty corners | Analog run manifest covering every tuple; STA reports for the three libraries | operating-life and corner characterization | — |
| `ENT-SRC` | Ring array sized by the law under "Entropy model and sizing law"; rings at non-integer nominal frequency ratios; each ring on its own supply branch from the block rail | jitter-energy characterization of the delay cell (`a`, `E_cycle`) and sampler aperture across the full analog grid; mismatch Monte Carlo | — | `GATE` |
| `H-RAW` | Screen the full analog grid at the rated sample clock, characterize the entropy-binding tuple with calibrated transient noise and assess mismatch yield at each selected tuple | Validated conditional min-entropy bound from characterized jitter, with the trial records and independence evidence the bound needs; the deterministic runs under INJ as negative controls | SP 800-90B §6 IID/non-IID estimators on the raw tap | `GATE` |
| `RAW-TAP` | `f_s,max` computed from the measured `a`, `E_cycle` and sampler resolution at the entropy-binding corner with margin M = 1.5, and published in the characterization report; internal tap checked at the digital core's `raw_bit` and `raw_valid` in every enabled state including `fault`. External access is not covered until [its method](#raw-validation-access) is decided | sizing tool with a `--check` that re-evaluates the inequality over the measured grid; cocotb raw-tap bench | re-derived from measured jitter | `GATE` |
| `COND` | RTL checked bit-exact against the normative behavioural model; state cleared at every block boundary; each word a function of exactly 128 accepted raw samples | cocotb bench, randomized vectors and the known-answer vector (DR-0001 "Reproduction") | — | — |
| `H-COND` | Evaluate at the H-RAW binding condition using the behavioural raw model and transient-noise raw streams; ≥ 10⁶ conditioned bits; credited per §3.1.5.2 with `n_in` = 128, `n_out` = `n_w` = 32 and a demonstrated joint min-entropy bound over the 128 samples | SP 800-90B §6.1/§6.2 estimators on the simulated stream (design-stage estimate, labelled as such) | SP 800-90B validation on the conditioned output | — |
| `HT` | Raw RCT and APT run undecimated at full `f_s`; the APT uses non-overlapping 1024-sample windows and trips on the cutoff match. Each ring's RCT uses its synchronized `ring_bit[i]` and its own `H_ring`. Stuck-source first-trip bounds: APT ≤ 2048 samples, RCT ≤ 2 × C_RCT, liveness ≤ 2 × C_LIVE | Directed cutoff tests for C − 1 versus C for all three test types; the implementation rate check of the sibling (fair IID bits at elevated α); the RTL trace against the model | health-test counters read over operating life | — |
| `TTFV` | From the enable edge (or the edge that accepts `clear_fault`/`test_req` while enabled) through ring settling, synchronization, qualification and the first transfer, at 8.0 MHz with `data_ready` high | Ring start-up transients across the analog grid; cocotb cycle count; the arithmetic under "TTFV budget" | — | `HIGH-RISK` |
| `RATE` | Count accepted words over ≥ 10⁶ sample periods with `data_ready` high at nominal and 8.0 MHz (40 MHz for stretch); report words/s and bit/s | Gate-level simulation of the digital partition; `f_s,max` from RAW-TAP must exceed 8.0 MHz for the floor and cover 40 MHz for the stretch | — | `HIGH-RISK`, `GATE` |
| `INJ` | Ripple source `30 mV × sin(2πf·t)` in series with `VDD`; f on a geometric sweep 10 kHz–200 MHz at ≥ 20 points per decade plus a dense set (±5 %, 21 points) around every `f_osc,i`/m and `m·f_osc,i` for m ≤ 16 and every `f_s`/m, m ≤ 16. At each point ≥ 8 transient-noise runs at the binding corner | H-RAW modelled ≥ 0.50 at every swept point, or first trip gating within 2048 samples. Zero-noise controls: common-frequency lock; one stopped ring while `raw_bit` keeps toggling (must trip and retrip with `fault_src[2]` set); non-integer ring ratios | conducted ripple injection on the supply pin | — |
| `PWR` | Average `VDD` current over ≥ 1024 sample periods, all outputs loaded with 50 fF and toggling, `data_ready` high; analog at `mos_tt`/27 °C/1.20 V with typical passive sections, digital at `sg13cmos5l_stdcell_typ_1p20V_25C`; the bound applies to the nominal roll-up, and the analog-grid and three paired digital-corner envelopes are reported separately | SPICE for the analog partition; gate-level activity-based power for the digital partition; roll-up with both terms and both temperatures labelled | current measurement | — |
| `AREA` | Bounding-box area of the top-level block in the committed GDS, guard ring included, pad ring excluded, read from `klt economy` | `klt economy` on the composed layout; synthesized cell area and routed die area reported separately, never interchanged | — | `GATE` (final composed layout) |

## Entropy model and sizing law

The physical model used for H-RAW, RAW-TAP, RATE, PWR and TTFV comes from the
sibling at the import pin. [DR-0002](decision-records/DR-0002-ring-cell-and-count.md)
records simulation estimates of `a`, `E_cycle` and `T₀` for unloaded rings
on this pin (issue #3). The final design still needs loaded-array evidence.

### 1. Device noise to timing jitter

`sg13_lv` devices are PSP 103 cards whose channel noise is set by the
thermal factor `fnto` and the flicker terms `nfalw`, `nfblw`, `nfclw`, `efo`
((P) `sg13g2_moslv_parm.lib` lines 124–126 for the nMOS, 405–407 for the
pMOS; `fnto` 1.0 and 1.85 — identical to the values the sibling quotes at
release v0.3.0).

- An ngspice **transient** of these models contains **no device noise**:
  only explicitly declared `trnoise`/`trrandom` sources contribute. A plain
  transient is deterministic and is never entropy evidence.
- An ngspice **`.noise`** analysis *does* sum the device noise. It is the
  source of every injected equivalent: the output-referred band integral at
  the cell's operating point is the target a noise equivalent must reproduce.
- The equivalent is one shunt-current `trnoise` source per node, amplitude
  **calibrated on the very deck that runs it**; the series-voltage form
  aborts the transient at the first driven edge.
- Flicker is excluded because ngspice's transient noise underestimates 1/f.
  The net error — downward bias from omitting flicker, upward bias from a
  static equivalent on a switching stage — is unquantified on this ring cell.

### 2. Jitter to phase, phase to entropy

For a ring of period `T₀` whose phase performs a random walk, the jitter
accumulated over a sample interval `T_s` is `σ²_acc(T_s) = κ² · T_s` (white
accumulation). With `σ₁² = κ² · T₀` the per-ring normalized phase variance is
`Q₁ = σ₁² · T_s / T₀³`, and Baudet, Lubicz, Micolod and Tassiaux bound the
min-entropy of one sampled bit of that ring by (L, as quoted by the sibling
and gf180-trng DR-0007)

```
H ≥ 1 − (4 / (π² · ln 2)) · exp(−4π² · Q₁)
```

**Status of this expression: a planning estimate, not a bound.** It returns
0.4153 bit/sample at `Q = 0` for a deterministic ring whose true min-entropy
is 0 (the paper's Corollary 1 gives an average conditional *Shannon* entropy
with an asymptotic remainder this expression drops); it describes one sampled
ring, not the XOR of separately sampled bits; and the no-"piling-up" reading
that keeps the single-ring expression with `Q_array = Σ Q_i` inherits both
defects. Consequences, binding on every number below that derives from it:
`Q_H₀`, `f_s,max` and the rate arithmetic are **planning estimates**. For
planning only: `H = 0.5` corresponds to `Q_H₀ = 3.96 × 10⁻³` and `H = 0.75`
to `2.15 × 10⁻²`.

### 3. The sizing law

The proposed sizing law requires `Q_array(T_s) ≥ M · Q_H₀` **at the
entropy-binding corner and rated sample clock**, with `Q_H₀ = 3.96 × 10⁻³` and
`M = 1.5`. `M` is margin on the *model*; it is not sized to cover the
measurement uncertainty on `Q` itself. With the jitter-energy law
`κ² · P_ring = a · k_B · T` (S, gf180-trng DR-0010, its equation `(★)`) and
`E_cycle = P_ring · T₀`:

```
Q_array = a · k_B · T · T_s · P_rings / E_cycle²          N = M · Q_H₀ · E_cycle · T₀ / (a · k_B · T · T_s)
```

The sample-rate ceiling at the entropy floor is linear in total ring power
and in the jitter-energy constant `a`, inverse square in the energy per ring
cycle, and independent of N and ring frequency separately. The proposal
combines three constraints.

1. **Entropy.** The law above, at the entropy-binding corner.
2. **Sampler resolution.** `T₀ ≥ 2 · A_s · margin`, with `A_s` the measured
   setup-plus-hold aperture of the chosen sampler cell on this pin (#4).
   The suitability of the library flip-flop `sg13cmos5l_dfrbp_1` remains
   open pending paired timing evidence; the baseline uses the sibling's
   custom sampler cell.
3. **Injection tolerance.** N ≥ 2 with deliberately non-integer nominal
   frequency ratios, each ring on its own supply branch; SP 800-90B §3.1.6
   counts sampled, XOR-combined rings as one noise source.

`f_s,max` — the RAW-TAP ceiling — is the largest `1/T_s` at which
constraint 1 holds with M = 1.5 at the entropy-binding corner. It is a
ceiling on what an integrator may clock, not a target: above it the H-RAW
floor is void.

**Basis for N (DR-0001 §3).** N is **OPEN**. The proposed range is 2 ≤ N ≤ 6 —
the lower bound by constraint 3, the upper by the HT block budget: at
α_test = 2⁻⁴³ the union bound `(N + 1)·α_test + α_test/W` stays inside
2⁻⁴⁰ only for N ≤ 6 — and its value is `N = ⌈M · Q_H₀ · E_cycle · T₀ /
(a · k_B · T · T_s)⌉` at the binding corner with the measured `a`, `E_cycle`
and `T₀` (#3), cross-checked against the sampler aperture (#4). The
sibling's RTL is built at N = 3 and is parameterized in N.

### 4. What the sibling measured, as comparison data

(S, `sg13g2-trng` `design/starved-ring/README.md` and DR-0002 at the import
pin, a different PDK release.) Reproduced by the
DR-0001 script from the sibling's recorded `a`, `E_cycle` and `T₀`:

| Cell | Tuple | `a` | `E_cycle` | `T₀` | Rings at 8.0 MHz | Ring power at that count | `f_s,max` at that count |
|---|---|---|---|---|---|---|---|
| committed five-stage starved ring | nominal | 11.59 | 11.300 fJ | 1011.0 ps | 12 | 134 µW | 8.4 MHz |
| | slow / hot / low | 11.46 | 8.824 fJ | 1789.9 ps | 12 | 59 µW | 8.0 MHz |
| | fast / cold / high | 12.54 | 14.597 fJ | 644.0 ps | 12 | 272 µW | 8.7 MHz |
| `l050-3s-ob` (three stages + output buffer) | nominal | 13.47 | 7.771 fJ | 658.3 ps | 5 | 59 µW | 9.1 MHz |
| | slow / hot / low | 14.24 | 6.089 fJ | 1170.8 ps | 5 | 26 µW | 9.2 MHz |
| | fast / cold / high | 16.03 | 10.326 fJ | 414.0 ps | 4 | 100 µW | 8.1 MHz |

Read it as a window, not an answer. The jitter-energy constant the sibling
measured (11.5–16) sits well above the gf180 range (1.79–7.32) the sibling's
own first cut was sized against, so on SG13G2 the 8.0 MHz floor was reached
with 4–5 buffered three-stage rings. But the ring count is sized *to* the
floor: at that count the ceiling is 8.0–9.2 MHz, so the 10 Mbit/s stretch at
40 MHz needs about five times the ring power. And nothing here was measured
on this pin: the model files changed after v0.3.0 and `a` is the quantity
that decides whether RATE stands.

## Health-test parameters

Formulas per SP 800-90B §4.4 (L), parameterized in the assessed min-entropy
H so that a change of H is an edit to one parameter. They are inherited
unchanged with the RTL; the cutoffs are **provisional** until the measured
H and `H_ring` from #3 replace the assumptions below.

- **RCT**: `C_RCT = 1 + ⌈(−log₂ α) / H⌉` (§4.4.1).
- **APT**, binary source, window `W = 1024`: the reference counts as match
  one; the match count is bounded under IID by `1 + Binomial(W − 1, 2^(−H))`;
  use the smallest `C_APT ≤ W` whose tail is at most α. The standard's
  spreadsheet recipe uses `Binomial(W, 2^(−H))`; DR-0001 reproduces that
  recipe separately and checks the achieved trip probability.
- **Per-ring liveness RCT**: `C_LIVE[i] = 1 + ⌈(−log₂ α_test) / H_ring[i]⌉`,
  on each ring's own synchronized `ring_bit[i]`.
- **α**: the row's bound is α ≤ 2⁻³⁰ per evaluation, per test (the band SP
  800-90B §4.3 recommends is 2⁻²⁰ to 2⁻⁴⁰). The block runs N + 1 per-sample
  tests and one APT per window, any of which gates output, so the **block**
  budget is 2⁻⁴⁰ and the **per-test design point is 2⁻⁴³**, which keeps the
  block inside 2⁻⁴⁰ for N ≤ 6.

Cutoffs at the design-point H₀ = 0.5, and at the stretch (derived; DR-0001
"Reproduction" recomputes every cell):

| α | H = 0.50: C_RCT / C_APT | H = 0.75: C_RCT / C_APT | H = 1.00: C_RCT / C_APT |
|---|---|---|---|
| 2⁻³⁰ (bound) | 61 / 810 | 41 / 703 | 31 / 609 |
| 2⁻⁴⁰ (single-stream budget) | 81 / 824 | 55 / 719 | 41 / 626 |
| 2⁻⁴³ (per-test design point) | **87 / 828** | 59 / 723 | 44 / 630 |

**Raw entropy assumption.** Until measurements exist, derive the cutoffs from
the H-RAW floor, **H₀ = 0.50 bit/sample** — the same number the H-RAW row
bounds, so a reviewer traces every cutoff to the row's own floor.

**Per-ring liveness assumption.** **H_ring = 0.04 bit/sample**, the
sibling's planning value, gives `C_LIVE = 1076` at α_test = 2⁻⁴³. The
liveness RCT is a run test: `C_LIVE` is the run length at which a ring of
entropy `H_ring` trips with probability at most α_test per evaluation. So a
ring at or above 0.04 bit/sample is, by construction, almost never flagged
— a healthy ring near H_ring = 0.5 sits twelve times above the assumption —
while a stopped ring, whose bit is constant, is flagged on sample 1076
exactly: the value fixes the stopped-ring detection latency (134.5 µs at
8.0 MHz) and, through L, the qualification length and TTFV. It sits at the
degeneracy floor of the raw-stream tests (at the design α the APT has no
valid cutoff at H ≤ 0.04). A lower `H_ring` lengthens L and with it TTFV; a
higher one shortens both and raises the false-alarm ceiling on a degraded
ring. The test detects stopped rings, not degraded ones. The measured
per-ring `H_ring` at the worst corner (#3) replaces it.

### Qualification length and failure policy

[SP 800-90B](https://doi.org/10.6028/NIST.SP.800-90B) §4.3 items 4 and 6
require start-up tests on at least 1024 consecutive noise-source samples
before conditioning. The **source capture** is the edge on which the
per-ring samplers latch the rings. An enabled interval starts on the first
rising edge with reset released and `enable` high (edge 1) and ends on
reset or disable.

On each enable, exclude the first `n_settle` source captures from all test
histories and qualification. This is a fixed delay in sample clocks. Its
value is **OPEN** pending loaded ring measurements (open item 3). The
first eligible capture is on edge `1 + n_settle`. It becomes **valid** at
the tests only after both synchronizer stages, within the same enabled
interval. Keep `enable` and `raw_valid` high throughout settling and fill.

Let `n_samp` be the clocks from capture to the edge on which the first
synchronizer stage takes the sample. The first valid sample reaches all
tests on edge `3 + n_samp + n_settle`. The table assumes zero settling clocks.

| Sample path | `n_samp` | Edge 1 | Edge 2 | Edge 3 | First valid sample at the tests |
|---|---|---|---|---|---|
| Digital bench: the sample is stable at the core's inputs before edge 1, and edge 1 stands for its source capture | 0 | stage one | stage two | tests | edge 3 |
| Candidate [sampler](../design/sampler/sampler.sp) on the same `clk`: Q changes after the rising edge that captures | 1 | sampler | stage one | stage two | edge 4 |

The internal tap shows the reset or pre-enable values (including the
sampler's old Q), then any settling samples. None counts. The first valid
sample starts the raw RCT run, the APT window (reference and first match)
and each ring's liveness run together. `raw_valid` reports tap availability
only. The final sampler and its clocking are open. Changing either means
deriving `n_samp` again.

**Slow start.** The delay expires even if a ring never oscillates. A ring
that stays constant for `C_LIVE` valid samples can trip liveness and, if
it stays constant through the re-run, latch `fault` at power-up. Neither
a trip nor an enabled restart extends or repeats the settling delay.

1. Start-up and requalification require `L = max(W, C_RCT, max_i C_LIVE[i])`
   consecutive trip-free valid samples with all tests active. Begin with
   empty histories on enable. An accepted `clear_fault` or `test_req` clears
   the histories and restarts counting on the next valid sample. The
   provisional `H_ring` gives **L = 1076**. When `W` binds, L = 1024.
2. A first trip of any test gates conditioned output, flushes the
   conditioned path, increments `trip_count` once and re-runs start-up from
   the next valid sample with fresh counters. A trip on any of the `L`
   re-run samples, the last included, latches `fault` and the triggering
   `fault_src` bit. A permanently stopped ring retrips on re-run sample
   `C_LIVE`.
3. The latched path reopens only after `clear_fault` and a passing
   start-up test. The raw tap continues in every enabled state.

**False-alarm model for the block.** Under the healthy-source assumptions,
the union bound on the mean first-trip rate per sample is

```
α_block ≤ (N + 1)·α_test + α_test / W          (RCT + N liveness; APT per window)
```

At α_test = 2⁻⁴³ this is 7.96 × 10⁻¹³ at N = 6 (4.55 × 10⁻¹³ at N = 3),
inside 2⁻⁴⁰ = 9.09 × 10⁻¹³: a modelled mean first-trip interval of at least
1.82 days at N = 6 (3.18 days at N = 3) at 8.0 MHz. The retrip probability
within a re-run of length `L` is bounded by `((N + 1)·L + ⌈L/W⌉)·α_test`
**if** the same per-test bounds hold after conditioning on the first trip;
at L = 1076 and N = 6 that is 8.57 × 10⁻¹⁰. These are conditional examples;
the full calculation uses the configured L and a conditional bound supported
by data.

**Degeneracy floor.** `C_APT` cannot exceed W. At 2⁻⁴⁰ it reaches 1024 at
H = 0.04 and no valid cutoff exists at H ≤ 0.03; at 2⁻⁴³ none exists at
H ≤ 0.04: the APT could never trip. The parameterization is meaningful only
for H ≳ 0.06. If the measured H lands below that, the response is structural
(decimation ahead of the tests, a larger W, or fixing the source) by
superseding record — never a lower row of the table.

## TTFV budget

The row's events, then its arithmetic at 8.0 MHz, so a reviewer can
recompute it or see the shortfall.

**Counting convention.** The start event is edge 1. A clock count is the
number of the transfer edge, so it includes the start edge. The committed
records and the **1200-clock** budget use this count. Elapsed time is one
period shorter: `(transfer edge − 1) × T_s`, with `T_s` = 125 ns. The
budget is therefore one period stricter than 150 µs of elapsed time, which
ends on edge 1201.

- **Start event**: the rising `clk` edge that samples `enable` = 1 with
  `clear_fault` released, or the edge that accepts `clear_fault` or
  `test_req` while enabled (a restart edge).
- **Endpoint**: the first rising `clk` edge on which a transfer occurs
  (`data_valid` and `data_ready` both 1), with `data_ready` held high from
  the start event.
- **Validity**: `data_valid` is low from the start event until the start-up
  test has passed on `L` valid samples and one conditioner block of 128
  samples has been collected and enqueued; no word from before the restart
  can become valid.

The enable budget assumes uninterrupted operation with no trips. A restart
while already enabled, with a valid sample in every stage, uses the next
valid sample and needs no new fill.

| Term | Clocks | Source |
|---|---|---|
| Ring start-up settling, `n_settle` | **OPEN** | Number of source captures excluded on each enable before qualification can begin. Zero in the digital bench. See #3 and #4. |
| Sampler latency, `n_samp` | 1 with the candidate sampler, 0 in the digital bench | Clocks from the source capture to the first synchronizer stage ([sample paths](#qualification-length-and-failure-policy)) |
| Synchronizer latency, `n_sync` | 2 | Like `n_samp`, these clocks precede qualification on enable and re-enable. |
| Start-up qualification, `L` | 1076 (provisional) | `max(W, C_RCT, max C_LIVE)` at the design point above; 1024 when `W` binds |
| Conditioner collection | 128 | K = 4 × 32 bits (COND row) |
| Output overhead, `n_out` | 1 | the edge on which the completed word is transferred |
| **Budget arithmetic** | `n_settle + n_samp + 2 + L + 128 + 1` | From enable through the first accepted word |

### First transfer with zero settling time

| Path | `n_samp` | L | Valid samples at qualification | Qualification edge | Transfer edge (clock count) | Against 1200 clocks | Elapsed time at 8.0 MHz |
|---|---|---|---|---|---|---|---|
| Imported core | 0 | 1076 | 1074 | 1076 | 1205 | 5 over | 150.500 µs |
| Imported core | 1 | 1076 | 1073 | 1076 | 1205 | 5 over | 150.500 µs |
| Required path | 0 | 1076 | 1076 | 1078 | 1207 | 7 over | 150.750 µs |
| Required path | 1 | 1076 | 1076 | 1079 | 1208 | **8 over** | 150.875 µs |
| Required path | 1 | 1068 | 1068 | 1071 | 1200 | 0 left | 149.875 µs |
| Required path | 0 | 1024 | 1024 | 1026 | 1155 | 45 left | 144.250 µs |
| Required path | 1 | 1024 | 1024 | 1027 | 1156 | 44 left | 144.375 µs |

**Recorded result.** Only the first line is a recorded trace. The throughput
bench presents the first sample before edge 1 (`n_samp` = 0), then supplies
a pseudorandom stream with N = 3 and `data_ready` high. The
[local netlist record](../verification/records/throughput/20261231-075843-9805bd95.json)
shows the first transfer at zero-based cycle 1204, which is edge **1205**
and 1204 periods after the start edge. The
[imported core](../rtl/trng_digital.v) starts counting on edge 1. After
reset it counts two reset values, and behind the candidate sampler also the
old Q. After a disable it counts values captured before the re-enable. The
core and model therefore fail the qualification rule even when L exceeds
1024.

**Projections.** The [spec test](tests/test_spec_tables.py) drives the
pinned model with the actual enable sequence. A separate reference feeds
only eligible samples into the health tests and conditioner. At L = 1076
the digital core alone needs 1207 clocks under that rule. The composed
path with the candidate sampler needs **1208 clocks**,
eight over the budget before settling. With that sampler, meeting the
target requires `L + n_settle ≤ 1068`. At L = 1068 this needs
`H_ring ≥ 43/1067` (about 0.0403) and leaves no settling time. When W binds
(`H_ring ≥ 43/1023`, about 0.0420), 44 clocks remain for settling. TTFV
stays `HIGH-RISK` pending #3's measurements and the corrected traces (open
item 9). Any bound change requires a superseding decision record.

### Example with one settling clock

With the candidate sampler the tap presents capture 1 on edge 4. The tests
skip it and start with capture 2 on edge 5. At L = 1024 they qualify on
edge 1028 and the first transfer is on edge 1157 (144.500 µs). The actual
settling time still needs measurement.

## Area budgets

AREA is **OPEN**: no number is proposed. It traces to three budgets, each
with its assumptions and its open entries stated, and it keeps synthesized
cell area and routed die area apart — they differ by the routing overhead,
and the sibling's proposal failed precisely by conflating them.

The [issue #5 synthesis record](../flow/records/20261228-214144-2063363/record.md)
and [issue #6 routing record](../flow/par/records/20261229-021601-6ac3c36/record.md)
cover the same provisional digital configuration (N = 3, K = 4, L = 1076).
The final digital, analog and integration budgets are open.

| Budget | What it is | Here | SG13G2 comparison data (S) |
|---|---|---|---|
| Digital — synthesized cell area | Yosys `area_um2`: the sum of the mapped cells' LEF areas, before placement | 17,383.46 µm², provisional (#5, R) | 17,387.09 µm² (0.017387 mm², 2,396 GE) at N = 3, K = 4, L = 1076: 940 instances, 214 flip-flops, 25 cell types, `sg13g2_stdcell` typ 1.20 V/25 °C |
| Digital — routed core area | The placeable core of the routed die | 42,424.3 µm², provisional (#6, R) | 42,424 µm² |
| Digital — routed die area | The die the router drew around that core | 46,859.3 µm², provisional (#6, R) | 46,868 µm² (**0.046868 mm²**), utilization 44.8 %, wirelength 30,909 µm, 987 logic and buffer instances |
| Analog | Rings (N × cell area), N samplers, the XOR combiner, the starve bias — scales with N and the cell #3 chooses | **OPEN** — no schematic, no layout | none recorded |
| Integration | Guard ring, filler, supply straps, decoupling if any | **OPEN** | none recorded |
| **Block bounding box** | The AREA row's reading: `klt economy` on the composed GDS, guard ring in, pad ring out | **OPEN** | the sibling proposes ≤ 0.04 mm² (stretch ≤ 0.02 mm²); its routed digital die alone is 0.0469 mm² |

**Assumptions and what carries over.** 1 gate equivalent is
`sg13cmos5l_nand2_1` at 1.92 × 3.78 µm = **7.26 µm²** (P,
`sg13cmos5l_stdcell.lef`); a `sg13cmos5l_dfrbpq_1` register is 12.96 × 3.78
µm = 6.75 GE. The digital partition this repo imports is the sibling's RTL,
and `sg13cmos5l_stdcell` is that library migrated (release notes rev0.1.4:
"migrated from the library `sg13g2_stdcell`"), with the same cell geometry —
so the sibling's **synthesized** cell area is a fair comparison at the same
N and parameters. Its **routed** die is not carried over: this process has
five metals (Metal1–4 and TopMetal1) where SG13G2 has seven, with no
TopMetal2. Issue #6 records the provisional power grid for this stack. The
sizing guides the sibling used — digital ≤ 0.020 mm² placed, analog
≤ 0.015 mm², integration ≤ 0.005 mm² — are (E) planning splits, not
evidence, and are not adopted as numbers here.

## Power delivery (digital partition)

Follow the three-read procedure in [`flow/README.md`](../flow/README.md) on
the same routed digital revision: `power.pdn: true` in the P&R response,
`power_connectivity.status: "match"` in a gate-level `klt lvs`, and a `klt
erc` supply read with one island per supply and zero `missing_tie`.

The SG13G2 power preset straps vertical TopMetal1
and horizontal TopMetal2. SG13CMOS5L's technology LEF removes TopMetal2 and
Metal5 (P, `sg13cmos5l_tech.lef`: "Removed: Via4, Metal5, TopVia2,
TopMetal2"), and its TopMetal1 is **horizontal** (pitch 3.28 µm, 2.0 µm
thick, 21 mΩ/□). The library has no separate tap or endcap master (P, the
84-cell list: `fill_*`, `decap_*`, `tiehi`/`tielo`, no `tapcell`/`endcap`),
so the body ties must be shown in routed ERC. The
[issue #6 routing record](../flow/par/records/20261229-021601-6ac3c36/record.md)
uses Metal1 row rails and Metal4 and TopMetal1 straps for the provisional
digital configuration. It reports LVS supply match, one ERC island per supply
and zero missing ties. Repeat the three reads on the final routed revision.

## Evidence rules

- **Append-only.** A re-run is a new record; a result is superseded by a
  later record that says why, never by deletion.
- **Identify the evidence for each claim.** Record the applicable analog
  tuple, digital timing corner, functional test or layout revision from the
  row's test condition. Label the nominal power result and its
  characterization envelopes separately.
- **Physical noise, and its absence.** An entropy claim rests on
  transient-noise runs with calibrated physical noise. The same benches
  carry deterministic zero-noise and locked-oscillator negative controls,
  and the health tests' response to them is recorded. A health test that
  does not trip on a zero-noise stream is a finding to record, not to hide.
- **A bitstream that looks random proves nothing.** No health-test cutoff is
  tuned to make a run pass.
- **Digital verification.** Use cocotb to check RTL bit-exactly against
  the behavioural model. Both must also meet the
  [sample validity rule](#qualification-length-and-failure-policy).
  Their agreement alone cannot close open item 9.
- **Silicon is the final gate.** SP 800-90B validation attaches to measured
  silicon. A simulated min-entropy estimate is not an entropy assessment and
  is never presented as one.

## Changes from the draft

The README table this document replaces was marked `DRAFT`. Differences:

- Every number the draft carried is unchanged — 1.2 V ± 10 %, −40 to 125 °C,
  0.50 and 0.75 bits per sample, 8.0 MHz, 128 raw bits, 0.99 bits per bit,
  window 1024, 150 µs, 2.0 and 10 Mbit/s, ±30 mV, 10 kHz to 200 MHz, 2048
  samples, 1.0 and 0.4 mW — with one exception below.
- **Nominal temperature 25 °C → 27 °C** for the analog partition (PWR and
  RATE test conditions). The draft's 25 °C was the digital Liberty corner
  inherited from the sibling; this repository's harness recording gate
  mandates 27 °C, the PDK card's TNOM. The digital partition stays at its
  25 °C typical corner; both temperatures are stated where both partitions
  are quoted. No bound changes (DR-0001, "Alternatives").
- The AREA row was `OPEN` and stays `OPEN`; it now traces to separate
  digital, analog and integration budgets with the sibling's synthesized
  and routed figures labelled as comparison data.
- Rows that the draft carried only as prose are made explicit in the
  sections: the external boundary and load model, the corner matrix, the
  entropy model and sizing law, the health-test formulas with their
  assumptions, the TTFV budget and the power-delivery reads.
- The PDK pin is IHP-Open-PDK `dev` `f7bca326` with the SG13CMOS5L
  differences recorded (no MIM capacitor, MoM capacitors without spread,
  `mm_ok` default 0, five metals, no tap or endcap master).

## Open items

Each names its gate. None blocks design work on the rows it does not touch.

1. **Jitter-energy constant `a`, switched energy `E_cycle` and period `T₀`
   for the loaded array.** DR-0002 records unloaded candidate estimates
   (issue #3). Evidence for the final array gates ENT-SRC, RAW-TAP, RATE,
   PWR and the H-RAW verdict.
2. **Conditional min-entropy bound for the sampled-XOR topology** — not
   derived. Gate for the H-RAW verdict, `Q_H₀`, `f_s,max` and the rate
   arithmetic.
3. **Sampler aperture `A_s` and the sampler's load on the ring.** The
   [baseline campaign](../sim/README.md#sampler-aperture-and-its-load) fails
   one check, and the current mismatch campaign is characterization only.
   Qualifying the loaded sampler gates the ring period, final N,
   `n_settle` and `n_samp`.
4. **Block entropy bound and `h′` for the conditioned output** — not derived
   or measured. Gate for H-COND and the non-vetted credit rule.
5. **`H_ring`, the conditional restart bounds, locked-state coverage and the
   calibration error of the switched-cell noise equivalent** — unmeasured or
   unargued. Gate for `C_LIVE`, L, TTFV, the false-latch interval, any
   continuous-band INJ claim and any use of simulated jitter as a bound.
6. **Final digital area and power.** Issues #5 and #6 record synthesis and
   routing for the provisional digital configuration. Final area and
   activity-based power gate AREA and the digital term of PWR.
7. **Transient-noise replay and independence** — open for the `trnoise`
   source; mismatch draws have their own recordable seeds.
8. **External raw access** — the method that keeps validation samples out of
   normal output is undecided ([Raw validation access](#raw-validation-access)).
   Gate for ratifying external access and for the silicon H-RAW evidence
   taken through it.
9. **Sample validity in the imported core.** The fix belongs in
   [`sg13g2-trng`](https://github.com/2AMLogic/sg13g2-trng/tree/2a336c4204adcde15fb93da70fcb34f1198edac3).
   Correct `rtl/trng_digital.v`, `verification/digital_model.py` and the
   start-up trace in `verification/digital/test_digital.py` together. Track
   validity from the [source capture](#qualification-length-and-failure-policy)
   through both synchronizer stages. Exclude the first `n_settle` captures
   on every enable without delaying `enable` or `raw_valid`. Record these
   traces separately. Each pair of edges is for L = 1024 / 1076.

   | Trace | `n_samp` | `n_settle` | First valid sample at the tests | Qualification edge | First transfer |
   |---|---|---|---|---|---|
   | Digital core, sample stable before edge 1 | 0 | 0 | edge 3 | 1026 / 1078 | 1155 / 1207 |
   | Composed, one rising-edge sampler register per ring on the same `clk`, then XOR | 1 | 0 | edge 4 | 1027 / 1079 | 1156 / 1208 |
   | Same composed path with one settling clock | 1 | 1 | edge 5 | 1028 / 1080 | 1157 / 1209 |

   Run each after reset and after disables of one clock and of three or more
   clocks, with the sampler's old Q and the disabled inputs nonzero. Verify
   the exact disable duration and the tap from edge 1. Until
   the first valid sample, the raw RCT, the APT, every ring's liveness
   history and the qualification count must stay empty while the tap stays
   available. A `clear_fault` or `test_req` during settling or fill must not admit
   an earlier sample. Then update the
   [import pin](../verification/upstream.json), rerun the benches here and
   record the first transfers with `data_ready` high. This gates HT and
   TTFV evidence.
