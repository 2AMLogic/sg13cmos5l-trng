# 20261229-185836-bd44ecd

Gate-level simulation of the routed `trng_digital` with extracted delays, at commit
`bd44ecdd55847d4c99791279ac447b1b4dc58a17`, from place-and-route record `flow/par/records/20261229-021601-6ac3c36/`.
**The layout uses three rings** (N = 3, the bench parameters, not ratified numbers).
**The SPEF predates metal fill**, so fill coupling is in none of these delays; it is also the
nominal interconnect corner only. Clock 125 ns.

| Corner | cases passed | timing checks declared | evaluated | unevaluated | violated | delay entries annotated |
|---|---|---|---|---|---|---|
| slow (`slow_1p08V_125C`, `max`) | 11 | 1926 | 1866 | 60 events_never_seen | 0 | 4268 of 5459 (78.18 %) |
| fast (`fast_1p32V_m40C`, `min`) | 11 | 1926 | 1869 | 57 events_never_seen | 0 | 4268 of 5459 (78.18 %) |

**No violation is excluded or filtered.** The bench drives every input, `raw_in` and `ring_in`
included, on the falling edge, half a period from the capturing edge. A zero violation count
therefore says nothing about asynchronous arrival at the first synchronizer flops, or about
metastability. An unevaluated check is one whose events never met, not one that was met. This
is monitoring of the paths the bench exercised, not timing closure.

**Evaluated is counted from the `timing-checks-*.log` files, one `E` line per monitor that
compared.** klt itself reports fewer (slow: 1438, fast: 1441) because its
monitors log some of them under another check's number under Icarus (klayout-tools#12080). For
the same reason the checks it names as never seen in `sim-*.json` are **not reliable**, and a
violation's named instance would not be either; the violation count is not affected.

**Hold and removal limits are not the SDF's own where those are negative.** The monitors cannot
evaluate a negative limit, so the simulator reads a copy of each SDF with those limits raised to 0
(slow: 642, fast: 642),
which is stricter. The SDF files here are as `klt sta` wrote them.

## Dropped or unannotated delay entries

| Class (klt's name) | slow | fast |
|---|---|---|
| `iopath_cond_expression` | 656 | 656 |
| `iopath_cond_unsupported` | 18 | 18 |
| `zero_delay_alias_port_interconnect` | 2 | 2 |
| `zero_delay_bus_port_source_interconnect` | 3 | 3 |
| `zero_delay_internal_bus_net_interconnect` | 512 | 512 |

`zero_delay_*`: removed because Icarus cannot insert them; every value is 0, so no delay is lost.
`iopath_cond_*`: state-dependent cell delays Icarus cannot apply. Each such arc runs with the
delay of its unconditional entry; the dependence on the other inputs is **not** simulated (STA
covers it). The affected arcs are named in `sim-*.json`, with klt's full reasons. The SDF's
`TIMINGCHECK` sections, which Icarus drops, are the checks counted above.

## Cases not run

- `test_block_fault_acceptance_trace`: its retrip lands inside the re-run only on a ring with C_LIVE < L; C_LIVE (1076, 1076, 1076), L 1076
- `test_raw_tap_is_never_gated`: it holds a ring from re-run sample 5 and needs the trip before the re-run of L = 1076 samples passes; the shortest C_LIVE is 1076

## Control

A scratch copy of the bench with a 3 ns clock, slow corner, 3 cases:
with the SDF it fails (3 of the cases and 26 timing-check violations,
`control-sdf.json`); without the SDF the same bench passes (`control-zero-delay.json`), so the
failure comes from the delays and not from the edit.
