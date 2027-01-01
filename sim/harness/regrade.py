"""Regrade a retained jitter-energy record from verified calibration reruns.

``python3 -m sim.harness.regrade [--backend local] <record-id> ...`` reruns
only the calibration decks, since the original spectra were not retained.
Results go to ``sim/jitter-energy/regrades/<record-id>.json``.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import math
import re
import sys
import tempfile
from pathlib import Path

from . import jitter_energy as je
from . import klt_request, pdk as pdk_mod, runner, toolchain as toolchain_mod

# Deterministic .noise/.ac results may vary slightly between ngspice builds.
# This comparison is separate from the bench's tolerance on transient injection.
TARGET_DENSITY_REL_TOL = 0.001


def _recorded_bench(experiment: Path, record_id: str) -> je.Bench:
    """Resolve the recorded manifest without changing its relative input paths."""
    record = (experiment / "records" / f"{record_id}.md").read_text()
    digests = re.findall(r"^- \*\*Manifest SHA-256\*\*: `([0-9a-f]{64})`$", record, re.M)
    if len(digests) != 1:
        raise je.BenchError(f"{record_id}: expected one manifest SHA-256")
    testbench = experiment / "testbench"
    archived = testbench / f"bench-{digests[0]}.json"
    bench = je.load_bench(archived if archived.is_file() else testbench / je.BENCH_FILENAME)
    if hashlib.sha256(bench.manifest_bytes).hexdigest() != digests[0]:
        raise je.BenchError(f"{record_id}: bench manifest differs from the retained record")
    return bench


def _verify_stimulus(staged, retained: Path) -> dict:
    """Verify the portable decks and their shared include before submission."""
    report = json.loads((retained / "cal-klt-report.json").read_bytes())
    reported = {unit["deck"]: unit["deck_sha256"] for unit in report["units"]}
    if len(reported) != len(report["units"]) or {deck.deck_path.name for deck in staged} != reported.keys():
        raise je.BenchError("staged calibration deck list differs from the retained fleet report")

    deck_hashes, fragment_hashes = {}, {}
    for deck in staged:
        deck_name = deck.deck_path.name
        contents = deck.deck_path.read_bytes()
        digest = hashlib.sha256(contents).hexdigest()
        if contents != (retained / deck_name).read_bytes() or digest != reported[deck_name]:
            raise je.BenchError(f"{deck_name}: staged deck differs from the retained calibration")
        deck_hashes[deck_name] = digest

        fragment = Path(runner.FRAGMENT_DIRNAME) / deck.tb.netlist.name
        stimulus = (deck.deck_path.parent / fragment).read_bytes()
        if stimulus != (retained / fragment).read_bytes():
            raise je.BenchError(f"{fragment}: staged stimulus differs from the retained calibration")
        fragment_hashes[fragment.as_posix()] = hashlib.sha256(stimulus).hexdigest()

    return {"deck_sha256": deck_hashes, "fragment_sha256": fragment_hashes}


def _compare_calibration(old_tuple: dict, rerun: dict, limit: float) -> tuple[dict, list[dict]]:
    name = old_tuple["tuple"]
    original = old_tuple["calibration"]
    recorded_target = original["target_density_a2_hz"]
    rerun_target = rerun["target_density_a2_hz"]
    if not all(math.isfinite(value) and value > 0 for value in (recorded_target, rerun_target)):
        raise je.BenchError(f"{name}: invalid calibration target density")
    relative_error = abs(rerun_target - recorded_target) / recorded_target
    density = {
        "tuple": name,
        "recorded_a2_hz": recorded_target,
        "rerun_a2_hz": rerun_target,
        "relative_error": relative_error,
        "pass": relative_error <= TARGET_DENSITY_REL_TOL,
    }
    flatness = []
    for state in je.STATES:
        new_state = rerun["states"][state]
        ratio = new_state["band_flatness_ratio"]
        flatness.append(
            {
                "tuple": name,
                "state": state,
                "band_samples": new_state["band_samples"],
                "recorded": original["states"][state]["band_flatness_ratio"],
                "full_band": ratio if math.isfinite(ratio) else None,
                "limit": limit,
                "pass": ratio <= limit,
            }
        )
    return density, flatness


def regrade(record_id: str, *, backend: str = klt_request.BATCH) -> dict:
    experiment = je.SIM_DIR / je.EXPERIMENT
    bundle = experiment / "corners" / record_id
    recorded = json.loads((bundle / "evidence" / "jitter-energy.json").read_bytes())
    bench = _recorded_bench(experiment, record_id)
    bench = je.select_candidate(bench, recorded["design"]["name"])

    design = bench.bytes_of(bench.design)
    if hashlib.sha256(design).hexdigest() != recorded["design"]["sha256"]:
        raise je.BenchError(f"{record_id}: design netlist differs from the retained record")
    if {tup.name for tup in bench.tuples} != {old["tuple"] for old in recorded["tuples"]}:
        raise je.BenchError(f"{record_id}: operating points differ from the retained record")

    pins = toolchain_mod.load_pins(je.SIM_DIR)
    local_pdk = None
    if backend == klt_request.LOCAL:
        pdk = je.prerequisites(je.SIM_DIR)["pdk"]
        drifts = toolchain_mod.check(pdk.version, runner.ngspice_version(), sys.version.split()[0], pins)
        if drifts:
            raise je.BenchError(toolchain_mod.format_drifts(drifts))
        local_pdk = pdk.provenance()
        local_pdk.pop("path")
        local_pdk.pop("discovered_via")
        if pdk.sibling:
            local_pdk["sibling_revision"] = pdk_mod.tree_revision(pdk.path.parent / pdk.sibling)
    else:
        pdk = pdk_mod.find_pdk(je.SIM_DIR)

    jobs = [job for tup in bench.tuples for job in je.calibration_jobs(bench, tup)]
    routing = klt_request.route(len(jobs), backend)
    with tempfile.TemporaryDirectory() as work:
        work = Path(work)
        staged, units, request = je._stage_klt(
            jobs, pdk, work, hook=je.design_hook([design.decode()]),
            timeout_s=je.DEFAULT_TIMEOUT_S, routing=routing,
        )
        stimulus = _verify_stimulus(staged, bundle / "units")
        request_path = work / klt_request.REQUEST_FILENAME
        request_path.write_text(klt_request.request_text(request))
        outdir = work / klt_request.ARTIFACTS_DIRNAME
        report = klt_request.submit(
            request_path, backend=backend, outdir=outdir,
            pdk_root=pdk.path.parent if local_pdk is not None else None,
        )
        dispatch = klt_request.dispatch_record(routing, report)
        if local_pdk is not None:
            dispatch.update(
                engine_version=report["environment"]["engine_version"],
                klt_version=report["environment"]["klt_version"],
                pdk=local_pdk,
            )
        drift = [d.as_dict() for d in je._worker_drift({"pins": pins}, dispatch, pdk.variant)]
        outcomes = je._grade_klt(
            jobs, staged, units, report, outdir, dispatch, timeout_s=je.DEFAULT_TIMEOUT_S,
        )

        density, flatness = [], []
        for old in recorded["tuples"]:
            rerun = je.calibrate(bench, [o for o in outcomes if o.job.tup.name == old["tuple"]])
            target, states = _compare_calibration(old, rerun, bench.checks["white_band_max_ratio"])
            density.append(target)
            flatness.extend(states)

    return {
        "record_id": record_id,
        "manifest_sha256": hashlib.sha256(bench.manifest_bytes).hexdigest(),
        "dispatch": dispatch,
        "worker_drift": drift,
        "decks_identical_to_retained": True,
        "stimulus": stimulus,
        "band_hz": [bench.f1_hz, bench.f2_hz],
        "target_density_relative_tolerance": TARGET_DENSITY_REL_TOL,
        "target_density": density,
        "flatness": flatness,
        "pass": not drift and all(check["pass"] for check in [*density, *flatness]),
    }


def main(argv: list[str]) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("record_ids", metavar="record-id", nargs="+")
    parser.add_argument("--backend", choices=klt_request.BACKENDS, default=klt_request.BATCH)
    args = parser.parse_args(argv)
    ok = True
    for record_id in args.record_ids:
        try:
            result = regrade(record_id, backend=args.backend)
            out = je.SIM_DIR / je.EXPERIMENT / "regrades" / f"{record_id}.json"
            out.parent.mkdir(exist_ok=True)
            encoded = json.dumps(result, indent=2, allow_nan=False) + "\n"
            with out.open("x") as handle:  # append-only, like the records
                handle.write(encoded)
        except (
            OSError, ValueError, je.BenchSkipped, klt_request.KltSimError,
            pdk_mod.PdkNotFound, pdk_mod.PdkConfigError,
        ) as exc:
            print(f"{record_id}: {exc}", file=sys.stderr)
            ok = False
        else:
            passed = result["pass"]
            print(record_id, "pass" if passed else "FAIL", flush=True)
            ok = ok and passed
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
