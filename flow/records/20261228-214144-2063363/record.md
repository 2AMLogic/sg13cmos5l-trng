# 20261228-214144-2063363

Digital partition at commit `20633636251951d0b45727672931b1322f97c8d8`, in-file parameters (N = 3, K = 4, W = 1024, C_RCT = 87,
C_APT = 828, C_LIVE = 1076). These are bench values, not ratified numbers.

## Cells, area, leakage (for the area and power rows of #1)

| Quantity | Value |
|---|---|
| Cells | 936 (214 flip-flops, `sg13cmos5l_dfrbpq_1`) |
| Cell area (not die area) | 17383.46 um2, of which sequential 10483.60 um2 |
| Leakage, typical corner, Liberty `cell_leakage_power` sum | 193.7 nW |

Cell area excludes placement utilization, clock tree, buffering, tap and filler cells and routing.

## Timing and per-corner leakage

Clock 125 ns (8.0 MHz) on `clk`. Every other input: delay 0 ns min, 25 ns max after the clock edge.
Every output: external delay 0 ns min, 25 ns max. Input slew 0.75 ns, load 0.05 pF, wire-load model `5k`.
**All of these are assumptions.** No placement: ideal clock, zero skew, no uncertainty.

| Corner | reg-to-reg setup slack (ns) | reg-to-reg hold slack (ns) | worst setup slack, all paths (ns) | worst hold slack, all paths (ns) | OpenSTA leakage (uW) |
|---|---|---|---|---|---|
| `typ_1p20V_25C` | 119.076 | 0.197 | 72.967 | 0.000 | 0.182 |
| `fast_1p32V_m40C` | 121.121 | 0.132 | 73.623 | 0.000 | 0.426 |
| `slow_1p08V_125C` | 115.484 | 0.312 | 71.841 | 0.000 | 0.784 |

No setup or hold violations at any corner. A hold slack of 0.000 over all paths is the wire from
`enable` to the output `raw_valid` against the assumed 0 ns minimum delays.

## Checks

- Cells: every leaf instance is a `sg13cmos5l_stdcell` cell; no latches, no bare constants.
- Equivalence to the RTL: `equivalent`. Negative control (one NOR turned into a NAND): `inconclusive`, so not reported equivalent.
- Netlist simulation (zero delay): 11 bench cases pass; 2 cannot be driven at these parameters (`benches.json`);
  the planted fault-latch edit is caught.
- RTL benches and a seeded fault for each health test: pass (`benches.json`).
