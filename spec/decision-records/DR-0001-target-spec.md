---
dr: DR-0001-target-spec
title: sg13cmos5l-trng target specification — design scope and proposed performance targets
status: RATIFIED
date: 2026-12-28
deciders: "Independent EE and market reviewers on the ratifying PR head for issue #1"
supersedes: n/a (this is the first decision record; it replaces the README's DRAFT target table)
superseded_by: n/a
related: "issue #1 (origin), #2 (PDK connection and smoke run), #3 (ring jitter, cell and N), #4 (sampler window and load), #5 (synthesis), #6 (place and route); spec/target-spec.md (the row table this record argues); README.md (the same rows, verbatim); sg13g2-trng DR-0001 and DR-0002 at ef5495f; gf180-trng DR-0010 at 5dccfbd6"
---

# DR-0001: sg13cmos5l-trng target specification

## Status

**RATIFIED in part.** Only the five design decisions in [§12](#12-ratified-scope)
become binding when the reviewed head merges. All performance targets remain
proposed or open. No row is claimed met.

The Builder drafted this record on 2026-12-28 for issue #1. Under the
[January 1 ruling](https://github.com/2AMLogic/sg13cmos5l-trng/issues/1#issuecomment-8282948780),
the EE and market reviewers must approve the same PR head containing this
status change in separate sessions. Neither may have authored the PR or
the design. [Verify both approvals and reviewer independence](../README.md#verifying-dr-0001)
and check that `2am/ratification` is green on that SHA before merge.
A push requires fresh reviews and evidence of independence. Issue #1
needs no separate operator approval.

- The PDK-connection smoke run
  (`sim/ring-smoke/records/20261228-200404-ffe5017.md`) supports no entropy,
  jitter or specification claim.
- The [synthesis](../../flow/records/20261228-214144-2063363/record.md)
  and [routing](../../flow/par/records/20261229-021601-6ac3c36/record.md)
  records cover provisional digital parameters (issues #5 and #6). The
  entropy-source schematic and composed layout are pending.
- Design work may proceed against proposed targets. Compliance requires
  append-only evidence. Any later bound change requires a **superseding
  decision record**. No later result relaxes a row to make itself pass.

## Context

The repository opened with a README target table marked `DRAFT — engineering
to ratify, see issue #1`: twelve rows carrying starting values inherited from
the sibling `sg13g2-trng` for a 1.2 V `sg13_lv` true random number generator
— supply and temperature, entropy source, raw and conditioned min-entropy,
raw tap, conditioner, health tests, time to first word, conditioned rate,
supply-ripple resilience, power and area. Issue #1 asks for a versioned
target specification in `spec/`, a decision record behind it, and a README
table that matches both.

Three facts shaped how that was done.

**The models are shared; the results are not.** SG13CMOS5L's `sg13_lv`
model libraries are symlinks into `ihp-sg13g2/` of the same IHP-Open-PDK
commit, so the device physics the sibling measured on SG13G2 is the best
available comparison — but three of those files changed after release
v0.3.0 (per the check recorded on issue #3: a `gauss()` term in
`sg13g2_moslv_stat.lib`; an `mm_ok` default moved from 1 to 0 in
`sg13g2_moslv_mod.lib` and `sg13g2_moslv_mod_mismatch.lib` — the latter
re-read at this pin for this record), the PSP Verilog-A sources differ by
hash, and this repository pins a later commit (`f7bca326`).
[DR-0002](DR-0002-ring-cell-and-count.md) records issue #3's ring simulations on
this pin. The resulting cell and count are provisional pending loaded-array
qualification.

**The fleet has built this block three times, and the rate and area rows
fell each time.** gf180-trng ratified a raw rate above 1 Mbit/s and moved it
to above 2 kbit/s once it had measured its ring jitter (DR-0010, DR-0011);
sky130-trng settled at 50 kbit/s behind a measured combiner ceiling; both
missed their area rows by 2.5–3.5×. On SG13G2 the sibling's routed digital
partition alone is 46,868 µm² (0.046868 mm²) at N = 3 against its proposed
0.04 mm² whole-block bound, and its start-up is 1205 clocks at 8.0 MHz
(150.5 µs elapsed) against a proposed 150 µs. A third target spec that ignored that
history would be a draft with a ratification date on it.

**The backend is different.** SG13CMOS5L is the CMOS-only, five-metal
derivative of SG13G2: no HBT, no MIM capacitor, no TopMetal2 or Metal5, MoM
capacitors without a characterised spread, and a standard-cell library
migrated from `sg13g2_stdcell`. The specification records each of these
where it touches a row.

The research behind this record was done against the sources themselves:
the PDK files at the pinned commit (the tarball's SHA-256 verified against
`sim/pdk.json`, and the installed tree compared file by file), the sibling's
committed records at its import pin, and gf180-trng's rate decision at its
pin. Each source class is labelled (P), (S), (L) or (E) as in the spec; (R)
marks a record in this repository. Every number that is arithmetic on other
numbers is derived, and the reproduction script at the end recomputes it.

## Decision

The [twelve rows](../target-spec.md#row-status) retain their original
bounds. Sections 1–11 give the rationale and planning assumptions. Section
12 defines which parts of the rows bind the design.

### 1. Entropy source: sample each ring, then XOR — and the basis for N

The noise source uses **N free-running, series-starved ring oscillators of
`sg13_lv` inverters. Each ring has its own sampler on the common sample
clock. XOR combines the N sampled bits into one raw bit.** This matches
the sibling's `ENT-SRC` topology and preserves its N + 1 crossings, one
per ring plus the combined bit. It belongs to the
XOR-combined ring-array family whose tolerance to active attacks Sunar,
Martin and Stinson analyzed (L), and it is the form SP 800-90B §3.1.6 names
when it counts sampled, XOR-combined rings as one noise source.

**N is OPEN.** The proposed sizing law (§3) sets a range of 2 ≤ N ≤ 6.
Measurements determine the final count.

- **Lower bound, N ≥ 2** — for injection tolerance, the sizing law proposes
  at least two rings with non-integer nominal frequency ratios and one
  supply branch per ring (L, Markettos–Moore).
- **Upper bound, N ≤ 6** — the health-test block budget. The block runs
  N + 1 per-sample RCTs and one APT per window; at the per-test design point
  α_test = 2⁻⁴³ the union bound `(N + 1)·α_test + α_test/W` stays inside the
  2⁻⁴⁰ block budget only for N ≤ 6 (at N = 6 it is 7.96 × 10⁻¹³ against
  9.09 × 10⁻¹³; at N = 7 it would be 9.096 × 10⁻¹³, over the 9.095 × 10⁻¹³
  budget). A larger N needs a smaller α_test, which lengthens every cutoff and with them TTFV.
- **Value** — from the sizing law of §3 at the entropy-binding corner:
  `N = ⌈M · Q_H₀ · E_cycle · T₀ / (a · k_B · T · T_s)⌉`, with `a`, `E_cycle`
  and `T₀` measured on this pin by issue #3, cross-checked against the
  sampler aperture and load that issue #4 measures (`T₀ ≥ 2 · A_s · margin`,
  and the ring must still drive its sampler to the rails). The sibling's
  RTL is built at N = 3 and parameterized in N.

**What the sibling measured, as comparison only.** On SG13G2 at release
v0.3.0 (S, `design/starved-ring/README.md`, DR-0002) the committed
five-stage starved ring needs 12, 12 and 12 rings for the 8.0 MHz floor at
nominal, slow/hot/low and fast/cold/high, and the buffered three-stage
candidate `l050-3s-ob` needs 5, 5 and 4; the unbuffered three-stage cells
need 3 to 4 but cannot drive the sampler to its rails. The DR-0001
reproduction script re-derives every one of those counts from the recorded
`a`, `E_cycle` and `T₀`, so the law this record uses is the law that
produced them. **None of it carries to this pin as a result**: DR-0002 is
itself still `PROPOSED` there, the model files changed, and `a` is exactly
the quantity that decides whether the RATE row stands. The sizing-law
constants `Q_H₀ = 3.96 × 10⁻³` and `M = 1.5` are planning estimates (§2).

**Per-ring liveness assumptions** are in §6; they bound N from above through
L and TTFV as well as through the false-alarm budget.

### 2. Physical entropy model — and the raw entropy assumption

The chain, each link labelled by its source:

1. **Device noise.** `sg13_lv` cards are PSP 103 with channel thermal noise
   set by `fnto` and flicker by `nfalw`, `nfblw`, `nfclw`, `efo` (P at this
   pin — `sg13g2_moslv_parm.lib` lines 124–126 nMOS, 405–407 pMOS; `fnto`
   1.0 and 1.85 — the same values the sibling quotes at v0.3.0).
2. **Noise to timing jitter.** ngspice's transient engine contributes no
   device noise for these models; `.noise` does. The timing jitter is the
   `.noise` output-referred band integral at the operating point divided by
   the slew, delivered in a transient by a shunt-current `trnoise` source
   calibrated on the deck that runs (S — sg13g2-dll record 0014, adopted
   with its caveats; `trnoise` takes no seed, S — gf180-trng DR-0031).
3. **Jitter to phase.** White accumulation `σ²_acc(t) = κ²·t`, hence
   `Q₁ = σ₁²·T_s/T₀³` per ring (S — gf180-trng DR-0007).
4. **Phase to min-entropy.** Baudet, Lubicz, Micolod and Tassiaux:
   `H ≥ 1 − (4/(π²·ln 2))·exp(−4π²·Q)` (L, as quoted by gf180-trng DR-0007).
5. **Array.** `Q_array = Σ Q_i` is the planning convention for XOR-combined,
   separately sampled rings.

**Status: a planning estimate, not a bound.** The expression returns
0.4153 bit/sample at `Q = 0` for a deterministic ring whose min-entropy is
0 — Baudet et al.'s Corollary 1 gives an average conditional *Shannon*
entropy with an asymptotic remainder the expression drops — and it describes
one sampled ring, not the XOR of separately sampled bits. So `Q_H₀`,
`f_s,max` and the rate arithmetic are planning estimates, and the H-RAW
**acceptance decision stays open** until a conditional min-entropy bound
valid at low `Q` and for the sampled-XOR topology is derived or cited
(spec open item 2). Lubicz and Fischer's 2024 algorithms (L) are the
reference for that refinement, not a number taken today. The transient
estimate omits flicker, and static calibration can overpredict
switched-stage jitter; the net error on this ring cell is unquantified.

**Raw entropy assumption.** Until measurements exist, every derived quantity
uses the H-RAW floor itself: **H₀ = 0.50 bit/sample**, the row's minimum.
Under the planning expression that is `Q_H₀ = 3.96 × 10⁻³` (the stretch,
0.75, is 2.15 × 10⁻²). Every health-test cutoff in §6 is computed at this
H₀, so a reviewer traces each cutoff to the row's own floor; when the
measured worst-corner H differs, the cutoffs are recomputed and the values
the measured H supports are used. Every entropy figure in this record is a
pre-silicon **estimate**; only silicon measures entropy.

### 3. Sizing law and the sample-clock window

The array is sized so that, at the entropy-binding corner and at the rated
sample clock, `Q_array ≥ M·Q_H₀` with `Q_H₀ = 3.96 × 10⁻³` and `M = 1.5`
(S — gf180-trng DR-0007 §2, adopted as written; a planning threshold). In
its measured form (S — gf180-trng DR-0010, equation `(★)`):

```
Q_array = a · k_B · T · T_s · P_rings / E_cycle²        N = M · Q_H₀ · E_cycle · T₀ / (a · k_B · T · T_s)
```

with `a` the jitter-energy constant (`κ²·P_ring = a·k_B·T`), `P_rings` the
total ring power and `E_cycle` the energy switched per ring cycle. The
sample-rate ceiling is linear in total ring power and in `a`, inverse square
in `E_cycle`, and independent of N and ring frequency separately. The
sizing law applies alongside the sampler resolution criterion and the
injection constraints (§1). The baseline sampler is the sibling's custom
cell (`design/sampler/sampler.sp`), whose aperture is measured here by #4;
the suitability of the library flip-flop `sg13cmos5l_dfrbp_1` is open
pending paired setup/hold evidence on this pin.

The raw sample rate is a **window**, not a point: `8.0 MHz ≤ f_s ≤ f_s,max`.
The floor is the conditioned RATE row times K (2.0 Mbit/s × 4 = 8.0 MHz;
derived). The ceiling is the largest `f_s` at which the law holds with
M = 1.5 at the binding corner; it is computed from #3's measurement,
published with the characterization, and is a ceiling on what an
integrator may clock — above it the raw min-entropy floor is void.

**The rate precedent.** gf180-trng's DR-0010 shows how process evidence
moves the rate: its DR-0007 bound collided with its power row once #32
measured the ring, and the raw-rate row moved to what a minimum-energy
array delivered inside the ratified power. DR-0011 then moved it again on
the starved cell's own jitter energy. The sibling's first-cut sizing
(its DR-0001) needed `a` between about 2 and 3.5 for the 8.0 MHz floor and
measured 11.5–16; this record keeps the operator's 2.0 Mbit/s floor
because nothing measured on this pin contradicts it, flags RATE `HIGH-RISK`,
and names #3 as its gate. Moving the goal before the first measurement would
be "relax the spec to make a result pass", run backwards; the superseding
record is the sanctioned path.

### 4. Raw tap and sampler clock

The raw tap carries the XOR of the sampled ring bits once per sample
clock, before conditioning. It is **never gated** in any enabled state,
including `fault`. Both raw health tests observe it. The sampler uses a
fixed external clock. The entropy rings are the only oscillators in the
block, and there is no divider
(gf180-trng DR-0001 and DR-0012, sky130-trng DR-0004).
[SG13G2 row status](https://github.com/2AMLogic/sg13g2-trng/blob/ef5495feb9416ab2bfa5562f9a6094fd8bbd57d1/spec/target-spec.md#row-status)
ratifies the never-gated tap under `IF`. Its `RAW-TAP` clock window remains
proposed.

**Internal tap and external access are separate decisions.** The never-gated
tap above is internal to the block. It feeds the health tests and supports
fault diagnostics. Access from outside the block stays **proposed**. In the
imported RTL, `raw_bit` carries the same bit the conditioner admits during
normal collection. SP 800-90B §3.2.1 item 5 (L) allows a raw interface to stay
active in normal operation only if its samples are not conditioned into
normal output. Two methods could meet that rule: disable external access
outside validation, or withhold exposed samples from the conditioner. Neither
has been designed or benched here. The spec's
[Raw validation access](../target-spec.md#raw-validation-access) lists what a
later record must show, including across mode changes.

### 5. Conditioner and output-entropy accounting

**32-bit CRC-32 LFSR compressor (Galois, polynomial `0xEDB88320`, state
cleared to zero at every block boundary), K = 4: 128 raw samples in, one
32-bit word out.** One output word is a function of exactly 128 raw samples
and of no earlier sample. K = 8 (256 in) is the stretch's fallback if the
measured raw-stream correlation needs the margin.

**Normative serial model.** Start each block with unsigned 32-bit state
`s = 0`. For each admitted raw bit `b` in acquisition order, oldest first:

```text
feedback = (s & 1) ^ b
s = (s >> 1) ^ (0xEDB88320 if feedback else 0)
```

After updating on sample 128, drive `data[i] = (s >> i) & 1` for i = 0…31.
There is no final XOR or bit reversal. The known-answer block is octets
`00 01 … 0F`, each presented least-significant bit first; its word is
`0x2275A9DD` (reproduced below — the only figure in this record that is a
computation on this repository's own script rather than a quoted source).
The conditioner follows the sibling's FIFO admission and restart rules,
imported with the RTL.

The H-COND row is credited per SP 800-90B §3.1.5.2 (L): for a non-vetted
conditioner `h_out = min(Output_Entropy(n_in, n_out, n_w, h_in), 0.999·n_out,
h′·n_out)`. With §3.1.5.1.2's `Output_Entropy` and, for the arithmetic
illustration only, an assumed joint block bound `h_in = H × 128` at
`n_in = 128`, `n_out = n_w = 32`: 32.00 bit at H = 0.5, 31.98 at H = 0.30,
**31.00 bit per word (0.96875 bit/bit) at H = 0.25**. The 0.99 bit/bit
target (31.68 bit) is met by the `Output_Entropy` term only for
H ≥ 0.2657, and the 0.999 cap (31.968 bit) first binds near H = 0.2928. So
the row requires a demonstrated joint bound over the 128 samples and a
measured `h′ ≥ 0.99`; a per-bit raw estimate alone cannot establish the
joint bound, and the row stays **proposed** (spec open item 4). Full-entropy
credit is reserved for the vetted stretch.

### 6. Health tests: parameters, assumptions and failure policy

Both approved tests on the raw stream, before conditioning, at full sample
rate, undecimated; APT window W = 1024. Cutoffs are formulas in the assessed
min-entropy H, computed by a tool, never hard-coded (L — SP 800-90B §4.4;
the reproduction script reproduces the standard's Table 2 at α = 2⁻²⁰,
941/840/748/664/589, as its check of the APT recipe):

- **RCT**: `C_RCT = 1 + ⌈(−log₂ α)/H⌉` (§4.4.1).
- **APT**: the reference-inclusive count, bounded under IID by
  `1 + Binomial(W − 1, 2^(−H))`; the smallest reachable cutoff whose tail is
  at most α. The standard's separate `Binomial(W, 2^(−H))` spreadsheet
  recipe is also reproduced and its achieved trip probability checked (at
  H = 1 and α = 2⁻⁴⁰ the spreadsheet's 625 exceeds the budget at ≈ 1.125 α;
  626 meets it at ≈ 0.713 α).
- **Per-ring liveness RCT**: `C_LIVE[i] = 1 + ⌈(−log₂ α_test)/H_ring[i]⌉` on
  each ring's own synchronized `ring_bit[i]`, adopted from gf180-trng
  DR-0016 — a stopped ring is a silent entropy collapse the combined tap
  hides.

**Assumptions, stated once so that every cutoff traces to them:**

| Assumption | Value | Basis | What it decides |
|---|---|---|---|
| Raw entropy at the design point | H₀ = 0.50 bit/sample | the H-RAW row's minimum (E, inherited) | `C_RCT = 87`, `C_APT = 828` |
| Per-test false-alarm design point | α_test = 2⁻⁴³ | (E) chosen so that `(N + 1)·α_test + α_test/W ≤ 2⁻⁴⁰` for N ≤ 6; the row's bound is the standard's α ≤ 2⁻³⁰ | every cutoff; the block budget |
| Window | W = 1024 | (L) SP 800-90B §4.4.2 binary alphabet window; the start-up minimum of §4.3 | `C_APT`; the lower bound of L |
| Per-ring entropy for liveness | H_ring = 0.04 bit/sample | (E) the sibling's planning value — see below | `C_LIVE = 1076`, hence L = 1076 |
| Margin on the entropy model | M = 1.5 | (S) gf180-trng DR-0007 §2 | the sizing law, `f_s,max` |

**The per-ring liveness assumption.** `H_ring = 0.04` is the sibling's
planning value, inherited. What the number does: the liveness RCT is a run
test, and `C_LIVE` is the run length at which a ring of entropy `H_ring`
trips with probability at most α_test per evaluation — so a ring at or
above 0.04 bit/sample is, by construction, almost never flagged (a healthy
ring near H_ring = 0.5 sits twelve times above the assumption, and its
liveness false alarm is negligible), while a stopped ring, whose bit is
constant, is flagged on sample `C_LIVE = 1076` exactly. The value therefore
fixes the stopped-ring detection latency — 1076 samples, 134.5 µs at
8.0 MHz — and, through L, the qualification length and TTFV. It sits at the
degeneracy floor of the raw-stream tests (at the design α the APT has no
valid cutoff at H ≤ 0.04; spec "Degeneracy floor"), the lowest entropy the
parameterization is defined for. The trade-off: a lower `H_ring` lengthens
`C_LIVE` and with it L, TTFV and every re-run; a higher one shortens them
and raises the false-alarm ceiling on a degraded ring. Note what the test
does not do: it detects stopped rings, not degraded ones — a ring fallen to
H = 0.1 is flagged with probability `2^(−0.1 × 1075)` per evaluation, never
in practice. **It is provisional.**
The measured per-ring `H_ring` at the worst corner (#3) replaces it, and
with it `C_LIVE`, L and the TTFV arithmetic; a reviewer tracing any cutoff
in the table above lands on one of these five assumptions.

**Qualification.** SP 800-90B §4.3 items 4 and 6 require at least 1024
consecutive noise-source samples at start-up, tested before conditioning.
Start-up and requalification require `L = max(W, C_RCT, max_i C_LIVE[i])`
consecutive trip-free valid samples, **1076 at the provisional design
point, 1024 when W binds**. Reset or disable ends the enabled interval.
On each enable, exclude the first `n_settle` source captures from every
history and from L. This fixed delay is **OPEN** pending loaded ring
measurements. Count later captures only after both synchronizer stages
and within the same enabled interval. Keep the internal tap available
from edge 1. A slow or stopped ring can still trip liveness after this
delay and latch `fault` on a retrip at power-up. An enabled restart or
trip does not start another settling delay.

The candidate sampler changes Q after the rising edge that captures. On the
same clock, capture 1 reaches the synchronizer stages on edges 2 and 3 and
the tests on **edge 4**. With one settling clock the tests skip that capture
and start on **edge 5**. In the digital bench there is no settling and the
sample is stable at the core's inputs before edge 1, so testing begins on
edge 3. The
[sample paths](../target-spec.md#qualification-length-and-failure-policy)
give both cases.

The imported RTL and model count from edge 1. When W binds and settling
takes zero clocks they qualify on 1022 valid samples in the digital bench
and 1021 behind the sampler.
[Open item 9](../target-spec.md#open-items) tracks the upstream correction
and the start-up traces.

**Failure policy.** On the first trip, gate conditioned output and flush
the FIFO and CRC even under backpressure. Requalify from the next valid
sample with fresh histories. A second trip on or before sample L latches
`fault`. At `H_ring = 0.04` a permanently stopped ring retrips on re-run
sample 1076. The saturating 16-bit `trip_count` spans enable cycles and
fault recovery; the raw tap remains active while enabled. Under the
healthy-source and conditional restart assumptions, the block's mean
first-trip interval at 8.0 MHz is at least 1.82 days at N = 6 (3.18 days at
N = 3) and the retrip probability within a 1076-sample re-run is at most
8.57 × 10⁻¹⁰ (4.90 × 10⁻¹⁰ at N = 3) — conditional examples; the
conditional bounds themselves remain open (spec open item 5). A first trip
re-runs the start-up test without latching; this departs from both older
siblings' latch-on-first-trip, for the reason the sibling's DR-0001 gives
(a latching RCT at α = 2⁻³⁰ would fault every 134 s at 8 MHz).

### 7. Rate, time to first word, power — and the TTFV finding

- **RATE ≥ 2.0 Mbit/s conditioned** (stretch ≥ 10 at `f_s` = 40 MHz),
  sustained at `tt`, 1.2 V, 27 °C analog, `f_s` = 8.0 MHz, `data_ready`
  high: 8.0 MHz × 32/128. The digital cadence is inherited and
  bench-verified on the sibling (2.0 Mbit/s exactly over 10⁶ sample periods
  at 8.0 MHz, 10.0 at 40 MHz — a zero-delay functional count on a
  pseudorandom stream, not a RATE verdict). **Flagged `HIGH-RISK` and
  `GATE`**: the row also needs `f_s,max` above 8.0 MHz, and the sibling's
  data shows the count sized *to* the floor leaves a ceiling of only
  8.0–9.2 MHz, so the stretch needs about five times the ring power.
- **TTFV ≤ 150 µs at 8.0 MHz** (1200 clocks) from the enable edge to the
  first accepted word with `data_ready` high. Clock counts include the
  enable edge, so elapsed time is one period less. At the provisional
  L = 1076 the
  [imported netlist](../../verification/records/throughput/20261231-075843-9805bd95.json)
  took **1205 clocks** (150.500 µs elapsed), five over. It counted two
  reset values. With §6 applied, the [budget](../target-spec.md#ttfv-budget)
  projects 1207 clocks (150.750 µs) for the digital core alone. With the
  candidate sampler it projects **1208 clocks** (150.875 µs), eight over
  before ring settling: one sampler clock, two synchronizer clocks, 1076
  valid samples, 128 collection clocks and one transfer edge. The 150 µs
  target then requires `L + n_settle ≤ 1068`, leaving 44 clocks for
  settling if W binds. TTFV stays `HIGH-RISK` pending #3's measurements and
  the corrected traces.
- **PWR ≤ 1.0 mW active** (stretch ≤ 0.4) at `tt`, 27 °C analog, 1.2 V, the
  digital partition at its 25 °C typical Liberty corner, both temperatures
  stated in the roll-up. The analog planning split for the first cut —
  0.5 mW rings, ≤ 0.25 mW samplers and combiner, ≤ 0.25 mW digital — is
  inherited as (E) and re-derived with N by #3 and #5; the sibling's
  measured ring powers (26–272 µW at the counts its cells need) are
  comparison data only. At the floor the bound is 500 pJ/bit (40 pJ/bit at
  the stretch), derived.

### 8. Injection resilience

The INJ target applies at the spec's sweep points from 10 kHz to 200 MHz
with ±30 mV sinusoidal ripple, including the dense sets around ring and
sample-clock harmonics and sub-harmonics. At a swept point the H-RAW floor
must hold or the first health-test trip must gate conditioned output within
2048 samples; a second trip during requalification latches `fault`. The
other zero-noise controls check a stuck raw stream and record whether the
tests see balanced periodic lock. The sampled-XOR architecture draws on
Sunar–Martin–Stinson (2007). Continuous-band coverage and detection of all
locked states require further evidence (spec open item 5).

### 9. PDK devices, metals and pin — what is different on SG13CMOS5L

- **Devices**: `sg13_lv_nmos` and `sg13_lv_pmos` only (PSP 103; card
  maximum drain-source 1.5 V; valid L 0.13–10 µm, W 0.15–10 µm — P,
  `sg13g2_moslv_parm.lib` lines 52–57). No `sg13_hv` device (larger switched
  energy, rate inverse square), no HBT (CMOS-only process; `cornerHBT.lib`
  is not linked). The inherited ring and sampler cells instantiate no
  passive. If a bias or decoupling needs one: `rppd` or `rsil` resistors
  (P, `cornerRES.lib`, each family's three sections joining the matrix), and
  for capacitance **only the MoM devices `cap_cmomi` and `cap_cmomf`** —
  SG13CMOS5L has no MIM capacitor (`cornerCAP.lib` line 21), and the MoM
  devices carry **no characterised corner or mismatch spread** (lines
  29–36: every section maps to the same nominal models, "not validated on
  cmos5l silicon"). A design that depends on a capacitor's value or
  matching therefore needs silicon, and no capacitor axis adds information
  to a sweep.
- **Mismatch**: `mos_*_mismatch` sections with `mm_ok = 1` (P — the LV
  coefficients `delvto` 3.9 mV·µm, `factuo` 0.5 %·µm, `dw` 4 nm, `dl` 2 nm
  nMOS and 2.2 mV·µm, 0.33 %·µm, 4 nm, 2 nm pMOS, `sg13g2_moslv_mismatch.lib`
  lines 20–28, unchanged from v0.3.0). **The default of `mm_ok` is 0 at
  this pin** (`sg13g2_moslv_mod_mismatch.lib` line 67 and the pMOS wrapper),
  where the sibling's cells were written against a default of 1. Every
  mismatch run here passes `mm_ok = 1` explicitly, and the per-model control
  of §10 is what refuses a run that forgot it. The resistor mismatch model
  differs from SG13G2 v0.3.0 as well.
- **Digital library**: IHP's `sg13cmos5l_stdcell` rev0.1.4 (P), "migrated
  from the library `sg13g2_stdcell`" per its release notes: 84 cells with
  the same geometry — 1 gate equivalent (`sg13cmos5l_nand2_1`) is 1.92 ×
  3.78 µm = 7.26 µm², a `sg13cmos5l_dfrbpq_1` register 6.75 GE — and flip-flops
  (`dfrbp`, `dfrbpq`, `sdfrbp`, `sdfrbpq`, `sdfbbp`). `2AMLogic/sg13cmos5l-stdcells`
  offers 40 combinational cells and no flip-flop today, so the first netlist
  uses the PDK's own library.
- **Metals** (P — `sg13cmos5l_tech.lef`, process spec Rev. 0.2 §1.1, §3.6):
  Metal1 horizontal (420 nm, cell rails), Metal2 vertical, Metal3
  horizontal, Metal4 vertical (490 nm each), TopMetal1 horizontal (2.0 µm,
  pitch 3.28 µm, 21 mΩ/□). **No TopMetal2, no Metal5** ("Removed: Via4,
  Metal5, TopVia2, TopMetal2", line 19). Each ring has its own supply
  branch from the block rail.
- **Power delivery.** Issue #6 records the provisional digital grid with
  Metal1 row rails, Metal4 and TopMetal1 straps, and ties inside the
  standard cells. The routing record reports LVS supply match and ERC
  with one island per supply and zero missing ties. The three reads in
  [`flow/README.md`](../../flow/README.md) also apply to the final route.
- **Pin**: IHP-Open-PDK `dev` commit `f7bca32694fe3d58be0cc7d9df4b9f5db7161a14`
  (P — `sim/pdk.json`, `sim/toolchain.json`; tarball SHA-256
  `5eb6f8a9…`). A pin bump re-reads every (P) row before anything else is
  rebuilt on it.

### 10. Corner matrix and statistical campaigns

- Analog SPICE: 5 MOS sections × 3 temperatures (−40, 27, 125 °C) × 3
  supplies (1.08, 1.20, 1.32 V) = 45 points, full factorial — the axes this
  repository's harness recording gate mandates
  (`sim/harness/corners.py` `DEFAULT_TEMPERATURES_C`, supply ±10 %), the
  process specification's extracted range (P), and the card's TNOM of 27 °C.
  Each instantiated resistor family adds an independent three-setting axis
  (135 tuples); a capacitor axis adds nothing here (§9). The recording gate
  reconciles every requested tuple with a successful result; the smoke
  record shows what a one-point subset reports.
- Digital: the three paired 1.2 V-class Liberty corners IHP ships (P):
  `typ_1p20V_25C`, `fast_1p32V_m40C`, `slow_1p08V_125C` — the library's own
  characterization of the VDD box. The 1.5 V-class decks are outside the box.
- For H-RAW: rank all complete analog tuples with mismatch off by
  increasing entropy margin, select the three lowest (the fourth if within
  screening uncertainty of the third), add the three fixed tuples, deduplicate
  by full tuple, and run ≥ 1000 draws per selected tuple with the matching
  mismatch sections and `mm_ok = 1` on every mismatch-capable device. Record
  the seed, tuple ID and loaded sections per draw. At each selected tuple
  isolate each mismatch-capable model and require spread across two recorded
  seeds with its mismatch enabled and none with it disabled — the control
  that refuses a run held at the pin's `mm_ok = 0` default. A draw passes if
  the entropy bound on its own jitter statistics meets the H-RAW floor; at
  1000 draws a tuple passes at ≤ 4 failures (yield ≥ 99 % at 95 % one-sided
  confidence). Yield applies to each tested tuple separately; report the
  selected IDs and the omitted count.
- Transient noise: ≥ 8 fresh ngspice processes per binding corner with the
  per-run records of the sibling's trial protocol; `trnoise` has no
  replayable seed and cross-run independence is unverified, so these are
  characterization until that closes. Mismatch draws replay from their
  separately recorded seeds.
- Expected entropy-binding corner: `mos_ss` / 125 °C / 1.08 V, by sibling
  precedent (gf180-trng DR-0015) and by the law's dependence on T, V³ and
  drive current — though on SG13G2 the sibling found `a·k_B·T/(E_cycle·T₀)`
  nearly constant across its three fixed tuples. A measured binding corner
  supersedes the expectation.

### 11. Area — three budgets, no number

AREA is **OPEN** pending area evidence for the final design. The row traces
to three budgets, each with its assumptions and open entries stated in the
spec's "Area budgets" table:

- **Digital.** Synthesized cell area (#5) and routed die area (#6) are
  reported separately and never interchanged: they differ by placement and
  routing overhead. The provisional local values are in the specification's
  [area budgets](../target-spec.md#area-budgets). Comparison data from the
  sibling at N = 3, K = 4, L = 1076 (S): synthesized 17,387.09 µm²
  (2,396 GE, 940 instances, 214
  flip-flops); routed core 42,424 µm²; routed die 46,868 µm² = **0.046868 mm²**
  at 44.8 % utilization, 987 logic and buffer instances. Because the RTL and
  the cell geometry carry over, the synthesized figure is a fair comparison
  at the same N and parameters; the routed figure is not, because the metal
  stack differs.
- **Analog.** N rings of the cell #3 chooses, N samplers, the combiner and
  the starve bias — no schematic, no layout; it scales with N.
- **Integration.** Guard ring, filler, straps, decoupling — none drawn.

The sibling's sizing guides (digital ≤ 0.020 mm² placed, analog ≤ 0.015 mm²,
integration ≤ 0.005 mm²) and its ≤ 0.04 mm² proposal are (E) planning splits
there; **they are not adopted as numbers here**, and its own routed die
already exceeds its whole-block proposal. A later record sets the bound
from final digital, analog and integration area evidence.

### 12. Ratified scope

| Row | RATIFIED design decision | Proposed or open |
|---|---|---|
| `VDD` | The `sg13_lv` operating box (1.08–1.32 V, −40 to +125 °C) and its analog and digital corner axes (§10). | Evidence of operation across the box is open. |
| `ENT-SRC` | Sample each free-running starved ring separately, then XOR the samples (§1). | The proposed sizing law includes 2 ≤ N ≤ 6, non-integer nominal frequency ratios and one supply branch per ring. The final cell, N, stage count, period and sampler load are open. |
| `RAW-TAP` | Keep the unconditioned bit available inside the block, without gating, in every enabled state, including `fault` (§4). | External raw access is proposed and its method is undecided (§4). The clock window is proposed, including the 8.0 MHz floor. `f_s,max` is open. |
| `COND` | The bit-exact CRC-32 function in §5, K = 4, with state cleared for each 128-bit block and one 32-bit word out. | Alternatives and output entropy credit remain proposed. |
| `HT` | Raw RCT and 1024-sample APT, per-ring liveness RCT and the two-trip policy (§6). Start-up and requalification require `L = max(W, C_RCT, max_i C_LIVE[i])` consecutive trip-free valid samples. A sample counts toward `L` or any test history only if its sampler captured it after the first `n_settle` clocks of the current enabled interval and it has passed both synchronizer stages. The first trip gates and flushes conditioned output and restarts qualification. A trip on any re-run sample, including the last, latches `fault`. | False-alarm targets, cutoff formulas and values, and the resulting L = 1076 samples are provisional. The settling delay is open. The imported core needs the fix in [open item 9](../target-spec.md#open-items). |

`H-RAW`, `H-COND`, `TTFV`, `RATE`, `INJ`, `PWR` and all stretch targets remain
**PROPOSED**. `AREA` remains **OPEN** without a numeric bound.

If evidence shows that rate and power cannot both hold at the H-RAW floor,
this record recommends protecting H-RAW, H-COND, HT and the raw tap first.
The sibling precedents suggest moving RATE. The operator would decide between
PWR and RATE at that time, with the change documented in a superseding record.

## Public literature, standards and datasheet comparison

The table uses public sources tabulated by the sibling for its DR-0001
at the import pin (S). The one 130 nm rate and power estimate comes from
simulation. The separate [cold-start comparison](#cold-start-comparison)
uses the vendor's public SDK. No target relies on a datasheet figure.

| Source | What it is | Rate / power / area it reports | What this record takes from it |
|---|---|---|---|
| NIST SP 800-90B (January 2018), DOI 10.6028/NIST.SP.800-90B | Recommendation for entropy sources | none | RCT and APT (§4.4); start-up over ≥ 1024 samples, on-demand test, tests before conditioning, α band 2⁻²⁰–2⁻⁴⁰ (§4.3); non-vetted credit `min(Output_Entropy, 0.999·n_out, h′·n_out)` (§3.1.5.2); XOR-combined sampled rings are one noise source (§3.1.6). The script reproduces the standard's Table 2 cutoffs |
| OpenTitan `ENTROPY_SRC` theory of operation @ `a2622806` (lowRISC) | Open-source hardware entropy-source block | not stated | RCT, APT, bucket and Markov tests on raw symbols; SHA-3 conditioning; start-up = two passing windows; alert threshold two — the two-failure policy and the observe path (our raw tap); it conditions with a *vetted* function, this block's stretch |
| Sunar, Martin, Stinson, IEEE Trans. Computers 56(1):109–119, 2007, DOI 10.1109/TC.2007.250627 | Provably injection-tolerant ring-array TRNG | — | the injection-tolerance argument behind §1 and the INJ row |
| Markettos, Moore, CHES 2009, LNCS, DOI 10.1007/978-3-642-04138-9_23 | The frequency injection attack on RO-TRNGs | — | the threat the INJ row and N ≥ 2 answer |
| Baudet, Lubicz, Micolod, Tassiaux, J. Cryptology 24(2):398–425, DOI 10.1007/s00145-010-9089-3 | On the security of oscillator-based TRNGs | — | the per-bit entropy expression of §2 — a planning estimate, as quoted by gf180-trng DR-0007 |
| Lubicz, Fischer, J. Cryptology 37(2), 2024, DOI 10.1007/s00145-024-09494-6 | Entropy computation for oscillator-based TRNGs | — | the reference for the refinement of §2 (a bound valid at low Q) |
| Monteiro, Oliveira, Casaleiro, YEF-ECE 2022, DOI 10.1109/YEF-ECE55092.2022.9849994 | A *simulated* 130 nm hybrid TRNG | 25 Mbit/s at 1.19 mW, 47.6 pJ/bit (simulation — an estimate) | the only 130 nm rate/power datapoint; against it this block's bound is ≤ 500 pJ/bit at 2.0 Mbit/s |
| gf180-trng (3.3 V, `main` @ `5dccfbd6`) | the fleet's first TRNG | ratified > 1 Mbit/s, moved to > 2 kbit/s; area 0.173 mm² against < 0.05 | the sizing law (DR-0007), the jitter-energy law (DR-0010), the health-test record (DR-0002), the liveness RCT (DR-0016), the FIFO lesson (DR-0019, DR-0020) |
| sky130-trng (1.8 V) | the fleet's port of that design | 50 kbit/s behind a ~78 kbit/s combiner ceiling; 0.126 mm² against < 0.05 | the combining-bandwidth ceiling that decides the sampled-XOR topology |
| sg13g2-trng (1.2 V, `ef5495f`) | the same block on SG13G2, this repo's sibling | proposed ≥ 2.0 Mbit/s; routed digital die 0.046868 mm² at N = 3 against a proposed 0.04 mm²; start-up 1205 clocks at 8.0 MHz | the twelve rows, the RTL and benches to import, the measured ring cells (comparison data), the rate and area precedents |

### Cold-start comparison

For a first fresh 32-bit word, compare the proposed block with the
[TI CC2652](https://github.com/TexasInstruments/simplelink-lowpower-f2-sdk/blob/3615ad5d3f4f271258d18a2f5ce1785064ff9a58/source/ti/devices/cc13x2_cc26x2/driverlib/chipinfo.h#L341-L348)
TRNG from hardware enable with empty buffers. Exclude the driver's
[prefilled pool](https://github.com/TexasInstruments/simplelink-lowpower-f2-sdk/blob/3615ad5d3f4f271258d18a2f5ce1785064ff9a58/source/ti/drivers/trng/TRNGCC26XX.h#L40-L53)
and any software read latency. TI makes the low word of
each 64-bit result available in
[`OUT0` when `RDY` asserts](https://github.com/TexasInstruments/simplelink-lowpower-f2-sdk/blob/3615ad5d3f4f271258d18a2f5ce1785064ff9a58/source/ti/devices/cc13x2_cc26x2/inc/hw_trng.h#L114-L132).

At 48 MHz with all oscillators active, use the
[SDK default of 240,000 samples](https://github.com/TexasInstruments/simplelink-lowpower-f2-sdk/blob/3615ad5d3f4f271258d18a2f5ce1785064ff9a58/source/ti/drivers/trng/TRNGCC26XX.h#L63-L95).
The [driver](https://github.com/TexasInstruments/simplelink-lowpower-f2-sdk/blob/3615ad5d3f4f271258d18a2f5ce1785064ff9a58/source/ti/drivers/trng/TRNGCC26XX.c#L338-L344)
selects one sample per clock and enables the TRNG.
[DriverLib](https://github.com/TexasInstruments/simplelink-lowpower-f2-sdk/blob/3615ad5d3f4f271258d18a2f5ce1785064ff9a58/source/ti/devices/cc13x2_cc26x2/driverlib/trng.c#L64-L79)
writes `240000 >> 8 = 937` to
[`STARTUP_CYCLES`](https://github.com/TexasInstruments/simplelink-lowpower-f2-sdk/blob/3615ad5d3f4f271258d18a2f5ce1785064ff9a58/source/ti/devices/cc13x2_cc26x2/inc/hw_trng.h#L225-L253).
Hardware start-up alone then requires 937 × 256 = 239,872 samples. Even
counting the enable edge as sample 1, the first fresh word takes at least
239,871 periods at 48 MHz (**4,997.3125 µs**).

Our 150.875 µs projection at 8 MHz with L = 1076 and zero settling clocks
is shorter than that configured lower bound. TI allows shorter settings
and produces twice as many bits per result. This comparison establishes
neither equivalent entropy nor a guaranteed latency for either part.
The projected miss against our own **150 µs** target remains open.

## Sibling adopt-or-keep decisions

This table tracks the origin of each design choice and target. Only the
scope in §12 is binding. The last column identifies what needs a new
calculation or measurement on this pin.

| Decision | Sibling | Here | Carries over | Re-derived, or needs SG13CMOS5L evidence |
|---|---|---|---|---|
| `VDD` | 1.2 V ± 10 %, −40 to 125 °C, 25 °C nominal | adopted; nominal 27 °C | the box, the rails, the temperature range — (P) confirmed at this pin by the three paired Liberty corners and the process spec | the nominal temperature ([Alternatives considered](#alternatives-considered)) and the 45-point grid on this harness |
| `ENT-SRC` topology | sample each ring, then XOR | adopted unchanged | the topology, the N + 1 crossings, the RTL it implies | N, the ring cell, stage count and period — #3; sampler load — #4 |
| `H-RAW` ≥ 0.50 (stretch 0.75) | proposed | adopted as proposed | the floor and the stretch; the planning model and its caveats | `a`, `E_cycle`, `T₀` on this pin (#3); the conditional min-entropy bound (open); every figure an estimate |
| `RAW-TAP` | never gated under `IF`, proposed window under `RAW-TAP` | adopted internally, external access proposed (§4) | the never-gated tap and proposed 8.0 MHz floor (= RATE × K) | `f_s,max` (#3, #4) and the external access method |
| `COND` | CRC-32 128:32, K = 4 | adopted unchanged | the function, the serial model, the known-answer word (reproduced here) | nothing in the function; the imported bench's record on this repo |
| `H-COND` ≥ 0.99 bit/bit | proposed | adopted as proposed | the credit rule and its arithmetic | the joint block bound and `h′` — open |
| `HT` structure and cutoffs | RCT/APT W = 1024, α ≤ 2⁻³⁰, design point 2⁻⁴³, per-ring liveness, two-trip policy | adopted with sample validity defined in §6 | W, the failure policy, provisional formulas and α | upstream correction to track validity from the sampler, measured H and `H_ring` for the final cutoffs and L |
| `TTFV` ≤ 150 µs | proposed | adopted, flagged `HIGH-RISK` | the bound and event definitions | at L = 1076 the recorded shortfall is 5 clocks. The projected shortfall before `n_settle` is 7 for the digital core and 8 with the candidate sampler (#3, #4) |
| `RATE` ≥ 2.0 Mbit/s (stretch 10) | proposed, `HIGH-RISK` | adopted; flagged `HIGH-RISK` | the floor and stretch; the digital cadence | `f_s,max` (#3); the comparison window shows the stretch needs ~5× ring power |
| `INJ` ±30 mV, 10 kHz–200 MHz, 2048 samples | proposed | adopted | the target and the control set | every swept-point result |
| `PWR` ≤ 1.0 mW (stretch 0.4) at `tt`, 25 °C | proposed | adopted; 27 °C analog | the bounds; the planning split as (E) | N (#3); digital activity (#5, #6); the Liberty corner stays 25 °C |
| `AREA` ≤ 0.04 mm² (stretch 0.02) | proposed | **OPEN** | the three-way budget structure; the two-word FIFO and port list the sibling froze | final digital, analog and integration area; #5 and #6 provide provisional digital figures |
| Sample-then-XOR, not XOR-then-sample | sg13g2 DR-0001 §1 vs gf180/sky130 | kept | the sibling's reasoning (combiner ceiling, combiner power) | — |
| `AREA-EFF`, `IF`, `PDN`, `CORNERS` as rows | sg13g2 | this spec keeps the original twelve rows | their content lives in the spec's sections (boundary, corners, area budgets, power delivery) | the provisional digital PDN is recorded in #6; the final route needs its own power delivery checks |
| Two-trip policy, not latch on first trip | sg13g2 vs gf180/sky130 | kept | the reasoning | — |
| Nominal temperature 25 °C | sg13g2 DR-0001 | **not adopted** — 27 °C | — | see Alternatives |

## Changes from the draft

- Every number the draft carried is unchanged with one exception: **the
  analog nominal temperature is 27 °C, not 25 °C** (PWR and RATE test
  conditions). No bound moved.
- AREA stays `OPEN` and now traces to three budgets.
- RAW-TAP separates the internal tap from external access, which stays
  proposed until a method meets SP 800-90B §3.2.1 item 5 (§4).
- The TTFV row states its start event and endpoint, and records the
  shortfall at the provisional design point.
- The PDK pin and the SG13CMOS5L differences are recorded where they touch
  a row.

## Alternatives considered

### Nominal temperature 25 °C (the draft and the sibling's choice)

- **What**: quote the analog rows at the digital library's typical Liberty
  corner, as the sibling does, so both partitions share one temperature.
- **Why rejected here**: this repository's harness recording gate mandates a
  (−40, 27, 125) °C axis (`DEFAULT_TEMPERATURES_C`), the PDK card's TNOM is
  27 °C, the process specification's T₀ is 27 °C, and the committed smoke
  record is at 27 °C. A 25 °C nominal would leave every full-grid record
  reporting a missing 27 °C tuple or need a harness edit outside this
  issue. The digital partition is quoted at its 25 °C typical corner, 2 °C
  away and inside the characterized range; both temperatures are stated
  where both partitions appear, and the digital power envelopes are
  reported at all three Liberty corners. The 2 °C difference in the digital
  term is far below the resolution of a 1.0 mW bound.

### Propose an AREA number now (the sibling's ≤ 0.04 mm²)

- **What**: adopt the sibling's proposal so the row has a value.
- **Why rejected**: the sibling's own routed digital partition is
  0.0469 mm², which exceeds its whole-block proposal. The local synthesis
  and routing records cover the provisional digital configuration. The
  value stays `OPEN` until there is area evidence for the final composed
  design.

### Relax TTFV to 151 µs now

The projected eight-clock shortfall depends on a provisional L. Both
`H_ring` and settling time still need measurement. Keep the proposed
150 µs bound. If #3 shows it cannot be met, a superseding record must
justify any change.

### Lower the RATE row now

- **What**: ratify a rate the comparison window supports with margin.
- **Why rejected**: no measurement on this pin contradicts the operator's
  floor, and the sibling's measured `a` is well above what the floor needs.
  The row is flagged, its gate is named, and the superseding record is the
  sanctioned path — the gf180-trng DR-0010 route.

### Add the sibling's five extra rows (`AREA-EFF`, `IF`, `PDN`, `CORNERS`)

- **What**: mirror the sibling's seventeen-row table.
- **Why rejected**: the draft defines twelve parameters and the issue asks
  for one row per parameter; the extra rows' content — the load model, the
  corner matrix, the power-delivery reads, the area-efficiency reads — is
  normative and belongs in the spec's sections, where it is. A later record
  can promote any of them to a row.

## Consequences

- **Design work can start** against every row. Once the sibling corrects
  sample validity ([open item 9](../target-spec.md#open-items)), update the
  pin to import its corrected RTL, model and benches together.
- **The first benches supply provisional evidence.** DR-0002 records the
  unloaded ring estimates (`a`, `E_cycle`, `T₀`) from #3. Qualifying the
  loaded sampler still gates the final ring choice, N, sample-clock ceiling
  and `n_settle`.
- **RATE and TTFV may not survive measurement.** If they do not, the
  superseding record moves them by evidence — RATE first, with the RAW-TAP
  floor and the false-alarm intervals that are arithmetic on it; TTFV by
  way of `H_ring`.
- **The entropy figures are planning estimates** until a low-Q conditional
  bound exists; every pre-silicon entropy figure is an estimate and only
  silicon measures entropy.
- **The `mm_ok = 0` default is a standing trap** on this pin; the §10
  per-model control is mandatory on every mismatch campaign.
- **Area has no number**, and the sibling's routed die says the digital
  partition alone may be comparable to the whole-block proposal it was
  measured against. Expect the AREA record to be argued, not filled in.
- **What this record does not do**: claim any row is met, estimate
  min-entropy on this pin, fix N, choose the ring's stage count and period,
  or set an area bound.

## Reproduction

Every derived number in this record and in the spec — `Q_H₀`, the cutoff
table, `C_LIVE`, the credit figures, the false-alarm intervals, the TTFV
budget, the ring counts and ceilings re-derived from the sibling's measured
cells, the gate-equivalent arithmetic — comes out of the following, Python
3 standard library only. It reproduces SP 800-90B Table 2 (941, 840, 748,
664, 589 at α = 2⁻²⁰) as its check of the APT recipe, and the CRC-32
known-answer word. Run from any directory: `python3 -` with the block on
stdin, or paste into a file.

```python
import math

kB = 1.380649e-23
C = 4.0 / (math.pi ** 2 * math.log(2))          # 4 / (pi^2 ln 2)


def H_of_Q(Q):
    return 1.0 - C * math.exp(-4 * math.pi ** 2 * Q)


def Q_of_H(H):
    return -math.log((1.0 - H) / C) / (4 * math.pi ** 2)


Q_H0 = Q_of_H(0.5)                              # 3.964e-3; Q(0.75) = 2.152e-2
M = 1.5


def c_rct(H, bits):
    return 1 + math.ceil(bits / H - 1e-12)


def apt_tail(cutoff, H, W=1024, *, count_reference=True):
    p = 2.0 ** -H
    n = W - int(count_reference)
    matches = cutoff - int(count_reference)
    return sum(math.comb(n, k) * p ** k * (1 - p) ** (n - k)
               for k in range(matches, n + 1))


def c_apt(H, bits, W=1024, *, count_reference=True):
    p, alpha = 2.0 ** -H, 2.0 ** -bits
    n = W - int(count_reference)
    tail = 0.0
    best = None
    for k in range(n, -1, -1):
        tail += math.comb(n, k) * p ** k * (1 - p) ** (n - k)
        if tail > alpha:
            break
        best = k + int(count_reference)
    if best is None:
        raise ValueError("no reachable APT cutoff")
    return best


def crc32_word(bits):
    state = 0
    for bit in bits:
        feedback = (state & 1) ^ bit
        state = (state >> 1) ^ (0xEDB88320 if feedback else 0)
    return state


def output_entropy(n_in, n_out, n_w, h_in):    # SP 800-90B 3.1.5.1.2
    P_hi = 2.0 ** -h_in
    P_lo = math.exp(math.log1p(-P_hi) - math.log(2.0 ** n_in - 1.0))
    n = min(n_out, n_w)
    a = 2.0 ** (n_in - n)                       # exponent uses min(n_out, n_w)
    psi = a * P_lo + P_hi
    omega = (a + math.sqrt(2.0 * n * a * math.log(2.0))) * P_lo
    return -math.log2(max(psi, omega)), -math.log2(psi), -math.log2(omega)


def alpha_block(alpha_test, N, W=1024):        # union bound over every trip source
    return (N + 1) * alpha_test + alpha_test / W


def p_second_trip(alpha_test, N, length, W=1024):
    return ((N + 1) * length + math.ceil(length / W)) * alpha_test


def rings_at(a, E_cycle, T0, T_k, f_s):        # N = M Q_H0 E_cycle T0 / (a kB T T_s)
    return M * Q_H0 * E_cycle * T0 / (a * kB * T_k * (1.0 / f_s))


def fs_max_at(a, E_cycle, T0, T_k, N):         # f_s,max = N a kB T / (M Q_H0 E_cycle T0)
    return N * a * kB * T_k / (M * Q_H0 * E_cycle * T0)


if __name__ == "__main__":
    print(f"Q_H0 = {Q_H0:.3e}   Q(0.75) = {Q_of_H(0.75):.3e}   H(M*Q_H0) = {H_of_Q(M * Q_H0):.4f}   H(0) = {H_of_Q(0.0):.4f}")
    for bits in (30, 40, 43):
        print(f"alpha=2^-{bits}: " + "  ".join(f"H={H}: {c_rct(H, bits)}/{c_apt(H, bits)}" for H in (0.5, 0.75, 1.0)))
    table_2 = [c_apt(H, 20, count_reference=False) for H in (0.2, 0.4, 0.6, 0.8, 1.0)]
    assert table_2 == [941, 840, 748, 664, 589], table_2          # SP 800-90B Table 2
    assert (c_rct(0.5, 40), c_apt(0.5, 40, count_reference=False)) == (81, 824)
    assert c_apt(0.5, 43) == 828 and c_rct(0.5, 43) == 87
    print("Table 2 check:", table_2, " fair APT tails in units of 2^-40:",
          *(round(apt_tail(c, 1.0) * 2 ** 40, 4) for c in (625, 626)))
    word = crc32_word((octet >> i) & 1 for octet in range(16) for i in range(8))
    assert word == 0x2275A9DD
    print(f"CRC-32 known-answer word: 0x{word:08X}")
    for H in (0.30, 0.2928, 0.2657, 0.25):
        oe = output_entropy(128, 32, 32, H * 128)[0]
        print(f"128->32 H={H}: Output_Entropy={oe:.4f} bit = {oe / 32:.5f} bit/bit")
    assert c_rct(0.04, 43) == 1076
    print(f"C_LIVE(H_ring=0.04, 2^-43) = {c_rct(0.04, 43)};  H_ring for C_LIVE<=1068: {43 / 1067:.4f}; for C_LIVE<=1024: {43 / 1023:.4f}")
    at, fs = 2.0 ** -43, 8.0e6
    for N in (3, 6):
        ab = alpha_block(at, N)
        print(f"N={N}: alpha_block={ab:.3e} (2^-40={2.0 ** -40:.3e}); first trip every {1 / (ab * fs) / 86400:.2f} d; "
              f"P(second|first, L=1076) <= {p_second_trip(at, N, 1076):.2e}")
    Ts = 1.0 / fs
    # The import counts every edge. The required path excludes settling and sampler/synchronizer fill.
    for path, fill, settle in (("imported core", 0, 0), ("digital core", 2, 0),
                               ("with sampler", 1 + 2, 0), ("with sampler", 1 + 2, 1)):
        for length in (1076, 1068, 1024):
            n = settle + fill + length + 128 + 1  # transfer edge, counting enable as edge 1
            print(f"TTFV {path} n_settle={settle} L={length}: {n} clocks, margin to 1200 = {1200 - n}; "
                  f"elapsed {(n - 1) * Ts * 1e6:.3f} us")
    ti_samples = (240000 >> 8) * 256
    print(f"CC2652 start-up: {ti_samples} samples span at least {(ti_samples - 1) / 48:.4f} us at 48 MHz")
    # Ring count and ceiling from the sibling's measured cells (comparison data): a, E_cycle fJ, T0 ps, ring power uW or None
    cells = {
        "committed 5-stage": {"nominal": (11.59, 11.300, 1011.0, 11.177), "slow/hot/low": (11.46, 8.824, 1789.9, 4.930),
                              "fast/cold/high": (12.54, 14.597, 644.0, 22.667)},
        "l050-3s-ob": {"nominal": (13.47, 7.771, 658.3, None), "slow/hot/low": (14.24, 6.089, 1170.8, None),
                       "fast/cold/high": (16.03, 10.326, 414.0, None)},
        "l050-3s": {"nominal": (11.51, 5.497, 528.7, 10.398), "slow/hot/low": (11.54, 4.389, 949.5, 4.622),
                    "fast/cold/high": (15.60, 6.880, 328.7, 20.931)},
    }
    T_k = {"nominal": 298.15, "slow/hot/low": 398.15, "fast/cold/high": 233.15}
    for name, tuples in cells.items():
        for t, (a, E_fJ, T0_ps, P_uW) in tuples.items():
            E, T0, Tk = E_fJ * 1e-15, T0_ps * 1e-12, T_k[t]
            N = math.ceil(rings_at(a, E, T0, Tk, fs))
            P_ring = (P_uW * 1e-6) if P_uW else E / T0
            print(f"{name:19s} {t:14s} N@8MHz={N:2d}  ring power at count={N * P_ring * 1e6:6.1f} uW  "
                  f"f_s,max at count={fs_max_at(a, E, T0, Tk, N) / 1e6:4.1f} MHz")
    GE = 1.92 * 3.78
    print(f"GE={GE:.4f} um2; sibling synth 17387.09 um2 = {17387.09 / GE:.0f} GE = {17387.09 / 1e6:.6f} mm2; "
          f"routed die 46868 um2 = {46868 / 1e6:.6f} mm2; dfrbpq_1 = {12.96 * 3.78 / GE:.2f} GE")
    print(f"rate: 8 MHz x 32/128 = {8e6 * 32 / 128 / 1e6} Mbit/s; 40 MHz -> {40e6 * 32 / 128 / 1e6} Mbit/s; "
          f"floor clock = 2.0 Mbit/s x 4 = {2.0e6 * 4 / 1e6} MHz")
    print(f"stuck fraction at H_ring=0.04: {2 ** -0.04:.4f}; pJ/bit: {1.0e-3 / 2.0e6 * 1e12:.0f} at the floor, {0.4e-3 / 10e6 * 1e12:.0f} at the stretch")
```

The single-test false-alarm intervals are `1/(α·f_s)` for the RCT and
`W/(α·f_s)` for the APT; at α = 2⁻⁴⁰ and `f_s` = 8.0 MHz, 1.59 days and
4.5 years. The block's interval is `1/(α_block·f_s)`: 1.82 days at N = 6,
3.18 days at N = 3, under the healthy-source assumptions of §6.

## References

Public sources only; each was read at its pin for this record or, where
marked, read by the sibling for its DR-0001 and quoted from there.

- IHP, IHP-Open-PDK `dev` commit
  [`f7bca32694fe3d58be0cc7d9df4b9f5db7161a14`](https://github.com/IHP-GmbH/IHP-Open-PDK/commit/f7bca32694fe3d58be0cc7d9df4b9f5db7161a14),
  `ihp-sg13cmos5l/`: *SG13CMOS5L Process Specification* Rev. 0.2 and
  *Layout Rules* (`libs.doc/doc/`); `sg13cmos5l_stdcell` rev0.1.4 release
  notes, cell list, LEF and Liberty (`libs.ref/sg13cmos5l_stdcell/`);
  `cornerMOSlv.lib`, `cornerRES.lib`, `cornerCAP.lib`, `sg13g2_moslv_*.lib`
  (`libs.tech/ngspice/models/`, several symlinks into `ihp-sg13g2/`).
- NIST, *Recommendation for the Entropy Sources Used for Random Bit
  Generation*, SP 800-90B, January 2018. DOI 10.6028/NIST.SP.800-90B.
- 2AMLogic, `sg13g2-trng` @ `ef5495feb9416ab2bfa5562f9a6094fd8bbd57d1`:
  `spec/target-spec.md`; `spec/decision-records/DR-0001-target-spec.md`,
  `DR-0002-starved-ring-resize.md`; `design/starved-ring/README.md`;
  `rtl/README.md`; `flow/README.md` (synthesis and route records);
  `verification/README.md` and `verification/records/throughput/20261222-112809-6b840763.json`;
  `verification/digital_model.py`.
- 2AMLogic, `gf180-trng` @ `5dccfbd65f28e0524044b5d8aa70be3cf03fb911`:
  DR-0002, DR-0003, DR-0007, DR-0008, DR-0010 (`raw-rate-moves-to-the-measured-jitter-energy-limit`),
  DR-0011, DR-0015, DR-0016, DR-0019, DR-0020, DR-0031.
- 2AMLogic, `sky130-trng`: DR-0003, DR-0004 (the combiner ceiling), as cited
  by the sibling.
- 2AMLogic, `sky130-rcosc` PR #7: the proposed-first path (a spec merged as
  proposed on the operator's ruling, design proceeding against it,
  ratification deferred to a later PR with evidence).
- 2AMLogic, `pdks` — `pdks/ihp-sg13cmos5l/README.md`: the SG13CMOS5L
  mismatch and noise reading of the same model files, and the differences
  from SG13G2 v0.3.0.
- Baudet, Lubicz, Micolod, Tassiaux, "On the Security of Oscillator-Based
  Random Number Generators," *Journal of Cryptology* 24(2):398–425, 2011.
  DOI 10.1007/s00145-010-9089-3.
- Lubicz, Fischer, "Entropy Computation for Oscillator-based Physical
  Random Number Generators," *Journal of Cryptology* 37(2), 2024.
  DOI 10.1007/s00145-024-09494-6.
- Sunar, Martin, Stinson, "A Provably Secure True Random Number Generator
  with Built-In Tolerance to Active Attacks," *IEEE Transactions on
  Computers* 56(1):109–119, 2007. DOI 10.1109/TC.2007.250627.
- Markettos, Moore, "The Frequency Injection Attack on
  Ring-Oscillator-Based True Random Number Generators," CHES 2009, LNCS,
  pp. 317–331. DOI 10.1007/978-3-642-04138-9_23.
- Monteiro, Oliveira, Casaleiro, "True Random Number Generator Implemented
  in 130 nm CMOS Nanotechnology," 2022 International Young Engineers Forum
  (YEF-ECE). DOI 10.1109/YEF-ECE55092.2022.9849994.
- lowRISC, OpenTitan `ENTROPY_SRC` theory of operation,
  `hw/ip/entropy_src/doc/theory_of_operation.md`, commit `a2622806`.
