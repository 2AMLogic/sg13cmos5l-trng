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

To rebuild for another `N` (issue #3 chooses it), set `parameters` (`N` and
`C_LIVE`) in the synthesis and equivalence requests, add the `ring_in` bits to
`sta-request.json`, and match the bench parameters.

Assumptions behind the timing numbers, none of them a system requirement:

- Clock 125 ns (8.0 MHz, the sample clock floor in the draft spec).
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

No `request-par.json` is scaffolded here, so gate 1 above stays out of
reach until one is: the scaffold generator has
no PDN strap geometry for this PDK — no verified tap and endcap masters or
strap layers to put in a `power` block. That is a gap in the generator's
coverage, not a statement about this PDK's standard-cell library, which the
generator has not characterized. To enable gate 1, establish which tap and
endcap masters and strap layers this PDK's flow uses, and write the
`power` block from what you establish — or add that geometry to the
generator's `pnr_power_*` tables and regenerate.
