# 20261229-021601-6ac3c36

Placed and routed digital partition at commit `6ac3c363fa1ba6609fd9dbe799c0edc0c24848cb`, netlist
`flow/records/20261228-214144-2063363/trng_digital_synth.v`.
**Bench parameters, not ratified numbers:** N = 3, K = 4, W = 1024, C_RCT = 87, C_APT = 828,
C_LIVE = 1076. Area and timing change when issue #3 chooses N. Ring and sampler are not included.

## Die area (for the area row of #1)

| Quantity | Value |
|---|---|
| Die area | 46859.3 um2 (216.47 um square) |
| Core area | 42424.3 um2 |
| Cell utilization of the core | 44.8 % (18997 um2 of cells; request: 40 % before clock tree and repair) |
| Wirelength | 30842 um |

## Timing after routing

Clock 125 ns (8.0 MHz), propagated; routed DEF with its SPEF (nominal interconnect corner only).
Port delays 0 to 25 ns, input slew 0.75 ns, load 0.05 pF: **all assumptions**, as in
`flow/sta-request.json`. The SPEF predates metal fill, so fill coupling is not in these numbers.

| Corner | reg-to-reg setup slack (ns) | reg-to-reg hold slack (ns) | worst setup slack, all paths (ns) | worst hold slack, all paths (ns) | hold violations |
|---|---|---|---|---|---|
| `typ_1p20V_25C` | 120.417 | 0.189 | 73.934 | -0.015 | 4 |
| `fast_1p32V_m40C` | 121.993 | 0.126 | 74.285 | -0.003 | 4 |
| `slow_1p08V_125C` | 117.775 | 0.297 | 73.397 | -0.075 | 4 |

No setup violations and no register-to-register violations at any corner. **The hold violations
listed are real against the assumption**: all are `raw_in` or `ring_in` into the first synchronizer
flop. Those inputs are asynchronous, so a 0 ns minimum port delay does not describe them and no
choice of it would; metastability is not analysed here. Any other hold violation fails the run.

## Checks

- Routing on Metal1 to Metal4 and TopMetal1; no Metal5, TopMetal2 or their vias drawn (`layers.json`).
- Every row rail is on its supply: 55 rails of 54 rows (`rows.json`).
- ERC: one island each for VDD and VSS, no missing substrate or n-well tie (`erc.json`).
  The library has no tap or endcap cells; the ties are inside the standard cells.
- LVS of the filled stream against the as-built netlist: signals `match`, power and ground `match`
  (standard cells as black boxes; transistors inside them are not compared).
- DRC of the filled stream: `klt` deck clean; PDK deck (maximum rule set, density, antenna) passes.
- Fill is at least 1.0 um wide with 0.42 um between shapes (TopMetal1: 5.0 and 3.0 um), measured
  by `layout_tools.py` because the PDK deck has no rule for either (`layers.json`). The PDK's
  rule-value file also lists `MFil_b` = 0.6 um, which no rule in its deck reads and which this
  fill does **not** meet on Metal2 and Metal3 (0.42 um gaps).
- The as-built netlist passes 11 bench cases at zero delay.

## Negative controls (`controls.json`)

| Change | Result |
|---|---|
| Metal fill left out | PDK deck fails M2.j, M3.j, M4.j, TM1.c |
| One Metal4 VDD strap removed | **still connected**: rows pass, one island. The grid is redundant |
| All Metal4 VDD straps removed | 27 rails open; VDD in 28 islands |
| PDN Via1 stacks removed from one rail | 1 rail open; VDD in 2 islands; LVS power `mismatch`, signals `match` |
| One NOR turned into a NAND in the LVS reference | LVS `mismatch` |
| n-well tie required under a layer never drawn | 27 `missing_tie` findings |
