#!/usr/bin/env python3
"""Place and route ``trng_digital``, check the result, write one record.

    source .cache/env.sh             # scripts/setup-env.sh
    python3 flow/par/run.py          # writes flow/par/records/<UTC>-<commit>/
    python3 flow/par/run.py --scratch   # writes flow/build/par/record/, not evidence

Needs cocotb and iverilog (verification/README.md), openroad, the ``klayout``
binary and uvx on PATH. klt is the pin in layout/toolchain.json. One local,
single-threaded run of about 20 minutes, most of it routing and the PDK's DRC.

A record is written only if every check passes and every negative control is
caught. A recorded run needs a clean tree, so the record names its commit.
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

PAR = Path(__file__).resolve().parent
ROOT = PAR.parents[1]
sys.path.insert(0, str(ROOT / "verification"))

import netlist_sim  # noqa: E402

TOP = "trng_digital"
VARIANT = "ihp-sg13cmos5l"
LIBRARY = "sg13cmos5l_stdcell"
BUILD = ROOT / "flow" / "build" / "par"
ROUTE = BUILD / "route"  # request-par.json's outputs.dir
KLAYOUT_WHEEL = "klayout==0.30.14"
CORNERS = ("typ_1p20V_25C", "fast_1p32V_m40C", "slow_1p08V_125C")
SYNTH_NETLIST = ROOT / "flow" / "records" / "20261228-214144-2063363" / "trng_digital_synth.v"
FILL_RULES = ("fill-rules-5um.json", "fill-rules-2um.json", "fill-rules-1um.json")
DENSITY_RULES = {"M2.j", "M3.j", "M4.j", "TM1.c"}


class Failed(RuntimeError):
    pass


def require(condition: bool, what: str) -> None:
    if not condition:
        raise Failed(what)


def sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def run(argv: list[str], ok: tuple[int, ...] = (0,), env: dict | None = None) -> subprocess.CompletedProcess:
    done = subprocess.run(argv, cwd=ROOT, env=env, capture_output=True, text=True, check=False)
    if done.returncode not in ok:
        raise Failed(f"{argv[:6]}: exit {done.returncode}, expected {ok}: {(done.stdout + done.stderr)[-3000:]}")
    return done


class Tools:
    def __init__(self) -> None:
        self.pdk_root = Path(os.environ.get("PDK_ROOT") or ROOT / "pdks" / "ihp-open-pdk").resolve()
        commit = json.loads((ROOT / "sim" / "pdk.json").read_text())["source"]["commit"]
        marker = self.pdk_root / VARIANT / ".pdk-commit"
        require(marker.is_file() and marker.read_text().strip() == commit, f"{marker}: not the pinned PDK {commit}")
        self.pdk_commit = commit
        toolchain = json.loads((ROOT / "layout" / "toolchain.json").read_text())
        self.pin = toolchain["klt_install"]
        self.tech = self.pdk_root / VARIANT / "libs.tech" / "klayout" / "tech"
        self.lef = self.pdk_root / VARIANT / "libs.ref" / LIBRARY / "lef" / f"{LIBRARY}.lef"
        self.env = dict(os.environ, PDK_ROOT=str(self.pdk_root), PDK=VARIANT)
        os.environ["PDK_ROOT"] = str(self.pdk_root)
        listed = self.klt_raw(["--help"]).stdout
        for command in toolchain["klt_required_commands"]:
            require(re.search(rf"^    {command}\s", listed, re.M) is not None, f"pinned klt lacks `{command}`")

    def klt_raw(self, args: list[str], ok: tuple[int, ...] = (0,)) -> subprocess.CompletedProcess:
        return run(["uvx", "--from", self.pin, "klt", *args], ok, self.env)

    def klt(self, *args: str, ok: tuple[int, ...] = (0,)) -> dict:
        return json.loads(self.klt_raw([*args, "--format", "json"], ok).stdout)

    def layout(self, *args: object) -> str:
        return run(["uv", "run", "--no-project", "--with", KLAYOUT_WHEEL, "python", "-I",
                    str(PAR / "layout_tools.py"), *map(str, args)]).stdout

    def fill(self, source: Path, target: Path) -> list[dict]:
        """klt fill on Metal2 and Metal3, then the PDK's filler on all metals."""
        reports, current = [], source
        for i, rules in enumerate(FILL_RULES):
            step = BUILD / f"fill-{i}.gds"
            reports.append(self.klt("fill", str(current), "--rules", str(PAR / rules),
                                    "--extent", self.extent(source), "-o", str(step)))
            current = step
        sealed, filled = BUILD / "sealed.gds", BUILD / "sealed-filled.gds"
        self.layout("seal-add", current, sealed)
        env = dict(self.env, KLAYOUT_PATH=str(self.tech.parent), KLAYOUT_HOME=str(BUILD / "klayout-home"))
        # no_activ: the Activ and GatPoly density rules already pass.
        run(["klayout", "-n", "sg13cmos5l", "-zz", "-r", str(self.tech / "scripts" / "filler.py"),
             "-rd", f"output_file={filled}", "-rd", "no_activ", str(sealed)], env=env)
        self.layout("seal-strip", filled, target)
        return reports

    def extent(self, gds: Path) -> str:
        area = re.search(r"^DIEAREA \( 0 0 \) \( (\d+) (\d+) \)", gds.with_suffix(".def").read_text(), re.M)
        return f"0,0,{int(area[1]) / 1000},{int(area[2]) / 1000}"

    def pdk_drc(self, gds: Path, name: str) -> dict:
        """The PDK's own deck: maximum rule set, density and antenna."""
        out = BUILD / f"drc-{name}"
        done = run(["uv", "run", "--no-project", "--with", KLAYOUT_WHEEL, "--with", "docopt==0.6.2",
                    "--with", "pyyaml", "python", "-I", str(self.tech / "drc" / "run_drc.py"),
                    f"--path={gds}", f"--topcell={TOP}", "--antenna", f"--run_dir={out}"],
                   (0, 1), self.env)
        log = done.stdout + done.stderr
        counts = {rule: int(n) for rule, n in re.findall(r"Rule (\S+): (\d+) error\(s\)", log)}
        violated = re.search(r"Violated rules are : \{(.*)\}", log)
        rules = sorted(re.findall(r"'([^']+)'", violated[1])) if violated else []
        passed = done.returncode == 0 and "KLayout DRC Check Passed" in log
        require(passed or bool(rules), f"PDK DRC on {name} neither passed nor named a violation: {log[-3000:]}")
        return {"passed": passed, "violated_rules": rules, "rule_error_counts": counts,
                "options": "maximum rule set, density, antenna", "gds_sha256": sha256(gds)}

    def erc(self, gds: Path, spec: Path, name: str) -> dict:
        out = BUILD / f"erc-{name}.json"
        # --findings-only skips the antenna half: a clean run exits 4, a finding 3.
        self.klt_raw(["erc", str(gds), str(spec), "--top", TOP, "--findings-only", "--compact",
                      "-o", str(out), "--format", "json"], (3, 4))
        return json.loads(out.read_text())

    def lvs(self, request: Path) -> dict:
        return self.klt("lvs", str(request), ok=(0, 3))

    def extract(self, gds: Path, netlist: Path) -> dict:
        return self.klt("extract", str(gds), "--deck", "sg13cmos5l", "--abstract-cells", "sg13cmos5l_*",
                        "--abstract-cell-lef", str(self.lef), "--def-net-names", "-o", str(netlist))


def stray_hold(corner: dict) -> list:
    """Hold violations other than an asynchronous input into its first synchronizer flop.

    ``raw_in`` and ``ring_in`` come from free-running oscillators, so a hold
    check against the assumed 0 ns minimum port delay says nothing about them
    (flow/README.md). They are still listed in the record.
    """
    found = corner["violating_endpoints"]
    require(found["status"] == "ok" and not found["hold_truncated"]
            and len(found["hold"]) == corner["hold_violation_count"], "sta: incomplete violating-endpoint list")
    stray = []
    for path in found["hold"]:
        start, net = path["startpoint"], path["endpoint_register_net"]
        bit = re.fullmatch(r"ring_in(\[\d+\])", start)
        if not (start == "raw_in" and net == "raw_m") and not (bit and net == f"ring_m{bit[1]}"):
            stray.append((start, net, path["slack_ns"]))
    return stray


def islands(erc: dict) -> dict:
    return {n["name"]: n["matched_islands"] for n in erc["nets"]}


def lvs_verdict(lvs: dict) -> dict:
    return {"status": lvs["status"], "power": (lvs.get("power_connectivity") or {}).get("status")}


def flow(tools: Tools, out: Path, commit: str) -> None:
    shutil.rmtree(BUILD, ignore_errors=True)  # place-and-route refuses a populated outputs.dir
    BUILD.mkdir(parents=True)
    reports: dict[str, object] = {}
    gds, def_, spef = ROUTE / f"{TOP}.gds", ROUTE / f"{TOP}.def", ROUTE / f"{TOP}_route.spef"
    as_built, gate = ROUTE / f"{TOP}.v", ROUTE / f"{TOP}.gate.spice"

    print("place and route ...", flush=True)
    par = tools.klt("place-and-route", str(PAR / "request-par.json"), "--backend", "local")
    reports["par"] = par
    power = par["power"]
    require(par["status"] == "ok" and par["stage_reached"] == "route", "par: did not route")
    require(par["route_drc_violation_count"] == 0 and par["antenna_violation_count"] == 0, "par: violations")
    require(power["pdn"] and power["placed"]["status"] == "complete", "par: no complete power grid")
    require(power["unconnected_supplies"]["count"] == 0 and power["crossed_supplies"]["count"] == 0, "par: supplies")

    print("metal fill ...", flush=True)
    unfilled = BUILD / "unfilled.gds"
    shutil.copy(gds, unfilled)
    final = BUILD / "final" / f"{TOP}.gds"
    final.parent.mkdir()
    reports["fill"] = tools.fill(gds, final)

    print("STA ...", flush=True)
    sta = tools.klt("sta", str(PAR / "request-sta.json"), "--pdk", VARIANT, "--pdk-root", str(tools.pdk_root))
    reports["sta"] = sta
    require([c["corner"] for c in sta["corners"]] == list(CORNERS), "sta: corners")
    for c in sta["corners"]:
        require(c["timing_status"] == "constrained" and not c["setup_violation_count"],
                f"sta {c['corner']}: unconstrained or setup violations")
        require(c["reg_to_reg"]["setup"][0]["slack_ns"] >= 0 and c["reg_to_reg"]["hold"][0]["slack_ns"] >= 0,
                f"sta {c['corner']}: reg-to-reg")
        stray = stray_hold(c)
        require(not stray, f"sta {c['corner']}: hold violations outside the synchronizer inputs: {stray}")

    print("netlist benches on the as-built netlist ...", flush=True)
    sim = netlist_sim.run(as_built)
    reports["netlist-sim"] = sim
    require(sim["status"] == "pass", f"netlist sim: {sim}")

    print("extraction, LVS, ERC, rows ...", flush=True)
    reports["extract"] = tools.extract(final, gate)
    reports["lvs"] = lvs = tools.lvs(PAR / "request-lvs.json")
    require(lvs_verdict(lvs) == {"status": "match", "power": "match"}, f"lvs: {lvs_verdict(lvs)}")
    reports["erc"] = erc = tools.erc(final, PAR / "erc-spec.json", "final")
    require(islands(erc) == {"VDD": 1, "VSS": 1} and not erc["erc_findings"], f"erc: {islands(erc)}")
    reports["rows"] = rows = json.loads(tools.layout("rows", final, def_))
    require(rows["status"] == "pass", f"rows: {rows}")
    reports["layers"] = layers = json.loads(tools.layout("layers", final))
    require(not layers["absent_layers_drawn"], f"layers: {layers}")
    require(not any(f["width_violations"] or f["space_violations"] for f in layers["fill"].values()),
            f"fill geometry: {layers['fill']}")

    print("DRC ...", flush=True)
    reports["drc-klt"] = drc = tools.klt("drc", str(final), "--deck", "sg13cmos5l")
    require(drc["status"] == "clean", f"klt drc: {drc['status']}")
    reports["drc-pdk"] = pdk = tools.pdk_drc(final, "final")
    require(pdk["passed"], f"PDK DRC: {pdk['violated_rules']}")

    print("negative controls ...", flush=True)
    controls: dict[str, object] = {}
    # 1. Without the fill the PDK deck must see the density shortfall.
    bare = tools.pdk_drc(unfilled, "unfilled")
    require(set(bare["violated_rules"]) == DENSITY_RULES, f"unfilled DRC: {bare['violated_rules']}")
    controls["drc_without_fill"] = {"violated_rules": bare["violated_rules"]}
    # 2-4. Straps and rails removed from the finished layout.
    for name, command, extra in (("one_vdd_strap_removed", "cut-strap", ()),
                                 ("all_vdd_straps_removed", "cut-straps", ()),
                                 ("one_rail_vias_removed", "cut-rail", (def_,))):
        cut = BUILD / f"{name}.gds"
        tools.layout(command, final, cut, *extra)
        cut_rows = json.loads(tools.layout("rows", cut, def_))
        controls[name] = {"rows": cut_rows, "erc_islands": islands(tools.erc(cut, PAR / "erc-spec.json", name))}
    one = controls["one_vdd_strap_removed"]
    # The grid is redundant: losing one strap must leave every rail fed.
    require(one["rows"]["status"] == "pass" and one["erc_islands"] == {"VDD": 1, "VSS": 1}, f"one strap: {one}")
    for name in ("all_vdd_straps_removed", "one_rail_vias_removed"):
        got = controls[name]
        require(got["rows"]["status"] == "fail" and got["erc_islands"]["VDD"] > 1, f"{name} not caught: {got}")
    # ... and power-aware LVS must see the isolated rail too.
    cut_netlist = BUILD / "one_rail.gate.spice"
    tools.extract(BUILD / "one_rail_vias_removed.gds", cut_netlist)
    request = json.loads((PAR / "request-lvs.json").read_text())
    request["layout"]["netlist"] = str(cut_netlist)
    request["reference"]["netlist"] = str(as_built)
    (BUILD / "control-lvs-rail.json").write_text(json.dumps(request))
    got = lvs_verdict(tools.lvs(BUILD / "control-lvs-rail.json"))
    require(got["power"] == "mismatch", f"lvs missed the isolated rail: {got}")
    controls["one_rail_vias_removed"]["lvs"] = got
    # 5. A wrong gate in the reference must fail the signal compare.
    wrong, count = re.subn(r"\bsg13cmos5l_nor2_1\b", "sg13cmos5l_nand2_1", as_built.read_text(), count=1)
    require(count == 1, "no nor2 to plant the LVS control on")
    (BUILD / "control-wrong-gate.v").write_text(wrong)
    request["layout"]["netlist"] = str(gate)
    request["reference"]["netlist"] = str(BUILD / "control-wrong-gate.v")
    (BUILD / "control-lvs-gate.json").write_text(json.dumps(request))
    got = lvs_verdict(tools.lvs(BUILD / "control-lvs-gate.json"))
    require(got["status"] == "mismatch", f"lvs missed the wrong gate: {got}")
    controls["lvs_wrong_reference_gate"] = got
    # 6. The tie read is not vacuous: an n-well tie under a layer never drawn.
    spec = json.loads((PAR / "erc-spec.json").read_text())
    next(t for t in spec["ties"] if t["name"] == "nwell_vdd")["tap_requires"] = ["31/0", "250/0"]
    (BUILD / "erc-spec-notie.json").write_text(json.dumps(spec))
    findings = tools.erc(final, BUILD / "erc-spec-notie.json", "notie")["erc_findings"]
    require(any(f["rule"] == "erc.missing_tie" for f in findings), "erc tie control not caught")
    controls["erc_impossible_nwell_tie"] = {"missing_tie_findings": len(findings)}
    reports["controls"] = controls

    out.mkdir(parents=True)
    artifacts = [final, def_, as_built, spef, gate]
    for path in artifacts:
        shutil.copy(path, out / path.name)

    def write(name: str, text: str) -> None:
        # No host paths in evidence.
        for old, new in ((str(tools.pdk_root), "$PDK_ROOT"), (str(ROOT) + "/", ""), (str(Path.home()), "~")):
            text = text.replace(old, new)
        (out / name).write_text(text)

    for name, payload in reports.items():
        write(f"{name}.json", json.dumps(payload, indent=2) + "\n")
    inputs = [SYNTH_NETLIST, ROOT / "sim" / "pdk.json", ROOT / "layout" / "toolchain.json",
              *sorted(PAR.glob("*.py")), *sorted(PAR.glob("*.json"))]
    write("inputs.json", json.dumps({
        "commit": commit,
        "pdk_commit": tools.pdk_commit,
        "klt": par["provenance"]["klt_version"],
        "openroad": par["engine_version"],
        "klayout_binary": run(["klayout", "-v"]).stdout.strip(),
        "klayout_wheel": KLAYOUT_WHEEL,
        "iverilog": run(["iverilog", "-V"]).stdout.splitlines()[0],
        "sha256": {str(p.relative_to(ROOT)): sha256(p) for p in inputs},
        "artifacts_sha256": {p.name: sha256(out / p.name) for p in artifacts},
    }, indent=2) + "\n")
    write("record.md", summary(out.name, commit, reports))


def summary(run_id: str, commit: str, r: dict) -> str:
    par, sta, controls = r["par"], r["sta"], r["controls"]
    die = par["die_area_um2"]
    side = die ** 0.5
    cell = par["core_area_um2"] * par["utilization_pct"] / 100
    timing = []
    for c in sta["corners"]:
        r2r = c["reg_to_reg"]
        timing.append(
            f"| `{c['corner']}` | {r2r['setup'][0]['slack_ns']:.3f} | {r2r['hold'][0]['slack_ns']:.3f} "
            f"| {c['worst_slack_ns']:.3f} | {c['worst_hold_slack_ns']:.3f} | {c['hold_violation_count']} |"
        )
    rail = controls["one_rail_vias_removed"]
    every = controls["all_vdd_straps_removed"]
    return "\n".join([
        f"# {run_id}",
        "",
        f"Placed and routed digital partition at commit `{commit}`, netlist",
        f"`{SYNTH_NETLIST.relative_to(ROOT)}`.",
        "DR-0001 §12 fixes K = 4 and W = 1024. The bench uses provisional N = 3, C_RCT = 87, C_APT = 828,",
        "C_LIVE = 1076. Area and timing change when issue #3 chooses N. Ring and sampler are not included.",
        "",
        "## Die area (for the area row of #1)",
        "",
        "| Quantity | Value |",
        "|---|---|",
        f"| Die area | {die:.1f} um2 ({side:.2f} um square) |",
        f"| Core area | {par['core_area_um2']:.1f} um2 |",
        f"| Cell utilization of the core | {par['utilization_pct']:.1f} % ({cell:.0f} um2 of cells; request: 40 % before clock tree and repair) |",
        f"| Wirelength | {par['wirelength_um']} um |",
        "",
        "## Timing after routing",
        "",
        "Clock 125 ns (8.0 MHz), propagated; routed DEF with its SPEF (nominal interconnect corner only).",
        "Port delays 0 to 25 ns, input slew 0.75 ns, load 0.05 pF: **all assumptions**, as in",
        "`flow/sta-request.json`. The SPEF predates metal fill, so fill coupling is not in these numbers.",
        "",
        "| Corner | reg-to-reg setup slack (ns) | reg-to-reg hold slack (ns) | worst setup slack, all paths (ns) | worst hold slack, all paths (ns) | hold violations |",
        "|---|---|---|---|---|---|",
        *timing,
        "",
        "No setup violations and no register-to-register violations at any corner. **The hold violations",
        "listed are real against the assumption**: all are `raw_in` or `ring_in` into the first synchronizer",
        "flop. Those inputs are asynchronous, so a 0 ns minimum port delay does not describe them and no",
        "choice of it would; metastability is not analysed here. Any other hold violation fails the run.",
        "",
        "## Checks",
        "",
        "- Routing on Metal1 to Metal4 and TopMetal1; no Metal5, TopMetal2 or their vias drawn (`layers.json`).",
        f"- Every row rail is on its supply: {r['rows']['rails']} rails of {r['rows']['rows']} rows (`rows.json`).",
        "- ERC: one island each for VDD and VSS, no missing substrate or n-well tie (`erc.json`).",
        "  The library has no tap or endcap cells; the ties are inside the standard cells.",
        "- LVS of the filled stream against the as-built netlist: signals `match`, power and ground `match`",
        "  (standard cells as black boxes; transistors inside them are not compared).",
        "- DRC of the filled stream: `klt` deck clean; PDK deck (maximum rule set, density, antenna) passes.",
        "- Fill is at least 1.0 um wide with 0.42 um between shapes (TopMetal1: 5.0 and 3.0 um), measured",
        "  by `layout_tools.py` because the PDK deck has no rule for either (`layers.json`). The PDK's",
        "  rule-value file also lists `MFil_b` = 0.6 um, which no rule in its deck reads and which this",
        "  fill does **not** meet on Metal2 and Metal3 (0.42 um gaps).",
        f"- The as-built netlist passes {len(r['netlist-sim']['cases_run'])} bench cases at zero delay.",
        "",
        "## Negative controls (`controls.json`)",
        "",
        "| Change | Result |",
        "|---|---|",
        "| Metal fill left out | PDK deck fails " + ", ".join(controls["drc_without_fill"]["violated_rules"]) + " |",
        "| One Metal4 VDD strap removed | **still connected**: rows pass, one island. The grid is redundant |",
        f"| All Metal4 VDD straps removed | {len(every['rows']['open_rails'])} rails open; VDD in {every['erc_islands']['VDD']} islands |",
        f"| PDN Via1 stacks removed from one rail | {len(rail['rows']['open_rails'])} rail open; VDD in {rail['erc_islands']['VDD']} islands; LVS power `{rail['lvs']['power']}`, signals `{rail['lvs']['status']}` |",
        f"| One NOR turned into a NAND in the LVS reference | LVS `{controls['lvs_wrong_reference_gate']['status']}` |",
        f"| n-well tie required under a layer never drawn | {controls['erc_impossible_nwell_tie']['missing_tie_findings']} `missing_tie` findings |",
        "",
    ])


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--scratch", action="store_true", help="write under flow/build/, allow a dirty tree")
    args = parser.parse_args(argv)
    commit = run(["git", "rev-parse", "HEAD"]).stdout.strip()
    name = f"{dt.datetime.now(dt.timezone.utc):%Y%m%d-%H%M%S}-{commit[:7]}"
    if args.scratch:
        out = ROOT / "flow" / "build" / "par-record" / name
    else:
        dirty = run(["git", "status", "--porcelain", "--", "rtl", "verification", "flow", "sim/pdk.json",
                     "layout"]).stdout.strip()
        if dirty:
            print(f"REFUSED: commit these first (or use --scratch):\n{dirty}")
            return 1
        out = PAR / "records" / name
    try:
        flow(Tools(), out, commit)
    except Failed as exc:
        print(f"FAIL: {exc}")
        return 1
    print(f"PASS: {out.relative_to(ROOT)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
