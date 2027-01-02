# Starved delay cell and ring (imported)

Netlist fragments taken unchanged from
[`2AMLogic/sg13g2-trng` `design/starved-ring/`](https://github.com/2AMLogic/sg13g2-trng/tree/ef5495feb9416ab2bfa5562f9a6094fd8bbd57d1/design/starved-ring)
at commit `ef5495feb9416ab2bfa5562f9a6094fd8bbd57d1`. Device sizes and the reason
for each are documented there. Defects are fixed there first.

| File | Ring |
|---|---|
| `sro_ring.sp` | five stages (`committed` in the bench) |
| `candidates/l050-3s.sp` | three stages |
| `candidates/l050-3s-ob.sp` | three stages and an output inverter |
| `candidates/l050-3s-puw030.sp` | three stages, wider pull-up starve |

The comments inside these imports refer to sg13g2-trng issue numbers, records
and files. Local `l044-3s-ob`, `l047-3s-ob`, `l053-3s-ob` and `l056-3s-ob`
netlists in `candidates/` vary the two starve lengths of `l050-3s-ob` for
the [five-ring spacing screen](../../sim/ring-spacing/README.md).

These are characterization candidates, not ratified schematics. The bench is
[`sim/jitter-energy/`](../../sim/jitter-energy/); the choice among them is
[DR-0002](../../spec/decision-records/DR-0002-ring-cell-and-count.md).
`mm_ok` (default 1) is passed explicitly to every device. On this repo's PDK pin
it acts only in the `*_mismatch` model sections, which the bench does not load.
