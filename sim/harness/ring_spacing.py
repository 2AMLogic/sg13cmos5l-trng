"""Report a five-ring sizing screen from append-only jitter-energy records."""

import argparse
import hashlib
import json
import math
import re
from dataclasses import dataclass
from fractions import Fraction
from itertools import combinations

from . import jitter_energy, report as report_mod
from .entropy import q_ring
from .jitter import MARGIN, Q_H0, RAW_RATE_FLOOR_HZ
from .strict_json import no_duplicate_keys

EXPERIMENT = jitter_energy.SIM_DIR / jitter_energy.EXPERIMENT
REFERENCE = "20261229-041611-b5d4a45"
PVT = (("tt", 25, 1.20), ("ss", 125, 1.08), ("ff", -40, 1.32))
SCREEN = sorted({Fraction(p, q) for p in range(1, 6) for q in range(1, p + 1)})
MIN_DETUNING = Fraction("0.020")
SAMPLE_S = 1 / RAW_RATE_FLOOR_HZ


def _check_provenance(bundle, lines, design, phases):
    """A timestamp and commit can coincide across independent checkouts."""
    snapshot = bundle / "design-snapshot.sp"
    if (
        not snapshot.is_file()
        or hashlib.sha256(snapshot.read_bytes()).hexdigest() != design["sha256"]
    ):
        raise ValueError(f"{bundle.name}: missing or mismatched design snapshot")

    expected = {
        "Candidate": f"`{design['name']}`",
        "Design": f"`{design['path']}`, sha256 `{design['sha256']}`",
        "Where each phase ran": jitter_energy.phase_lines(phases),
    }
    for key, value in expected.items():
        prefix = f"- **{key}**: "
        fields = [
            line.removeprefix(prefix).partition(" -- ")[0] for line in lines if line.startswith(prefix)
        ]
        if fields != [value]:
            raise ValueError(f"{bundle.name}: {key} differs between record and evidence")

    jobs = [d.get("job_id") for d in phases]
    if not all(jobs) or len(set(jobs)) != len(jobs):
        raise ValueError(f"{bundle.name}: missing or repeated fleet job ID")
    for phase in phases:
        path = bundle / "units" / f"{phase['phase']}-klt-report.json"
        fleet = json.loads(
            path.read_bytes(), parse_float=Fraction, object_pairs_hook=no_duplicate_keys
        )
        remote = fleet["environment"]["remote"]
        # A job-id attach can omit the launcher's capacity-wait echo.
        wait = (remote.get("capacity_wait") or {}).get("requested_s")
        if (
            fleet["status"] != "pass"
            or remote.get("job_id") != phase["job_id"]
            or (wait is not None and wait != phase["capacity_wait_s"])
        ):
            raise ValueError(f"{bundle.name}: {phase['phase']} fleet report differs from evidence")


@dataclass
class Ring:
    name: str
    record_id: str
    points: dict
    design: dict
    dispatches: list

    @property
    def revision(self):
        """The checkout the run started from: the record id's last field."""
        return self.record_id.rsplit("-", 1)[1]

    def pins(self):
        """(worker PDK version, simulator version) of every fleet phase."""
        return {
            ((d.get("worker_pdk") or {}).get("install", {}).get("version", "not reported"),
             d.get("engine_version", "not reported"))
            for d in self.dispatches
        }

    @classmethod
    def load(cls, record_id):
        if not report_mod.record_exists(EXPERIMENT, record_id):
            raise ValueError(f"{record_id}: missing jitter-energy record")
        bundle = EXPERIMENT / "corners" / record_id
        if (bundle / report_mod.INCOMPLETE_MARKER).exists():
            raise ValueError(f"{record_id}: incomplete jitter-energy bundle")
        md = EXPERIMENT / "records" / f"{record_id}.md"
        lines = md.read_text().splitlines()
        header = [f"# {record_id}", "", "**Status**: characterized", "**Experiment**: jitter-energy"]
        if lines[:4] != header:
            raise ValueError(f"{record_id}: jitter-energy record did not grade characterized")
        evidence = bundle / "evidence" / "jitter-energy.json"
        # Keep the original decimal periods exact through the inclusive 2% test.
        data = json.loads(
            evidence.read_bytes(), parse_float=Fraction, object_pairs_hook=no_duplicate_keys
        )
        design = data["design"]
        if data["record_id"] != record_id:
            raise ValueError(f"{record_id}: evidence refers to another record")
        if design["stages"] != 3 or not re.fullmatch(r"l[0-9]+-3s-ob", design["name"]):
            raise ValueError(f"{record_id}: expected a sized three-stage buffered ring")
        phases = data["dispatches"]
        if [d["phase"] for d in phases] != ["cal", "sense-a", "tran"] or not all(
            d["resolved"] == "batch" and d["capacity_wait_s"] > 0 for d in phases
        ):
            raise ValueError(f"{record_id}: expected batch runs with capacity waiting")
        _check_provenance(bundle, lines, design, phases)
        points = {(t["corner"], t["temp_c"], float(t["vdd"])): t["pooled"] for t in data["tuples"]}
        if len(data["tuples"]) != len(PVT) or set(points) != set(PVT):
            raise ValueError(f"{record_id}: expected the three fixed jitter-energy tuples")
        return cls(design["name"], record_id, points, design, phases)


def screen_pair(period_a, period_b):
    """Grade exactly, converting to floats only for display."""
    a, b = Fraction(str(period_a)), Fraction(str(period_b))
    if min(a, b) <= 0:
        raise ValueError("expected positive periods")
    ratio = max(a, b) / min(a, b)
    nearest = min(SCREEN, key=lambda s: abs(ratio / s - 1))
    distance = abs(ratio / nearest - 1)
    return float(ratio), nearest, float(distance), distance >= MIN_DETUNING


def array_estimate(points):
    power = math.fsum(p["power_w"] for p in points)
    q = math.fsum(q_ring(p["sigma_1_s"], p["period_s"], SAMPLE_S) for p in points)
    # The DR's planning expression is meaningful only as a comparison here.
    h_plan = 1 - 4 / (math.pi**2 * math.log(2)) * math.exp(-4 * math.pi**2 * q)
    return power, q, h_plan


def report(rings, reference):
    if len({ring.name for ring in rings}) != 5 or len(rings) != 5:
        raise ValueError("five distinct buffered ring sizes are required")
    lines = [
        "# Five-ring free-running characterization", "",
        "Simulation estimates for isolated schematic rings. Coupling, locking, mismatch and",
        "parasitics are not simulated. The entropy column is a model-based planning estimate.",
        "", "## Measurement records", "",
        "| Ring | Record | Netlist | Netlist sha256 | Revision | Fleet jobs (cal, sense-a, tran) "
        "| Capacity wait (s) |",
        "|---|---|---|---|---|---|---|",
    ]
    sources = list(rings)
    if reference.record_id not in {r.record_id for r in rings}:
        sources.append(reference)
    for r in sources:
        jobs = ", ".join(f"`{d['job_id']}`" for d in r.dispatches)
        waits = ", ".join(f"{float(d['capacity_wait_s']):g}" for d in r.dispatches)
        lines.append(
            f"| {r.name} | [{r.record_id}](../../jitter-energy/records/{r.record_id}.md) "
            f"| `{r.design['path']}` | `{r.design['sha256']}` | `{r.revision}` | {jobs} | {waits} |"
        )
    pins = sorted({pin for r in sources for pin in r.pins()})
    lines.extend([
        "", "Pins reported by the fleet workers, over every phase above: " + "; ".join(
            f"IHP-Open-PDK `{pdk}`, ngspice {engine}" for pdk, engine in pins) + ".",
        "", "Load: every ring, the reference included, drives only its own output inverter.",
        "The `out` pin is unloaded and no sampler is attached. Period and jitter are read at",
        "`out`, and the supply current includes the output inverter.",
        "", "## Screen", "",
        "`r = max(T_i, T_j) / min(T_i, T_j)` from the pooled mean periods of one tuple. Screened",
        "ratios: " + ", ".join(f"{s.numerator}/{s.denominator}" for s in SCREEN) + ".",
        f"Distance `d = abs(r/s - 1)` to the nearest of them. A pair passes if `d >= {float(MIN_DETUNING)}`,",
        "graded on unrounded values.",
        "", "## Array comparison at 8 MHz", "",
        "One sample interval is 125 ns. Array power is the sum of the five ring powers, and",
        "array energy is that power times 125 ns. Array `Q` is the sum of the five per-ring",
        "`Q` values, which assumes independent white phase increments in every ring. The",
        "reference array is five copies of the DR-0002 reference ring. Planning",
        "`H = 1 - 4 exp(-4 pi^2 Q) / (pi^2 ln 2)` is a model, not a measured entropy.",
    ])
    passed = True
    fails = 0
    for pvt in PVT:
        corner, temp, vdd = pvt
        lines.extend([
            "", f"## {corner}, {temp} °C, {vdd:.2f} V", "",
            "| Ring | Period T (ps) | Period jitter σ₁ (ps) | Energy/cycle (fJ) "
            "| Ring power (µW) | Q = σ₁² × 125 ns / T³ (cycles²) |",
            "|---|---:|---:|---:|---:|---:|",
        ])
        for ring in sources:
            p = ring.points[pvt]
            label = ring.name if ring in rings else f"{ring.name} (DR-0002 reference)"
            lines.append(
                f"| {label} | {p['period_s'] * 1e12:.3f} | {p['sigma_1_s'] * 1e12:.3f} "
                f"| {p['e_cycle_j'] * 1e15:.3f} | {p['power_w'] * 1e6:.3f} "
                f"| {q_ring(p['sigma_1_s'], p['period_s'], SAMPLE_S):.7f} |"
            )
        lines.extend([
            "", "| Rings | Fast/slow | Nearest p/q | Relative detuning | Screen |",
            "|---|---:|---:|---:|---|",
        ])
        for a, b in combinations(rings, 2):
            ratio, s, d, ok = screen_pair(a.points[pvt]["period_s"], b.points[pvt]["period_s"])
            passed = passed and ok
            fails += not ok
            lines.append(f"| {a.name}, {b.name} | {ratio:.6f} | {s.numerator}/{s.denominator} "
                         f"| {d:.3%} | {'pass' if ok else 'fail'} |")
        lines.extend([
            "", "| Array at 8 MHz | Ring power (µW) | Energy/125 ns (pJ) | "
            "Q (cycles²) | Model-based planning H (bit/sample) | Q / (M·Q_H₀) |",
            "|---|---:|---:|---:|---:|---:|",
        ])
        for label, points in (
            ("Five sizes", [r.points[pvt] for r in rings]),
            ("DR-0002 reference", [reference.points[pvt]] * 5),
        ):
            power, q, h = array_estimate(points)
            lines.append(f"| {label} | {power * 1e6:.3f} | {power * SAMPLE_S * 1e12:.3f} "
                         f"| {q:.7f} | {h:.4f} | {q / (MARGIN * Q_H0):.3f} |")
    pairs = len(PVT) * 10
    lines.extend(["", "## Result", "", f"{pairs - fails} of {pairs} pair grades pass."])
    return "\n".join(lines), passed


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("records", nargs=5, metavar="RECORD", help="jitter-energy record IDs")
    args = parser.parse_args()
    try:
        output, passed = report([Ring.load(r) for r in args.records], Ring.load(REFERENCE))
    except (OSError, ValueError, KeyError) as exc:
        parser.exit(2, f"{parser.prog}: {exc}\n")
    print(output)
    return 0 if passed else 1


if __name__ == "__main__":
    raise SystemExit(main())
