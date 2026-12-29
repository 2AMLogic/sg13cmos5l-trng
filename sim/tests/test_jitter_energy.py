"""Jitter-energy bench: the parts that need neither ngspice nor the PDK."""

from __future__ import annotations

import math

import pytest

from sim.harness import corners, jitter, klt_request, report, ring_start, runner
from sim.harness import jitter_energy as je
from sim.harness.pdk import Pdk

BENCH = je.SIM_DIR / "jitter-energy" / "testbench" / "bench.json"
TUPLES = [("tt", 25.0, 1.2), ("ss", 125.0, 1.08), ("ff", -40.0, 1.32)]


def _pdk(tmp_path) -> Pdk:
    return Pdk(
        name="sg13cmos5l",
        path=tmp_path / "ihp-sg13cmos5l",
        variant="ihp-sg13cmos5l",
        source="test",
        model_lib_rel="models/cornerMOSlv.lib",
        osdi_rel=("osdi/psp103.osdi",),
    )


def test_bench_measures_the_three_tuples_with_at_least_eight_trials():
    bench = je.load_bench(BENCH)
    assert [(t.corner, t.temp_c, t.vdd) for t in bench.tuples] == TUPLES
    assert bench.trials >= 8
    names = {c.name: c.nodes for c in bench.candidates}
    assert names["committed"] == 5 and names["l050-3s-ob"] == 3


def test_no_check_compares_with_another_process():
    assert je.first_record(je.load_bench(BENCH)) is None


def test_trial_decks_are_portable_and_distinct(tmp_path):
    bench = je.select_candidate(je.load_bench(BENCH), "l050-3s-ob")
    hook = je.design_hook([bench.design.read_text()])
    jobs = je.transient_jobs(bench, bench.tuples[0], 1e-7)
    staged = [
        runner.stage_point(j.tb, _pdk(tmp_path), j.point, tmp_path / "w", extra_subckts=hook)
        for j in jobs
    ]
    assert len({d.point.corner_id for d in staged}) == bench.trials + 1
    text = staged[1].deck_path.read_text()
    assert str(tmp_path) not in text
    assert '.lib "$PDK_ROOT/ihp-sg13cmos5l/models/cornerMOSlv.lib" mos_tt' in text
    assert "pre_osdi $PDK_ROOT/ihp-sg13cmos5l/osdi/psp103.osdi" in text
    assert '.include "frozen/ring.sp"' in text
    assert (tmp_path / "w" / "frozen" / "ring.sp").is_file()
    # Behind the output inverter `out` is outside the loop.
    assert ".ic v(xr.n1)=0" in text


def test_start_lines_only_for_a_ring_whose_out_is_not_a_loop_node():
    bench = je.load_bench(BENCH)
    assert ring_start.start_lines(bench.design.read_text()) == ()


def test_several_decks_go_to_the_fleet_and_one_stays_local():
    assert klt_request.route(1).backend == klt_request.LOCAL
    assert klt_request.route(2).backend == klt_request.BATCH


def test_a_sample_number_labels_the_point_only():
    point = corners.PvtPoint(corners.CORNERS["tt"], 25.0, 1.2, sample_seed=3)
    assert point.corner_id == "tt_25c_1.20v_seed3"


def test_jitter_arithmetic():
    # trnoise na over nt is white with one-sided density 2 na^2 nt.
    assert jitter.amplitude_for_density(2 * (1e-7) ** 2 * 2e-12, 2e-12) == pytest.approx(1e-7)
    kappa2 = jitter.random_walk_rate(1e-12, 1e-9)
    assert kappa2 == pytest.approx(1e-15)
    a = jitter.jitter_energy_constant(kappa2, 1e-5, 300.0)
    assert math.isclose(a, kappa2 * 1e-5 / (jitter.K_B * 300.0))


def test_noise_off_control_refuses_a_jittering_quiet_run():
    assert jitter.noise_off_control(1e-16, [1e-12] * 8, 0.05)["pass"]
    assert not jitter.noise_off_control(2e-13, [1e-12] * 8, 0.05)["pass"]


def test_repeated_trials_at_one_point_are_not_duplicate_results():
    points = [
        corners.PvtPoint(corners.CORNERS["tt"], 25.0, 1.2, sample_seed=i) for i in (1, 2)
    ]
    results = [runner.PointResult(point=p, status="ok") for p in points]
    assert report.reconcile_results(points, results)["complete"]
    twice = report.reconcile_results(points, [results[0], results[0]])
    assert not twice["complete"]
