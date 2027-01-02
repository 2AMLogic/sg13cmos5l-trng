"""Check the ring-spacing comparison independently of a new fleet submission."""

import hashlib
import json
import shutil
from dataclasses import replace
from fractions import Fraction
from math import isclose

import pytest

from sim.harness import jitter_energy, ring_spacing as spacing


def test_candidate_netlists_only_change_the_two_starve_lengths():
    bench = jitter_energy.load_bench(spacing.EXPERIMENT / "testbench/bench.json")

    def devices(name):
        path = jitter_energy.select_candidate(bench, name).design
        return [line for line in path.read_text().splitlines()
                if line.strip() and not line.startswith("*")]

    reference = devices("l050-3s-ob")
    for length in (44, 47, 53, 56):
        assert devices(f"l{length:03d}-3s-ob") == [
            line.replace("l=0.50u", f"l=0.{length}u") if line.startswith(("XMSN", "XMSP"))
            else line for line in reference
        ]


def test_every_candidate_dimension_is_on_the_5nm_drawing_grid():
    bench = jitter_energy.load_bench(spacing.EXPERIMENT / "testbench/bench.json")
    starves = set()
    for length in (44, 47, 50, 53, 56):
        text = jitter_energy.select_candidate(bench, f"l{length:03d}-3s-ob").design.read_text()
        # The four cell devices and the output inverter.
        cards = [line.split() for line in text.splitlines() if " sg13_lv_" in line]
        assert [card[0] for card in cards] == ["XMN", "XMSN", "XMP", "XMSP", "XON", "XOP"]
        for card in cards:
            size = dict(field.split("=") for field in card if field[:2] in ("w=", "l="))
            assert set(size) == {"w", "l"}
            for value in size.values():
                assert value.endswith("u")
                # Exact: rounding to whole nanometres would hide a sub-nanometre error.
                assert Fraction(value[:-1]) * 1000 % 5 == 0, (length, card[0], value)
            if card[0] in ("XMSN", "XMSP"):
                starves.add((length, card[0], size["l"]))
    assert len({length for _, _, length in starves}) == 5 and len(starves) == 10


def test_nearest_ratio_uses_relative_distance_and_either_period_order():
    # 1.12 is nearer 1 than 5/4 in absolute units, but nearer 5/4 in percent.
    ratio, nearest, distance, passed = spacing.screen_pair(1.12, 1.0)
    assert nearest == Fraction(5, 4) and isclose(distance, 0.104) and passed
    assert spacing.screen_pair(1, 1.12) == (ratio, nearest, distance, passed)
    assert not spacing.screen_pair(1, 1.01999)[-1]
    assert spacing.screen_pair(1, 1.02001)[-1]
    assert not spacing.screen_pair(1, 5/3)[-1]


@pytest.mark.parametrize(("period", "passes"), [
    (734.9999999999999e-12, True), (735e-12, True), (735.0000000000001e-12, False),
    (764.9999999999999e-12, False), (765e-12, True), (765.0000000000001e-12, True),
])
def test_two_percent_is_inclusive_on_both_sides_of_five_fourths(period, passes):
    _, nearest, _, passed = spacing.screen_pair(period, 600e-12)
    assert nearest == Fraction(5, 4)
    assert passed is passes


def test_reference_reproduces_dr0002_and_duplicate_sizes_fail():
    reference = spacing.Ring.load(spacing.REFERENCE)
    for pvt, ref_power, ref_ceiling in zip(spacing.PVT, (59, 26, 124.7), (11.5, 9.3, 11.3)):
        power, q, _ = spacing.array_estimate([reference.points[pvt]] * 5)
        assert power * 1e6 == pytest.approx(ref_power, abs=0.1)
        assert 8 * q / (spacing.MARGIN * spacing.Q_H0) == pytest.approx(ref_ceiling, abs=0.05)
    with pytest.raises(ValueError, match="distinct"):
        spacing.report([reference] * 5, reference)


def test_report_shows_every_pair_even_if_all_frequencies_coincide():
    ref = spacing.Ring.load(spacing.REFERENCE)
    # Same period under five fixture names gives exactly ten 1:1 failures per tuple.
    rings = [replace(ref, name=f"fixture-{i}") for i in range(5)]
    text, passed = spacing.report(rings, ref)
    assert not passed
    assert text.count("| 1.000000 | 1/1 | 0.000% | fail |") == 30
    assert text.endswith("0 of 30 pair grades pass.")


def test_report_identifies_the_jobs_pins_netlist_and_capacity_wait():
    ref = spacing.Ring.load(spacing.REFERENCE)
    text, _ = spacing.report([replace(ref, name=f"fixture-{i}") for i in range(5)], ref)
    for job in ("klt-sim-22d80de09373", "klt-sim-5fe4c652ae93", "klt-sim-5e1288c064ed"):
        assert f"`{job}`" in text
    assert "| 3600, 3600, 3600 |" in text
    assert f"`{ref.design['sha256']}` | `b5d4a45` |" in text
    assert "IHP-Open-PDK `f7bca32694fe3d58be0cc7d9df4b9f5db7161a14`, ngspice 47." in text
    # Per-ring inputs of the array sum: 59.0 uW is five times the reference row.
    power, q, _ = spacing.array_estimate([ref.points[spacing.PVT[0]]] * 5)
    row = next(line for line in text.splitlines() if line.startswith("| fixture-0 | 658.291 |"))
    assert f"| {power * 1e6 / 5:.3f} | {q / 5:.7f} |" in row


SELECTED = (
    "20270101-181851-5e2deaf", "20270101-214921-dfc68d2", "20270101-214429-dfc68d2",
    "20270101-210953-dfc68d2", "20270101-214611-dfc68d2",
)
EXPERIMENT = spacing.EXPERIMENT
REPORTS = EXPERIMENT.parent / "ring-spacing" / "records"
# The first 560 nm run, collected from its fleet jobs after an ID collision.
FIRST_L056 = "20270102-002102-6ab8883"


@pytest.fixture
def retained(tmp_path, monkeypatch):
    record_id = SELECTED[-1]
    (tmp_path / "records").mkdir()
    shutil.copy(EXPERIMENT / "records" / f"{record_id}.md", tmp_path / "records")
    bundle = tmp_path / "corners" / record_id
    shutil.copytree(
        EXPERIMENT / "corners" / record_id, bundle,
        ignore=shutil.ignore_patterns("*.log", "*.spice", "edges"),
    )
    monkeypatch.setattr(spacing, "EXPERIMENT", tmp_path)
    return bundle


def test_unfinished_bundle_is_never_graded(retained):
    (retained / "INCOMPLETE").touch()
    with pytest.raises(ValueError, match="incomplete"):
        spacing.Ring.load(retained.name)


@pytest.mark.parametrize("missing", [True, False])
def test_snapshot_must_exist_and_match_the_digest(retained, missing):
    snapshot = retained / "design-snapshot.sp"
    if missing:
        snapshot.unlink()
    else:
        snapshot.write_bytes(snapshot.read_bytes() + b"* changed\n")
    with pytest.raises(ValueError, match="design snapshot"):
        spacing.Ring.load(retained.name)


def test_same_id_does_not_join_a_560_nm_record_to_a_530_nm_bundle(retained):
    other = EXPERIMENT / "corners" / SELECTED[-2]
    shutil.copy(other / "design-snapshot.sp", retained)
    evidence = other / "evidence" / "jitter-energy.json"
    data = json.loads(evidence.read_bytes())
    data["record_id"] = retained.name
    (retained / "evidence" / evidence.name).write_text(json.dumps(data))
    with pytest.raises(ValueError, match="Candidate differs"):
        spacing.Ring.load(retained.name)


@pytest.mark.parametrize("field", ["Design", "Where each phase ran"])
def test_record_must_match_netlist_and_job_ids(retained, field):
    md = spacing.EXPERIMENT / "records" / f"{retained.name}.md"
    data = json.loads((retained / "evidence" / "jitter-energy.json").read_bytes())
    if field == "Design":
        md.write_text(md.read_text().replace(data["design"]["sha256"], "0" * 64))
    else:
        tran = data["dispatches"][2]["job_id"]
        md.write_text(md.read_text().replace(tran, "klt-sim-8b330decd092"))
    with pytest.raises(ValueError, match=f"{field} differs"):
        spacing.Ring.load(retained.name)


def test_fleet_report_must_belong_to_the_recorded_job(retained):
    path = retained / "units" / "sense-a-klt-report.json"
    fleet = json.loads(path.read_bytes())
    fleet["environment"]["remote"]["job_id"] = "klt-sim-a41a2908768f"
    path.write_text(json.dumps(fleet))
    with pytest.raises(ValueError, match="sense-a fleet report"):
        spacing.Ring.load(retained.name)


def test_period_precision_survives_loading_json(retained):
    # Just inside the exclusion band. A binary float would collapse this to 735 ps.
    path = retained / "evidence" / "jitter-energy.json"
    data = json.loads(path.read_bytes())
    data["tuples"][0]["pooled"]["period_s"] = "period"
    path.write_text(json.dumps(data).replace('"period"', '735.0000000000000001e-12'))
    period = spacing.Ring.load(retained.name).points[spacing.PVT[0]]["period_s"]
    assert not spacing.screen_pair(period, 600e-12)[-1]


@pytest.mark.parametrize(("records", "kept"), [
    (SELECTED, "20270101-five-sized-rings.md"),
    ((*SELECTED[:-1], FIRST_L056), "20270102-first-l056-run.md"),
])
def test_five_sizes_pass_the_screen_and_match_the_kept_report(records, kept):
    rings = [spacing.Ring.load(r) for r in records]
    assert {r.name for r in rings} == {f"l{length:03d}-3s-ob" for length in (44, 47, 50, 53, 56)}
    text, passed = spacing.report(rings, spacing.Ring.load(spacing.REFERENCE))
    assert passed and text.endswith("30 of 30 pair grades pass.")
    for pvt in spacing.PVT:
        for shorter, longer in zip(rings, rings[1:]):
            ratio, nearest, distance, _ = spacing.screen_pair(
                shorter.points[pvt]["period_s"], longer.points[pvt]["period_s"])
            assert nearest == Fraction(1, 1) and ratio > 1, (pvt, shorter.name, longer.name)
            assert distance > spacing.MIN_DETUNING, (pvt, shorter.name, longer.name)
    assert (REPORTS / kept).read_text() == text + "\n"


def test_first_560nm_run_is_retained_with_its_original_jobs_and_periods():
    ring = spacing.Ring.load(FIRST_L056)
    assert ring.name == "l056-3s-ob"
    assert [d["job_id"] for d in ring.dispatches] == [
        "klt-sim-a63a4cf6c7b1", "klt-sim-a41a2908768f", "klt-sim-8b330decd092"]
    # As the Builder reported them from the original checkout.
    assert [f"{float(ring.points[pvt]['period_s']) * 1e12:.3f}" for pvt in spacing.PVT] == [
        "699.955", "1250.578", "438.113"]
    # Everything the workers ran is in the bundle, byte for byte.
    units = EXPERIMENT / "corners" / FIRST_L056 / "units"
    for phase in ("cal", "sense-a", "tran"):
        for unit in json.loads((units / f"{phase}-klt-report.json").read_bytes())["units"]:
            files = {unit["deck"]: unit["deck_sha256"], **unit["include_sha256"]}
            assert len(files) == 2
            for name, digest in files.items():
                assert hashlib.sha256((units / name).read_bytes()).hexdigest() == digest
