"""Sampler-aperture bench, mismatch mode: the parts that need neither ngspice
nor the PDK (imported from sg13g2-trng ``sim/tests/test_sampler_mismatch.py``
at ``ef5495f``; the synthetic-campaign suite was not taken, see
``test_sampler_aperture.py``)."""

from __future__ import annotations

import math

import pytest

from sim.harness import corners, sampler_aperture as sa
from sim.harness import sampler_mismatch as mm

PS = 1e-12
TUP = sa.Tuple("nominal", "tt", 25.0, 1.2, 9e-9)


def test_the_mismatch_corner_renames_only_the_mos_section():
    c = mm.mm_corner(TUP)
    assert c.name == "tt_mismatch"
    assert c.sections == ("mos_tt_mismatch", "res_typ", "cap_typ")
    assert mm.repeat_corner(c).name == "tt_mismatch-r"


def test_ring_cards_match_a_ring_with_and_without_an_output_stage():
    inside = "n.xr.x1.xmn.nsg13_lv_nmos sg13_lv_nmos w=1.5e-07 l=1.5e-07 delvto=0.0 factuo=1.0"
    output_stage = "n.xr.xon.nsg13_lv_nmos sg13_lv_nmos w=1.5e-07 l=1.5e-07 delvto=0.0 factuo=1.0"
    sampler = "n.xs.xdn.nsg13_lv_nmos sg13_lv_nmos w=1.5e-07 l=1.5e-07 delvto=1e-3 factuo=1.1"
    other = "n.xr.x1.xmn.nsg13_lv_nmos x"
    cards = (inside, output_stage, sampler)
    assert mm.ring_cards(cards) == (inside, output_stage)
    assert mm.sampler_cards(cards) == (sampler,)
    assert mm.ring_at_nominal(cards) is True
    assert mm.ring_at_nominal((inside.replace("delvto=0.0", "delvto=2e-3"), sampler)) is False
    assert mm.ring_at_nominal((sampler,)) is None
    assert len(mm.draw_digest(cards)) == 64


def test_the_search_limit_is_set_on_each_side_of_the_sampler_delay():
    data, half = 3.0e-9, 207 * PS
    opposite = [data - half, data + half]
    wide = (-600 * PS, 600 * PS)
    clear = half - 30 * PS
    assert mm.search_limit_s(data, opposite, 30 * PS, wide) == pytest.approx((-clear, clear))
    # The latch closes 107 ps late: the range moves up, it does not shrink, so
    # a window beyond the old symmetric limit (clear - delay) is admissible.
    delay = 107 * PS
    lo, hi = mm.search_limit_s(data, opposite, 30 * PS, wide, sampler_delay_s=delay)
    assert (lo, hi) == pytest.approx((delay - clear, delay + clear))
    window = (105.94 * PS, delay)
    assert window[0] > clear - delay
    mm.require_control_window("x", window, (lo, hi), 1 * PS)
    # Unequal neighbours: each side follows its own edge.
    uneven = [data - 300 * PS, data + 200 * PS]
    assert mm.search_limit_s(data, uneven, 30 * PS, wide, sampler_delay_s=delay) == pytest.approx(
        (delay - 170 * PS, delay + 270 * PS)
    )
    # The export window bounds each side separately.
    assert mm.search_limit_s(data, opposite, 30 * PS, (-50 * PS, 600 * PS), delay) == pytest.approx(
        (-50 * PS, delay + clear)
    )
    assert mm.search_limit_s(data, opposite, 30 * PS, (-600 * PS, 100 * PS), delay) == pytest.approx(
        (delay - clear, 100 * PS)
    )
    with pytest.raises(sa.ApertureError):
        mm.search_limit_s(data, [data - half], 30 * PS, wide)


def test_probes_past_either_neighbouring_clearance_are_excluded():
    data, delay, slew = 3.0e-9, 107 * PS, 30 * PS
    lo, hi = mm.search_limit_s(
        data, [data - 300 * PS, data + 200 * PS], slew, (-600 * PS, 600 * PS), sampler_delay_s=delay
    )
    for new_bit, captured in ((1, 0), (1, 1)):  # all old, then all new
        search = mm.WindowSearch(
            new_bit=new_bit, control_lo_s=106 * PS, control_hi_s=delay, prior_s=40 * PS,
            coarse_step_s=10 * PS, search_step_s=1 * PS, limit_lo_s=lo, limit_hi_s=hi,
        )
        while not search.done:
            for off in search.next_offsets():
                assert lo - 1e-15 <= off <= hi + 1e-15
                search.add(sa.Point(off, captured, 100 * PS, off))
        assert search.at_limit
        # The latch time (data - offset + delay) stays a slew inside both edges.
        for off in search.probes:
            assert data - 300 * PS + slew - 1e-15 <= data - off + delay <= data + 200 * PS - slew + 1e-15


@pytest.mark.parametrize("limit", [(-80 * PS, 81 * PS), (106 * PS, 300 * PS), (-80 * PS, 107 * PS)])
def test_a_limit_leaving_out_the_control_window_is_refused(limit):
    with pytest.raises(sa.ApertureError, match="excludes the control"):
        mm.require_control_window("nominal up", (106 * PS, 107 * PS), limit, 1 * PS)


def test_coarse_search_grid_brackets_the_control_window():
    offs = mm.coarse_search_offsets(20 * PS, 60 * PS, 40 * PS, 10 * PS, 1 * PS)
    assert offs[0] == -20 * PS and offs[-1] == 100 * PS and offs[1] - offs[0] == 10 * PS
    assert 20 * PS in offs and 60 * PS in offs


def test_within_step_spread_and_round_cap():
    assert mm.within_step(5 * PS, 5.9 * PS, 1 * PS) and not mm.within_step(5 * PS, 7 * PS, 1 * PS)
    s = mm.spread([1.0, 2.0, 3.0])
    assert s["min"] == 1.0 and s["max"] == 3.0 and s["median"] == 2.0
    assert mm.search_round_cap(10 * PS, 1 * PS) >= 4


def test_normal_fit_of_a_known_sample():
    rng = __import__("random").Random(4)
    values = [rng.gauss(50e-12, 5e-12) for _ in range(40)]
    f = mm.normal_fit(values)
    assert f["n"] == 40 and abs(f["mean"] - 50e-12) < 3e-12 and abs(f["sigma"] - 5e-12) < 2e-12


def test_the_trimmed_seed_log_keeps_the_draws():
    text = "\n".join(
        ["Seed value for random number generator is set to 68001", "    1 : .model x", "    2 : n.xs.xdn.nsg13_lv_nmos delvto=1e-3 factuo=1.1",
         "Warning: output of command 'listing' will be truncated", "m_x = 1"]
    )
    kept = mm.trim_seed_log(text)
    assert ".model x" not in kept and "truncated" not in kept
    assert "set to 68001" in kept and "delvto=1e-3" in kept and "m_x = 1" in kept
    assert "1 per-instance .model cards" in kept
