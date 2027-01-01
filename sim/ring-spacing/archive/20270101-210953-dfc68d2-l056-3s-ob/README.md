# First 560 nm run, 2027-01-01

**Recovery pending.** The Builder reported `characterized` with pooled
periods of 699.955 ps (tt), 1250.578 ps (ss) and 438.113 ps (ff).
The original calibration, jitter and energy results are missing here.
The [530 nm record](../../../jitter-energy/records/20270101-210953-dfc68d2.md)
has the same ID. The [560 nm repeat](../../../jitter-energy/records/20270101-214611-dfc68d2.md)
uses fresh noise trials. Neither supplies the missing measurements.

The original ID was `20270101-210953-dfc68d2`. The
[netlist](https://github.com/2AMLogic/sg13cmos5l-trng/blob/dfc68d2b4dbcc69b715609575ae8d4cc63860825/design/starved-ring/candidates/l056-3s-ob.sp)
and [bench](https://github.com/2AMLogic/sg13cmos5l-trng/blob/dfc68d2b4dbcc69b715609575ae8d4cc63860825/sim/jitter-energy/testbench/bench.json)
come from that checkout. The [Builder's job log](https://github.com/2AMLogic/sg13cmos5l-trng/issues/16#issuecomment-8293511214)
gives the phase order, launch times and 1800 s capacity wait.

| Phase | Fleet job | Launch UTC |
|---|---|---|
| cal | `klt-sim-a63a4cf6c7b1` | 21:27:57 |
| sense-a | `klt-sim-a41a2908768f` | 21:35:43 |
| tran | `klt-sim-8b330decd092` | 21:42:33 |

## Recover the evidence

If the original checkout survives, copy its complete `corners/<id>/` and
`records/<id>.md` here after verifying the candidate and all three jobs.
Otherwise, from the repository root on a configured fleet host, collect only
these existing jobs. The bench uses the collected calibration and sense
outputs to compose the next phase's decks and checks their reported hashes.

```bash
set -e
scripts/setup-env.sh
source .cache/env.sh
python3 - <<'PY'
from sim.harness import jitter_energy, klt_request

jobs = {"cal": "klt-sim-a63a4cf6c7b1", "sense-a": "klt-sim-a41a2908768f",
        "tran": "klt-sim-8b330decd092"}

def collect(request, **kwargs):
    phase = request.parent.parent.name
    return klt_request.submit(request, attach=jobs[phase], **kwargs)

result = jitter_energy.run_bench(candidate="l056-3s-ob", backend="batch",
                                 capacity_wait_s=1800.0, max_workers=2, submitter=collect)
print(result.get("record"), result["status"], result.get("reason", ""))
raise SystemExit(result["exit"])
PY
```

Collection mints a new ID under `sim/jitter-energy/`. Its timestamp and
checkout describe the collection. Verify all three periods against the
figures above, retain the new record and bundle together and link them
here alongside the original ID. Leave both selected records unchanged.
