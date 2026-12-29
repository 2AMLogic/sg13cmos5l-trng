"""Sampler-aperture bench: the parts that need neither ngspice nor the PDK.

Imported from 2AMLogic/sg13g2-trng ``sim/tests/test_sampler_aperture.py`` at
``ef5495feb9416ab2bfa5562f9a6094fd8bbd57d1`` (the waveform, extractor, config
and deck cases on this repo's bench; the synthetic-sampler end-to-end suite
and the ``local-parallel`` / replay cases were not taken).  The recorded fleet
runs under ``sim/sampler-aperture/records/`` are the bench's end-to-end
evidence.  The cases marked "issue #4" cover what this repo added: the
half-period and neighbouring-edge checks, the jitter phase's decks and
readers, and the seed machinery the mismatch mode needs.
"""

from __future__ import annotations

import dataclasses
import json
import math
import random
from pathlib import Path

import pytest

from sim.harness import corners, entropy, jitter, klt_request, pdk, report, runner
from sim.harness import jitter_energy as je
from sim.harness import sampler_aperture as sa
from sim.harness import testbench as tb_mod

BENCH = sa.SIM_DIR / "sampler-aperture" / "testbench" / "bench.json"
PS = 1e-12
VDD = 1.2


def _pdk(tmp_path) -> pdk.Pdk:
    return pdk.Pdk(
        name="sg13cmos5l",
        path=tmp_path / "ihp-sg13cmos5l",
        variant="ihp-sg13cmos5l",
        source="test",
        model_lib_rel="models/cornerMOSlv.lib",
        osdi_rel=("osdi/psp103.osdi",),
    )


def _hook(bench=None):
    bench = bench or sa.load_bench(BENCH)
    return sa.design_hook([Path(p).read_text() for p in bench.design_netlists])


# ---------------------------------------------------------------------------
# waveform readers
# ---------------------------------------------------------------------------


def _square(t, e0, period, vdd=VDD):
    """A ring node with rising 50 % crossings at ``e0 + k period`` and
    falling ones half a period later: a step per half period."""
    return [vdd if ((x - e0) % period) < period / 2 else 0.0 for x in t]


def test_crossings_and_slews_of_a_linear_edge():
    t = [i * 1e-12 for i in range(0, 400)]
    v = [min(1.0, max(0.0, (x - 100e-12) / 100e-12)) for x in t]
    assert entropy.crossing_times(t, v, 0.5, edge="rising") == pytest.approx([150e-12])
    assert sa.transition_slews(t, v, 1.0, rising=True) == pytest.approx([80e-12])


def test_settle_time_is_the_last_entry_into_the_band():
    t = [0.0, 1e-12, 2e-12, 3e-12, 4e-12]
    v = [0.0, 1.0, 0.5, 1.1, 1.2]
    # The node is outside the 0.144 V band around 1.2 at index 2 and back
    # inside at 3: the last entry, interpolated between the two samples.
    band = 0.12 * 1.2
    entry = 2.0e-12 + ((1.2 - 0.5) - band) / ((1.2 - 0.5) - (1.2 - 1.1)) * 1e-12
    assert math.isclose(sa.settle_time(t, v, 1.2, band, 0.0), entry)
    assert sa.settle_time(t, [1.2] * 5, 1.2, 0.1, 0.0) == 0.0


def test_rail_bit_and_window_integral():
    assert sa.rail_bit(1.1, VDD) == 1 and sa.rail_bit(0.05, VDD) == 0
    assert sa.rail_bit(0.6, VDD) is None
    t = [0.0, 1e-9, 2e-9, 3e-9]
    assert sa.window_integral(t, [1e-6, 1e-6, 0.0, 0.0], 0.0, 3e-9) == pytest.approx(1.5e-15)
    assert sa.window_integral(t, [1.0] * 4, 1e-9, 1e-9) == 0.0
    with pytest.raises(sa.ApertureError):
        sa.window_integral(t, [1.0] * 4, 0.0, 4e-9)


def test_ring_summary_recovers_a_known_ring():
    period = 600 * PS
    t = [i * 1 * PS for i in range(0, 8000)]
    out = _square(t, 141.8 * PS, period)
    s = sa.ring_summary(t, out, VDD, 6)
    assert s["t0_s"] == pytest.approx(period)
    assert s["t0_min_s"] == pytest.approx(period)
    assert s["n_edges"] == len(s["rising_edges_s"])
    # A ring that stops short of 90 % of VDD has no 10-90 % transition: an
    # error by default, and no slew when the caller grades the swing itself.
    short = [0.2 + 0.6 * x / VDD for x in out]
    with pytest.raises(sa.ApertureError, match="does not reach both"):
        sa.ring_summary(t, short, VDD, 6)
    graded = sa.ring_summary(t, short, VDD, 6, complete_swing=False)
    assert graded["rise_slew_s"] is None and graded["fall_slew_s"] is None
    assert graded["out_max_v"] == pytest.approx(0.8)


def test_a_later_cycle_cannot_substitute_for_the_swept_edge():
    period = 640 * PS
    e0 = 100 * PS
    t = [i * 2 * PS for i in range(0, 6000)]
    out = _square(t, e0, period)
    t_data = e0 + 5 * period
    tc = t_data + 100 * PS  # the clock crosses 100 ps after the data edge
    clk = [VDD if x >= tc else 0.0 for x in t]
    # The slave captures the new value (1) at the clock.
    sa_v = [0.0 if x < tc else VDD for x in t]
    q = [0.0 if x < tc + 100 * PS else VDD for x in t]
    p = sa.sample_point(t, out, clk, sa_v, q, VDD, direction="up", t_data_s=t_data)
    assert p["offset_s"] == pytest.approx(-100 * PS, abs=3 * PS)  # the step's sample grid
    assert p["captured_bit"] == 1 and p["q_valid"]
    assert p["clk_to_q_s"] == pytest.approx(0.0, abs=2 * PS)


# ---------------------------------------------------------------------------
# the sweep and its window
# ---------------------------------------------------------------------------


def _points(new_bit, offsets, *, capture_until):
    """Points over ``offsets``: the new value while ``offset <= capture_until``
    with a 300 ps clock-to-Q, the old one after; one unresolved offset in
    between when the grid has a gap."""
    pts = []
    for o in offsets:
        if o <= capture_until:
            pts.append(sa.Point(o, new_bit, 300 * PS, nominal_offset_s=o, energy_sample_j=1e-15))
        elif o > capture_until + 10 * PS:
            pts.append(sa.Point(o, 1 - new_bit, 300 * PS, nominal_offset_s=o, energy_sample_j=1e-15))
        else:
            pts.append(sa.Point(o, None, None, nominal_offset_s=o, energy_sample_j=1e-15))
    return pts


def test_extract_aperture_bounds_a_clean_sweep():
    offs = [k * 10 * PS for k in range(-10, 21)]
    pts = _points(1, offs, capture_until=30 * PS)
    ap = sa.extract_aperture(pts, 1)
    assert ap["last_clean_capture_offset_s"] == 30 * PS
    assert ap["first_clean_hold_offset_s"] == 50 * PS
    assert ap["aperture_s"] == pytest.approx(20 * PS)
    assert ap["aperture_inner_s"] == 0.0  # the one unresolved offset is both brackets' neighbour
    assert ap["n_inside"] == 1 and ap["unresolved_offsets_s"] == [40 * PS]


def test_a_sweep_that_is_not_bracketed_is_refused_not_zeroed():
    offs = [k * 10 * PS for k in range(-10, 21)]
    # Every offset captures the new value: no hold side.
    pts = [sa.Point(o, 1, 300 * PS, nominal_offset_s=o, energy_sample_j=1e-15) for o in offs]
    with pytest.raises(sa.ApertureError, match="no offset holds the old value"):
        sa.extract_aperture(pts, 1)
    # The lowest offset is an old value (the next edge decided it): refused.
    pts = _points(1, offs, capture_until=30 * PS)
    pts[0] = sa.Point(offs[0], 0, 0.0, nominal_offset_s=offs[0], energy_sample_j=1e-15)
    with pytest.raises(sa.ApertureError, match="not bracketed below"):
        sa.extract_aperture(pts, 1)


def test_fine_offsets_and_union():
    ap = sa.extract_aperture(_points(1, [k * 10 * PS for k in range(-10, 21)], capture_until=30 * PS), 1)
    fine = sa.fine_offsets(ap, 10 * PS, 1 * PS)
    assert fine == pytest.approx([k * PS for k in (*range(31, 40), *range(41, 50))])
    up = dict(ap, last_clean_capture_offset_s=20 * PS, first_clean_hold_offset_s=50 * PS,
              capture_bracket_s=[20 * PS, 30 * PS], hold_bracket_s=[40 * PS, 50 * PS])
    down = dict(ap, last_clean_capture_offset_s=10 * PS, first_clean_hold_offset_s=60 * PS,
                capture_bracket_s=[10 * PS, 20 * PS], hold_bracket_s=[50 * PS, 60 * PS])
    u = sa.union_window({"up": up, "down": down})
    assert (u["start_s"], u["end_s"]) == (10 * PS, 60 * PS)
    assert u["aperture_inner_s"] == pytest.approx(30 * PS)  # the down window's own brackets
    with pytest.raises(sa.ApertureError):
        sa.union_window({"up": up, "down": None})


# ---------------------------------------------------------------------------
# the half-period and neighbouring-edge rules (issue #4)
# ---------------------------------------------------------------------------


def test_half_period_check_judges_the_nominal_grid_against_the_loaded_period():
    bench = sa.load_bench(BENCH)
    inside = sa.half_period_check(bench, 414 * PS, [{"offset_s": 199 * PS}, {"offset_s": -100 * PS}])
    assert inside["pass"] and inside["name"] == sa.HALF_PERIOD_RULE
    # A ring whose half period is shorter than the grid's reach fails it.
    outside = sa.half_period_check(bench, 390 * PS)
    assert not outside["pass"] and "leaves" in outside["detail"]
    # A measured offset past T_0 / 2 fails it too, grid or no grid.
    assert not sa.half_period_check(bench, 414 * PS, [{"offset_s": 208 * PS}])["pass"]


def test_neighbour_edge_check_places_the_boundary_from_the_window():
    bench = sa.load_bench(BENCH)
    ap = {"first_clean_hold_offset_s": 50 * PS}
    # T_0 / 2 = 207 ps, h = 50 ps: the boundary is -157 ps; the grid ends at -100 ps.
    ok = sa.neighbour_edge_check(bench, 414 * PS, "up", ap)
    assert ok["pass"] and ok["name"] == "sweep_clear_of_neighbouring_edge_up"
    # h = 120 ps: the boundary is -87 ps, and -100 ps is inside it.
    assert not sa.neighbour_edge_check(bench, 414 * PS, "up", {"first_clean_hold_offset_s": 120 * PS})["pass"]
    assert not sa.neighbour_edge_check(bench, 414 * PS, "down", None)["pass"]


# ---------------------------------------------------------------------------
# configuration
# ---------------------------------------------------------------------------


def test_committed_bench_loads_and_names_this_repo_s_ring_and_sampler():
    bench = sa.load_bench(BENCH)
    assert [t.name for t in bench.tuples] == ["nominal", "slow_hot_low", "fast_cold_high"]
    assert [(t.corner, t.temp_c, t.vdd) for t in bench.tuples] == [
        ("tt", 25.0, 1.2), ("ss", 125.0, 1.08), ("ff", -40.0, 1.32)
    ]
    assert bench.design_netlists[0].name == "l050-3s-ob.sp"
    assert bench.design_netlists[1].parts[-2:] == ("sampler", "sampler.sp")
    assert (bench.sweep["lo_s"], bench.sweep["hi_s"]) == (-100 * PS, 200 * PS)
    assert bench.trials >= 8
    assert bench.mismatch is None or bench.mismatch.draws >= 1


def test_the_jitter_bench_is_the_ring_s_own_calibration():
    bench = sa.load_bench(BENCH)
    noise = sa.load_jitter_bench(bench)
    assert noise.candidate is not None and noise.candidate.name == "l050-3s-ob"
    assert noise.candidate.design.resolve() == bench.design_netlists[0]
    assert [t.name for t in noise.tuples] == [t.name for t in bench.tuples]
    # A ring the jitter-energy bench does not list has no calibration.
    other = dataclasses.replace(bench, design_netlists=(
        bench.design_netlists[0].parent / "l050-3s-puw030.sp", *bench.design_netlists[1:]))
    assert sa.load_jitter_bench(other).candidate.name == "l050-3s-puw030"
    stranger = other.design_netlists[0].parent / "sro_ring.sp"
    with pytest.raises(sa.BenchError, match="no candidate"):
        sa.load_jitter_bench(dataclasses.replace(bench, design_netlists=(stranger, *bench.design_netlists[1:])))


def test_bad_configurations_are_refused(tmp_path):
    src = json.loads(BENCH.read_text())
    base = tmp_path / "sim" / "sampler-aperture" / "testbench"
    base.mkdir(parents=True)
    for rel in ("ring", "bare", "load", "static"):
        (base / f"{rel}.sp").write_text("* empty\n")
    (tmp_path / "design").mkdir()

    def write(raw):
        (base / "bench.json").write_text(json.dumps(raw))
        return base / "bench.json"

    with pytest.raises(sa.BenchError):
        sa.load_bench(write({**src, "sweeep": src["sweep"]}))
    with pytest.raises(sa.BenchError, match="jitter_bench"):
        sa.load_bench(write({k: v for k, v in src.items() if k != "jitter_bench"}))
    with pytest.raises(sa.BenchError):
        sa.load_bench(write({**src, "jitter": {"trials": 0}}))
    with pytest.raises(sa.BenchError):
        sa.load_bench(write({**src, "sweep": {**src["sweep"], "coarse_step_s": 15e-12}}))
    text = json.dumps(src).replace('"trials": 8', '"trials": 8, "trials": 4', 1)
    (base / "bench.json").write_text(text)
    with pytest.raises((sa.BenchError, ValueError)):
        sa.load_bench(base / "bench.json")


# ---------------------------------------------------------------------------
# decks
# ---------------------------------------------------------------------------


def test_ring_jobs_have_unique_ids_and_the_buffered_ring_s_start_line():
    bench = sa.load_bench(BENCH)
    for tup in bench.tuples:
        jobs = sa.ring_jobs(bench, tup)
        assert len({j.point.corner_id for j in jobs}) == len(jobs) == 5
        assert {j.kind for j in jobs} == {"bare", "ref", "static"}
    # Behind the output inverter ``out`` is outside the loop: the ring decks
    # force the first cell's output inside ``Xr``.
    for job in sa.ring_jobs(bench, bench.tuples[0]):
        if job.kind in ("bare", "ref"):
            assert job.tb.deck_lines == (".ic v(xr.n1)=0",)
        else:
            assert job.tb.deck_lines == ()


def test_every_composed_deck_defines_the_parameters_its_fragment_reads(tmp_path):
    bench = sa.load_bench(BENCH)
    noise = sa.load_jitter_bench(bench)
    tup = bench.tuples[0]
    hook = _hook(bench)
    pdk_ = _pdk(tmp_path)
    jobs = sa.ring_jobs(bench, tup)
    jobs.append(sa.load_job(bench, tup, 70 * PS, 96 * PS))
    jobs += sa.sweep_jobs(bench, tup, "up", 2.8e-9, sa.coarse_offsets(bench)[:3], "c")
    jobs += [sa.sense_job(bench, noise, tup, 4e-7, "a")]
    jobs += sa.noise_trial_jobs(bench, noise, tup, 4e-7, "bare", 1.85e-7, 2)
    jobs += sa.noise_trial_jobs(bench, noise, tup, 4e-7, "loaded", 1.81e-7, 2)
    for job in jobs:
        deck = runner.compose_deck(job.tb, pdk_, job.point, extra_subckts=hook, portable=True)
        assert ".subckt sampler d clk q vdd" in deck and ".subckt sro_ring out vdd" in deck
        assert ".param na=0.0" in deck or ".param na=4e-07" in deck
        if job.kind in ("bare", "ref", "sense", "noise-control", "noise-trial") and job.tb.netlist.name in ("ring.sp", "bare.sp"):
            assert "Xr out vdd sro_ring mm_ok={ring_mm} na={na} nt={nt}" in job.tb.captured_netlist().decode()
    text = runner.compose_deck(jobs[0].tb, pdk_, jobs[0].point, extra_subckts=hook, portable=True)
    assert ".ic v(xr.n1)=0" in text and '.include "frozen/bare.sp"' in text
    assert "na=0.0" in text  # noise-free by default
    # The sweep deck's clock pulse is placed by the offset; the parked reference's is not.
    sweep = runner.compose_deck(
        sa.sweep_jobs(bench, tup, "up", 2.8e-9, [-100 * PS], "c")[0].tb,
        pdk_, jobs[0].point, extra_subckts=hook, portable=True,
    )
    assert "pwl(0 0 {t_clk-t_half} 0" in sa.sweep_jobs(bench, tup, "up", 2.8e-9, [-100 * PS], "c")[0].tb.captured_netlist().decode()
    assert ".options interp" in sweep


def test_jitter_decks_differ_by_the_sampler_alone(tmp_path):
    bench = sa.load_bench(BENCH)
    noise = sa.load_jitter_bench(bench)
    tup = bench.tuples[0]
    pdk_ = _pdk(tmp_path)
    hook = _hook(bench)
    bare, loaded = (sa.noise_trial_jobs(bench, noise, tup, 4e-7, r, 1.85e-7, 2) for r in ("bare", "loaded"))
    assert [j.kind for j in bare] == ["noise-control", "noise-trial", "noise-trial"]
    assert [j.group for j in loaded] == ["loaded"] * 3
    assert bare[0].point.corner_id != loaded[0].point.corner_id
    assert {j.point.corner_id for j in bare + loaded} == {
        "tt-jctrl-bare_25c_1.20v", "tt-jtrial-bare_25c_1.20v_seed1", "tt-jtrial-bare_25c_1.20v_seed2",
        "tt-jctrl-loaded_25c_1.20v", "tt-jtrial-loaded_25c_1.20v_seed1", "tt-jtrial-loaded_25c_1.20v_seed2",
    }
    tb_bare = runner.compose_deck(bare[1].tb, pdk_, bare[1].point, extra_subckts=hook, portable=True)
    tb_loaded = runner.compose_deck(loaded[1].tb, pdk_, loaded[1].point, extra_subckts=hook, portable=True)
    frag_bare, frag_loaded = bare[1].tb.captured_netlist().decode(), loaded[1].tb.captured_netlist().decode()
    assert "Xs out clk q qvdd sampler" not in frag_bare and "Xs out clk q qvdd sampler" in frag_loaded
    assert ".ic v(xr.n1)=0" in tb_bare and ".ic v(xr.n1)=0" in tb_loaded
    # The sources are on in a trial, off in the control; the jitter-energy settings, not the sweep's.
    assert ".param na=4e-07" in tb_bare and "interp" not in tb_bare
    assert "tran 5e-13 1.85e-07 2e-08 1e-12" in tb_bare
    ctrl = runner.compose_deck(bare[0].tb, pdk_, bare[0].point, extra_subckts=hook, portable=True)
    assert ".param na=0.0" in ctrl
    sense = sa.sense_job(bench, noise, tup, 4e-7, "a")
    deck = runner.compose_deck(sense.tb, pdk_, sense.point, extra_subckts=hook, portable=True)
    assert "wrdata sense.txt i(v.xr.vsen1) i(v.xr.vsen2) i(v.xr.vsen3)" in deck
    with pytest.raises(sa.ApertureError):
        sa.noise_trial_jobs(bench, noise, tup, 4e-7, "sideways", 1e-7, 1)


def test_trial_length_and_amplitude_correction():
    bench = sa.load_bench(BENCH)
    noise = sa.load_jitter_bench(bench)
    # 20 ns skip + 250 periods of 658 ps, rounded up to 1 ns.
    assert sa.noise_tstop_s(noise, 658.26 * PS) == pytest.approx(185e-9)
    assert sa.noise_tstop_s(noise, 1170.5 * PS) == pytest.approx(313e-9)
    cal = {"amplitude_a": 4.0e-7, "target_density_a2_hz": 7.0e-25}
    exact = sa.corrected_amplitude(noise, cal, {"median_a2_hz": 7.0e-25})
    assert exact == pytest.approx(4.0e-7)
    # Delivered 4 % high: the amplitude comes down by 2 %.
    low = sa.corrected_amplitude(noise, cal, {"median_a2_hz": 7.28e-25})
    assert low == pytest.approx(4.0e-7 / math.sqrt(1.04), rel=1e-6)
    # Clipped to a factor 2 either way.
    assert sa.corrected_amplitude(noise, cal, {"median_a2_hz": 1e-20}) == pytest.approx(2.0e-7)
    assert sa.corrected_amplitude(noise, cal, {"median_a2_hz": 1e-30}) == pytest.approx(8.0e-7)


def _noise_wave(path: Path, period_s: float, jitter_s: float, seed: int, vdd: float, n: int = 300):
    """A ``wrdata wave.txt v(out)`` of a ring whose periods walk like a white
    jitter: rising edges at ``e_k``, periods ~ N(period, jitter), each
    falling edge half a period after its rising one; every edge is a linear
    ramp of 40 ps so a 50 % crossing interpolates onto the edge's time."""
    rng = random.Random(seed)
    rising, now = [], period_s
    for _ in range(n + 2):
        rising.append(now)
        now += rng.gauss(period_s, jitter_s)
    falling = [x + period_s / 2 for x in rising]
    step = period_s / 200
    ramp = 40 * PS

    def node(x):
        best, sign = None, 0
        for e in rising:
            if abs(x - e) <= ramp / 2:
                best, sign = e, 1
        for e in falling:
            if abs(x - e) <= ramp / 2:
                best, sign = e, -1
        if best is None:
            k = sum(1 for e in rising if x > e) - sum(1 for e in falling if x > e)
            return vdd if k % 2 else 0.0
        return vdd / 2 + sign * (x - best) / ramp * vdd

    t = [i * step for i in range(int(now / step))]
    v = [min(vdd, max(0.0, node(x))) for x in t]
    path.write_text("".join(f"{a:.9e} {b:.9e}\n" for a, b in zip(t, v)))
    return rising


def test_jitter_ring_result_reads_trials_like_the_jitter_energy_bench(tmp_path):
    bench = sa.load_bench(BENCH)
    noise = sa.load_jitter_bench(bench)
    tup = bench.tuples[0]
    corner = corners.CORNERS["tt"]
    outcomes = []
    for kind, seed, jit in (("noise-control", None, 1e-16), ("noise-trial", 1, 2e-12), ("noise-trial", 2, 2e-12)):
        d = tmp_path / f"{kind}{seed}"
        d.mkdir()
        _noise_wave(d / "wave.txt", 658 * PS, jit, seed or 0, VDD)
        point = corners.PvtPoint(corner, 25.0, 1.2, sample_seed=seed)
        outcomes.append(je.DeckOutcome(
            job=sa.DeckJob(kind, None, point, ("wave.txt",), tup, group="bare"),
            result=runner.PointResult(point=point, status="ok", measurements={
                "i_supply_a": 1.18e-5, "vout_max_v": 1.22, "vout_min_v": -0.01,
            }, log_path=d / "x.log"),
            files={"wave.txt": d / "wave.txt"},
        ))
    r = sa.jitter_ring_result(outcomes, tup, noise, "bare")
    assert r["sigma_1_s"]["n"] == 2 and r["sigma_1_s"]["mean"] > 1e-12
    assert r["control_sigma_1_s"] < 1e-14
    assert [c["name"] for c in r["checks"]] == [
        "jitter_noise_off_bare", "jitter_trials_distinct_bare",
        "jitter_oscillates_rail_to_rail_bare", "jitter_white_accumulation_bare",
    ]
    assert all(c["pass"] for c in r["checks"]), r["checks"]
    with pytest.raises(sa.ApertureError):
        sa.jitter_ring_result(outcomes[:1], tup, noise, "bare")


def test_jitter_result_states_both_rings_and_a_conservative_ratio(tmp_path):
    bench = sa.load_bench(BENCH)
    noise = sa.load_jitter_bench(bench)
    tup = bench.tuples[0]
    corner = corners.CORNERS["tt"]

    def outcomes(ring, jit):
        out = []
        for kind, seed, j in (("noise-control", None, 1e-16), ("noise-trial", 1, jit), ("noise-trial", 2, jit)):
            d = tmp_path / f"{ring}{kind}{seed}"
            d.mkdir()
            _noise_wave(d / "wave.txt", 658 * PS, j, seed or 0, VDD)
            point = corners.PvtPoint(corner, 25.0, 1.2, sample_seed=seed)
            out.append(je.DeckOutcome(
                job=sa.DeckJob(kind, None, point, ("wave.txt",), tup, group=ring),
                result=runner.PointResult(point=point, status="ok", measurements={
                    "i_supply_a": 1.18e-5, "vout_max_v": 1.22, "vout_min_v": -0.01}, log_path=d / "x.log"),
                files={"wave.txt": d / "wave.txt"},
            ))
        return out

    rings = {r: sa.jitter_ring_result(outcomes(r, j), tup, noise, r) for r, j in (("bare", 2e-12), ("loaded", 3e-12))}
    cal = {"target_density_a2_hz": 7e-25}
    before = after = {"by_node_a2_hz": [7e-25, 7.1e-25, 6.9e-25], "median_a2_hz": 7e-25}
    j = sa.jitter_result(bench, noise, tup, cal, before, after, 4e-7, {"bare": 1e-7, "loaded": 1e-7}, rings)
    assert j["sigma_1_ratio"] == pytest.approx(rings["loaded"]["sigma_1_s"]["mean"] / rings["bare"]["sigma_1_s"]["mean"])
    lo, hi = j["sigma_1_ratio_interval"]
    assert lo < j["sigma_1_ratio"] < hi
    assert {c["name"] for c in j["checks"]} >= {"jitter_calibration_reproduces_noise_band", "jitter_trials_distinct_across_rings"}
    assert all(c["pass"] for c in j["checks"]), [c for c in j["checks"] if not c["pass"]]


# ---------------------------------------------------------------------------
# the seed machinery the mismatch mode needs
# ---------------------------------------------------------------------------


def test_a_seeded_deck_states_its_seed_and_lists_its_draws(tmp_path):
    tb = tb_mod.Testbench(
        directory=tmp_path, name="t", manifest_bytes=b"{}", netlist=tmp_path / "t.sp",
        description="d", claim="c", netlist_provenance="schematic", analyses=("op",),
        measure={"m": "1"}, params={}, options=("reltol=1e-5",),
    )
    (tmp_path / "t.sp").write_text("* empty\n")
    point = corners.PvtPoint(corners.CORNERS["tt"], 25.0, 1.2)
    plain = runner.compose_deck(tb, _pdk(tmp_path), point)
    seeded = runner.compose_deck(tb, _pdk(tmp_path), point, seed=68001)
    assert ".options seed=" not in plain and "listing e" not in plain
    assert ".options seed=68001 seedinfo" in seeded and "listing e" in seeded
    assert seeded.index(".options seed=68001") < seeded.index(".options reltol")
    for bad in (0, -1, 2**31, True, 1.5, "68001"):
        with pytest.raises(ValueError):
            runner.compose_deck(tb, _pdk(tmp_path), point, seed=bad)
    tb2 = dataclasses.replace(tb, options=("seed=5",))
    with pytest.raises(ValueError, match="set a seed"):
        runner.compose_deck(tb2, _pdk(tmp_path), point, seed=68001)


def test_a_seeded_point_is_ok_only_with_the_acknowledgement_and_the_listing(tmp_path):
    tb = tb_mod.Testbench(
        directory=tmp_path, name="t", manifest_bytes=b"{}", netlist=tmp_path / "t.sp",
        description="d", claim="c", netlist_provenance="schematic", analyses=("op",),
        measure={"m": "1"}, params={}, options=(),
    )
    point = corners.PvtPoint(corners.CORNERS["tt"], 25.0, 1.2)
    refs = {"deck": "t.sp", "log": "t.log", "deck_path": tmp_path / "t.sp", "log_path": tmp_path / "t.log"}
    good = "Seed value for random number generator is set to 68001\n    1 : n.xs.xdn.nsg13_lv_nmos delvto=1e-3 factuo=1.1\n    2 : .model x\n    3 : .end\nm_m = 1.0\n"
    r = runner.grade_output(tb, point, good, 0, 0.1, refs, seed=68001)
    assert r.status == "ok" and r.seed == 68001 and r.draw_set_devices == 1
    assert r.as_dict()["seed"] == 68001 and r.as_dict()["draw_set_sha256"] == r.draw_set_sha256
    no_ack = runner.grade_output(tb, point, good.replace("68001", "68002"), 0, 0.1, refs, seed=68001)
    assert no_ack.status == "failed" and "did not acknowledge seed" in no_ack.message
    no_listing = runner.grade_output(tb, point, good.splitlines()[0] + "\nm_m = 1.0\n", 0, 0.1, refs, seed=68001)
    assert no_listing.status == "failed" and "no expanded deck" in no_listing.message
    unseeded = runner.grade_output(tb, point, "m_m = 1.0\n", 0, 0.1, refs)
    assert unseeded.status == "ok" and unseeded.seed is None and unseeded.draw_set == ()
    assert runner.draw_set_sha256(()) == "" and runner.seed_convention(68001).startswith("ngspice")


def test_the_fleet_stages_the_seed_with_the_deck(tmp_path):
    tb = tb_mod.Testbench(
        directory=tmp_path, name="t", manifest_bytes=b"{}", netlist=tmp_path / "t.sp",
        description="d", claim="c", netlist_provenance="schematic", analyses=("op",),
        measure={"m": "1"}, params={}, options=(),
    )
    (tmp_path / "t.sp").write_text("* empty\n")
    point = corners.PvtPoint(corners.CORNERS["tt"], 25.0, 1.2, sample_seed=68001)
    staged = runner.stage_point(tb, _pdk(tmp_path), point, tmp_path / "w", seed=68001)
    assert staged.seed == 68001 and staged.measure_names == ("m",)
    assert ".options seed=68001 seedinfo" in staged.deck_path.read_text()
    job = je.DeckJob("trial", tb, point, ("wave.txt",), je.Tuple("nominal", "tt", 25.0, 1.2, 1e-7))
    assert je.job_seed(job) is None
    assert je.job_seed(sa.DeckJob("ref", tb, point, ("wave.txt",), job.tup, seed=7)) == 7


def test_routing_and_a_sample_number_label_the_point_only():
    assert klt_request.route(1).backend == klt_request.LOCAL
    assert klt_request.route(2).backend == klt_request.BATCH
    point = corners.PvtPoint(corners.CORNERS["tt"], 25.0, 1.2, sample_seed=3)
    assert point.corner_id == "tt_25c_1.20v_seed3"
    with pytest.raises(sa.BenchError):
        sa.check_max_workers(klt_request.LOCAL, 2)
    sa.check_max_workers(klt_request.BATCH, 2)


def test_repeated_trials_at_one_point_are_not_duplicate_results():
    points = [corners.PvtPoint(corners.CORNERS["tt"], 25.0, 1.2, sample_seed=i) for i in (1, 2)]
    results = [runner.PointResult(point=p, status="ok") for p in points]
    assert report.reconcile_results(points, results)["complete"]
    assert not report.reconcile_results(points, [results[0], results[0]])["complete"]


def test_skip_jitter_is_only_for_a_run_that_records_nothing():
    with pytest.raises(sa.BenchError, match="--skip-jitter"):
        sa.run_bench(sa.SIM_DIR, None, skip_jitter=True, which=lambda n: None)
