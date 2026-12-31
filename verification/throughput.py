#!/usr/bin/env python3
"""Measure sustained conditioned throughput on the recorded synthesis netlist.

With PDK_ROOT set, run 'python3 verification/throughput.py --record' to
append a full RATE characterization. The imported bench counts handshakes
and logs (cycle, word) pairs. The control must lose words against the ready-high reference and match a
second replay with the stall applied.
"""

from __future__ import annotations

import argparse
import datetime as dt
import hashlib
import json
import os
import platform
import subprocess
import sys
import tempfile
from fractions import Fraction
from importlib.metadata import version
from itertools import zip_longest
from pathlib import Path

import conditioner_model as cm
import digital_model as dm
import netlist_sim
import smoke

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
NETLIST = ROOT / "flow/records/20261228-214144-2063363/trng_digital_synth.v"
BENCH = HERE / "throughput"
TOP = "trng_throughput_bench"
RECORDS = HERE / "records/throughput"
SEED = 47_047
BLOCK = cm.WORD_BITS * dm.DEFAULTS["k"]
WINDOW = 7813 * BLOCK
PERIOD_EDGES = 8
DRAIN = 1


def sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def model_transfers(samples: list[int], stall_at: int = 0, stall_len: int = 0) -> list[tuple[int, int]]:
    """Expected (cycle, word) at every handshake, from reset through the last sample."""
    model = dm.DigitalPartition(**dm.DEFAULTS)
    transfers = []
    for cycle, sample in enumerate(samples):
        ready = not (stall_at <= cycle < stall_at + stall_len)
        pins, accepted = model.cycle(dm.Inputs.sample(sample, model.n, enable=1, data_ready=ready))
        if accepted:
            transfers.append((cycle, pins.data))
    if model.fault or model.trip_count:
        raise ValueError("reference stimulus tripped a health test")
    return transfers


def simulate(build: Path, cells: list[Path], period: int, samples: int, stall_at: int, stall_len: int):
    """Return the bench counters and the complete HDL transfer log from a passing run."""
    runner = smoke._get_runner()("icarus")
    runner.build(
        sources=[BENCH / f"{TOP}.v", NETLIST, *cells],
        hdl_toplevel=TOP,
        build_dir=build,
        timescale=smoke.TIMESCALE,
        parameters={"SAMPLE_WORDS": samples, "CLK_HALF_NS": period / 2},
    )
    # cocotb passes the parent's sys.path to the simulator to find the test module.
    if str(BENCH) not in sys.path:
        sys.path.insert(0, str(BENCH))
    results = runner.test(
        hdl_toplevel=TOP,
        test_module="test_throughput",
        test_dir=build,
        plusargs=[
            "+samples=../samples.hex", f"+count={samples}", "+transfers=transfers.txt",
            f"+stall_at={stall_at}", f"+stall_len={stall_len}",
        ],
        extra_env={
            "TRNG_THROUGHPUT_COUNT": str(samples),
            "TRNG_THROUGHPUT_PERIOD_NS": str(period),
            "TRNG_THROUGHPUT_STALL_AT": str(stall_at),
            "TRNG_THROUGHPUT_STALL_LEN": str(stall_len),
            "TRNG_THROUGHPUT_OBSERVED": "observed.json",
        },
    )
    cases = smoke.parse_results(results)
    if cases["names"] != ["test_sustained_throughput"] or cases["skipped"] or cases["failed"]:
        raise ValueError(f"throughput bench did not pass in {build}: {cases}")
    observed = json.loads((build / "observed.json").read_text())
    transfers = []
    for line in (build / "transfers.txt").read_text().splitlines():
        cycle, word = line.split()
        transfers.append((int(cycle), int(word, 16)))
    return observed, transfers


def compare(observed, transfers, expected, *, samples, period, stall_at=0, stall_len=0):
    """Check completion before attributing any missing transfers to the control."""
    for field, want in {
        "fed_cycles": samples, "ready_cycles": samples - stall_len, "stall_cycles": stall_len,
        "period_measured_ns": period, "accepted_handshakes": len(transfers),
        "final": {"fault": 0, "fault_src": 0, "trip_count": 0},
    }.items():
        if observed[field] != want:
            raise ValueError(f"{field} was {observed[field]}, expected {want}")

    first_difference = None
    for got, want in zip_longest(transfers, expected):
        if got != want:
            first_difference = min(entry[0] for entry in (got, want) if entry is not None)
            break

    first_word = expected[0][0]
    accepted = sum(first_word < cycle < samples for cycle, _ in transfers)
    missing = len(expected) - 1 - accepted
    result = {**observed, "accepted_in_window": accepted, "first_difference_cycle": first_difference}
    if stall_len:
        if first_difference is None or first_difference < stall_at or missing <= 0:
            raise ValueError(f"stall at {stall_at}: first difference {first_difference}, missing {missing} words")
        result.update(caught=True, missing_words=missing)
    elif first_difference is not None:
        raise ValueError(f"transfer differs from the reference model at cycle {first_difference}")
    return result


def rate(accepted: int, window: int, period: int, bound: int) -> dict:
    words_per_s = Fraction(accepted * 10**9, window * period)
    bits_per_s = words_per_s * cm.WORD_BITS
    return {
        "words_per_s": float(words_per_s), "bits_per_s": float(bits_per_s),
        "bound_bits_per_s": bound, "at_or_above_bound": bits_per_s >= bound,
    }


def run(build: Path, window: int = WINDOW) -> dict:
    smoke.prerequisites()
    if not os.environ.get("PDK_ROOT"):
        raise smoke.SmokeSkipped("set PDK_ROOT to the pinned IHP-Open-PDK installation")
    cells = [p.absolute() for p in netlist_sim.cell_models()]
    for path in cells:
        if not path.is_file():
            raise smoke.SmokeSkipped(f"missing SG13CMOS5L simulation model: {path}")

    # Bind both the netlist and the cell models to the original synthesis record.
    synth = json.loads((NETLIST.parent / "synthesize.json").read_text())
    inputs = json.loads((NETLIST.parent / "inputs.json").read_text())
    recorded = {Path(name).name: digest for name, digest in inputs["sha256"].items()}
    cell_hashes = {p.name: sha256(p) for p in cells}
    if sha256(NETLIST) != synth["netlist_sha256"] or any(recorded[k] != v for k, v in cell_hashes.items()):
        raise ValueError("netlist or cell models differ from the synthesis record")

    stall_len = min(4000, window // 4)
    if stall_len <= 3 * BLOCK:
        raise ValueError("window is too short for the consumer stall to fill the FIFO and stall the conditioner")
    started = dt.datetime.now(dt.timezone.utc)
    vectors = build / "samples.hex"
    model = dm.DigitalPartition(**dm.DEFAULTS)
    # uniform_samples has the same prefix at every length. Locate the first
    # accepted word before sizing the bench memory to startup plus the window.
    prefix = dm.uniform_samples(SEED, model.length + 2 * BLOCK, model.n)
    start = model_transfers(prefix)[0][0] + 1
    samples = start + window
    words = dm.uniform_samples(SEED, samples, model.n)
    with vectors.open("w", encoding="ascii") as output:
        output.writelines(f"{word:08x}\n" for word in words)
    expected = model_transfers(words)

    runs = []
    for period, bound in [(125, 2_000_000), (25, 10_000_000)]:
        observed, transfers = simulate(build / f"{period}ns", cells, period, samples, 0, 0)
        result = compare(observed, transfers, expected, samples=samples, period=period)
        runs.append({**result, **rate(result["accepted_in_window"], window, period, bound)})

    stall_at = start + window // 2
    observed, transfers = simulate(build / "control", cells, 125, samples, stall_at, stall_len)
    control = compare(observed, transfers, expected, samples=samples, period=125, stall_at=stall_at, stall_len=stall_len)
    if transfers != model_transfers(words, stall_at, stall_len):
        raise ValueError("control transfer log differs from the model with the consumer stall applied")
    control["matches_stalled_model"] = True
    tools = {"python": platform.python_version(), "cocotb": version("cocotb")}
    for tool in ("iverilog", "vvp"):
        output = subprocess.check_output([tool, "-V"], stderr=subprocess.STDOUT, text=True)
        tools[tool] = output.splitlines()[0]

    sources = [
        NETLIST, BENCH / f"{TOP}.v", BENCH / "test_throughput.py", Path(__file__).resolve(),
        HERE / "smoke.py", HERE / "netlist_sim.py",
        HERE / "digital_model.py", HERE / "conditioner_model.py", HERE / "health_model.py",
    ]
    return {
        "started_utc": started.isoformat(), "simulation": "zero-delay functional, no SDF",
        "sha256": {str(p.relative_to(ROOT)): sha256(p) for p in sources},
        "cell_models_sha256": cell_hashes, "pdk_commit": inputs["pdk_commit"], "tools": tools,
        "stream_seed": SEED, "samples_sha256": sha256(vectors),
        "first_word_cycle": start - 1, "window_start_cycle": start, "window_periods": window,
        "model_words_in_window": len(expected) - 1, "runs": runs, "negative_control": control,
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--record", action="store_true", help="append the full result under verification/records/throughput")
    args = parser.parse_args()
    smoke.BUILD_PARENT.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix="throughput-", dir=smoke.BUILD_PARENT) as build:
        try:
            report = run(Path(build))
        except smoke.SmokeSkipped as exc:
            parser.exit(1, f"{exc.reason}\n")
    data = json.dumps(report, indent=2) + "\n"
    if args.record:
        RECORDS.mkdir(parents=True, exist_ok=True)
        stamp = dt.datetime.fromisoformat(report["started_utc"]).strftime("%Y%m%d-%H%M%S")
        digest = report["sha256"][str(NETLIST.relative_to(ROOT))]
        path = RECORDS / f"{stamp}-{digest[:8]}.json"
        with path.open("x") as record:
            record.write(data)
        print(path.relative_to(ROOT))
    else:
        print(data, end="")


if __name__ == "__main__":
    main()
