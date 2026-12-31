# verification

cocotb testbenches. Recorded results are append-only evidence.

The benches (including both files in `throughput/`), reference models,
`smoke.py` and model tests in `tests/` come verbatim from the sg13g2-trng
commit in `upstream.json`. Their docstrings refer to that repository.
The following files are local to SG13CMOS5L.

| File | What it does |
|---|---|
| `check_upstream.py` | Fails if an imported file differs from the pin (`--upstream DIR` also checks the manifest against a clone) |
| `health_faults.py` | One seeded fault per health test; the guarding case must fail |
| `netlist_sim.py` | The digital bench on the mapped netlist, zero delay, with one planted netlist fault |
| `throughput.py` | Measures accepted words on the synthesized SG13CMOS5L netlist and checks their cycles and values against the digital model |
| `tests/test_throughput_record.py` | Checks the recorded counts and input hashes offline, and runs a short window when the PDK and simulator are available |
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

## Conditioned throughput (RATE)

The synthesized digital netlist accepted 7,813 words in each window of
1,000,064 samples with `data_ready` high. Counting started at cycle 1,205,
the sample after the first accepted word. The input was a seeded pseudorandom
stream. Every transferred 32-bit word matched `digital_model.py` on its
handshake cycle, and both runs ended with `fault` low and `trip_count` zero.

| Sample clock | Words/s | Bit/s | RATE target |
|---|---:|---:|---|
| 8 MHz (125 ns) | 62,500 | 2,000,000 | 2.0 Mbit/s floor |
| 40 MHz (25 ns) | 312,500 | 10,000,000 | 10 Mbit/s stretch |

Withdrawing `data_ready` for 4,000 cycles reduced the count to 7,783.
The first difference from the always-ready model appeared at cycle 501,300.
Replaying the same stall in the model reproduced every transfer.
[Measurement record](records/throughput/20261231-075843-9805bd95.json)

The clock periods set the time scale in a zero-delay functional simulation.
Establishing 40 MHz timing requires separate timing evidence. The RATE row
also requires the `RAW-TAP` sample-clock ceiling `f_s,max` to exceed 8.0 MHz
for the floor and cover 40 MHz for the stretch.

To repeat both measurements and the stalled control, activate the Python
environment above and load the PDK environment from `scripts/setup-env.sh`.

```sh
source .cache/env.sh
python3 verification/throughput.py --record
```
