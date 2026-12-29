# verification

cocotb testbenches. Recorded results are append-only evidence.

The benches, reference models, `smoke.py` and the model tests in `tests/` are
verbatim copies from sg13g2-trng at the commit in `upstream.json` (their
docstrings refer to that repository). Written here:

| File | What it does |
|---|---|
| `check_upstream.py` | Fails if an imported file differs from the pin (`--upstream DIR` also checks the manifest against a clone) |
| `health_faults.py` | One seeded fault per health test; the guarding case must fail |
| `netlist_sim.py` | The digital bench on the mapped netlist, zero delay, with one planted netlist fault |
| `tests/test_sdf_record.py` | Freshness of the delay-annotated record; the run itself is `../flow/sdf/run.py` |
| `tests/test_upstream_pin.py`, `tests/test_flow_records.py`, `tests/test_par_record.py` | Drift check and record freshness |

Upstream's `gate_level.py` and `equivalence.py` are tied to SG13G2 and are not
imported; `netlist_sim.py` and `flow/run.py` do their jobs here.

```sh
python3 -m venv .venv && .venv/bin/pip install pytest cocotb==2.1.0   # plus iverilog
source .venv/bin/activate
python3 verification/smoke.py --require-tools
python3 verification/health_faults.py
python3 -m pytest verification/tests
```
