"""Check the ring-spacing comparison independently of a new fleet submission."""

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
        cards = [line.split() for line in text.splitlines() if line.startswith("XM")]
        assert len(cards) == 4
        for card in cards:
            size = dict(field.split("=") for field in card if field[:2] in ("w=", "l="))
            for value in size.values():
                assert value.endswith("u")
                # Micrometres to nanometres, exactly: every value has two decimals.
                assert round(float(value[:-1]) * 1000) % 5 == 0, (length, card[0], value)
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
REPORT = spacing.EXPERIMENT.parent / "ring-spacing" / "records" / "20270101-five-sized-rings.md"


def test_selected_sizes_pass_the_screen_and_match_the_kept_report():
    rings = [spacing.Ring.load(r) for r in SELECTED]
    assert {r.name for r in rings} == {f"l{length:03d}-3s-ob" for length in (44, 47, 50, 53, 56)}
    text, passed = spacing.report(rings, spacing.Ring.load(spacing.REFERENCE))
    assert passed and text.endswith("30 of 30 pair grades pass.")
    for pvt in spacing.PVT:
        for shorter, longer in zip(rings, rings[1:]):
            ratio, nearest, distance, _ = spacing.screen_pair(
                shorter.points[pvt]["period_s"], longer.points[pvt]["period_s"])
            assert nearest == Fraction(1, 1) and ratio > 1, (pvt, shorter.name, longer.name)
            assert distance > spacing.MIN_DETUNING, (pvt, shorter.name, longer.name)
    assert REPORT.read_text() == text + "\n"
