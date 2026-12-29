"""Regrade a retained jitter-energy record without editing it (PR #12 review).

``python3 -m sim.harness.regrade <record-id> ...`` reruns only the record's
calibration decks on the fleet (the raw spectra were not retained), grades
the band flatness over every in-band point.  The result goes to ``sim/jitter-energy/regrades/<record-id>.json``.
"""

from __future__ import annotations

import hashlib
import json
import sys
import tempfile
from pathlib import Path

from . import jitter_energy as je
from . import pdk as pdk_mod
from . import toolchain as toolchain_mod


def regrade(record_id: str) -> dict:
    experiment = je.SIM_DIR / je.EXPERIMENT
    bundle = experiment / "corners" / record_id
    recorded = json.loads((bundle / "evidence" / "jitter-energy.json").read_text())
    bench = je.load_bench(experiment / "testbench" / je.BENCH_FILENAME)
    bench = je.select_candidate(bench, recorded["design"]["name"])
    design = bench.bytes_of(bench.design)
    if hashlib.sha256(design).hexdigest() != recorded["design"]["sha256"]:
        raise je.BenchError(f"{record_id}: the design netlist is not the recorded one")
    pdk = pdk_mod.find_pdk(je.SIM_DIR)
    jobs = [j for tup in bench.tuples for j in je.calibration_jobs(bench, tup)]
    with tempfile.TemporaryDirectory() as work:
        outcomes, dispatch = je.run_decks(
            jobs, pdk, Path(work), hook=je.design_hook([design.decode()]),
            timeout_s=je.DEFAULT_TIMEOUT_S, backend="batch", capacity_wait_s=600,
        )
        summary = {"pins": toolchain_mod.load_pins()}
        drift = [d.as_dict() for d in je._worker_drift(summary, dispatch, pdk.variant)]
        same_decks = all(
            Path(o.result.deck_path).read_bytes()
            == (bundle / "units" / f"{o.job.point.corner_id}.spice").read_bytes()
            for o in outcomes
        )
        calibrations = {
            tup.name: je.calibrate(bench, [o for o in outcomes if o.job.tup.name == tup.name])
            for tup in bench.tuples
        }
    flatness, density = [], []
    for old in recorded["tuples"]:
        new = calibrations[old["tuple"]]
        density.append(
            {
                "tuple": old["tuple"],
                "recorded_a2_hz": old["calibration"]["target_density_a2_hz"],
                "rerun_a2_hz": new["target_density_a2_hz"],
            }
        )
        for state in je.STATES:
            ratio = new["states"][state]["band_flatness_ratio"]
            flatness.append(
                {
                    "tuple": old["tuple"],
                    "state": state,
                    "recorded": old["calibration"]["states"][state]["band_flatness_ratio"],
                    "full_band": ratio,
                    "limit": bench.checks["white_band_max_ratio"],
                    "pass": ratio <= bench.checks["white_band_max_ratio"],
                }
            )
    return {
        "record_id": record_id,
        "dispatch": dispatch,
        "worker_drift": drift,
        "decks_identical_to_retained": same_decks,
        "target_density": density,
        "flatness": flatness,
    }


def main(argv: list[str]) -> int:
    ok = True
    for record_id in argv:
        result = regrade(record_id)
        out = je.SIM_DIR / je.EXPERIMENT / "regrades" / f"{record_id}.json"
        out.parent.mkdir(exist_ok=True)
        with out.open("x") as handle:  # append-only, like the records
            json.dump(result, handle, indent=2)
        passed = (
            not result["worker_drift"]
            and result["decks_identical_to_retained"]
            and all(f["pass"] for f in result["flatness"])
        )
        print(record_id, "pass" if passed else "FAIL", flush=True)
        ok = ok and passed
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
