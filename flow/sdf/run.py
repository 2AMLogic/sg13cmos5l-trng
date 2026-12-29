#!/usr/bin/env python3
"""Simulate the routed ``trng_digital`` netlist with its extracted delays.

    scripts/setup-env.sh && source .cache/env.sh
    python3 flow/sdf/run.py             # writes flow/sdf/records/<UTC>-<commit>/
    python3 flow/sdf/run.py --scratch   # writes flow/build/sdf/record/, not evidence

Needs iverilog >= 13, openroad and uvx on PATH; klt is the pin in
layout/toolchain.json. From the newest place-and-route record (routed netlist,
DEF, SPEF) it

* writes one SDF per corner with ``klt sta``;
* runs the digital bench with ``klt functional-verification`` at the slow
  (``max``) and fast (``min``) corners with ``options.sdf.timing_checks``;
* runs the control: a scratch copy of the bench with a clock too short for the
  routed block must fail with timing-check violations at the slow corner, and
  the same short-clock bench without the SDF must pass.

A record is written only if every run does what it should. A recorded run needs
a clean tree, so the record names its commit.
"""

from __future__ import annotations

import argparse
import datetime as dt
from concurrent.futures import ThreadPoolExecutor
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
VERIFICATION = ROOT / "verification"
sys.path[:0] = [str(VERIFICATION), str(VERIFICATION / "digital")]

import digital_cases  # noqa: E402
import digital_model as dm  # noqa: E402
import smoke  # noqa: E402

TOP = "trng_digital"
VARIANT = "ihp-sg13cmos5l"
LIBRARY = "sg13cmos5l_stdcell"
BUILD = ROOT / "flow" / "build" / "sdf"
#: Per run: the Liberty corner of its SDF and the triplet member Icarus takes.
CORNERS = {"slow": ("slow_1p08V_125C", "max"), "fast": ("fast_1p32V_m40C", "min")}
CLOCK_NS = 125
#: Well under the slow corner's critical register-to-register path (125 ns less
#: the reg-to-reg setup slack of the place-and-route record, about 7 ns). The
#: control's short cases do not exercise that path: they still pass at 6 ns.
CONTROL_CLOCK_NS = 3
#: A few short cases are enough to show the shortened clock failing.
CONTROL_CASES = (
    "test_first_trip_on_a_ready_edge_transfers_nothing",
    "test_single_transient_trip_recovers_into_a_fresh_word",
    "test_test_req_on_a_ready_edge_transfers_nothing",
)
#: The bench and the models it is checked against, relative to verification/.
BENCH_FILES = (
    "digital/trng_digital_bench.v",
    "digital/test_digital.py",
    "digital/digital_cases.py",
    "digital_model.py",
    "conditioner_model.py",
    "health_model.py",
)
#: The one line of each file that fixes the bench clock.
CLOCK_ANCHORS = {
    "digital/trng_digital_bench.v": r"(parameter integer\s+CLK_NS\s*=\s*)125\b",
    "digital/test_digital.py": r"(?m)^(CLK_NS = )125$",
}


class Failed(RuntimeError):
    pass


def require(condition: bool, what: str) -> None:
    if not condition:
        raise Failed(what)


def sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def par_record() -> Path:
    return sorted((ROOT / "flow" / "par" / "records").iterdir())[-1]


def inputs() -> list[Path]:
    """Every file in this repo that decides a verdict."""
    record = par_record()
    return [
        Path(__file__).resolve(),
        *(record / name for name in (f"{TOP}.v", f"{TOP}.def", f"{TOP}_route.spef")),
        *(VERIFICATION / name for name in BENCH_FILES),
        ROOT / "layout" / "toolchain.json",
        ROOT / "sim" / "pdk.json",
    ]


def cases() -> tuple[list[str], dict[str, str]]:
    """The cases the netlist's parameter set can drive, and the rest with why."""
    d = dm.DEFAULTS
    skipped = digital_cases.inapplicable(d["n"], d["w"], d["c_rct"], d["c_live"])
    return sorted(smoke.DIGITAL_CASES - set(skipped)), skipped


def klt(pin: str, *args: str, ok: tuple[int, ...] = (0,)) -> tuple[int, dict]:
    argv = ["uvx", "--from", f"klayout-tools[functional-verification] @ {pin}", "klt", *args, "--format", "json"]
    env = {k: v for k, v in os.environ.items() if k != "PYTHONPATH"}
    done = subprocess.run(argv, cwd=ROOT, env=env, capture_output=True, text=True, check=False)
    tail = (done.stdout[-3000:] + done.stderr[-3000:])
    require(done.returncode in ok, f"klt {args[0]}: exit {done.returncode}, expected {ok}: {tail}")
    return done.returncode, json.loads(done.stdout)


def write_sdf(pin: str, pdk_root: Path) -> tuple[dict, dict[str, Path]]:
    work = BUILD / "sta"
    work.mkdir(parents=True)
    record = par_record()
    request = {
        "schema": "klt.sta.request/1",
        "def": os.path.relpath(record / f"{TOP}.def", work),
        "spef": os.path.relpath(record / f"{TOP}_route.spef", work),
        "sdf": True,
        "hdl_toplevel": TOP,
        "pdk": {"cell_library": LIBRARY, "corners": [corner for corner, _ in CORNERS.values()]},
        "constraints": {
            "clock_port": "clk",
            "clock_period_ns": float(CLOCK_NS),
            "propagated_clock": True,
            "input_transition_ns": 0.75,
            "output_load_pf": 0.05,
        },
    }
    (work / "request.json").write_text(json.dumps(request, indent=2) + "\n")
    _, report = klt(pin, "sta", str(work / "request.json"), "--pdk", VARIANT, "--pdk-root", str(pdk_root))
    # klt reports no path for a file under a git-ignored directory, only its hash.
    files = {c["corner"]: work / ".klt" / "sta" / f"{TOP}.{c['corner']}.sdf" for c in report["corners"]}
    for c in report["corners"]:
        require(c["sdf"]["content_hash"] == f"sha256:{sha256(files[c['corner']])}", f"sta: {c['corner']} SDF hash")
    require(set(files) == {corner for corner, _ in CORNERS.values()}, f"sta: corners {sorted(files)}")
    return report, files


#: A HOLD or REMOVAL entry whose whole limit triplet is negative.
NEGATIVE_LIMIT = re.compile(
    r"(?m)^(\s*\((?:HOLD|REMOVAL) \([^()]*\) \([^()]*\) )\(-[\d.]+:-[\d.]+:-[\d.]+\)(\)\s*)$"
)


def clamp_negative_limits(sdf: Path, out: Path) -> int:
    """Write the SDF the simulator reads: negative HOLD and REMOVAL limits
    raised to 0, and nothing else changed. Returns how many.

    The pinned klt's monitors cannot evaluate a negative limit, which would
    leave every hold and removal check unevaluated. A limit of 0 is stricter
    than the negative one, so meeting it meets the real one. Delays are untouched.
    """
    text, count = NEGATIVE_LIMIT.subn(r"\g<1>(0.000:0.000:0.000)\g<2>", sdf.read_text())
    out.write_text(text)
    return count


def bench_tree(tree: Path, clock_ns: int) -> Path:
    """A scratch copy of the bench with its clock period changed. The copies
    under verification/ are pinned upstream and are not edited."""
    for name in BENCH_FILES:
        (tree / name).parent.mkdir(parents=True, exist_ok=True)
        shutil.copy(VERIFICATION / name, tree / name)
    for name, anchor in CLOCK_ANCHORS.items():
        text, count = re.subn(anchor, rf"\g<1>{clock_ns}", (tree / name).read_text())
        require(count == 1, f"{name}: expected one clock period to edit, found {count}")
        (tree / name).write_text(text)
    return tree


def cell_models(library: Path, work: Path) -> Path:
    """The PDK's cell models with their whole-line comments removed.

    The pinned klt indexes modules for its timing monitors without skipping
    comments, so the ``module name : ...`` header above every cell hides the
    cell and the monitors evaluate nothing. No Verilog changes.
    """
    copy = work / library.name
    copy.write_text(re.sub(r"(?m)^[ \t]*//.*$", "", library.read_text()))
    return copy


def simulate(pin: str, pdk_root: Path, name: str, tree: Path, sdf: Path | None, corner: str,
             testcases: list[str], ok: tuple[int, ...] = (0,)) -> tuple[int, dict, Path]:
    work = BUILD / name
    out = work / "out"
    out.mkdir(parents=True)
    netlist = par_record() / f"{TOP}.v"
    # The netlist was synthesized at the RTL's in-file defaults (one liveness
    # cutoff for every ring), not at the RTL bench's per-ring set.
    d = dm.DEFAULTS
    config = smoke.DigitalConfig(
        name="netlist", n=d["n"], w=d["w"], c_rct=d["c_rct"], c_apt=d["c_apt"], c_live=d["c_live"], k=d["k"]
    )
    count = smoke.write_digital_vectors(out / "samples.hex", config)
    models = pdk_root / VARIANT / "libs.ref" / LIBRARY / "verilog"
    options: dict = {
        "coverage": False,
        "timescale": ["1ns", "1ps"],
        "random_seed": 29,
        "defines": {"TRNG_DUT_NETLIST": None},
    }
    if sdf is not None:
        options["sdf"] = {"file": os.path.relpath(sdf, work), "scope": "dut", "corner": corner, "timing_checks": True}
    request = {
        "engine": "icarus",
        # The netlist first and the bench last: see cell_models().
        "sources": [
            os.path.relpath(netlist, work),
            os.path.relpath(cell_models(models / f"{LIBRARY}.v", work), work),
            os.path.relpath(models / "sg13cmos5l_udp.v", work),
            os.path.relpath(tree / "digital" / "trng_digital_bench.v", work),
        ],
        "hdl_toplevel": "trng_digital_bench",
        "testbench": {
            "module": "test_digital",
            "search_path": [os.path.relpath(tree / "digital", work)],
            "testcase": testcases,
            "plusargs": ["+samples=samples.hex", f"+count={count}", "+transfers=transfers.txt"],
        },
        "env": {
            "TRNG_DIGITAL_COUNT": str(count),
            "TRNG_DIGITAL_TRANSFERS": "transfers.txt",
            "TRNG_DIGITAL_DETECT": "detections.jsonl",
            "TRNG_DIGITAL_C_LIVE": ",".join(map(str, config.c_live)),
            "TRNG_DIGITAL_NETLIST": sha256(netlist),
        },
        "options": options,
    }
    (work / "request.json").write_text(json.dumps(request, indent=2) + "\n")
    code, report = klt(pin, "functional-verification", str(work / "request.json"), "-o", str(out), ok=ok)
    return code, report, out


def statuses(report: dict) -> dict[str, str]:
    return {t["name"]: t["status"] for t in report.get("tests", [])}


def delay_entries(sdf: Path) -> dict[str, int]:
    text = sdf.read_text()
    return {kind: len(re.findall(rf"\({kind}\s", text)) for kind in ("IOPATH", "INTERCONNECT")}


def coverage(report: dict, sdf: Path) -> dict:
    """What share of the SDF's delay entries Icarus was given."""
    found = report["environment"]["sdf"]
    entries = delay_entries(sdf)
    dropped = {k: v for k, v in (found.get("dropped") or {}).items() if k != "timingcheck"}
    total = sum(entries.values())
    lost = sum(v["count"] for v in dropped.values())
    return {
        "delay_entries": entries,
        "dropped": dropped,
        "annotated_entries": total - lost,
        "annotated_share_pct": 100.0 * (total - lost) / total,
    }


def account(checks: dict, log: str) -> dict:
    """Declared, evaluated and unevaluated timing checks of one run.

    Under Icarus the pinned klt's monitors log some first comparisons under
    another check's number (klayout-tools#12080), so its count of distinct
    numbers is low. Each monitor logs exactly one ``E`` line when it first
    compares, so the lines are the count. Which checks never fired cannot be
    recovered from the log, and klt's names for them are not reliable.
    """
    require(len(re.findall(r"(?m)^RUN ", log)) == 1, "timing-check log: expected one simulator run")
    fired = len(re.findall(r"(?m)^E ", log))
    other = {reason: g["count"] for reason, g in checks["unevaluated"].items() if reason != "events_never_seen"}
    never = checks["declared"] - fired - sum(other.values())
    require(checks["evaluated"] <= fired and never >= 0, f"timing-check log does not fit the report: {fired}")
    return {
        "declared": checks["declared"],
        "evaluated": fired,
        "evaluated_as_klt_reports": checks["evaluated"],
        "unevaluated": {**other, **({"events_never_seen": never} if never else {})},
        "violated": checks["violation_count"],
    }


def flow(pin: str, pdk_root: Path, out: Path, commit: str) -> None:
    shutil.rmtree(BUILD, ignore_errors=True)
    BUILD.mkdir(parents=True)
    wanted, skipped = cases()

    print("SDF from the routed DEF and SPEF ...", flush=True)
    sta, sdf = write_sdf(pin, pdk_root)

    monitored, clamped = {}, {}
    for corner, path in sdf.items():
        monitored[corner] = BUILD / f"{corner}.monitored.sdf"
        clamped[corner] = clamp_negative_limits(path, monitored[corner])

    print("both corners, in parallel ...", flush=True)
    with ThreadPoolExecutor(max_workers=len(CORNERS)) as pool:
        pending = {
            name: pool.submit(simulate, pin, pdk_root, name, VERIFICATION, monitored[corner], triplet, wanted, (0, 3))
            for name, (corner, triplet) in CORNERS.items()
        }
    runs, summary = {}, {}
    for name, (corner, triplet) in CORNERS.items():
        code, report, work = pending[name].result()
        (BUILD / f"sim-{name}.json").write_text(json.dumps(report, indent=2) + "\n")
        require(code == 0 and report["status"] == "pass", f"{name}: {statuses(report)} "
                f"{report['environment'].get('sdf', {}).get('timing_checks', {}).get('violations', [])[:5]}")
        require(statuses(report) == dict.fromkeys(wanted, "passed"), f"{name}: {statuses(report)}")
        found = report["environment"]["sdf"]
        checks = found["timing_checks"]
        require(found["annotated"] is True and found["corner"] == triplet, f"{name}: not annotated: {found}")
        counted = account(checks, (work / "klt_sdf_timing_checks.log").read_text())
        require(counted["evaluated"] > 0 and counted["violated"] == 0, f"{name}: {checks}")
        runs[name] = (report, work)
        summary[name] = {
            "corner": corner,
            "delays": triplet,
            "cases_passed": len(wanted),
            **counted,
            "limits_raised_to_zero": clamped[corner],
            **coverage(report, sdf[corner]),
        }

    print(f"control: {CONTROL_CLOCK_NS} ns clock ...", flush=True)
    tree = bench_tree(BUILD / "control-tree", CONTROL_CLOCK_NS)
    subset = list(CONTROL_CASES)
    corner, triplet = CORNERS["slow"]
    code, broken, _ = simulate(pin, pdk_root, "control-sdf", tree, monitored[corner], triplet, subset, ok=(3,))
    (BUILD / "control-sdf.json").write_text(json.dumps(broken, indent=2) + "\n")
    violations = broken["environment"]["sdf"]["timing_checks"]["violation_count"]
    require(violations > 0, f"control failed without a timing violation: {statuses(broken)}")
    _, zero, _ = simulate(pin, pdk_root, "control-zero-delay", tree, None, triplet, subset)
    (BUILD / "control-zero-delay.json").write_text(json.dumps(zero, indent=2) + "\n")
    require(zero["status"] == "pass" and statuses(zero) == dict.fromkeys(subset, "passed"),
            f"the short-clock bench fails without delays, so the control says nothing: {statuses(zero)}")
    control = {
        "clock_ns": CONTROL_CLOCK_NS,
        "cases": subset,
        "with_sdf": {"statuses": statuses(broken), "violated": violations},
        "without_sdf": {"statuses": statuses(zero)},
    }

    out.mkdir(parents=True)

    def write(name: str, text: str) -> None:
        # No host paths in evidence.
        for old, new in ((str(pdk_root), "$PDK_ROOT"), (str(ROOT) + "/", ""), (str(Path.home()), "~")):
            text = text.replace(old, new)
        (out / name).write_text(text)

    for corner, path in sdf.items():
        write(f"{TOP}.{corner}.sdf", path.read_text())
    write("sta.json", json.dumps(sta, indent=2) + "\n")
    for name in ("sim-slow", "sim-fast", "control-sdf", "control-zero-delay"):
        write(f"{name}.json", (BUILD / f"{name}.json").read_text())
    for name, (_, work) in runs.items():
        write(f"timing-checks-{name}.log", (work / "klt_sdf_timing_checks.log").read_text())
    result = {
        "commit": commit,
        "klt_install": pin,
        "iverilog": subprocess.run(["iverilog", "-V"], capture_output=True, text=True).stdout.splitlines()[0],
        "par_record": par_record().name,
        "sha256": {p.relative_to(ROOT).as_posix(): sha256(p) for p in inputs()},
        "cases": wanted,
        "not_applicable": skipped,
        "corners": summary,
        "control": control,
        "files_sha256": {p.name: sha256(p) for p in sorted(out.iterdir())},
    }
    write("record.json", json.dumps(result, indent=2) + "\n")
    write("record.md", markdown(out.name, result))


def markdown(run_id: str, r: dict) -> str:
    rows = []
    for name, s in r["corners"].items():
        reasons = ", ".join(f"{n} {reason}" for reason, n in s["unevaluated"].items()) or "none"
        rows.append(
            f"| {name} (`{s['corner']}`, `{s['delays']}`) | {s['cases_passed']} | {s['declared']} | {s['evaluated']} "
            f"| {reasons} | {s['violated']} | {s['annotated_entries']} of {sum(s['delay_entries'].values())} "
            f"({s['annotated_share_pct']:.2f} %) |"
        )
    kinds = sorted({kind for s in r["corners"].values() for kind in s["dropped"]})
    dropped = [
        f"| `{kind}` | " + " | ".join(str(s["dropped"].get(kind, {}).get("count", 0)) for s in r["corners"].values()) + " |"
        for kind in kinds
    ]
    control = r["control"]
    failed = sum(v != "passed" for k, v in control["with_sdf"]["statuses"].items() if k in control["cases"])
    return "\n".join([
        f"# {run_id}",
        "",
        "Gate-level simulation of the routed `trng_digital` with extracted delays, at commit",
        f"`{r['commit']}`, from place-and-route record `flow/par/records/{r['par_record']}/`.",
        "**The layout uses three rings** (N = 3, the bench parameters, not ratified numbers).",
        "**The SPEF predates metal fill**, so fill coupling is in none of these delays; it is also the",
        "nominal interconnect corner only. Clock 125 ns.",
        "",
        "| Corner | cases passed | timing checks declared | evaluated | unevaluated | violated | delay entries annotated |",
        "|---|---|---|---|---|---|---|",
        *rows,
        "",
        "**No violation is excluded or filtered.** The bench drives every input, `raw_in` and `ring_in`",
        "included, on the falling edge, half a period from the capturing edge. A zero violation count",
        "therefore says nothing about asynchronous arrival at the first synchronizer flops, or about",
        "metastability. An unevaluated check is one whose events never met, not one that was met. This",
        "is monitoring of the paths the bench exercised, not timing closure.",
        "",
        "**Evaluated is counted from the `timing-checks-*.log` files, one `E` line per monitor that",
        "compared.** klt itself reports fewer ("
        + ", ".join(f"{name}: {s['evaluated_as_klt_reports']}" for name, s in r["corners"].items()) + ") because its",
        "monitors log some of them under another check's number under Icarus (klayout-tools#12080). For",
        "the same reason the checks it names as never seen in `sim-*.json` are **not reliable**, and a",
        "violation's named instance would not be either; the violation count is not affected.",
        "",
        "**Hold and removal limits are not the SDF's own where those are negative.** The monitors cannot",
        "evaluate a negative limit, so the simulator reads a copy of each SDF with those limits raised to 0",
        "(" + ", ".join(f"{name}: {s['limits_raised_to_zero']}" for name, s in r["corners"].items()) + "),",
        "which is stricter. The SDF files here are as `klt sta` wrote them.",
        "",
        "## Dropped or unannotated delay entries",
        "",
        "| Class (klt's name) | " + " | ".join(r["corners"]) + " |",
        "|---" * (len(r["corners"]) + 1) + "|",
        *dropped,
        "",
        "`zero_delay_*`: removed because Icarus cannot insert them; every value is 0, so no delay is lost.",
        "`iopath_cond_*`: state-dependent cell delays Icarus cannot apply. Each such arc runs with the",
        "delay of its unconditional entry; the dependence on the other inputs is **not** simulated (STA",
        "covers it). The affected arcs are named in `sim-*.json`, with klt's full reasons. The SDF's",
        "`TIMINGCHECK` sections, which Icarus drops, are the checks counted above.",
        "",
        "## Cases not run",
        "",
        *(f"- `{case}`: {why}" for case, why in r["not_applicable"].items()),
        "",
        "## Control",
        "",
        f"A scratch copy of the bench with a {control['clock_ns']} ns clock, slow corner, {len(control['cases'])} cases:",
        f"with the SDF it fails ({failed} of the cases and {control['with_sdf']['violated']} timing-check violations,",
        "`control-sdf.json`); without the SDF the same bench passes (`control-zero-delay.json`), so the",
        "failure comes from the delays and not from the edit.",
        "",
    ])


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--scratch", action="store_true", help="write under flow/build/, allow a dirty tree")
    args = parser.parse_args(argv)

    def git(*a: str) -> str:
        return subprocess.run(["git", *a], cwd=ROOT, capture_output=True, text=True, check=True).stdout.strip()

    commit = git("rev-parse", "HEAD")
    name = f"{dt.datetime.now(dt.timezone.utc):%Y%m%d-%H%M%S}-{commit[:7]}"
    if args.scratch:
        out = ROOT / "flow" / "build" / "sdf-record" / name
    else:
        dirty = git("status", "--porcelain", "--", "rtl", "verification", "flow", "sim/pdk.json", "layout")
        if dirty:
            print(f"REFUSED: commit these first (or use --scratch):\n{dirty}")
            return 1
        out = HERE / "records" / name
    try:
        pdk_root = Path(os.environ.get("PDK_ROOT") or ROOT / "pdks" / "ihp-open-pdk").resolve()
        pinned = json.loads((ROOT / "sim" / "pdk.json").read_text())["source"]["commit"]
        marker = pdk_root / VARIANT / ".pdk-commit"
        require(marker.is_file() and marker.read_text().strip() == pinned, f"{marker}: not the pinned PDK {pinned}")
        os.environ["PDK_ROOT"] = str(pdk_root)
        pin = json.loads((ROOT / "layout" / "toolchain.json").read_text())["klt_install"]
        flow(pin, pdk_root, out, commit)
    except Failed as exc:
        print(f"FAIL: {exc}")
        return 1
    print(f"PASS: {out.relative_to(ROOT)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
