#!/usr/bin/env python3
"""The digital bench on the mapped sg13cmos5l_stdcell netlist (zero delay).

Same ``digital/test_digital.py`` as the RTL run, with the netlist and the
PDK's Verilog cell models in place of the RTL. Cases the netlist's parameter
set cannot drive (``digital_cases.inapplicable``) are not run and are listed.
The negative control ties the D input of the ``fault`` flip-flop low; the
retrip case must then fail.

    python3 verification/netlist_sim.py NETLIST   # PDK_ROOT must be set
"""

from __future__ import annotations

import dataclasses
import json
import os
import re
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(HERE / "digital"))

import digital_cases  # noqa: E402
import digital_model as dm  # noqa: E402
import smoke  # noqa: E402

VARIANT = "ihp-sg13cmos5l"
CELL_MODELS = ("sg13cmos5l_stdcell.v", "sg13cmos5l_udp.v")
CONTROL_CASE = "test_retrip_on_the_last_rerun_sample_latches_fault"
FAULT_FLOP_D = re.compile(r"(\.D\()([^)]*)(\),\s*\.Q\(fault\))")


def cell_models() -> list[Path]:
    directory = Path(os.environ["PDK_ROOT"]) / VARIANT / "libs.ref" / "sg13cmos5l_stdcell" / "verilog"
    return [directory / name for name in CELL_MODELS]


def plant(text: str) -> str:
    planted, count = FAULT_FLOP_D.subn(r"\g<1>1'b0\g<3>", text)
    if count != 1:
        raise ValueError(f"expected one flip-flop driving `fault`, found {count}")
    return planted


def _simulate(netlist: Path, cases: list[str], build: Path) -> dict:
    d = dm.DEFAULTS
    config = smoke.DigitalConfig(
        name="netlist", n=d["n"], w=d["w"], c_rct=d["c_rct"], c_apt=d["c_apt"], c_live=d["c_live"], k=d["k"]
    )
    bench = smoke.digital_bench(config)
    bench = dataclasses.replace(
        bench, hdl_sources=(HERE / "digital" / "trng_digital_bench.v", netlist.resolve(), *cell_models())
    )
    names = "|".join(cases)
    env = {"TRNG_DIGITAL_NETLIST": str(netlist), "COCOTB_TEST_FILTER": f"({names})$"}
    saved = {key: os.environ.get(key) for key in env}
    os.environ.update(env)
    try:
        return smoke._run_cocotb(smoke.Run(bench, build, defines={"TRNG_DUT_NETLIST": 1}))
    finally:
        for key, value in saved.items():
            if value is None:
                os.environ.pop(key, None)
            else:
                os.environ[key] = value


def run(netlist: Path, build_dir: Path | None = None) -> dict:
    smoke.prerequisites()
    d = dm.DEFAULTS
    skipped = digital_cases.inapplicable(d["n"], d["w"], d["c_rct"], d["c_live"])
    cases = sorted(smoke.DIGITAL_CASES - set(skipped))

    results = _simulate(netlist, cases, smoke._allocate_build_dir(build_dir))
    # cocotb lists a filtered-out case as skipped on some versions.
    ran_ok = set(cases) <= set(results["names"]) and not results["failed"]

    build = smoke._allocate_build_dir(build_dir)
    planted = build / "planted.v"
    planted.write_text(plant(netlist.read_text()))
    control = _simulate(planted, [CONTROL_CASE], build)
    caught = CONTROL_CASE in control["failed"] and control["errors"] == 0

    return {
        "status": "pass" if ran_ok and caught else "fail",
        "cases_run": cases,
        "failed": results["failed"],
        "not_applicable": skipped,
        "control": {"edit": "D of the `fault` flip-flop tied to 0", "case": CONTROL_CASE, "caught": caught},
    }


def main(argv: list[str] | None = None) -> int:
    args = sys.argv[1:] if argv is None else argv
    if len(args) != 1:
        print(__doc__)
        return 2
    report = run(Path(args[0]))
    print(json.dumps(report, indent=2))
    return 0 if report["status"] == "pass" else 1


if __name__ == "__main__":
    sys.exit(main())
