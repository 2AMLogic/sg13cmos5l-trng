#!/usr/bin/env python3
"""A seeded fault that disables each health test, and the case that must fail.

The upstream smoke (``smoke.py``) plants faults in the conditioner and in the
retrip and flush behaviour; none disables a health test. Here each of the RCT,
the APT and the per-ring liveness test is tied off in a scratch copy of the
RTL. A fault counts as caught only if every case of the bench ran, none
errored, and the case that guards that test failed -- the same case that
passes on the unmodified RTL under ``smoke.py``.
"""

from __future__ import annotations

import dataclasses
import json
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

import smoke  # noqa: E402

FIXTURE_RTL = smoke.HEALTH_TEST.rtl
DIGITAL_RTL = smoke.DIGITAL_RTL

#: name -> (bench, anchor that must occur once, replacement, guarding case)
FAULTS = {
    "fixture_rct_disabled": (
        smoke.HEALTH_TEST, "(rct_next == C_RCT_W) && (rct_run != C_RCT_W)", "1'b0",
        "test_stuck_at_stream_trips_rct_at_the_configured_boundary",
    ),
    "fixture_apt_disabled": (
        smoke.HEALTH_TEST, "(apt_matches_next == C_APT_W)", "1'b0",
        "test_biased_stream_trips_apt_inside_the_window_without_rct",
    ),
    "digital_rct_disabled": (
        smoke.DIGITAL, "(rct_next == C_RCT) && (rct_run != C_RCT)", "1'b0",
        "test_rct_and_apt_trip_at_their_cutoffs",
    ),
    "digital_apt_disabled": (
        smoke.DIGITAL, "(apt_matches_next == C_APT)", "1'b0",
        "test_rct_and_apt_trip_at_their_cutoffs",
    ),
    "digital_liveness_disabled": (
        smoke.DIGITAL, "(live_next[g] == C_LIVE[16*g +: 16]) && (live_run[g] != C_LIVE[16*g +: 16])", "1'b0",
        "test_each_ring_liveness_rct_trips_at_its_own_cutoff",
    ),
}


def planted_text(name: str) -> str:
    bench, anchor, replacement, _ = FAULTS[name]
    return smoke.plant_fault(bench.rtl.read_text(), name, {name: (anchor, replacement)})


def caught(name: str, results: dict) -> bool:
    bench, _, _, case = FAULTS[name]
    return (
        bench.required_cases <= set(results["names"])
        and results["errors"] == 0
        and results["skipped"] == 0
        and case in results["failed"]
    )


def run(build_dir: Path | None = None) -> dict:
    smoke.prerequisites()
    fixture = smoke.load_fixture()
    report = {}
    for name, (bench, _, _, case) in FAULTS.items():
        build = smoke._allocate_build_dir(build_dir)
        planted = build / f"{name}.v"
        planted.write_text(planted_text(name))
        faulty = dataclasses.replace(bench, rtl=planted, hdl_sources=tuple(bench.sources(planted)))
        results = smoke._run_cocotb(smoke.Run(faulty, build, defines=bench.defines(fixture)))
        report[name] = {"case": case, "failed": sorted(results["failed"]), "caught": caught(name, results)}
    return report


def main() -> int:
    report = run()
    print(json.dumps(report, indent=2))
    ok = all(entry["caught"] for entry in report.values())
    print(f"RESULT: {'PASS' if ok else 'FAIL'}")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
