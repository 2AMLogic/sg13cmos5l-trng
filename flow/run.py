#!/usr/bin/env python3
"""Synthesize the digital partition, check it, and write one append-only record.

    source .cache/env.sh            # scripts/setup-env.sh
    python3 flow/run.py             # writes flow/records/<UTC>-<commit>/
    python3 flow/run.py --scratch   # writes flow/build/record/, not evidence

Needs cocotb, iverilog, yosys, openroad and uvx on PATH. klt is taken from the
pin in layout/toolchain.json, not from PATH. A recorded run needs a clean tree,
so the record names the commit that produced it.
"""

from __future__ import annotations

import argparse
import datetime as dt
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
from pathlib import Path

FLOW = Path(__file__).resolve().parent
ROOT = FLOW.parent
sys.path.insert(0, str(ROOT / "verification"))

import check_upstream  # noqa: E402
import health_faults  # noqa: E402
import netlist_sim  # noqa: E402
import smoke  # noqa: E402

VARIANT = "ihp-sg13cmos5l"
LIBRARY = "sg13cmos5l_stdcell"
BUILD = FLOW / "build"
NETLIST = BUILD / "synth" / "trng_digital_synth.v"
CORNERS = ("typ_1p20V_25C", "fast_1p32V_m40C", "slow_1p08V_125C")
INSTANCE = re.compile(r"^\s*(sg13\w+)\s+\S+\s*\($", re.M)


class Failed(RuntimeError):
    pass


def sh(*argv: str) -> str:
    return subprocess.run(argv, cwd=ROOT, capture_output=True, text=True, check=True).stdout.strip()


def sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def klt(pin: str, *args: str) -> tuple[int, dict]:
    done = subprocess.run(
        ["uvx", "--from", pin, "klt", *args, "--format", "json"], cwd=ROOT, capture_output=True, text=True, check=False
    )
    try:
        return done.returncode, json.loads(done.stdout)
    except ValueError as exc:
        raise Failed(f"klt {args[0]}: exit {done.returncode}: {done.stderr[-2000:]}") from exc


def library_cells(liberty: Path) -> set[str]:
    return set(re.findall(r'^\s*cell\s*\(\s*"?(\w+)"?\s*\)', liberty.read_text(), re.M))


def first_nor_to_nand(text: str) -> str:
    """The netlist with its first two-input NOR turned into a NAND."""
    planted, count = re.subn(r"\bsg13cmos5l_nor2_1\b", "sg13cmos5l_nand2_1", text, count=1)
    if count != 1:
        raise Failed("no sg13cmos5l_nor2_1 to plant the equivalence control on")
    return planted


def require(condition: bool, what: str) -> None:
    if not condition:
        raise Failed(what)


def flow(out: Path, commit: str) -> None:
    pdk_root = Path(os.environ.get("PDK_ROOT") or ROOT / "pdks" / "ihp-open-pdk").resolve()
    os.environ["PDK_ROOT"] = str(pdk_root)
    pdk_commit = json.loads((ROOT / "sim" / "pdk.json").read_text())["source"]["commit"]
    marker = pdk_root / VARIANT / ".pdk-commit"
    require(marker.is_file() and marker.read_text().strip() == pdk_commit, f"{marker}: not the pinned PDK {pdk_commit}")
    pin = json.loads((ROOT / "layout" / "toolchain.json").read_text())["klt_install"]
    libs = {c: pdk_root / VARIANT / "libs.ref" / LIBRARY / "lib" / f"{LIBRARY}_{c}.lib" for c in CORNERS}
    pdk_args = ("--pdk", VARIANT, "--pdk-root", str(pdk_root))

    require(not check_upstream.problems(), "imported files differ from the pinned upstream")

    print("RTL benches ...", flush=True)
    rtl = smoke.run_smoke()
    require(rtl["status"] == "pass", f"smoke: {rtl['checks']}")
    faults = health_faults.run()
    require(all(e["caught"] for e in faults.values()), f"health-test faults: {faults}")

    print("synthesis ...", flush=True)
    shutil.rmtree(BUILD / "synth", ignore_errors=True)
    code, synth = klt(pin, "synthesize", "flow/synthesize-request.json", *pdk_args)
    require(code == 0 and synth["status"] == "ok", f"synthesize: exit {code}")
    structural = synth["structural"]
    require(not any(structural[k] for k in ("latches", "comb_loops", "multi_driven")), f"structural: {structural}")
    netlist_text = NETLIST.read_text()
    used = set(INSTANCE.findall(netlist_text))
    foreign = used - library_cells(libs[CORNERS[0]])
    require(used == set(synth["leakage_by_type_nw"]) and not foreign, f"cells outside {LIBRARY}: {sorted(foreign)}")
    require(not re.search(r"\d'[bh]", netlist_text), "netlist has bare constants (needs tie cells)")

    print("equivalence ...", flush=True)
    code, equiv = klt(pin, "equiv", "flow/equiv-request.json")
    require(code == 0 and equiv["status"] == "equivalent", f"equiv: exit {code} {equiv.get('status')}")
    planted = BUILD / "planted.v"
    planted.write_text(first_nor_to_nand(netlist_text))
    request = json.loads((FLOW / "equiv-request.json").read_text())
    request["gold"]["sources"] = [str((FLOW / s).resolve()) for s in request["gold"]["sources"]]
    request["gate"]["sources"] = [str(planted)]
    (BUILD / "equiv-control-request.json").write_text(json.dumps(request))
    code, control = klt(pin, "equiv", str(BUILD / "equiv-control-request.json"))
    codes = [d["code"] for d in control.get("diagnostics", [])]
    require(
        (code, control.get("status")) in ((3, "counterexample"), (4, "inconclusive"))
        and not any(c.endswith("_timeout") for c in codes),
        f"equivalence control not caught: exit {code} {control.get('status')} {codes}",
    )

    print("STA ...", flush=True)
    code, sta = klt(pin, "sta", "flow/sta-request.json", *pdk_args)
    require(code == 0 and [c["corner"] for c in sta["corners"]] == list(CORNERS), f"sta: exit {code}")
    for c in sta["corners"]:
        require(
            c["timing_status"] == "constrained" and not c["setup_violation_count"] and not c["hold_violation_count"]
            and c["reg_to_reg"]["setup"] and c["reg_to_reg"]["hold"],
            f"sta {c['corner']}: not clean",
        )

    print("netlist benches ...", flush=True)
    gate = netlist_sim.run(NETLIST)
    require(gate["status"] == "pass", f"netlist sim: {gate}")

    out.mkdir(parents=True)
    shutil.copy(NETLIST, out / NETLIST.name)

    def dump(name: str, payload: object) -> None:
        text = json.dumps(payload, indent=2).replace(str(ROOT), ".").replace(str(Path.home()), "~")
        (out / name).write_text(text + "\n")

    dump("synthesize.json", synth)
    dump("equiv.json", equiv)
    dump("equiv-control.json", {"edit": "first sg13cmos5l_nor2_1 becomes nand2_1", "report": control})
    dump("sta.json", sta)
    verdict = control["status"]
    checks = {c["name"]: c["detail"] for c in rtl["checks"]}
    dump("benches.json", {"rtl_smoke": checks, "health_test_faults": faults, "netlist": gate})
    inputs = [
        *sorted((ROOT / "rtl").glob("*.v")), *sorted(FLOW.glob("*-request.json")),
        ROOT / "verification" / "upstream.json", *libs.values(), *netlist_sim.cell_models(),
    ]
    dump("inputs.json", {
        "commit": commit,
        "pdk_commit": pdk_commit,
        "klt": synth["provenance"]["klt_version"],
        "yosys": sh("yosys", "-V"),
        "iverilog": sh("iverilog", "-V").splitlines()[0],
        "openroad": sta["engine_version"],
        "cocotb": __import__("cocotb").__version__,
        "sha256": {str(p.relative_to(ROOT) if p.is_relative_to(ROOT) else p.name): sha256(p) for p in inputs},
    })
    (out / "record.md").write_text(summary(out.name, commit, synth, sta, gate, verdict))


def summary(run_id: str, commit: str, synth: dict, sta: dict, gate: dict, control: str) -> str:
    flops = len(re.findall(r"^\s*sg13cmos5l_dfrbpq_1\s", NETLIST.read_text(), re.M))
    rows = []
    for c in sta["corners"]:
        r2r = c["reg_to_reg"]
        rows.append(
            f"| `{c['corner']}` | {r2r['setup'][0]['slack_ns']:.3f} | {r2r['hold'][0]['slack_ns']:.3f} "
            f"| {c['worst_slack_ns']:.3f} | {c['worst_hold_slack_ns']:.3f} "
            f"| {c['power_breakdown_mw']['leakage'] * 1e3:.3f} |"
        )
    return "\n".join([
        f"# {run_id}",
        "",
        f"Digital partition at commit `{commit}`, in-file parameters (N = 3, K = 4, W = 1024, C_RCT = 87,",
        "C_APT = 828, C_LIVE = 1076). These are bench values, not ratified numbers.",
        "",
        "## Cells, area, leakage (for the area and power rows of #1)",
        "",
        "| Quantity | Value |",
        "|---|---|",
        f"| Cells | {synth['instance_count']} ({flops} flip-flops, `sg13cmos5l_dfrbpq_1`) |",
        f"| Cell area (not die area) | {synth['area_um2']:.2f} um2, of which sequential {synth['sequential_area_um2']:.2f} um2 |",
        f"| Leakage, typical corner, Liberty `cell_leakage_power` sum | {synth['leakage_power_nw']:.1f} nW |",
        "",
        "Cell area excludes placement utilization, clock tree, buffering, tap and filler cells and routing.",
        "",
        "## Timing and per-corner leakage",
        "",
        "Clock 125 ns (8.0 MHz) on `clk`. Every other input: delay 0 ns min, 25 ns max after the clock edge.",
        "Every output: external delay 0 ns min, 25 ns max. Input slew 0.75 ns, load 0.05 pF, wire-load model `5k`.",
        "**All of these are assumptions.** No placement: ideal clock, zero skew, no uncertainty.",
        "",
        "| Corner | reg-to-reg setup slack (ns) | reg-to-reg hold slack (ns) | worst setup slack, all paths (ns) | worst hold slack, all paths (ns) | OpenSTA leakage (uW) |",
        "|---|---|---|---|---|---|",
        *rows,
        "",
        "No setup or hold violations at any corner. A hold slack of 0.000 over all paths is the wire from",
        "`enable` to the output `raw_valid` against the assumed 0 ns minimum delays.",
        "",
        "## Checks",
        "",
        "- Cells: every leaf instance is a `sg13cmos5l_stdcell` cell; no latches, no bare constants.",
        "- Equivalence to the RTL: `equivalent`. Negative control (one NOR turned into a NAND): "
        f"`{control}`, so not reported equivalent.",
        f"- Netlist simulation (zero delay): {len(gate['cases_run'])} bench cases pass; "
        f"{len(gate['not_applicable'])} cannot be driven at these parameters (`benches.json`);",
        "  the planted fault-latch edit is caught.",
        "- RTL benches and a seeded fault for each health test: pass (`benches.json`).",
        "",
    ])


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--scratch", action="store_true", help="write under flow/build/, allow a dirty tree")
    args = parser.parse_args(argv)
    commit = sh("git", "rev-parse", "HEAD")
    stamp = dt.datetime.now(dt.timezone.utc).strftime("%Y%m%d-%H%M%S")
    if args.scratch:
        out = BUILD / "record" / f"{stamp}-{commit[:7]}"
    else:
        dirty = sh("git", "status", "--porcelain", "--", "rtl", "verification", "flow", "sim/pdk.json", "layout")
        if dirty:
            print(f"REFUSED: commit these first (or use --scratch):\n{dirty}")
            return 1
        out = FLOW / "records" / f"{stamp}-{commit[:7]}"
    BUILD.mkdir(exist_ok=True)
    try:
        flow(out, commit)
    except Failed as exc:
        print(f"FAIL: {exc}")
        return 1
    print(f"PASS: {out.relative_to(ROOT)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
