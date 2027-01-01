# flow

Synthesis and place-and-route recipes (Yosys, OpenROAD), driven through klt.

## Synthesis, equivalence and timing

```sh
scripts/setup-env.sh && source .cache/env.sh   # pinned PDK (sim/pdk.json)
python3 flow/run.py                            # needs cocotb (verification/README.md)
```

`run.py` takes klt from the pin in `layout/toolchain.json`, runs the RTL
benches, the three `*-request.json` files (synthesis, sequential equivalence,
three-corner STA) and the netlist benches, and writes a new directory under
`records/` only if all of them pass. The newest record holds the netlist, the
klt reports and `record.md`, the summary with cells, area, leakage and slacks.
Records are never edited; a later one supersedes.

The original synthesis and routing records label the whole configuration
as bench parameters. [DR-0001 §12](../spec/decision-records/DR-0001-target-spec.md#12-ratified-scope)
fixes `K = 4` and `W = 1024`. The ring count and cutoffs remain provisional.
For the original routing record, the [freshness test](../verification/tests/test_par_record.py)
checks the new wording and restores the original phrase in memory before
comparing the runner with its recorded hash. New runs use the full file as written.

To rebuild for another `N`, set `parameters` (`N` and
`C_LIVE`) in the synthesis and equivalence requests, add the `ring_in` bits to
`sta-request.json`, and match the bench parameters.

Assumptions behind the timing numbers, none of them a system requirement:

- Clock 125 ns (8.0 MHz, the proposed `RAW-TAP` sample clock floor).
- Input delay 0 to 25 ns and output external delay 0 to 25 ns on every port.
  `raw_in` and `ring_in` come from unrelated oscillators and are asynchronous:
  their input delay only times the path to the first synchronizer flop and says
  nothing about metastability.
- Input slew 0.75 ns, output load 0.05 pF, wire-load model `5k`.
- No placement: ideal clock, zero skew and uncertainty, no buffering of `rst_n`
  or other high-fanout nets. These slacks do not replace post-route timing.

[cell-library.md](cell-library.md) says why the PDK library is used.

## Structural power delivery (T1 item 11)

**Every `klt place-and-route` request in this directory carries a `power`
block, and every digital claim built on one is gated on three reads, not
one.** Without `request.power`, `klt place-and-route` still reaches
`target_stage: "route"` and reports `status: "ok"` having run no `tapcell`,
no `global_connect`, no `pdngen` and no filler placement — the routed DEF
has no `SPECIALNETS` section at all, and gate-level LVS still reports
`match`, because a signal-only compare has nothing to say about power. That
is the exact shape `sky130-fpga#41` and `sky130-usb2-phy#59` shipped with.

**`power.row_rail.emitted: true` in a response is not evidence of a PDN
either.** It is a `sky130_fd_sc_hd`-only routing-obstruction fallback
(klayout-tools issue #1442): a real, drawn row-rail shape that keeps the
router from treating a standard cell's own `VPWR`/`VGND` rail as open space
even when `request.power` was omitted entirely. It draws no strap grid, runs
no `tapcell`, and inserts no filler — `emitted: true` only means the
fallback fired, never that a PDN exists.

The three gates, and where each is read:

1. **`power.pdn: true`** in the P&R response, with a named tapcell master.
2. **`power_connectivity.status: "match"`** in a `klt lvs` response — which
   requires `reference.form: "gate-level-verilog"`, the only reference form
   for which `klt lvs` runs the power/ground half of the compare at all.
   Gate on **both** `status` and `power_connectivity.status`; the exit code
   reflects the signal verdict only.
3. **A `klt erc` supply read** declaring `power_net`/`ground_net` as
   `"kind": "supply"` over every strap layer, reporting one electrical
   island per supply and zero `missing_tie`.

[par/request-par.json](par/request-par.json) uses the generator's built-in
`sg13cmos5l` preset (klayout-tools#11310, in the pinned klt): Metal1 row rails,
Metal4 and TopMetal1 straps. The library has no tap or endcap cells, so the
response says `tapless: true` with no tapcell master, and gate 1 reads
`power.pdn: true` with a complete grid. The ties are inside the standard cells;
gate 3 is what checks them.

## Place and route

```sh
source .cache/env.sh
python3 flow/par/run.py          # about 20 minutes; also needs cocotb
```

`par/run.py` routes the recorded synthesis netlist, adds metal fill, runs
post-route STA at three corners, LVS with power, ERC, a probe of every row
rail, both DRC decks and the negative controls, and writes a new directory
under `par/records/` only if all pass. `record.md` there is the summary with
die area, utilization and timing. To use a newer synthesis netlist, update
`SYNTH_NETLIST` in `par/run.py` and `netlist` in `par/request-par.json`.

Metal fill: the PDK's filler fills only inside a seal ring and leaves Metal2
and Metal3 under the 35 % density minimum, so the runner first fills those two
with `klt fill` (`par/fill-rules-*.json`), then runs the PDK filler with a
temporary ring.

## Delay-annotated simulation

```sh
source .cache/env.sh
python3 flow/sdf/run.py          # about 20 minutes; iverilog 13, openroad, uvx
```

`sdf/run.py` writes SDF for the slow and fast corners from the newest
place-and-route record's DEF and SPEF, runs the digital bench on that routed
netlist with `klt functional-verification` (`timing_checks` on), runs a
too-short-clock control, and writes a new directory under `sdf/records/` only
if all of that goes as it should. `record.md` there says how many timing checks
were evaluated, which delay entries Icarus could not apply, and which cases the
netlist cannot drive. A new place-and-route record needs a new one of these.

It differs from sg13g2-trng's `flow/par/sdf_sim.py` in evaluating timing checks,
and in working around the pinned klt three times: the simulator reads the cell
models without their comment lines; negative hold and removal limits are raised
to 0; and evaluated checks are counted from the monitor log (klayout-tools#12086,
#12087 and #12080 respectively).
