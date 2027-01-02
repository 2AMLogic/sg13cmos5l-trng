# First 560 nm run, 2027-01-01

**Recovered 2027-01-02** as record
[20270102-002102-6ab8883](../../../jitter-energy/records/20270102-002102-6ab8883.md)
with its [evidence bundle](../../../jitter-energy/corners/20270102-002102-6ab8883/).
It holds this run's calibration, jitter and energy results, collected from the
original fleet jobs. Nothing was simulated again.

| | ID |
|---|---|
| Original ID, shared with the 530 nm run | `20270101-210953-dfc68d2` |
| Recovered record of this run | `20270102-002102-6ab8883` |
| [530 nm record](../../../jitter-energy/records/20270101-210953-dfc68d2.md) that keeps the shared ID | `20270101-210953-dfc68d2` |
| [560 nm repeat](../../../jitter-energy/records/20270101-214611-dfc68d2.md) used by the screen, with its own noise trials | `20270101-214611-dfc68d2` |

The recovered record's ID, start time, wall time and git line describe the
collection. The simulations ran on 2027-01-01 from checkout `dfc68d2`, with the
[netlist](https://github.com/2AMLogic/sg13cmos5l-trng/blob/dfc68d2b4dbcc69b715609575ae8d4cc63860825/design/starved-ring/candidates/l056-3s-ob.sp)
and [bench](https://github.com/2AMLogic/sg13cmos5l-trng/blob/dfc68d2b4dbcc69b715609575ae8d4cc63860825/sim/jitter-energy/testbench/bench.json)
at that commit and an 1800 s capacity wait. The launch times are from the
[Builder's job log](https://github.com/2AMLogic/sg13cmos5l-trng/issues/16#issuecomment-8293511214).

| Phase | Fleet job | Launch UTC | Decks |
|---|---|---|---:|
| cal | `klt-sim-a63a4cf6c7b1` | 21:27:57 | 12 |
| sense-a | `klt-sim-a41a2908768f` | 21:35:43 | 9 |
| tran | `klt-sim-8b330decd092` | 21:42:33 | 30 |

## Checks

- All 51 decks and their includes match the digests the fleet workers reported.
- The pooled periods match the Builder's figures from the original checkout:
  699.955 ps (tt), 1250.578 ps (ss) and 438.113 ps (ff).
- None of the 24 edge traces matches one from the 560 nm repeat or the 530 nm run.

The two 560 nm runs compare as follows (first run / repeat):

| Tuple | Period (ps) | σ₁ (ps) | Energy/cycle (fJ) |
|---|---|---|---|
| tt | 699.955 / 700.018 | 1.990 / 2.150 | 7.748 / 7.748 |
| ss | 1250.578 / 1250.308 | 4.776 / 4.655 | 6.064 / 6.064 |
| ff | 438.113 / 438.083 | 1.043 / 1.018 | 10.345 / 10.344 |

[The spacing report with this run](../../records/20270102-first-l056-run.md)
in place of the repeat also grades all 30 pairs **pass**.

## How it was collected

From the repository root on a fleet host, with `scripts/setup-env.sh` run and
`.cache/env.sh` sourced. Each phase attaches to its finished job. The attach
refuses a job whose deck or include digests differ from the staged files.

```python
from sim.harness import jitter_energy, klt_request

jobs = {"cal": "klt-sim-a63a4cf6c7b1", "sense-a": "klt-sim-a41a2908768f",
        "tran": "klt-sim-8b330decd092"}

def collect(request, **kwargs):
    phase = request.parent.parent.name
    return klt_request.submit(request, attach=jobs[phase], **kwargs)

jitter_energy.run_bench(candidate="l056-3s-ob", backend="batch",
                        capacity_wait_s=1800.0, max_workers=2, submitter=collect)
```
