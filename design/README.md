# design

Schematics (xschem). No schematic is drawn yet; what is here are hand-written
SPICE netlists imported from [sg13g2-trng](https://github.com/2AMLogic/sg13g2-trng)
at a pinned commit, each with its source commit recorded beside it:

| Directory | What | Bench |
|---|---|---|
| [`starved-ring/`](starved-ring/README.md) | the series-starved delay cell and its ring candidates (issue #3) | [`sim/jitter-energy/`](../sim/README.md#jitter-energy) |
| [`sampler/`](sampler/README.md) | the candidate per-ring sampler cell (issue #4) | [`sim/sampler-aperture/`](../sim/README.md#sampler-aperture) |

Both are characterization candidates, not ratified schematics. Defects are
fixed upstream first, then the pin moves.
