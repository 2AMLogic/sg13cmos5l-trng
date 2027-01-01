"""Sampler-aperture bench: the custom sampler cell's paired setup/hold aperture.

BLOCK-SPECIFIC runner on top of the generic core.  Imported from
``2AMLogic/sg13g2-trng`` ``sim/harness/sampler_aperture.py`` at
``ef5495feb9416ab2bfa5562f9a6094fd8bbd57d1`` and bound to this repo's PDK pin
(issue #4). The offset sweep is checked against half the ring's period and
a fourth phase measures the ring's period jitter with the sampler attached.
Both modes support ``--resume WORKSPACE`` for interrupted fleet runs.
It characterizes and accepts nothing: no spec row is checked and no row is
claimed met.  Per fixed PVT tuple it

1. **runs the ring**: the starved ring ``bench.json`` names alone and with the
   candidate sampler (``design/sampler/sampler.sp``) attached, noise-free
   and with the clock parked, for the loaded period ``T_0``, the loaded
   output slews, the power the cell draws while its master tracks the ring,
   the cell's data-pin load and its leakage.  The loaded run is also the
   reference deck: the same ring and cell without a sampling edge.
2. **sweeps the data-to-clock offset**: the real ring drives the cell; the
   clock pin gets sg13g2-trng's external boundary (rail to rail, 10-90 % slew
   1 ns) with one rising edge whose 50 % crossing is ``t_clk``.  The offset
   ``t_data - t_clk`` (the 50 % crossing of one ring edge against the clock
   pin's) is swept at a coarse step, then at a fine step inside the two
   intervals that bracket the window, for a rising and for a falling data
   edge.  Every point yields ``captured_bit`` and ``clk_to_q`` on the cell's
   slave storage node: the time after ``t_clk`` at which the node has
   entered and stays within :data:`VALID_BAND` of its final rail.
3. **extracts the window**: a point is *clean* when the captured bit is the
   new data (setup side) or the old data (hold side) and its clock-to-Q is
   at most :data:`CLK_TO_Q_DEGRADATION` times the sweep's nominal clock-to-Q
   (the median clock-to-Q of the setup plateau, :data:`PLATEAU_TOLERANCE`).
   The loaded Q pin must also toggle to the new rail or stay in the old
   rail's band. The resolution window lies between the last clean capture
   and the first clean hold, with no unresolved points on either plateau.
   Its width is ``A_s`` for that data direction, and the union
   of the rising- and falling-data windows is the aperture a ring output
   (which carries both edge directions) presents.  A tuple whose window the
   sweep does not bracket is recorded as not resolved, never as zero.
4. **measures the jitter load**: the ring alone and with the sampler
   attached, each with the jitter-energy bench's calibrated noise sources
   on (``trials`` fresh runs, and a noise-off control), for the period
   jitter ``sigma_1`` of each, so the change the sampler's load makes to
   the ring's period and jitter is measured, not argued.  The sources sit
   on the ring's own nodes and are calibrated against the delay cell, so
   the same amplitude drives both decks of a tuple.

Every deck is composed by the core (``runner.compose_deck``) with the design
netlists inlined through the ``extra_subckts`` hook and stimulus staged
under ``frozen/``. By default a multi-deck phase goes to the batch fleet
as one ``klt sim`` request; ``--backend local`` runs ngspice on this host.
``--max-workers N`` stages a worker limit on every klt request, the fleet's
included.  A fleet worker given no limit runs one ``ngspice`` per physical
core, and in that pool this bench's ring decks ran tens of times slower
each than two-wide (sg13g2-trng record 20261224-221853-2f74c8c: at most
14 s per deck), into the per-deck timeout; so a fleet run states its limit.
``--capacity-wait-s N`` is how long each fleet launch waits out a capacity
refusal before the run fails (``klt_request``'s 600 s default). The record
is append-only under ``sim/sampler-aperture/records/`` with its bundle
under ``corners/<id>/``.
The run itself, from the resolved toolchain to the written record, is
``jitter_energy.BenchRun``, which the jitter-energy bench runs on too.

``--mismatch`` (sg13g2-trng issue #68) is the bench's second mode: seeded
local-mismatch draws of the sampler's devices, each searched for its window
by bracketing (:mod:`sim.harness.sampler_mismatch`).  It shares this module's
decks, waveform readers and resolution criterion; ``MismatchConfig``
(``bench.json``'s ``mismatch`` section) is its configuration, and its record
states the number of draws and how many searches reached the limit.  This
repo's ``bench.json`` has no such section yet, so the mode refuses to run; it
lands with the nominal record that gives it its control windows.

Noise-free transient SPICE has no thermal noise to widen a metastable
window: the window measured here is the cell's geometric one (the data
path's delay difference between a rising and a falling data edge, and the
clock phases' hand-over), a lower bound on the physical aperture.  The
record says so.

ngspice-47 facts the bench relies on (measured 2026-12-19): ``wrdata`` writes
a scale column before every vector; ``.options interp`` writes the solution
on the ``tran`` step grid, so an exported waveform is 2 ps samples whatever
the solver stepped; a node's last sample is ``v(n)[length(v(n))-1]`` (the
``$`` index does not parse); a ``.ic`` may name a subcircuit's internal node
and take ``{parameter}`` expressions, which is how the slave latch is
started holding the old bit.
"""

from __future__ import annotations

import hashlib
import json
import math
import re
import shutil
import statistics
import sys
from dataclasses import dataclass, field, replace
from pathlib import Path

from . import corners, jitter, jitter_energy, klt_request, ring_start, runner, sampler_session
from . import entropy as entropy_mod
from . import pdk as pdk_mod
from . import testbench as testbench_mod
from .evidence import BaseExtensions
from .jitter_energy import (
    BenchError,
    BenchRun,
    DeckOutcome,
    _ANY,
    _corner,
    _exact,
    _int,
    _number,
    cli_main,
    design_hook as design_hook,
    phase_lines,
    read_wrdata_real,
    run_decks,
)
from .strict_json import no_duplicate_keys

SIM_DIR = pdk_mod.SIM_DIR
EXPERIMENT = "sampler-aperture"
BENCH_FILENAME = "bench.json"
EXIT_OK, EXIT_FAIL, EXIT_USAGE, EXIT_DRIFT = 0, 1, 2, 3
DEFAULT_TIMEOUT_S = 900

#: The data edge directions: ``up`` = the ring node rises, ``down`` = it falls.
DIRECTIONS = ("up", "down")
NEW_BIT = {"up": 1, "down": 0}

#: A node is at a rail when it lies within this fraction of VDD of it.
VALID_BAND = 0.10
#: Resolution criterion (the record echoes it): a capture is resolved only
#: when its clock-to-Q is at most this multiple of the sweep's nominal
#: clock-to-Q.  The nominal is the median clock-to-Q of the setup plateau:
#: the new-value captures in the lowest quarter of the sweep that lie within
#: :data:`PLATEAU_TOLERANCE` of the fastest of them, so a slow capture does
#: not drag it up.  Anything slower than the limit, including a node that
#: never reaches a rail inside the observation window, is inside the
#: resolution window.
CLK_TO_Q_DEGRADATION = 2.0
PLATEAU_TOLERANCE = 1.25
#: sg13g2-trng spec/target-spec.md, "The sizing law", constraint 2 (carried
#: into this repo's draft target specification, issue #1):
#: ``T_0 >= 2*A_s*margin``.
SIZING_MARGIN = 1.5
#: This repo's draft target specification, RAW-TAP: the lowest sample clock,
#: for the per-sample energy figure.
FS_MIN_HZ = 8.0e6
#: sg13g2-trng spec/target-spec.md, "Loads": every output is loaded with 50 fF.
LOAD_F = 50e-15
#: The offset sweep must stay inside half the ring's period (issue #4): past
#: that, the sampling edge is nearer another edge of the same kind than the
#: one swept, and the offset names the wrong data edge.  A tuple whose sweep
#: range leaves ``+/- T_0 / 2`` fails this check.
HALF_PERIOD_RULE = "sweep_inside_half_period"
#: How the jitter phase rounds its trial length (ns), as the jitter-energy
#: bench does.
_TRIAL_GRID_S = 1e-9
#: How far an exported sweep waveform may fall short of the window it was
#: asked for at either end and still be read: ``.options interp`` writes its
#: first sample up to one step after the start and its last up to one step
#: before the stop, and the ``tran`` card's start and stop are written with
#: six significant digits, so a start near 10 ns lands up to 5 fs early or
#: late.  Nothing the readers use sits within 10 ps of either end (the clock
#: pin crosses 700 ps after the start; the observation runs 3 ns).
EXPORT_SLACK_S = 1e-11

WAVE_FILE = "wave.txt"
BARE_VECTORS = ("v(out)",)
RING_VECTORS = ("v(out)", "v(xs.sa)", "v(q)", "i(vvq)")
SWEEP_VECTORS = ("v(out)", "v(clk)", "v(xs.c0)", "v(xs.sa)", "v(q)", "i(vvq)")
LOAD_VECTORS = ("v(d)", "i(vd)", "v(xs.di)", "v(xs.sa)")
STATIC_VECTORS = ("i(vvq)", "v(q)", "v(xs.sa)")

DESCRIPTION = (
    "sampler-aperture characterization deck (issue #4): a measured value with "
    "provenance, not a spec check"
)
SUBSET_REASON = (
    "the three fixed tuples of issue #3 (typical; slow, 125 C, 1.08 V; fast, "
    "-40 C, 1.32 V) are the scope of issue #4; the full PVT grid, the sampler "
    "local-mismatch Monte Carlo of a ratified CORNERS row, the ring count N and "
    "any entropy or rate claim are out of scope"
)
CLAIM = (
    "CHARACTERIZATION: paired setup and hold, resolution window, energy, loaded "
    "ring period and loaded ring jitter of the candidate sampler cell at three "
    "fixed tuples; no spec row is accepted or claimed"
)
STATISTICAL_CONVENTION = (
    "noise-free transient for the ring, load and sweep decks: no trnoise source, "
    "no mismatch section; every such deck is deterministic, and the fine pass "
    "simulates only offsets the coarse pass did not. The jitter decks follow "
    "sim/harness/jitter_energy.py: one calibrated trnoise source per ring node, "
    "no seed exists for trnoise, every trial is a fresh ngspice process"
)
APERTURE_NOISE_NOTE = (
    "A noise-free transient has no thermal noise to widen a metastable window: the "
    "window measured here is the cell's geometric resolution window (the data path's "
    "delay difference between a rising and a falling data edge, and the clock "
    "phases' hand-over), a lower bound on the physical aperture."
)
NOISE_NOTE = (
    APERTURE_NOISE_NOTE + " The starved ring's "
    "own jitter at these tuples is in sim/jitter-energy/records/; the jitter phase "
    "below measures it again, bare and with the sampler attached, on this record's "
    "own decks."
)
CRITERION = (
    f"a capture is resolved when the slave storage node has entered and stays within "
    f"{VALID_BAND:g} of VDD of its final rail and its clock-to-Q (time from the clock "
    f"pin's 50 % crossing to that entry) is at most {CLK_TO_Q_DEGRADATION:g} x the "
    "sweep's nominal clock-to-Q (the median clock-to-Q of the setup plateau: the "
    "new-value captures in the lowest quarter of the sweep within "
    f"{PLATEAU_TOLERANCE:g} x of the fastest). The loaded Q pin must toggle from the "
    "old rail to the new rail or remain in the old rail's band throughout the hold. "
    "Every point that fails these criteria must lie inside the window "
    "(sim.harness.sampler_aperture: VALID_BAND, CLK_TO_Q_DEGRADATION, "
    "PLATEAU_TOLERANCE)"
)


class ApertureError(ValueError):
    """A sweep or a waveform that cannot yield a resolution window."""


# --------------------------------------------------------------------------
# waveforms (pure)
# --------------------------------------------------------------------------


def _columns(path, names) -> tuple[list[float], dict[str, list[float]]]:
    rows = read_wrdata_real(path, len(names))
    return [r[0] for r in rows], {n: [r[i + 1] for r in rows] for i, n in enumerate(names)}


def _crossings(time_s, values, threshold_v, edge: str) -> list[float]:
    return entropy_mod.crossing_times(time_s, values, threshold_v, edge=edge)


def transition_slews(
    time_s, values, vdd: float, *, rising: bool, lo: float = 0.1, hi: float = 0.9
) -> list[float]:
    """Duration of every transition between the ``lo`` and ``hi`` levels of VDD.

    Each crossing of the first level is paired with the next crossing of
    the second, so a waveform that bounces around a level still yields one
    duration per transition.
    """
    edge = "rising" if rising else "falling"
    a = _crossings(time_s, values, (lo if rising else hi) * vdd, edge)
    b = _crossings(time_s, values, (hi if rising else lo) * vdd, edge)
    out, j = [], 0
    for x in a:
        while j < len(b) and b[j] <= x:
            j += 1
        if j == len(b):
            break
        out.append(b[j] - x)
    return out


def settle_time(time_s, values, rail_v: float, band_v: float, t0_s: float) -> float:
    """Delay from ``t0_s`` after which ``values`` stays inside ``band_v`` of
    ``rail_v``: the last entry into the band, linearly interpolated; 0.0 when
    the waveform never leaves the band after ``t0_s``."""
    last_out = None
    for i, t in enumerate(time_s):
        if t >= t0_s and abs(values[i] - rail_v) > band_v:
            last_out = i
    if last_out is None:
        return 0.0
    i = last_out
    if i + 1 >= len(time_s):
        return time_s[i] - t0_s
    v0, v1 = values[i] - rail_v, values[i + 1] - rail_v
    edge = band_v if v0 > 0 else -band_v
    return time_s[i] + (edge - v0) / (v1 - v0) * (time_s[i + 1] - time_s[i]) - t0_s


def rail_bit(value_v: float, vdd: float, band: float = VALID_BAND) -> int | None:
    """1 near VDD, 0 near ground, None when the node sits between the rails."""
    if value_v >= (1.0 - band) * vdd:
        return 1
    if value_v <= band * vdd:
        return 0
    return None


def window_integral(time_s, values, start_s: float, stop_s: float) -> float:
    """Trapezoid integral of ``values`` over ``[start_s, stop_s]``, the two
    ends interpolated linearly onto the sample grid."""
    tol = 1e-15  # float noise at the window's ends, far below the 2 ps sample grid
    if not time_s or start_s < time_s[0] - tol or stop_s > time_s[-1] + tol:
        raise ApertureError(
            f"the integration window [{start_s:g}, {stop_s:g}] s leaves the waveform "
            f"[{time_s[0] if time_s else 0:g}, {time_s[-1] if time_s else 0:g}] s"
        )
    if stop_s <= start_s:
        return 0.0

    def at(t: float) -> float:
        for i in range(len(time_s) - 1):
            if time_s[i] <= t <= time_s[i + 1]:
                span = time_s[i + 1] - time_s[i]
                if span == 0:
                    return values[i]
                return values[i] + (values[i + 1] - values[i]) * (t - time_s[i]) / span
        return values[-1]

    ts, vs = [start_s, stop_s], [at(start_s), at(stop_s)]
    for t, v in zip(time_s, values):
        if start_s < t < stop_s:
            ts.insert(len(ts) - 1, t)
            vs.insert(len(vs) - 1, v)
    return math.fsum((vs[i] + vs[i + 1]) * 0.5 * (ts[i + 1] - ts[i]) for i in range(len(ts) - 1))


def ring_summary(
    time_s, out_v, vdd: float, periods: int, *, complete_swing: bool = True
) -> dict:
    """Period, edge times, swing and output slews of a free-running ring.

    ``t0_s`` is the mean of the last ``periods`` rising-to-rising periods;
    the slews are the medians of the last ``periods`` 10-90 % transitions.
    An output that does not run from 10 % to 90 % of VDD on every one of
    those transitions has no slew to state: that is an error by default (a
    deck driven at the loaded edge rates needs one), and with
    ``complete_swing`` off the slews are ``None`` and the swing is left to
    the caller to grade.
    """
    if periods < 1:
        raise ApertureError("periods must be at least 1")
    rising = _crossings(time_s, out_v, vdd / 2, "rising")
    if len(rising) < periods + 2:
        raise ApertureError(
            f"need at least {periods + 2} rising edges for {periods} periods, found {len(rising)}"
        )
    falling = _crossings(time_s, out_v, vdd / 2, "falling")
    rises = transition_slews(time_s, out_v, vdd, rising=True)
    falls = transition_slews(time_s, out_v, vdd, rising=False)
    complete = len(rises) >= periods and len(falls) >= periods
    if not complete and complete_swing:
        raise ApertureError("the ring output does not reach both 10 % and 90 % of VDD")
    tail = [b - a for a, b in zip(rising, rising[1:])][-periods:]
    return {
        "t0_s": statistics.fmean(tail),
        "t0_min_s": min(tail),
        "t0_max_s": max(tail),
        "rise_slew_s": statistics.median(rises[-periods:]) if len(rises) >= periods else None,
        "fall_slew_s": statistics.median(falls[-periods:]) if len(falls) >= periods else None,
        "rising_edges_s": rising,
        "falling_edges_s": falling,
        "out_min_v": min(out_v),
        "out_max_v": max(out_v),
        "n_edges": len(rising),
    }


def sample_point(
    time_s, out_v, clk_v, sa_v, q_v, vdd: float, *, direction: str, t_data_s: float,
    max_edge_shift_s: float | None = None,
) -> dict:
    """What one sampling edge did, as :class:`Point` fields.

    ``t_data_s`` is the nominal time of the data edge of interest; the
    measured edge is the 50 % crossing of the right kind nearest to it, so a
    fast ring, whose previous edge also falls inside the export window,
    cannot be misread. When ``max_edge_shift_s`` is supplied the measured
    crossing must also be within that distance of the reference. ``clk_to_q_s`` is :func:`settle_time` on the slave
    storage node from the clock pin's rising 50 % crossing; a node that
    ends between the rails captures no bit and has no clock-to-Q.
    For an internal hold, report the maximum deviation from the old rail
    at both nodes. For a toggle, require a Q crossing and a valid final rail.
    """
    new = NEW_BIT[direction]
    rising = direction == "up"
    tc = _crossings(time_s, clk_v, vdd / 2, "rising")
    if not tc:
        raise ApertureError("no rising clock-pin crossing in the waveform")
    tc = tc[0]
    data = _crossings(time_s, out_v, vdd / 2, "rising" if rising else "falling")
    if not data:
        raise ApertureError("no data edge of the swept kind in the waveform")
    t_data = min(data, key=lambda t: abs(t - t_data_s))
    if max_edge_shift_s is not None and abs(t_data - t_data_s) > max_edge_shift_s:
        raise ApertureError(
            f"nearest {direction} crossing at {_ps(t_data)} differs from the reference "
            f"at {_ps(t_data_s)} by more than {_ps(max_edge_shift_s)}"
        )
    bit = rail_bit(sa_v[-1], vdd)
    out = {
        "offset_s": t_data - tc,
        "captured_bit": bit,
        "clk_to_q_s": None,
        "q_delay_s": None,
        "disturbance_v": None,
        "q_disturbance_v": None,
        "q_valid": False,
        "q_final_v": q_v[-1],
        "t_clk_s": tc,
        "t_data_s": t_data,
    }
    if bit is None:
        return out
    rail = vdd if bit == 1 else 0.0
    band_v = VALID_BAND * vdd
    out["clk_to_q_s"] = settle_time(time_s, sa_v, rail, band_v, tc)
    if bit == 1 - new:
        out["disturbance_v"] = max(
            (abs(v - rail) for t, v in zip(time_s, sa_v) if t >= tc), default=0.0
        )
        out["q_disturbance_v"] = max(abs(v - rail) for v in q_v)
        out["q_valid"] = out["q_disturbance_v"] <= band_v
    else:
        q_edge = "rising" if bit == 1 else "falling"
        tq = _crossings(time_s, q_v, vdd / 2, q_edge)
        if tq:
            out["q_delay_s"] = tq[0] - tc
            out["q_valid"] = (
                abs(q_v[0] - (1 - bit) * vdd) <= band_v and abs(q_v[-1] - rail) <= band_v
            )
    return out


def load_geometry(rise_slew_s: float, fall_slew_s: float, settle_s: float, pad_s: float) -> dict:
    """The data-pin load deck's timeline: two up-down cycles of a linear
    ramp with the loaded ring node's measured 10-90 % slews (80 % of the
    swing in that time), each level held 1 ns, and the charge integration
    window of each transition.  The deck runs ``pad_s`` past the last window
    so the exported waveform covers it."""
    rise, fall = rise_slew_s / 0.8, fall_slew_s / 0.8
    t_a = 1.0e-9
    t_b = t_a + rise + 1.0e-9
    t_per = (t_b + fall - t_a) + 1.0e-9
    return {
        "params": {
            "t_a": t_a,
            "t_rise": rise,
            "t_b": t_b,
            "t_fall": fall,
            "t_per": t_per,
            "t_stop": t_b + t_per + fall + settle_s + pad_s,
        },
        "windows": [
            (t_a, t_a + rise + settle_s, "up"),
            (t_b, t_b + fall + settle_s, "down"),
            (t_a + t_per, t_a + t_per + rise + settle_s, "up"),
            (t_b + t_per, t_b + t_per + fall + settle_s, "down"),
        ],
    }


def data_pin_charge(time_s, d_v, i_source, vdd: float, windows) -> dict:
    """Charge the data source delivers per full-swing transition.

    ``windows`` are ``(start, stop, kind)`` intervals around each transition
    of ``d``; ``i_source`` is the current through the driving voltage source
    (positive from the pin into the source), so the charge delivered to the
    pin is minus its integral.  Returns the mean charge per rising and per
    falling transition and the equivalent capacitances ``Q / VDD``.
    """
    up, down = [], []
    for start, stop, kind in windows:
        q = -window_integral(time_s, i_source, start, stop)
        (up if kind == "up" else down).append(q)
    if not up or not down:
        raise ApertureError("need at least one rising and one falling transition")
    q_up, q_down = statistics.fmean(up), -statistics.fmean(down)
    return {
        "q_up_c": q_up,
        "q_down_c": q_down,
        "c_up_f": q_up / vdd,
        "c_down_f": q_down / vdd,
        "n_up": len(up),
        "n_down": len(down),
    }


# --------------------------------------------------------------------------
# the sweep and its window (pure)
# --------------------------------------------------------------------------


@dataclass
class Point:
    """One simulated data-to-clock offset and what the sampler did with it."""

    offset_s: float
    captured_bit: int | None
    clk_to_q_s: float | None
    nominal_offset_s: float = 0.0
    q_delay_s: float | None = None
    disturbance_v: float | None = None
    energy_sample_j: float | None = None
    t_data_s: float | None = None
    corner_id: str = ""
    # Pure extractor inputs can be prequalified; waveform inputs carry Q evidence.
    q_valid: bool = True
    q_final_v: float | None = None
    q_disturbance_v: float | None = None
    #: ``"new"`` or ``"old"`` once :func:`classify` has judged it clean, else None.
    clean: str | None = field(default=None, compare=False, repr=False)

    def as_dict(self) -> dict:
        return {
            "nominal_offset_s": self.nominal_offset_s,
            "offset_s": self.offset_s,
            "captured_bit": self.captured_bit,
            "clk_to_q_s": self.clk_to_q_s,
            "clean": self.clean,
            "q_delay_s": self.q_delay_s,
            "disturbance_v": self.disturbance_v,
            "q_valid": self.q_valid,
            "q_final_v": self.q_final_v,
            "q_disturbance_v": self.q_disturbance_v,
            "energy_sample_j": self.energy_sample_j,
            "t_data_s": self.t_data_s,
            "corner_id": self.corner_id,
        }


def classify(points, new_bit: int) -> dict:
    """Sort the sweep, find its nominal clock-to-Q and judge every point.

    Returns the sorted points (each with ``clean`` set to ``"new"``, ``"old"``
    or ``None``), the nominal clock-to-Q and the resolution limit.  The
    nominal is the median clock-to-Q of the setup plateau: of the new-value
    captures in the lowest quarter of the swept offsets, those within
    :data:`PLATEAU_TOLERANCE` of the fastest, so a slow capture inside a
    window that reaches into that quarter cannot drag the limit up with it.
    """
    pts = sorted(points, key=lambda p: p.offset_s)
    if len(pts) < 3:
        raise ApertureError(f"a sweep needs at least three offsets, got {len(pts)}")
    for a, b in zip(pts, pts[1:]):
        if not (math.isfinite(a.offset_s) and math.isfinite(b.offset_s)):
            raise ApertureError("offsets must be finite")
        if b.offset_s <= a.offset_s:
            raise ApertureError(
                f"offsets must be strictly increasing: {b.offset_s!r} follows {a.offset_s!r}"
            )
    for p in pts:
        if p.captured_bit not in (None, 0, 1):
            raise ApertureError(f"captured bit must be 0, 1 or None, got {p.captured_bit!r}")
        if p.captured_bit is not None and (
            p.clk_to_q_s is None or not math.isfinite(p.clk_to_q_s) or p.clk_to_q_s < 0
        ):
            raise ApertureError(
                f"a resolved point (offset {p.offset_s!r} s) must carry a finite, "
                "non-negative clock-to-Q"
            )
    lo, hi = pts[0].offset_s, pts[-1].offset_s
    quarter = lo + 0.25 * (hi - lo)
    captures = [
        p.clk_to_q_s for p in pts if p.q_valid and p.captured_bit == new_bit and p.offset_s <= quarter
    ]
    if not captures:
        raise ApertureError(
            "no capture of the new value verified at Q on the setup plateau "
            "(the lowest quarter of the sweep)"
        )
    plateau = [x for x in captures if x <= PLATEAU_TOLERANCE * min(captures)]
    nominal = statistics.median(plateau)
    limit = CLK_TO_Q_DEGRADATION * nominal
    for p in pts:
        if p.q_valid and p.captured_bit is not None and p.clk_to_q_s <= limit:
            p.clean = "new" if p.captured_bit == new_bit else "old"
        else:
            p.clean = None
    return {"points": pts, "nominal_clk_to_q_s": nominal, "clk_to_q_limit_s": limit}


def extract_aperture(points, new_bit: int) -> dict:
    """The resolution window of one data direction from its sweep.

    The window lies between the last clean capture of the new value and
    the first clean hold of the old one.  ``aperture_s`` is their distance,
    an upper bound on the true width: the setup boundary falls between the
    last clean capture and the next offset, the hold boundary between the
    offset before the first clean hold and the first clean hold.
    ``aperture_inner_s`` is the matching lower bound.  Refuses a sweep that
    does not bracket the window (its lowest offset must be a clean capture
    and its highest a clean hold), that resolves neither side, or whose
    clean captures and clean holds interleave or have unresolved gaps.
    """
    c = classify(points, new_bit)
    pts = c["points"]
    new_idx = [i for i, p in enumerate(pts) if p.clean == "new"]
    old_idx = [i for i, p in enumerate(pts) if p.clean == "old"]
    if not new_idx:
        raise ApertureError(
            "non-resolving sweep: no offset captures the new value within the "
            "resolution limit"
        )
    if not old_idx:
        raise ApertureError(
            "non-resolving sweep: no offset holds the old value within the resolution limit"
        )
    if pts[0].clean != "new":
        raise ApertureError(
            "window not bracketed below: the lowest offset "
            f"{pts[0].offset_s!r} s is not a clean capture of the new value (captured "
            f"{pts[0].captured_bit!r}, Q valid {pts[0].q_valid}, "
            f"clock-to-Q {pts[0].clk_to_q_s!r} s)"
        )
    if pts[-1].clean != "old":
        raise ApertureError(
            "window not bracketed above: the highest offset "
            f"{pts[-1].offset_s!r} s is not a clean hold of the old value (captured "
            f"{pts[-1].captured_bit!r}, Q valid {pts[-1].q_valid}, "
            f"clock-to-Q {pts[-1].clk_to_q_s!r} s)"
        )
    i_su, i_ho = max(new_idx), min(old_idx)
    if i_su >= i_ho:
        raise ApertureError(
            "non-resolving sweep: a clean capture of the new value at "
            f"{pts[i_su].offset_s!r} s lies at or beyond the first clean hold at "
            f"{pts[i_ho].offset_s!r} s"
        )
    for plateau, expected in ((pts[:i_su], "new"), (pts[i_ho + 1 :], "old")):
        for p in plateau:
            if p.clean != expected:
                raise ApertureError(
                    f"non-resolving sweep: unresolved offset {p.offset_s!r} s "
                    f"on the clean {'capture' if expected == 'new' else 'hold'} plateau "
                    f"(captured {p.captured_bit!r}, Q valid {p.q_valid}, "
                    f"clock-to-Q {p.clk_to_q_s!r} s)"
                )
    inside = pts[i_su + 1 : i_ho]
    quarter = pts[0].offset_s + 0.25 * (pts[-1].offset_s - pts[0].offset_s)
    plateau = [p.clk_to_q_s for p in pts if p.clean == "new" and p.offset_s <= quarter]
    return {
        "last_clean_capture_offset_s": pts[i_su].offset_s,
        "first_clean_hold_offset_s": pts[i_ho].offset_s,
        "capture_bracket_s": [pts[i_su].offset_s, pts[i_su + 1].offset_s],
        "hold_bracket_s": [pts[i_ho - 1].offset_s, pts[i_ho].offset_s],
        "capture_bracket_nominal_s": [pts[i_su].nominal_offset_s, pts[i_su + 1].nominal_offset_s],
        "hold_bracket_nominal_s": [pts[i_ho - 1].nominal_offset_s, pts[i_ho].nominal_offset_s],
        "aperture_s": pts[i_ho].offset_s - pts[i_su].offset_s,
        "aperture_inner_s": max(0.0, pts[i_ho - 1].offset_s - pts[i_su + 1].offset_s),
        "nominal_clk_to_q_s": c["nominal_clk_to_q_s"],
        "clk_to_q_limit_s": c["clk_to_q_limit_s"],
        "plateau_clk_to_q_s": plateau,
        "n_points": len(pts),
        "n_inside": len(inside),
        "inside": [p.as_dict() for p in inside],
        "unresolved_offsets_s": [p.offset_s for p in inside if p.captured_bit is None],
        "disturbance_max_v": max(
            (p.disturbance_v or 0.0 for p in inside if p.captured_bit == 1 - new_bit),
            default=0.0,
        ),
        # The first clean holds sit just past the hold boundary and are the
        # most disturbed held values of the sweep, clean by the criterion or not.
        "hold_disturbance_max_v": max(
            (p.disturbance_v or 0.0 for p in pts if p.captured_bit == 1 - new_bit),
            default=0.0,
        ),
        "q_clean_hold_disturbance_max_v": max(
            (p.q_disturbance_v for p in pts if p.clean == "old"
             and p.q_disturbance_v is not None),
            default=None,
        ),
    }


def fine_offsets(aperture: dict, coarse_step_s: float, fine_step_s: float) -> list[float]:
    """Nominal offsets of the fine pass: the interior of the coarse
    intervals that bracket the window, on the fine grid, each once.

    A window narrower than one coarse step has the last clean capture and
    the first clean hold on neighbouring offsets, so both brackets are the
    same interval and its interior is simulated once."""
    n = coarse_step_s / fine_step_s
    if not math.isfinite(n) or n < 2 or abs(n - round(n)) > 1e-9:
        raise ApertureError(
            f"the coarse step ({coarse_step_s:g} s) must be a whole multiple of at "
            f"least two fine steps ({fine_step_s:g} s)"
        )
    n = int(round(n))
    out = set()
    for lo, hi in (aperture["capture_bracket_nominal_s"], aperture["hold_bracket_nominal_s"]):
        if not hi > lo:
            raise ApertureError(f"bracket [{lo!r}, {hi!r}] is empty")
        out.update(lo + k * fine_step_s for k in range(1, n))
    return sorted(out)


def plateau_energies(points) -> dict:
    """Mean sampling energy of a capture that toggles the output (the clean
    captures in the lowest quarter of the sweep) and of one that holds it
    (the clean holds in the highest quarter); :func:`classify` must have run."""
    pts = sorted(points, key=lambda p: p.offset_s)
    lo, hi = pts[0].offset_s, pts[-1].offset_s
    quarter = 0.25 * (hi - lo)
    toggle = [p.energy_sample_j for p in pts if p.clean == "new" and p.offset_s <= lo + quarter]
    hold = [p.energy_sample_j for p in pts if p.clean == "old" and p.offset_s >= hi - quarter]
    if not toggle or not hold or any(e is None for e in toggle + hold):
        raise ApertureError("the plateaus carry no sampling energies")
    return {"e_toggle_j": statistics.fmean(toggle), "e_hold_j": statistics.fmean(hold)}


def union_window(apertures: dict) -> dict:
    """The window a ring output presents: the union of the rising- and
    falling-data windows, from the earliest last-clean capture to the latest
    first-clean hold.

    ``aperture_s`` is the union's width, an upper bound as in
    :func:`extract_aperture`; ``aperture_inner_s`` is the lower bound the
    brackets of the two directions that set its ends leave (0.0 when the
    union is wider than either window by more than their brackets).
    """
    if set(apertures) != set(DIRECTIONS) or any(a is None for a in apertures.values()):
        raise ApertureError("the union needs a window for every data direction")
    first = min(apertures.values(), key=lambda a: a["last_clean_capture_offset_s"])
    last = max(apertures.values(), key=lambda a: a["first_clean_hold_offset_s"])
    start = first["last_clean_capture_offset_s"]
    end = last["first_clean_hold_offset_s"]
    if end <= start:
        raise ApertureError("the union window is empty")
    inner = last["hold_bracket_s"][0] - first["capture_bracket_s"][1]
    return {
        "start_s": start,
        "end_s": end,
        "aperture_s": end - start,
        "aperture_inner_s": max(0.0, inner),
    }


# --------------------------------------------------------------------------
# configuration
# --------------------------------------------------------------------------


@dataclass(frozen=True)
class Tuple:
    name: str
    corner: str
    temp_c: float
    vdd: float
    ring_tstop_s: float


@dataclass(frozen=True)
class MismatchConfig:
    """``bench.json``'s ``mismatch`` section: the mismatch mode's campaign
    (issue #68; :mod:`harness.sampler_mismatch`).

    ``control_record`` is the nominal record whose windows the mode's
    mismatch-off control must reproduce, and ``control_windows_s`` those
    windows per tuple and data direction: ``(last clean capture, first
    clean hold)`` as that record measured them, in ``t_data - t_clk``.
    ``draws`` seeded draws per tuple come from ``base_seed + k`` for
    ``k = 1 .. draws``; the first ``control_draws`` of them run again with
    ``mm_ok = 0`` on every device as the negative control, and the first
    ``repeat_draws`` are drawn a second time as a recorded repeat (a second
    reference deck and search of the same seed, which must give the same
    window and draw set).  Each window
    edge is searched on the ``search_step_s`` grid inside the coarse
    bracket of ``coarse_step_s`` whose grid reaches ``prior_s`` beyond
    each control boundary.
    """

    control_record: str
    control_windows_s: dict[tuple[str, str], tuple[float, float]]
    draws: int
    control_draws: int
    repeat_draws: int
    base_seed: int
    prior_s: float
    coarse_step_s: float
    search_step_s: float


@dataclass(frozen=True)
class Bench:
    design_netlists: tuple[Path, ...]
    fragments: dict[str, Path]
    tuples: tuple[Tuple, ...]
    clock: dict[str, float]
    sweep: dict[str, float | int]
    transient: dict[str, float]
    checks: dict[str, float]
    options: tuple[str, ...]
    source: Path
    #: The jitter-energy bench's ``bench.json``: where the jitter phase takes
    #: the ring's noise calibration (band, ``nt``, the cell fragment's deck
    #: settings) for the ring ``design_netlists[0]`` names.
    jitter_bench: Path
    jitter: dict[str, int]
    mismatch: MismatchConfig | None = None

    @property
    def half_swing_s(self) -> float:
        """Half the clock pin's full-swing ramp: its 10-90 % slew is 80 % of it."""
        return self.clock["slew_10_90_s"] / 1.6

    @property
    def trials(self) -> int:
        """Noise-on trials per ring (bare, loaded) in the jitter phase."""
        return self.jitter["trials"]


def _whole_multiple(value: float, step: float, where: str, source: Path) -> None:
    ratio = value / step
    if abs(ratio - round(ratio)) > 1e-9:
        raise BenchError(f"{source}: {where} ({value:g} s) must be a whole multiple of {step:g} s")


def load_bench(path: Path) -> Bench:
    """Load and validate ``sim/sampler-aperture/testbench/bench.json``."""
    path = Path(path)
    try:
        raw = json.loads(path.read_text(), object_pairs_hook=no_duplicate_keys)
    except (OSError, ValueError) as exc:
        raise BenchError(f"{path}: {exc}") from exc
    has_mismatch = isinstance(raw, dict) and "mismatch" in raw
    raw = _exact(
        raw,
        (
            "design_netlists",
            "fragments",
            "tuples",
            "clock",
            "sweep",
            "transient",
            "checks",
            "options",
            "jitter_bench",
            "jitter",
        )
        + (("mismatch",) if has_mismatch else ()),
        "top level",
        path,
    )
    base = path.parent.parent  # paths in bench.json are relative to sim/sampler-aperture/
    if not isinstance(raw["design_netlists"], list) or not raw["design_netlists"]:
        raise BenchError(f"{path}: 'design_netlists' must be a non-empty array")
    designs = []
    for i, rel in enumerate(raw["design_netlists"]):
        if not isinstance(rel, str) or not rel.strip():
            raise BenchError(f"{path}: design_netlists[{i}] must be a non-blank string")
        p = (base / rel).resolve()
        if not p.is_file():
            raise BenchError(f"{path}: {p} is not a file")
        designs.append(p)
    if not isinstance(raw["jitter_bench"], str) or not raw["jitter_bench"].strip():
        raise BenchError(f"{path}: 'jitter_bench' must be a non-blank string")
    jitter_bench = (base / raw["jitter_bench"]).resolve()
    if not jitter_bench.is_file():
        raise BenchError(f"{path}: jitter_bench: {jitter_bench} is not a file")
    jitter_raw = _exact(raw["jitter"], ("trials",), "'jitter'", path)
    trials = _int(jitter_raw["trials"], "jitter.trials", path, 1)
    frags_raw = _exact(raw["fragments"], ("ring", "bare", "load", "static"), "'fragments'", path)
    fragments = {}
    for key, rel in frags_raw.items():
        p = (base / rel).resolve()
        if not p.is_file():
            raise BenchError(f"{path}: fragments.{key}: {p} is not a file")
        fragments[key] = p
    tuples_raw = raw["tuples"]
    if not isinstance(tuples_raw, list) or not tuples_raw:
        raise BenchError(f"{path}: 'tuples' must be a non-empty array")
    names: set[str] = set()
    tuples = []
    for i, t in enumerate(tuples_raw):
        t = _exact(t, ("name", "corner", "temp_c", "vdd", "ring_tstop_s"), f"tuples[{i}]", path)
        if not isinstance(t["name"], str) or not t["name"].strip() or t["name"] in names:
            raise BenchError(f"{path}: tuples[{i}].name must be a unique non-blank string")
        names.add(t["name"])
        if not isinstance(t["corner"], str) or not t["corner"].strip():
            raise BenchError(f"{path}: tuples[{i}].corner must be a non-blank string")
        tuples.append(
            Tuple(
                name=t["name"],
                corner=t["corner"],
                temp_c=_number(t["temp_c"], f"tuples[{i}].temp_c", path, positive=_ANY),
                vdd=_number(t["vdd"], f"tuples[{i}].vdd", path),
                ring_tstop_s=_number(t["ring_tstop_s"], f"tuples[{i}].ring_tstop_s", path),
            )
        )
    clock = _exact(
        raw["clock"], ("slew_10_90_s", "high_s", "lead_s", "observe_s"), "'clock'", path
    )
    clk = {k: _number(v, f"clock.{k}", path) for k, v in clock.items()}
    half = clk["slew_10_90_s"] / 1.6
    if clk["lead_s"] <= half:
        raise BenchError(
            f"{path}: clock.lead_s must exceed half the full-swing ramp ({half:g} s) "
            "so the export starts before the clock ramp"
        )
    if clk["observe_s"] <= 3 * half + clk["high_s"]:
        raise BenchError(
            f"{path}: clock.observe_s must exceed the pulse's extent after its crossing "
            f"({3 * half + clk['high_s']:g} s) so the whole pulse and the settling are observed"
        )
    sweep = _exact(
        raw["sweep"],
        ("lo_s", "hi_s", "coarse_step_s", "fine_step_s", "edge_index", "periods"),
        "'sweep'",
        path,
    )
    sw = {
        k: _number(sweep[k], f"sweep.{k}", path)
        for k in ("hi_s", "coarse_step_s", "fine_step_s")
    }
    sw["lo_s"] = _number(sweep["lo_s"], "sweep.lo_s", path, positive=_ANY)
    if not sw["lo_s"] < sw["hi_s"]:
        raise BenchError(f"{path}: need sweep.lo_s < sweep.hi_s")
    _whole_multiple(sw["fine_step_s"], 1e-12, "sweep.fine_step_s (deck ID precision)", path)
    if sw["fine_step_s"] < 1e-12:
        raise BenchError(f"{path}: sweep.fine_step_s must be at least 1 ps for unique deck IDs")
    _whole_multiple(sw["coarse_step_s"], sw["fine_step_s"], "sweep.coarse_step_s", path)
    if sw["coarse_step_s"] < 2 * sw["fine_step_s"]:
        raise BenchError(f"{path}: sweep.coarse_step_s must be at least two fine steps")
    _whole_multiple(-sw["lo_s"], sw["coarse_step_s"], "the sweep range below 0", path)
    _whole_multiple(sw["hi_s"], sw["coarse_step_s"], "the sweep range above 0", path)
    sw["edge_index"] = _int(sweep["edge_index"], "sweep.edge_index", path, 1)
    sw["periods"] = _int(sweep["periods"], "sweep.periods", path, 1)
    tr = _exact(
        raw["transient"],
        ("tstep_s", "tmax_s", "static_tstop_s", "load_settle_s"),
        "'transient'",
        path,
    )
    transient = {k: _number(v, f"transient.{k}", path) for k, v in tr.items()}
    checks_raw = _exact(
        raw["checks"],
        (
            "min_ring_amplitude",
            "max_period_spread",
            "max_plateau_spread",
            "max_edge_shift_s",
            "max_hold_disturbance",
        ),
        "'checks'",
        path,
    )
    checks = {k: _number(v, f"checks.{k}", path, positive=False) for k, v in checks_raw.items()}
    if not 0.0 < checks["min_ring_amplitude"] < 1.0:
        raise BenchError(f"{path}: checks.min_ring_amplitude must lie in (0, 1)")
    if not 0.0 < checks["max_hold_disturbance"] < 0.5:
        raise BenchError(f"{path}: checks.max_hold_disturbance must lie in (0, 0.5)")
    options = raw["options"]
    if not isinstance(options, list) or not all(isinstance(o, str) and o.strip() for o in options):
        raise BenchError(f"{path}: 'options' must be an array of non-blank strings")
    return Bench(
        design_netlists=tuple(designs),
        fragments=fragments,
        tuples=tuple(tuples),
        clock=clk,
        sweep=sw,
        transient=transient,
        checks=checks,
        options=tuple(options),
        source=path,
        jitter_bench=jitter_bench,
        jitter={"trials": trials},
        mismatch=load_mismatch(raw["mismatch"], tuples, path) if has_mismatch else None,
    )


def load_jitter_bench(bench: Bench) -> jitter_energy.Bench:
    """The jitter-energy bench that calibrates ``bench``'s ring, with its
    candidate selected: the one whose ``design_netlist`` is the same file as
    ``design_netlists[0]`` here, so the noise amplitude the jitter phase
    uses is calibrated for the ring the sampler loads.  Its tuples must
    carry this bench's, by name and PVT, for the trial deck's length."""
    noise = jitter_energy.load_bench(bench.jitter_bench)
    ring = bench.design_netlists[0]
    names = [c.name for c in noise.candidates if c.design.resolve() == ring]
    if not names:
        raise BenchError(
            f"{bench.source}: design_netlists[0] ({ring}) is no candidate of "
            f"{bench.jitter_bench}; the jitter phase has no calibration for it"
        )
    noise = jitter_energy.select_candidate(noise, names[0])
    by_name = {t.name: t for t in noise.tuples}
    for tup in bench.tuples:
        other = by_name.get(tup.name)
        if other is None or (other.corner, other.temp_c, other.vdd) != (
            tup.corner, tup.temp_c, tup.vdd
        ):
            raise BenchError(
                f"{bench.source}: tuple {tup.name} has no twin of the same corner, "
                f"temperature and supply in {bench.jitter_bench}"
            )
    return noise


def load_mismatch(raw, tuples: list[Tuple], path: Path) -> MismatchConfig:
    """Load and validate ``bench.json``'s ``mismatch`` section: a window per
    tuple and direction, and a search grid the coarse step fits on."""
    raw = _exact(
        raw,
        (
            "control_record",
            "control_windows_s",
            "draws",
            "control_draws",
            "repeat_draws",
            "base_seed",
            "prior_s",
            "coarse_step_s",
            "search_step_s",
        ),
        "'mismatch'",
        path,
    )
    if not isinstance(raw["control_record"], str) or not raw["control_record"].strip():
        raise BenchError(f"{path}: mismatch.control_record must be a non-blank string")
    windows_raw = raw["control_windows_s"]
    if not isinstance(windows_raw, dict):
        raise BenchError(f"{path}: 'mismatch.control_windows_s' must be an object")
    windows: dict[tuple[str, str], tuple[float, float]] = {}
    for tup in tuples:
        per_tuple = windows_raw.get(tup.name)
        if not isinstance(per_tuple, dict):
            raise BenchError(f"{path}: mismatch.control_windows_s.{tup.name} is missing")
        for direction in DIRECTIONS:
            pair = per_tuple.get(direction)
            if not isinstance(pair, list) or len(pair) != 2:
                raise BenchError(
                    f"{path}: mismatch.control_windows_s.{tup.name}.{direction} must be "
                    "[last clean capture, first clean hold] in seconds"
                )
            lo = _number(pair[0], f"mismatch.control_windows_s.{tup.name}.{direction}[0]", path, positive=_ANY)
            hi = _number(pair[1], f"mismatch.control_windows_s.{tup.name}.{direction}[1]", path, positive=_ANY)
            if not lo < hi:
                raise BenchError(
                    f"{path}: mismatch.control_windows_s.{tup.name}.{direction} must increase"
                )
            windows[(tup.name, direction)] = (lo, hi)
    cfg = MismatchConfig(
        control_record=raw["control_record"],
        control_windows_s=windows,
        draws=_int(raw["draws"], "mismatch.draws", path, 1),
        control_draws=_int(raw["control_draws"], "mismatch.control_draws", path, 1),
        repeat_draws=_int(raw["repeat_draws"], "mismatch.repeat_draws", path, 0),
        base_seed=_int(raw["base_seed"], "mismatch.base_seed", path, runner.SEED_MIN),
        prior_s=_number(raw["prior_s"], "mismatch.prior_s", path),
        coarse_step_s=_number(raw["coarse_step_s"], "mismatch.coarse_step_s", path),
        search_step_s=_number(raw["search_step_s"], "mismatch.search_step_s", path),
    )
    if cfg.control_draws > cfg.draws:
        raise BenchError(f"{path}: mismatch.control_draws must not exceed mismatch.draws")
    if cfg.repeat_draws > cfg.draws:
        raise BenchError(f"{path}: mismatch.repeat_draws must not exceed mismatch.draws")
    if cfg.base_seed + cfg.draws > runner.SEED_MAX:
        raise BenchError(f"{path}: mismatch.base_seed + draws leaves the range ngspice accepts")
    _whole_multiple(cfg.search_step_s, 1e-12, "mismatch.search_step_s (deck ID precision)", path)
    if cfg.search_step_s < 1e-12:
        raise BenchError(f"{path}: mismatch.search_step_s must be at least 1 ps for unique deck IDs")
    _whole_multiple(cfg.coarse_step_s, cfg.search_step_s, "mismatch.coarse_step_s", path)
    if cfg.coarse_step_s < 2 * cfg.search_step_s:
        raise BenchError(f"{path}: mismatch.coarse_step_s must be at least two search steps")
    _whole_multiple(cfg.prior_s, cfg.coarse_step_s, "mismatch.prior_s", path)
    if cfg.prior_s < cfg.coarse_step_s:
        raise BenchError(f"{path}: mismatch.prior_s must reach at least one coarse step")
    return cfg


def coarse_search_offsets(
    lo_s: float, hi_s: float, prior_s: float, step_s: float, grid_s: float
) -> list[float]:
    """The mismatch search's coarse grid for one window whose control
    boundaries are ``lo_s`` (last clean capture) and ``hi_s`` (first clean
    hold), as that record measured them: the boundaries snapped to the
    ``grid_s`` grid, then ``step_s`` apart from ``prior_s`` below the capture
    to at least ``prior_s`` above the hold, so both edges get a bracket."""
    lo = round(lo_s / grid_s)
    hi = round(hi_s / grid_s)
    first = lo - round(prior_s / grid_s)
    k = math.ceil((hi + round(prior_s / grid_s) - first) / (step_s / grid_s) - 1e-9)
    return [(first + i * round(step_s / grid_s)) * grid_s for i in range(k + 1)]


# --------------------------------------------------------------------------
# decks
# --------------------------------------------------------------------------


@dataclass(frozen=True)
class DeckJob:
    """One deck the bench composes, runs and reads back."""

    kind: str  # bare | ref | static | load | sweep
    tb: testbench_mod.Testbench
    point: corners.PvtPoint
    outputs: tuple[str, ...]
    tup: Tuple
    direction: str = ""
    offset_s: float | None = None
    t_data_s: float | None = None
    #: ``.options seed=`` of a mismatch draw (``None``: unseeded); the deck
    #: then also carries ``listing e`` (``runner.compose_deck``).
    seed: int | None = None
    #: Whether the run's bundle keeps this deck and its log.  A search
    #: retains its reference decks (the seed acknowledgement and the draw
    #: set) and not every probe.
    retain: bool = True
    #: The mismatch mode's name for the deck's draw (``sampler_mismatch``).
    group: str = ""

    @property
    def tag(self) -> str:
        """The deck's tag: the corner name without the process corner prefix."""
        _, _, tag = self.point.corner.name.partition("-")
        return tag


#: A ``{...}`` expression of a fragment, and a parameter name inside one (not
#: a function call, nor the suffix of a number).
_EXPRESSION_RE = re.compile(r"\{([^{}]*)\}")
_PARAM_NAME_RE = re.compile(r"(?<![\w.])[A-Za-z_]\w*(?![\w(]|\s*\()")


def fragment_parameters(text: str) -> set[str]:
    """The parameter names a fragment's ``{...}`` expressions read, comments
    apart, in lower case (ngspice does not distinguish case)."""
    names: set[str] = set()
    for line in text.splitlines():
        if line.lstrip().startswith("*"):
            continue
        for expression in _EXPRESSION_RE.findall(line.split(";")[0]):
            names.update(n.lower() for n in _PARAM_NAME_RE.findall(expression))
    return names


#: ``mm_ok`` of the two cells: both 1, the PDK's own default, so every
#: nominal deck simulates the circuit it always did.
NOMINAL_MM = {"ring_mm": 1, "s_mm": 1}
#: The ring's noise sources, off: what every noise-free deck passes.  ``nt``
#: is the ring netlist's own default and unused while ``na`` is 0.
NOISE_OFF = {"na": 0.0, "nt": 2e-12}


def _testbench(
    bench: Bench, fragment: str, analyses, measure, params, *, options=None
) -> testbench_mod.Testbench:
    """The testbench of one deck.  Every parameter the fragment reads must
    come from ``params`` or be one the harness defines per PVT point: only
    ngspice would otherwise notice, and the hermetic tests do not run it.
    The ring's noise parameters default to off (:data:`NOISE_OFF`);
    ``options`` replaces the bench's own solver options (the jitter phase's
    decks take the jitter-energy bench's)."""
    netlist = bench.fragments[fragment]
    params = {**NOISE_OFF, **params}
    supplied = {*testbench_mod.RESERVED_PVT_PARAMS, *(str(k).lower() for k in params)}
    missing = fragment_parameters(netlist.read_text()) - supplied
    if missing:
        raise BenchError(f"{netlist.name}: no value for parameter(s) {', '.join(sorted(missing))}")
    return testbench_mod.Testbench(
        directory=bench.source.parent,
        name=f"{EXPERIMENT}-{fragment}",
        manifest_bytes=bench.source.read_bytes(),
        netlist=netlist,
        # The fragments that start the ring; design_netlists[0] is the ring.
        deck_lines=(
            ring_start.start_lines(bench.design_netlists[0].read_text())
            if fragment in ("ring", "bare")
            else ()
        ),
        description=DESCRIPTION,
        claim=CLAIM,
        netlist_provenance="schematic",
        analyses=tuple(analyses),
        measure=dict(measure),
        params=dict(params),
        options=tuple(options) if options is not None else bench.options,
        evidence=BaseExtensions(
            record_kind="characterization",
            data_provenance="simulated: noise-free ngspice transient of the ring and the cell",
        ),
    )


#: ``mm_ok`` of the two cells: both 1, the PDK's own default, so every
#: nominal deck simulates the circuit it always did.
NOMINAL_MM = {"ring_mm": 1, "s_mm": 1}


def _point(tup: Tuple, tag: str, corner: corners.Corner | None = None) -> corners.PvtPoint:
    base = _corner(tup.corner) if corner is None else corner
    return corners.PvtPoint(
        corner=replace(base, name=f"{base.name}-{tag}"), temp_c=tup.temp_c, vdd=tup.vdd
    )


def reference_job(
    bench: Bench,
    tup: Tuple,
    *,
    corner: corners.Corner | None = None,
    seed: int | None = None,
    mm: dict = NOMINAL_MM,
    tag: str = "",
    retain: bool = True,
) -> DeckJob:
    """The loaded ring without a sampling edge (the ``ring_jobs`` reference
    deck for a rising data edge, the slave holding 0), under ``corner``,
    seeded with ``seed`` and with the two cells' ``mm_ok`` from ``mm``: the
    mismatch mode's per-draw reference, which gives the draw its own data
    edges and loaded period and carries the seed acknowledgement and the
    complete draw set in its log."""
    tr = bench.transient
    tran = f"tran {tr['tstep_s']:g} {tup.ring_tstop_s:g} 0 {tr['tmax_s']:g}"
    parked = tup.ring_tstop_s + 10 * bench.half_swing_s
    base = _corner(tup.corner) if corner is None else corner
    return DeckJob(
        "ref",
        _testbench(
            bench,
            "ring",
            [tran, f"wrdata {WAVE_FILE} " + " ".join(RING_VECTORS)],
            {
                "i_tracking_a": "-mean(i(vvq))",
                "sa_final_v": "v(xs.sa)[length(v(xs.sa))-1]",
                "t_end_s": "time[length(time)-1]",
            },
            _ring_params(bench, parked, 1 - NEW_BIT["up"], parked + 10 * bench.half_swing_s, mm),
        ),
        corners.PvtPoint(
            corner=replace(base, name=f"{base.name}-{tag or 'ref'}"),
            temp_c=tup.temp_c,
            vdd=tup.vdd,
            sample_seed=seed,
        ),
        (WAVE_FILE,),
        tup,
        direction="up",
        seed=seed,
        retain=retain,
    )


def _ring_params(
    bench: Bench, t_clk_s: float, old: int, t_stop_s: float, mm: dict = NOMINAL_MM
) -> dict:
    return {
        **mm,
        "t_clk": t_clk_s,
        "t_half": bench.half_swing_s,
        "t_high": bench.clock["high_s"],
        "t_stop": t_stop_s,
        "old": old,
    }


def _offset_tag(direction: str, offset_s: float, pass_name: str) -> str:
    sign = "p" if offset_s >= 0 else "m"
    return f"{pass_name}-{direction}-{sign}{abs(offset_s) * 1e12:04.0f}"


def ring_jobs(bench: Bench, tup: Tuple) -> list[DeckJob]:
    """The bare ring, the loaded reference per data direction and the cell
    alone at both data levels."""
    tr = bench.transient
    tran = f"tran {tr['tstep_s']:g} {tup.ring_tstop_s:g} 0 {tr['tmax_s']:g}"
    parked = tup.ring_tstop_s + 10 * bench.half_swing_s
    jobs = [
        DeckJob(
            "bare",
            _testbench(
                bench,
                "bare",
                [tran, f"wrdata {WAVE_FILE} " + " ".join(BARE_VECTORS)],
                {"t_end_s": "time[length(time)-1]"},
                {"ring_mm": NOMINAL_MM["ring_mm"]},
            ),
            _point(tup, "bare"),
            (WAVE_FILE,),
            tup,
        )
    ]
    for direction in DIRECTIONS:
        jobs.append(
            DeckJob(
                "ref",
                _testbench(
                    bench,
                    "ring",
                    [tran, f"wrdata {WAVE_FILE} " + " ".join(RING_VECTORS)],
                    {
                        "i_tracking_a": "-mean(i(vvq))",
                        "sa_final_v": "v(xs.sa)[length(v(xs.sa))-1]",
                        "t_end_s": "time[length(time)-1]",
                    },
                    _ring_params(
                        bench, parked, 1 - NEW_BIT[direction], parked + 10 * bench.half_swing_s
                    ),
                ),
                _point(tup, f"ref-{direction}"),
                (WAVE_FILE,),
                tup,
                direction=direction,
            )
        )
    for bit in (0, 1):
        jobs.append(
            DeckJob(
                "static",
                _testbench(
                    bench,
                    "static",
                    [
                        f"tran {tr['tstep_s']:g} {tr['static_tstop_s']:g} 0 {tr['tmax_s']:g}",
                        f"wrdata {WAVE_FILE} " + " ".join(STATIC_VECTORS),
                    ],
                    {
                        "i_static_a": "i(vvq)[length(i(vvq))-1]",
                        "q_final_v": "v(q)[length(v(q))-1]",
                    },
                    {"d_lev": bit * tup.vdd, **NOMINAL_MM},
                ),
                _point(tup, f"static{bit}"),
                (WAVE_FILE,),
                tup,
            )
        )
    return jobs


def load_job(bench: Bench, tup: Tuple, rise_slew_s: float, fall_slew_s: float) -> DeckJob:
    """The cell alone, its data pin driven by the loaded ring node's edge rates."""
    tr = bench.transient
    geometry = load_geometry(rise_slew_s, fall_slew_s, tr["load_settle_s"], 2 * tr["tstep_s"])
    return DeckJob(
        "load",
        _testbench(
            bench,
            "load",
            [
                f"tran {tr['tstep_s']:g} {geometry['params']['t_stop']:g} 0 {tr['tmax_s']:g}",
                f"wrdata {WAVE_FILE} " + " ".join(LOAD_VECTORS),
            ],
            {"t_end_s": "time[length(time)-1]"},
            {**geometry["params"], **NOMINAL_MM},
        ),
        _point(tup, "load"),
        (WAVE_FILE,),
        tup,
    )


def sweep_jobs(
    bench: Bench,
    tup: Tuple,
    direction: str,
    t_data_s: float,
    offsets,
    pass_name: str,
    *,
    corner: corners.Corner | None = None,
    seed: int | None = None,
    mm: dict = NOMINAL_MM,
    retain: bool = True,
) -> list[DeckJob]:
    """One deck per nominal offset: the ring, the cell and one sampling pulse.

    The offset is ``t_data - t_clk``, so a positive one puts the clock pin's
    crossing before the data edge and a negative one after it.  ``corner``
    replaces the tuple's process corner (the mismatch mode loads its
    ``*_mismatch`` twin); ``seed`` seeds the deck's draws; ``mm`` sets the
    two cells' ``mm_ok``; ``retain`` says whether the bundle keeps the deck."""
    tr, clk = bench.transient, bench.clock
    old = 1 - NEW_BIT[direction]
    base = _corner(tup.corner) if corner is None else corner
    jobs = []
    for off in offsets:
        t_clk = t_data_s - off
        t_stop = t_clk + clk["observe_s"]
        analyses = [
            f"tran {tr['tstep_s']:g} {t_stop:g} {t_clk - clk['lead_s']:g} {tr['tmax_s']:g}",
            f"wrdata {WAVE_FILE} " + " ".join(SWEEP_VECTORS),
        ]
        jobs.append(
            DeckJob(
                "sweep",
                _testbench(
                    bench,
                    "ring",
                    analyses,
                    {
                        "sa_final_v": "v(xs.sa)[length(v(xs.sa))-1]",
                        "q_final_v": "v(q)[length(v(q))-1]",
                        "t_end_s": "time[length(time)-1]",
                    },
                    _ring_params(bench, t_clk, old, t_stop + 10 * bench.half_swing_s, mm),
                ),
                corners.PvtPoint(
                    corner=replace(base, name=f"{base.name}-{_offset_tag(direction, off, pass_name)}"),
                    temp_c=tup.temp_c,
                    vdd=tup.vdd,
                    sample_seed=seed,
                ),
                (WAVE_FILE,),
                tup,
                direction=direction,
                offset_s=off,
                t_data_s=t_data_s,
                seed=seed,
                retain=retain,
            )
        )
    return jobs


def coarse_offsets(bench: Bench) -> list[float]:
    sw = bench.sweep
    n = int(round((sw["hi_s"] - sw["lo_s"]) / sw["coarse_step_s"]))
    return [sw["lo_s"] + k * sw["coarse_step_s"] for k in range(n + 1)]


# --------------------------------------------------------------------------
# the jitter phase: the ring's period jitter, bare and with the sampler
# --------------------------------------------------------------------------


#: The two rings the jitter phase compares: ``bare`` is the ring alone,
#: ``loaded`` the same ring with the sampler attached and its clock parked.
JITTER_RINGS = ("bare", "loaded")
NOISE_CONTROL = "noise-control"
NOISE_TRIAL = "noise-trial"


def noise_tstop_s(noise: jitter_energy.Bench, period_s: float) -> float:
    """How long a jitter trial runs: the jitter-energy bench's start-up skip
    plus its ``startup_periods`` at the period the noise-free ring deck
    measured, rounded up to 1 ns as that bench rounds."""
    return (
        math.ceil((noise.startup_s + noise.startup_periods * period_s) / _TRIAL_GRID_S)
        * _TRIAL_GRID_S
    )


def sense_job(
    bench: Bench, noise: jitter_energy.Bench, tup: Tuple, na: float, tag: str
) -> DeckJob:
    """The bare ring with its sources at ``na`` and the 0 V sense sources
    read: what each node's source delivers, as the jitter-energy bench's
    sense deck measures it, on this bench's own ``bare`` fragment so the
    bundle retains one file per fragment name.  The sources sit inside the
    ring instance ``Xr``, so their expanded names are ``v.xr.vsen<n>``."""
    corner = _corner(tup.corner)
    analyses = [
        f"tran {noise.tstep_s:g} {noise.sense_tstop_s:g} {noise.sense_tstart_s:g} "
        f"{noise.tmax_s:g}",
        f"wrdata {jitter_energy.SENSE_FILE} "
        + " ".join(f"i(v.xr.vsen{i})" for i in range(1, noise.nodes + 1)),
    ]
    return DeckJob(
        "sense",
        _testbench(
            bench,
            "bare",
            analyses,
            {"i_supply_a": jitter_energy.TRAN_MEASURE["i_supply_a"]},
            {"na": na, "nt": noise.nt_s, **NOMINAL_MM},
            options=noise.options,
        ),
        corners.PvtPoint(
            corner=replace(corner, name=f"{corner.name}-jsense-{tag}"),
            temp_c=tup.temp_c,
            vdd=tup.vdd,
        ),
        (jitter_energy.SENSE_FILE,),
        tup,
        direction=tag,
    )


def noise_trial_jobs(
    bench: Bench,
    noise: jitter_energy.Bench,
    tup: Tuple,
    na: float,
    ring: str,
    tstop_s: float,
    trials: int,
) -> list[DeckJob]:
    """The noise-off control and ``trials`` noise-on runs of one ring, its
    sources at ``na``, on the jitter-energy bench's transient settings and
    exported from its start-up skip to ``tstop_s``.  ``bare`` is the ``bare``
    fragment; ``loaded`` the ``ring`` fragment with the clock parked (the
    reference deck's stimulus), so the two differ by the sampler alone."""
    if ring not in JITTER_RINGS:
        raise ApertureError(f"unknown ring {ring!r}; choose one of {', '.join(JITTER_RINGS)}")
    corner = _corner(tup.corner)
    analyses = [
        f"tran {noise.tstep_s:g} {tstop_s:g} {noise.startup_s:g} {noise.tmax_s:g}",
        f"wrdata {WAVE_FILE} v(out)",
    ]
    params = {"na": na, "nt": noise.nt_s, **NOMINAL_MM}
    if ring == "loaded":
        parked = tstop_s + 10 * bench.half_swing_s
        params.update(_ring_params(bench, parked, 0, parked + 10 * bench.half_swing_s))
    tb = _testbench(
        bench, "bare" if ring == "bare" else "ring", analyses, jitter_energy.TRAN_MEASURE,
        params, options=noise.options,
    )
    quiet = _testbench(
        bench, "bare" if ring == "bare" else "ring", analyses, jitter_energy.TRAN_MEASURE,
        {**params, "na": 0.0}, options=noise.options,
    )
    jobs = [
        DeckJob(
            NOISE_CONTROL,
            quiet,
            corners.PvtPoint(
                corner=replace(corner, name=f"{corner.name}-jctrl-{ring}"),
                temp_c=tup.temp_c,
                vdd=tup.vdd,
            ),
            (WAVE_FILE,),
            tup,
            group=ring,
        )
    ]
    for i in range(1, trials + 1):
        jobs.append(
            DeckJob(
                NOISE_TRIAL,
                tb,
                corners.PvtPoint(
                    corner=replace(corner, name=f"{corner.name}-jtrial-{ring}"),
                    temp_c=tup.temp_c,
                    vdd=tup.vdd,
                    sample_seed=i,
                ),
                (WAVE_FILE,),
                tup,
                group=ring,
            )
        )
    return jobs


def corrected_amplitude(noise: jitter_energy.Bench, calibration: dict, before: dict) -> float:
    """The amplitude the jitter-energy bench settles on after its one
    correction (``jitter_energy.run_bench``): the ideal amplitude over the
    square root of the delivered-to-target density ratio, clipped to a
    factor 2 either way."""
    return calibration["amplitude_a"] * math.sqrt(
        min(4.0, max(0.25, 1.0 / jitter.density_ratio(
            before["median_a2_hz"], calibration["target_density_a2_hz"]
        )))
    )


def jitter_ring_result(outcomes, tup: Tuple, noise: jitter_energy.Bench, ring: str) -> dict:
    """One ring's period jitter over its trials, read as the jitter-energy
    bench reads a trial, with that bench's checks on a noise-off control and
    on the trials being distinct."""
    c = noise.checks
    control = next(o for o in outcomes if o.job.kind == NOISE_CONTROL)
    c_stats, _ = jitter_energy._ring_run(control, tup)
    runs = []
    for outcome in (o for o in outcomes if o.job.kind == NOISE_TRIAL):
        st, edges = jitter_energy._ring_run(outcome, tup)
        runs.append(
            {
                "run": outcome.job.point.sample_seed,
                "corner_id": outcome.job.point.corner_id,
                "deck_sha256": jitter_energy._deck_sha(outcome),
                "edges": edges,
                "edges_sha256": jitter_energy.edges_digest(edges),
                "seconds": outcome.result.seconds,
                "stats": st,
            }
        )
    if not runs:
        raise ApertureError(f"no noise-on trial of the {ring} ring at tuple {tup.name}")
    sigmas = [r["stats"]["sigma_1_s"] for r in runs]
    pooled_sigma1_sq = math.fsum(s * s for s in sigmas) / len(sigmas)
    residual = (
        max(
            abs(
                math.fsum(r["stats"]["sigma_k_s"][str(k)] ** 2 for r in runs) / len(runs)
                - k * pooled_sigma1_sq
            )
            / (k * pooled_sigma1_sq)
            for k in jitter_energy.KS
        )
        if pooled_sigma1_sq > 0
        else math.inf
    )
    noise_off = jitter.noise_off_control(
        c_stats["sigma_1_s"], sigmas, c["control_max_fraction"]
    )
    distinct = len({r["edges_sha256"] for r in runs})
    swings = [(r["stats"]["high_fraction"], r["stats"]["low_fraction"], r["stats"]["n_periods"]) for r in runs]
    checks = [
        {
            **noise_off,
            "name": f"jitter_noise_off_{ring}",
            "detail": f"{ring} ring: {noise_off['detail']}",
        },
        {
            "name": f"jitter_trials_distinct_{ring}",
            "pass": distinct == len(runs),
            "detail": f"{ring} ring: {distinct} distinct edge-time digests in {len(runs)} trials",
        },
        {
            "name": f"jitter_oscillates_rail_to_rail_{ring}",
            "pass": (
                c_stats["high_fraction"] >= c["min_high_fraction"]
                and c_stats["low_fraction"] <= c["max_low_fraction"]
                and c_stats["n_periods"] >= c["min_periods"]
                and all(
                    h >= c["min_high_fraction"] and l <= c["max_low_fraction"] and n >= c["min_periods"]
                    for h, l, n in swings
                )
            ),
            "detail": (
                f"{ring} ring: control high {c_stats['high_fraction']:.3f} / low "
                f"{c_stats['low_fraction']:.3f} of VDD over {c_stats['n_periods']} periods; trials "
                f"high at least {min(h for h, _, _ in swings):.3f} / low at most "
                f"{max(l for _, l, _ in swings):.3f}, at least {min(n for _, _, n in swings)} periods"
            ),
        },
        {
            "name": f"jitter_white_accumulation_{ring}",
            "pass": residual <= c["max_linearity_residual"],
            "detail": f"{ring} ring: pooled sigma_k^2 = k sigma_1^2 residual {residual:.3f} "
            f"(<= {c['max_linearity_residual']:g})",
        },
    ]
    return {
        "sigma_1_s": jitter.mean_interval(sigmas),
        "period_s": jitter.mean_interval([r["stats"]["period_s"] for r in runs]),
        "control_sigma_1_s": c_stats["sigma_1_s"],
        "control_n_periods": c_stats["n_periods"],
        "runs": runs,
        "checks": checks,
    }


def jitter_result(
    bench: Bench,
    noise: jitter_energy.Bench,
    tup: Tuple,
    calibration: dict,
    before: dict,
    after: dict,
    amplitude_a: float,
    tstop_s: dict,
    rings: dict,
) -> dict:
    """Everything the record states for one tuple's jitter load: the
    calibration behind the amplitude, both rings' ``sigma_1`` over their
    trials, and their ratio with a conservative interval (the loaded mean's
    interval over the bare mean's, each end against the other's)."""
    c = noise.checks
    ratios = [jitter.density_ratio(d, calibration["target_density_a2_hz"]) for d in after["by_node_a2_hz"]]
    worst = max(abs(r - 1.0) for r in ratios)
    bare, loaded = rings["bare"]["sigma_1_s"], rings["loaded"]["sigma_1_s"]
    ratio = loaded["mean"] / bare["mean"]
    checks = [
        {
            "name": "jitter_calibration_reproduces_noise_band",
            "pass": worst <= c["calibration_tolerance"],
            "detail": (
                f"delivered/target per node {', '.join(f'{r:.3f}' for r in ratios)} with the "
                f"amplitude used; worst |ratio - 1| {worst:.3f} (<= {c['calibration_tolerance']:g})"
            ),
        },
        *(
            check
            for ring in JITTER_RINGS
            for check in rings[ring]["checks"]
        ),
    ]
    bare_runs = [r["edges_sha256"] for r in rings["bare"]["runs"]]
    loaded_runs = [r["edges_sha256"] for r in rings["loaded"]["runs"]]
    checks.append(
        {
            "name": "jitter_trials_distinct_across_rings",
            "pass": len(set(bare_runs + loaded_runs)) == len(bare_runs) + len(loaded_runs),
            "detail": f"{len(set(bare_runs + loaded_runs))} distinct edge-time digests in "
            f"{len(bare_runs) + len(loaded_runs)} trials of both rings",
        }
    )
    return {
        "trials": bench.trials,
        "nt_s": noise.nt_s,
        "amplitude_a": amplitude_a,
        "target_density_a2_hz": calibration["target_density_a2_hz"],
        "calibration": calibration,
        "delivered_before": before,
        "delivered_after": after,
        "tstop_s": tstop_s,
        "sigma_1_ratio": ratio,
        "sigma_1_ratio_interval": [
            loaded["lo"] / bare["hi"],
            loaded["hi"] / bare["lo"],
        ],
        **rings,
        "checks": checks,
    }


# --------------------------------------------------------------------------
# reading the decks back
# --------------------------------------------------------------------------


def _ok(outcome: DeckOutcome) -> None:
    if outcome.result.status != "ok":
        raise ApertureError(f"{outcome.job.point.corner_id} is not ok: {outcome.result.message}")


def _wave(outcome: DeckOutcome, names) -> tuple[list[float], dict[str, list[float]]]:
    _ok(outcome)
    return _columns(outcome.files[WAVE_FILE], names)


def read_ring(outcome: DeckOutcome, tup: Tuple, periods: int) -> dict:
    """A free-running ring deck as :func:`ring_summary`."""
    t, v = _wave(outcome, BARE_VECTORS)
    return ring_summary(t, v["v(out)"], tup.vdd, periods)


def read_reference(
    outcome: DeckOutcome, tup: Tuple, bench: Bench, direction: str, *, complete_swing: bool = True
) -> dict:
    """The loaded ring without a sampling edge: period, slews, the data edge
    of interest, the tracking power and how well the slave held its bit."""
    t, v = _wave(outcome, RING_VECTORS)
    periods, edge_index = bench.sweep["periods"], bench.sweep["edge_index"]
    summary = ring_summary(t, v["v(out)"], tup.vdd, periods, complete_swing=complete_swing)
    kind = "rising_edges_s" if direction == "up" else "falling_edges_s"
    if len(summary[kind]) < edge_index:
        raise ApertureError(f"{outcome.job.point.corner_id}: fewer than {edge_index} {kind}")
    edges = summary["rising_edges_s"]
    first = next(i for i, tt in enumerate(t) if tt >= edges[-periods - 1])
    last = max(i for i, tt in enumerate(t) if tt <= edges[-1])
    i_supply = v["i(vvq)"]
    measured = outcome.result.measurements.get("i_tracking_a")
    whole = -statistics.fmean(i_supply)
    if measured is None or abs(measured - whole) > 1e-15 + 1e-3 * abs(measured):
        raise ApertureError(
            f"{outcome.job.point.corner_id}: the deck's own mean supply current {measured!r} A "
            f"disagrees with the waveform's {whole!r} A"
        )
    rail = (1 - NEW_BIT[direction]) * tup.vdd
    summary.update(
        {
            "t_data_s": summary[kind][edge_index - 1],
            "p_tracking_w": -tup.vdd * statistics.fmean(i_supply[first : last + 1]),
            "hold_disturbance_v": max(abs(x - rail) for x in v["v(xs.sa)"]),
            "time_s": t,
            "i_supply_a": i_supply,
        }
    )
    return summary


def read_static(outcome: DeckOutcome, tup: Tuple) -> dict:
    """The cell's supply current at rest, cross-checked against the deck's
    own measurement of its last sample."""
    t, v = _wave(outcome, STATIC_VECTORS)
    i = v["i(vvq)"][-1]
    measured = outcome.result.measurements.get("i_static_a")
    if measured is None or abs(measured - i) > 1e-15 + 1e-3 * abs(i):
        raise ApertureError(
            f"{outcome.job.point.corner_id}: the deck's own static current {measured!r} A "
            f"disagrees with the waveform's last sample {i!r} A"
        )
    return {
        "i_static_a": i,
        "p_static_w": -tup.vdd * i,
        "q_final_v": v["v(q)"][-1],
        "sa_final_v": v["v(xs.sa)"][-1],
    }


def read_load(
    outcome: DeckOutcome, tup: Tuple, bench: Bench, rise_slew_s: float, fall_slew_s: float
) -> dict:
    """The charge the data source delivers per transition, as equivalent
    capacitances at the data pin."""
    t, v = _wave(outcome, LOAD_VECTORS)
    tr = bench.transient
    return data_pin_charge(
        t,
        v["v(d)"],
        v["i(vd)"],
        tup.vdd,
        load_geometry(rise_slew_s, fall_slew_s, tr["load_settle_s"], 2 * tr["tstep_s"])["windows"],
    )


def read_sweep(
    outcome: DeckOutcome,
    tup: Tuple,
    direction: str,
    reference: dict,
    lead_s: float,
    observe_s: float,
    *,
    max_edge_shift_s: float | None = None,
) -> tuple[Point, dict]:
    """One sweep deck as a :class:`Point`, with the sampling energy.

    The energy is the cell's supply charge over the export window less the
    same interval of the reference deck (the same ring and cell, no pulse):
    what the sampling edge alone cost.  ``reference`` may be ``None``: the
    mismatch mode's searches read no energy.
    """
    t, v = _wave(outcome, SWEEP_VECTORS)
    res = sample_point(
        t,
        v["v(out)"],
        v["v(clk)"],
        v["v(xs.sa)"],
        v["v(q)"],
        tup.vdd,
        direction=direction,
        t_data_s=outcome.job.t_data_s,
        max_edge_shift_s=max_edge_shift_s,
    )
    # The energy window is the export window itself (the solver writes its first
    # interpolated sample one step after the requested start).
    tc = res["t_clk_s"]
    if not (
        tc - lead_s - EXPORT_SLACK_S <= t[0] <= tc - lead_s + EXPORT_SLACK_S
        and tc + observe_s - EXPORT_SLACK_S <= t[-1]
    ):
        raise ApertureError(
            f"{outcome.job.point.corner_id}: the export window [{t[0]:.6e}, {t[-1]:.6e}] s does "
            f"not cover [{tc - lead_s:.6e}, {tc + observe_s:.6e}] s"
        )
    e_window = -tup.vdd * window_integral(t, v["i(vvq)"], t[0], t[-1])
    e_reference = (
        -tup.vdd * window_integral(reference["time_s"], reference["i_supply_a"], t[0], t[-1])
        if reference is not None
        else None
    )
    return Point(
        offset_s=res["offset_s"],
        captured_bit=res["captured_bit"],
        clk_to_q_s=res["clk_to_q_s"],
        nominal_offset_s=outcome.job.offset_s,
        q_delay_s=res["q_delay_s"],
        disturbance_v=res["disturbance_v"],
        q_valid=res["q_valid"],
        q_final_v=res["q_final_v"],
        q_disturbance_v=res["q_disturbance_v"],
        energy_sample_j=(
            e_window - e_reference if e_reference is not None else None
        ),
        t_data_s=res["t_data_s"],
        corner_id=outcome.job.point.corner_id,
    ), {"e_window_j": e_window, "e_reference_j": e_reference, "t_clk_s": tc}


# --------------------------------------------------------------------------
# the bench
# --------------------------------------------------------------------------


def _ps(value: float, digits: int = 1) -> str:
    return f"{value * 1e12:.{digits}f} ps"


def _sci(value, digits: int = 3) -> str:
    if value is None or not math.isfinite(float(value)):
        return "n/a"
    return f"{float(value):.{digits}e}"


def _fj(value: float) -> str:
    return f"{value * 1e15:.2f} fJ"


def _uw(value: float) -> str:
    return f"{value * 1e6:.3f} uW"


def _nw(value: float) -> str:
    return f"{value * 1e9:.3f} nW"


def _ff(value: float) -> str:
    return f"{value * 1e15:.2f} fF"


def _spread(values) -> float:
    return (max(values) - min(values)) / statistics.median(values)


def ring_checks(bench: Bench, tup: Tuple, bare: dict, refs: dict) -> list[dict]:
    """The ring decks' own checks: rails, a settled period, a slave that holds."""
    c = bench.checks
    summaries = {"bare": bare, **{f"ref-{d}": r for d, r in refs.items()}}
    amplitude = {
        name: s["out_min_v"] <= (1 - c["min_ring_amplitude"]) * tup.vdd
        and s["out_max_v"] >= c["min_ring_amplitude"] * tup.vdd
        for name, s in summaries.items()
    }
    spreads = {name: (s["t0_max_s"] - s["t0_min_s"]) / s["t0_s"] for name, s in summaries.items()}
    holds = {d: r["hold_disturbance_v"] / tup.vdd for d, r in refs.items()}
    return [
        {
            "name": "ring_reaches_both_rails",
            "pass": all(amplitude.values()),
            "detail": "; ".join(
                f"{name} {s['out_min_v']:.3f} / {s['out_max_v']:.3f} V of a {tup.vdd:g} V rail"
                for name, s in summaries.items()
            )
            + f" (low <= {1 - c['min_ring_amplitude']:g}, high >= "
            f"{c['min_ring_amplitude']:g} of VDD)",
        },
        {
            "name": "ring_period_settled",
            "pass": all(x <= c["max_period_spread"] for x in spreads.values()),
            "detail": "; ".join(
                f"{name} {_ps(s['t0_s'], 3)} over {bench.sweep['periods']} periods, "
                f"spread {spreads[name]:.2e}"
                for name, s in summaries.items()
            )
            + f" (spread <= {c['max_period_spread']:g})",
        },
        {
            "name": "sampler_holds_between_edges",
            "pass": all(x <= c["max_hold_disturbance"] for x in holds.values()),
            "detail": "; ".join(
                f"holding {1 - NEW_BIT[d]} while the ring runs: slave node leaves its rail by "
                f"{holds[d]:.2e} of VDD" for d in DIRECTIONS
            )
            + f" (<= {c['max_hold_disturbance']:g})",
        },
    ]


NOT_SEARCHED = (
    "the loaded ring's output does not reach both rails on every edge, so there is no "
    "data edge to sweep a sampling clock against and no slew to drive the cell-alone "
    "decks at"
)


def drives_sampler(refs: dict, vdd: float, min_amplitude: float) -> bool:
    """Whether the loaded ring can be searched: its output reaches both rails
    on the bench's own ``min_ring_amplitude`` criterion and runs a complete
    10-90 % transition on each of the last edges, in both data directions."""
    return all(
        r["out_min_v"] <= (1 - min_amplitude) * vdd
        and r["out_max_v"] >= min_amplitude * vdd
        and r["rise_slew_s"] is not None
        and r["fall_slew_s"] is not None
        for r in refs.values()
    )


def unsearched() -> dict:
    """The two data directions of a tuple whose window was not searched."""
    return {
        d: {
            "aperture": None,
            "error": NOT_SEARCHED,
            "points": [],
            "energy": None,
            "checks": [
                {"name": f"window_bracketed_{d}", "pass": False, "detail": NOT_SEARCHED}
            ],
        }
        for d in DIRECTIONS
    }


def direction_result(
    bench: Bench, tup: Tuple, direction: str, points, *, with_fine: bool, t_data_ref_s: float
) -> dict:
    """One data direction: its window, energies and checks from its points."""
    c = bench.checks
    ordered = sorted(points, key=lambda p: p.offset_s)
    shifts = [abs(p.t_data_s - t_data_ref_s) for p in ordered]
    edge_check = {
        "name": f"data_edge_unchanged_by_pulse_{direction}",
        "pass": max(shifts) <= c["max_edge_shift_s"],
        "detail": (
            f"the sampling pulse moves the swept ring edge by at most {_ps(max(shifts), 3)} "
            f"across {len(ordered)} decks (<= {_ps(c['max_edge_shift_s'])})"
        ),
    }
    try:
        aperture = extract_aperture(ordered, NEW_BIT[direction])
    except ApertureError as exc:
        return {
            "aperture": None,
            "error": str(exc),
            "points": [p.as_dict() for p in ordered],
            "energy": None,
            "checks": [
                {"name": f"window_bracketed_{direction}", "pass": False, "detail": str(exc)},
                edge_check,
            ],
        }
    plateau = aperture["plateau_clk_to_q_s"]
    spread = _spread(plateau)
    checks = [
        {
            "name": f"window_bracketed_{direction}",
            "pass": True,
            "detail": (
                f"last clean capture at offset {_ps(aperture['last_clean_capture_offset_s'])}, "
                f"first clean hold at {_ps(aperture['first_clean_hold_offset_s'])}, "
                f"{aperture['n_inside']} offsets inside, "
                f"{len(aperture['unresolved_offsets_s'])} never resolved"
            ),
        },
        {
            "name": f"plateau_delay_stable_{direction}",
            "pass": spread <= c["max_plateau_spread"],
            "detail": (
                f"{len(plateau)} setup-plateau captures, clock-to-Q {_ps(min(plateau))} to "
                f"{_ps(max(plateau))}, spread {spread:.2e} (<= {c['max_plateau_spread']:g})"
            ),
        },
        edge_check,
    ]
    if with_fine:
        # Each boundary lies between a clean and a non-clean offset; after the
        # fine pass both neighbours of each boundary are fine-step apart on
        # the grid the fine pass simulated.  The nominal offsets are judged,
        # not the measured ones: the sampling pulse moves the swept ring edge
        # by a fraction of a picosecond, so a measured gap is one fine step
        # plus that shift.
        fine = bench.sweep["fine_step_s"]
        gaps = [
            hi - lo
            for lo, hi in (
                aperture["capture_bracket_nominal_s"],
                aperture["hold_bracket_nominal_s"],
            )
        ]
        resolved = max(gaps) <= fine + 1e-18
        checks.append(
            {
                "name": f"fine_pass_resolved_boundaries_{direction}",
                "pass": resolved,
                "detail": (
                    f"window {_ps(aperture['aperture_s'], 2)} (lower bound "
                    f"{_ps(aperture['aperture_inner_s'], 2)}): each boundary within "
                    f"{_ps(fine)} of a simulated offset"
                    if resolved
                    else f"window {_ps(aperture['aperture_s'], 2)}, lower bound "
                    f"{_ps(aperture['aperture_inner_s'], 2)}: a boundary is more than "
                    f"{_ps(fine)} from its neighbours"
                ),
            }
        )
    try:
        energy = plateau_energies(ordered)
    except ApertureError as exc:
        energy = None
        checks.append({"name": f"plateau_energies_{direction}", "pass": False, "detail": str(exc)})
    return {
        "aperture": aperture,
        "points": [p.as_dict() for p in ordered],
        "energy": energy,
        "checks": checks,
    }


def half_period_check(bench: Bench, t0_s: float, points=()) -> dict:
    """The offset sweep against half the ring's period (:data:`HALF_PERIOD_RULE`).

    The nominal grid is what the bench designs, so it is what is judged:
    its furthest offset from the data edge must not exceed ``T_0 / 2`` of
    the loaded ring, or the sampling edge is nearer another edge of the
    same kind than the one swept.  The measured offsets of ``points`` are
    reported beside it (the sampling pulse moves an edge by a fraction of a
    picosecond) and judged on the same bound."""
    sw = bench.sweep
    reach = max(-sw["lo_s"], sw["hi_s"])
    half = t0_s / 2
    measured = max((abs(p["offset_s"]) for p in points), default=None)
    inside = reach <= half and (measured is None or measured <= half)
    return {
        "name": HALF_PERIOD_RULE,
        "pass": inside,
        "detail": (
            f"sweep {_ps(sw['lo_s'], 0)} to {_ps(sw['hi_s'], 0)} against half the loaded "
            f"period {_ps(half, 1)} (T_0 {_ps(t0_s, 2)})"
            + (
                f"; the largest measured |offset| {_ps(measured, 2)} over {len(points)} decks"
                if measured is not None
                else ""
            )
            + (" (inside)" if inside else " -- the sweep leaves +/- T_0 / 2")
        ),
    }


def neighbour_edge_check(bench: Bench, t0_s: float, direction: str, aperture: dict | None) -> dict:
    """The sweep's low end against the next opposite edge as the sampler sees
    it.  Half the period is the bound the issue states, but the latch closes
    some delay ``h`` past the clock pin's crossing (the window's first clean
    hold), and the ring moves on meanwhile: a probe whose clock crosses
    ``h`` before the next opposite edge is decided by that edge, not by the
    one swept.  So the grid must end at least one coarse step above
    ``-(T_0 / 2 - h)``.  The first clean hold only estimates the latch's delay,
    and can understate it, so passing is a screen and does not show that every
    probe was decided by the swept edge.  A direction without a window has no ``h`` to state
    and is not judged here."""
    lo, step = bench.sweep["lo_s"], bench.sweep["coarse_step_s"]
    if aperture is None:
        return {
            "name": f"sweep_clear_of_neighbouring_edge_{direction}",
            "pass": False,
            "detail": f"{direction}: no window, so the sampler's delay past the clock pin is not known",
        }
    h = aperture["first_clean_hold_offset_s"]
    boundary = -(t0_s / 2 - h)
    passed = lo > boundary + step
    return {
        "name": f"sweep_clear_of_neighbouring_edge_{direction}",
        "pass": passed,
        "detail": (
            f"{direction}: the sweep ends at {_ps(lo, 0)}, {_ps(lo - boundary, 1)} above the "
            f"estimated neighbouring-edge boundary {_ps(boundary, 1)} = -(T_0 / 2 - h) with T_0 {_ps(t0_s, 1)} "
            f"and h = {_ps(h, 1)} (the first clean hold, an estimate of the latch's delay past the "
            f"clock pin; a screen, not proof that every probe saw the swept edge)"
            if passed
            else f"{direction}: the sweep ends at {_ps(lo, 0)}, inside {_ps(boundary + step, 1)}, "
            f"one coarse step above the neighbouring-edge boundary {_ps(boundary, 1)} = -(T_0 / 2 - h) "
            f"with h = {_ps(h, 1)}: the lowest offsets may be decided by the next opposite edge"
        ),
    }


def tuple_result(
    bench: Bench,
    tup: Tuple,
    bare: dict,
    refs: dict,
    static: list[dict],
    load: dict,
    directions: dict,
    *,
    with_fine: bool,
    jitter: dict | None = None,
) -> dict:
    """Everything the record states for one tuple, with its checks.  ``jitter``
    is the tuple's :func:`jitter_result` (``None``: the phase did not run)."""
    c = bench.checks
    loaded = refs["up"]
    checks = ring_checks(bench, tup, bare, refs)
    for d in DIRECTIONS:
        checks += directions[d]["checks"]
    checks.append(
        half_period_check(
            bench, loaded["t0_s"], [p for d in DIRECTIONS for p in directions[d]["points"]]
        )
    )
    if load is not None:
        checks += [
            neighbour_edge_check(bench, loaded["t0_s"], d, directions[d]["aperture"])
            for d in DIRECTIONS
        ]
    if jitter is not None:
        checks += jitter["checks"]
    union, sizing = None, None
    if all(directions[d]["aperture"] is not None for d in DIRECTIONS):
        union = union_window({d: directions[d]["aperture"] for d in DIRECTIONS})
        ratio = {
            d: loaded["t0_s"] / (2 * directions[d]["aperture"]["aperture_s"]) for d in DIRECTIONS
        }
        ratio_union = loaded["t0_s"] / (2 * union["aperture_s"])
        holds = ratio_union >= SIZING_MARGIN
        sizing = {
            "margin": SIZING_MARGIN,
            "ratio": ratio,
            "ratio_union": ratio_union,
            "required_period_s": 2 * union["aperture_s"] * SIZING_MARGIN,
            "holds": holds,
        }
        checks.append(
            {
                "name": "ring_period_covers_aperture",
                "pass": holds,
                "detail": (
                    f"loaded T_0 {_ps(loaded['t0_s'], 2)} against 2 A_s margin = "
                    f"{_ps(sizing['required_period_s'], 2)} for the union window "
                    f"{_ps(union['aperture_s'], 2)} (T_0 / 2 A_s = {ratio_union:.2f} against "
                    f"margin {SIZING_MARGIN:g}; per direction "
                    + ", ".join(f"{d} {ratio[d]:.2f}" for d in DIRECTIONS)
                    + ")"
                ),
            }
        )
    energies = [directions[d]["energy"] for d in DIRECTIONS if directions[d]["energy"]]
    energy = None
    if energies:
        p_static = max(s["p_static_w"] for s in static)
        p_tracking = statistics.fmean(r["p_tracking_w"] for r in refs.values())
        e_sample = statistics.fmean(
            0.5 * (e["e_toggle_j"] + e["e_hold_j"]) for e in energies
        )
        energy = {
            "e_toggle_j": statistics.fmean(e["e_toggle_j"] for e in energies),
            "e_hold_j": statistics.fmean(e["e_hold_j"] for e in energies),
            "e_sample_balanced_j": e_sample,
            "p_tracking_w": p_tracking,
            "p_static_w": p_static,
            "e_per_sample_at_fs_j": e_sample + p_tracking / FS_MIN_HZ,
            "fs_hz": FS_MIN_HZ,
            "load_capacitance_f": LOAD_F,
            "load_toggle_energy_j": LOAD_F * tup.vdd**2,
        }
    return {
        "tuple": tup.name,
        "corner": tup.corner,
        "temp_c": tup.temp_c,
        "vdd": tup.vdd,
        "ring": {
            "t0_loaded_s": loaded["t0_s"],
            "t0_bare_s": bare["t0_s"],
            "t0_ratio": loaded["t0_s"] / bare["t0_s"],
            "rise_slew_s": loaded["rise_slew_s"],
            "fall_slew_s": loaded["fall_slew_s"],
            "out_min_v": loaded["out_min_v"],
            "out_max_v": loaded["out_max_v"],
            "n_edges": loaded["n_edges"],
            "hold_disturbance_v": {d: refs[d]["hold_disturbance_v"] for d in DIRECTIONS},
            "t_data_s": {d: refs[d]["t_data_s"] for d in DIRECTIONS},
            "edge_index": bench.sweep["edge_index"],
        },
        "static": static,
        "load": load,
        "directions": directions,
        "union": union,
        "sizing": sizing,
        "energy": energy,
        "jitter": jitter,
        "fine_pass": with_fine,
        "searched": load is not None,
        "checks": checks,
    }


def check_max_workers(backend, max_workers) -> None:
    """Refuse a ``--max-workers`` that no klt request could carry: the
    bench's phases stage it on the fleet's pool."""
    if max_workers is not None and (
        backend == klt_request.LOCAL
        or isinstance(max_workers, bool)
        or not isinstance(max_workers, int)
        or max_workers < 1
    ):
        raise BenchError(
            "--max-workers stages a worker limit on a klt request: it needs "
            "--backend batch, and a positive integer"
        )


def jitter_phases(run: BenchRun, bench: Bench, results: list[dict], periods: dict) -> None:
    """The jitter phase (issue #4): calibrate the ring's noise sources as the
    jitter-energy bench does, then run the bare and the loaded ring with
    them on, and attach each tuple's :func:`jitter_result` (and its checks)
    to its result.  ``periods`` names each tuple's noise-free period per ring
    (``bare``, ``loaded``), which sizes its trial decks.

    Four fleet phases: the cell's ``.noise`` / ``.ac`` decks for every tuple
    at once, the sense deck at the ideal amplitude, the sense deck at the
    corrected amplitude, and every control and trial of both rings."""
    noise = load_jitter_bench(bench)
    by_name = {t.name: t for t in noise.tuples}
    of = lambda outcomes, tup: [o for o in outcomes if o.job.tup.name == tup.name]  # noqa: E731
    cal = run.phase(
        "jitter-cal", [j for tup in bench.tuples for j in jitter_energy.calibration_jobs(noise, by_name[tup.name])]
    )
    calibrations = {tup.name: jitter_energy.calibrate(noise, of(cal, tup)) for tup in bench.tuples}
    sensed = run.phase(
        "jitter-sense-a",
        [
            sense_job(bench, noise, tup, calibrations[tup.name]["amplitude_a"], "a")
            for tup in bench.tuples
        ],
    )
    amplitudes, prepared = {}, {}
    for tup in bench.tuples:
        before = jitter_energy.delivered(noise, of(sensed, tup)[0])
        na = corrected_amplitude(noise, calibrations[tup.name], before)
        amplitudes[tup.name] = na
        stops = {ring: noise_tstop_s(noise, periods[tup.name][ring]) for ring in JITTER_RINGS}
        prepared[tup.name] = (before, stops, na)
    tran_jobs = []
    for tup in bench.tuples:
        _, stops, na = prepared[tup.name]
        for ring in JITTER_RINGS:
            tran_jobs += noise_trial_jobs(bench, noise, tup, na, ring, stops[ring], bench.trials)
        tran_jobs.append(sense_job(bench, noise, tup, na, "b"))
    tran = run.phase("jitter-tran", tran_jobs)
    for r in results:
        tup = next(t for t in bench.tuples if t.name == r["tuple"])
        before, stops, na = prepared[tup.name]
        after = jitter_energy.delivered(noise, next(o for o in of(tran, tup) if o.job.kind == "sense"))
        rings = {
            ring: jitter_ring_result(
                [o for o in of(tran, tup) if o.job.kind in (NOISE_CONTROL, NOISE_TRIAL) and o.job.group == ring],
                tup,
                noise,
                ring,
            )
            for ring in JITTER_RINGS
        }
        r["jitter"] = jitter_result(
            bench, noise, tup, calibrations[tup.name], before, after, na, stops, rings
        )
        r["checks"] = r["checks"] + r["jitter"]["checks"]


def run_bench(
    sim_dir: Path | None = None,
    workdir: Path | None = None,
    *,
    backend=None,
    max_workers=None,
    tuples=None,
    ring=None,
    no_write=False,
    allow_toolchain_drift=False,
    timeout_s=DEFAULT_TIMEOUT_S,
    which=shutil.which,
    pdk_finder=pdk_mod.find_pdk,
    run_point=runner.run_point,
    submitter=None,
    ngspice_version=runner.ngspice_version,
    supersedes="",
    mismatch=False,
    draws: int | None = None,
    max_units_per_job: int | None = None,
    max_concurrent_jobs: int | None = None,
    capacity_wait_s: float | None = None,
    skip_jitter: bool = False,
    resume: Path | None = None,
) -> dict:
    """Run the phases and return the bench report (see :func:`main`).

    ``ring`` is a starved-ring netlist to drive the sampler in place of the
    one ``bench.json`` names (a re-sizing candidate; it must be a candidate
    of the jitter-energy bench for the jitter phase to calibrate it).
    ``max_workers`` is staged on every klt request and ``capacity_wait_s``
    is how long each fleet launch waits out a capacity refusal before the
    run fails (``klt_request``'s default when ``None``).  ``skip_jitter``
    leaves out the jitter phase of a ``--no-write`` run only: a recorded run
    measures the jitter load.

    ``mismatch`` runs the bench's mismatch mode instead (sg13g2-trng issue
    #68, :mod:`sim.harness.sampler_mismatch`), with ``draws`` draws per
    tuple in place of ``bench.json``'s ``mismatch.draws`` and its fleet
    rounds split into jobs of at most ``max_units_per_job`` decks."""
    if capacity_wait_s is not None and (
        isinstance(capacity_wait_s, bool)
        or not isinstance(capacity_wait_s, (int, float))
        or not math.isfinite(capacity_wait_s)
        or capacity_wait_s < 0
    ):
        raise BenchError(
            f"capacity_wait_s must be a non-negative number of seconds, got {capacity_wait_s!r}"
        )
    if skip_jitter and not no_write:
        raise BenchError("--skip-jitter records nothing: a recorded run measures the jitter load")
    if mismatch:
        from . import sampler_mismatch

        return sampler_mismatch.run_campaign(
            sim_dir,
            workdir,
            backend=backend,
            max_workers=max_workers,
            tuples=tuples,
            no_write=no_write,
            allow_toolchain_drift=allow_toolchain_drift,
            timeout_s=timeout_s,
            which=which,
            run_point=run_point,
            submitter=submitter,
            ngspice_version=ngspice_version,
            pdk_finder=pdk_finder,
            resume=resume,
            supersedes=supersedes,
            draws=draws,
            max_units_per_job=max_units_per_job,
            max_concurrent_jobs=max_concurrent_jobs,
            capacity_wait_s=capacity_wait_s,
        )

    def tune(bench):
        check_max_workers(backend, max_workers)
        if ring is not None:
            netlist = Path(ring).resolve()
            if not netlist.is_file():
                raise BenchError(f"--ring: {netlist} is not a file")
            if ".subckt sro_ring " not in netlist.read_text():
                raise BenchError(f"--ring: {netlist} does not define sro_ring")
            bench = replace(bench, design_netlists=(netlist, *bench.design_netlists[1:]))
        for name, value in (
            ("--max-units-per-job", max_units_per_job),
            ("--max-concurrent-jobs", max_concurrent_jobs),
        ):
            if value is not None and (
                isinstance(value, bool) or not isinstance(value, int) or value < 1
            ):
                raise BenchError(f"{name} must be a positive integer")
        if max_concurrent_jobs is not None and max_units_per_job is None:
            raise BenchError("--max-concurrent-jobs needs --max-units-per-job")
        return bench

    run = BenchRun(
        EXPERIMENT,
        sim_dir,
        workdir,
        error=ApertureError,
        run_decks=run_decks,
        timeout_s=timeout_s,
        backend=backend,
        max_workers=max_workers,
        max_units_per_job=max_units_per_job,
        max_concurrent_jobs=max_concurrent_jobs,
        capacity_wait_s=capacity_wait_s,
        supersedes=supersedes,
        allow_toolchain_drift=allow_toolchain_drift,
        which=which,
        run_point=run_point,
        submitter=submitter,
    )
    if not run.resolve(
        load=load_bench,
        designs=lambda bench: bench.design_netlists,
        tuples=tuples,
        no_write=no_write,
        tune=tune,
        pdk_finder=pdk_finder,
        ngspice_version=ngspice_version,
    ):
        return run.report
    return sampler_session.run_session(
        run, resume, _baseline, mode="baseline", skip_jitter=skip_jitter,
    )


def _baseline(run, session, skip_jitter):
    bench = run.bench
    design_sha = {
        p.relative_to(run.sim_dir.parent).as_posix(): hashlib.sha256(text.encode()).hexdigest()
        for p, text in zip(bench.design_netlists, run.design_texts)
    }

    lead, observe = bench.clock["lead_s"], bench.clock["observe_s"]
    coarse_step, fine_step = bench.sweep["coarse_step_s"], bench.sweep["fine_step_s"]
    try:
        results = []
        sweep_outcomes: list[DeckOutcome] = []
        periods: dict[str, dict] = {}
        ring_by_tag = {
            o.job.point.corner.name: o
            for o in run.phase("ring", [j for tup in bench.tuples for j in ring_jobs(bench, tup)])
        }
        for tup in bench.tuples:
            prefix = f"{_corner(tup.corner).name}-"
            bare = read_ring(ring_by_tag[prefix + "bare"], tup, bench.sweep["periods"])
            refs = {
                d: read_reference(
                    ring_by_tag[prefix + f"ref-{d}"], tup, bench, d, complete_swing=False
                )
                for d in DIRECTIONS
            }
            periods[tup.name] = {"bare": bare["t0_s"], "loaded": refs["up"]["t0_s"]}
            static = [read_static(ring_by_tag[prefix + f"static{b}"], tup) for b in (0, 1)]
            if not drives_sampler(refs, tup.vdd, bench.checks["min_ring_amplitude"]):
                # A ring that cannot drive the sampler has no window to
                # search: no sweep deck is run for this tuple, and what the
                # ring does under the load is graded and recorded instead.
                results.append(
                    tuple_result(
                        bench, tup, bare, refs, static, None, unsearched(), with_fine=False
                    )
                )
                continue
            coarse_jobs = [
                load_job(bench, tup, refs["up"]["rise_slew_s"], refs["up"]["fall_slew_s"])
            ]
            coarse_jobs += [
                j
                for d in DIRECTIONS
                for j in sweep_jobs(bench, tup, d, refs[d]["t_data_s"], coarse_offsets(bench), "c")
            ]
            coarse_out = run.phase("coarse-" + tup.name, coarse_jobs)
            load = read_load(
                coarse_out[0], tup, bench, refs["up"]["rise_slew_s"], refs["up"]["fall_slew_s"]
            )
            sweep_outcomes += coarse_out[1:]
            coarse_points = {
                d: [
                    read_sweep(o, tup, d, refs[d], lead, observe)[0]
                    for o in coarse_out[1:]
                    if o.job.direction == d
                ]
                for d in DIRECTIONS
            }
            coarse = {
                d: direction_result(
                    bench,
                    tup,
                    d,
                    coarse_points[d],
                    with_fine=False,
                    t_data_ref_s=refs[d]["t_data_s"],
                )
                for d in DIRECTIONS
            }
            fine_out: list[DeckOutcome] = []
            if all(coarse[d]["aperture"] is not None for d in DIRECTIONS):
                fine_out = run.phase(
                    "fine-" + tup.name,
                    [
                        j
                        for d in DIRECTIONS
                        for j in sweep_jobs(
                            bench,
                            tup,
                            d,
                            refs[d]["t_data_s"],
                            fine_offsets(coarse[d]["aperture"], coarse_step, fine_step),
                            "f",
                        )
                    ],
                )
                sweep_outcomes += fine_out
            directions = {}
            for d in DIRECTIONS:
                fine_points = [
                    read_sweep(o, tup, d, refs[d], lead, observe)[0]
                    for o in fine_out
                    if o.job.direction == d
                ]
                directions[d] = direction_result(
                    bench,
                    tup,
                    d,
                    coarse_points[d] + fine_points,
                    with_fine=bool(fine_out),
                    t_data_ref_s=refs[d]["t_data_s"],
                )
            results.append(
                tuple_result(
                    bench, tup, bare, refs, static, load, directions, with_fine=bool(fine_out)
                )
            )
        if not skip_jitter:
            jitter_phases(run, bench, results, periods)
        run.report["tuples"] = results
    except (ApertureError, klt_request.KltSimError) as exc:
        return run.aborted(exc)
    session.finish(run.dispatches)
    if run.drift_refused():
        return run.report
    run.judge([c for r in results for c in r["checks"]])
    run.report["_outcomes"] = sweep_outcomes
    run.report["_design_sha"] = design_sha
    run.report["_dispatches"] = run.dispatches
    if run.bundle is None:
        return run.report

    # The sweep deck IDs identify individual results. The physical tuples
    # describe process coverage independently of the number of offsets. A run
    # that searched nothing (every tuple's ring failed under the load) keeps
    # the ring decks as its grid.
    grid = sweep_outcomes or list(ring_by_tag.values())
    sweep_tb = grid[0].job.tb
    points = [o.job.point for o in grid]
    sweep_results = [o.result for o in grid]
    record = run.build_record(
        sweep_tb,
        points,
        sweep_results,
        render_evidence(run.record_id, design_sha, results, run.dispatches, bench),
        statistical_convention=STATISTICAL_CONVENTION,
        subset_reason=SUBSET_REASON,
    )
    payload = json.dumps(
        {
            "record_id": run.record_id,
            "design_sha256": design_sha,
            "criterion": CRITERION,
            "dispatches": run.dispatches,
            "toolchain": run.toolchain,
            "bench": str(bench.source.relative_to(run.sim_dir.parent)),
            "tuples": results,
        },
        indent=2,
        default=str,
    )
    return run.publish(record, [(run.bundle / "evidence" / f"{EXPERIMENT}.json", payload)])


# --------------------------------------------------------------------------
# the record
# --------------------------------------------------------------------------


def _window_cell(aperture: dict) -> str:
    if aperture is None:
        return "not resolved"
    return (
        f"[{_ps(aperture['last_clean_capture_offset_s'])}, "
        f"{_ps(aperture['first_clean_hold_offset_s'])}]"
    )


def _width(aperture: dict) -> str:
    return _ps(aperture["aperture_s"], 2) if aperture else "n/a"


def render_evidence(
    record_id: str, design_sha: dict, results, dispatches, bench: Bench
) -> list[str]:
    """The record's evidence as Markdown lines for the core's renderer."""
    from . import HARNESS_VERSION

    clk, sw, tr = bench.clock, bench.sweep, bench.transient
    lines = [
        "**CHARACTERIZATION, not acceptance.** Measured values with provenance for the "
        "sampler-resolution constraint of the sizing law (sg13g2-trng spec/target-spec.md "
        "section 3, constraint 2, carried into this repo's draft target specification; this "
        "repo's spec is not ratified, issue #1). No spec row is checked, edited or claimed "
        "met; `A_s` here is the candidate cell's measured window, and the ring count N stays "
        "open. Simulation estimates: no entropy figure here is a measurement until silicon.",
        "",
        "- **Design**: "
        + " and ".join(f"`{rel}`, sha256 `{sha}`" for rel, sha in design_sha.items())
        + " -- the series-starved ring whose output node drives the cell (the ring's netlist "
        "is the first design above; `design/starved-ring/README.md`) and the candidate "
        "sampler cell (data input buffer, three-inverter clock buffer, two transmission-gate "
        "master-slave latches, output buffer; device sizes and reasons in "
        "design/sampler/README.md). Both are imported from sg13g2-trng at the commit "
        "design/sampler/README.md records",
        f"- **Harness**: v{HARNESS_VERSION}; bench `sim/sampler-aperture/testbench/bench.json`",
        f"- **Stimulus**: the data pin is the loaded ring's own `out` node (the ring and the "
        "cell are in every deck); the clock pin is a rail-to-rail PWL with a 10-90 % slew of "
        f"{clk['slew_10_90_s'] * 1e9:g} ns (sg13g2-trng's slowest allowed input slew), one "
        f"rising edge per deck held high {clk['high_s'] * 1e9:g} ns; the output is loaded with "
        f"{LOAD_F * 1e15:g} fF; the cell has its own supply source; the slave "
        "latch starts holding the old bit through `.ic` (the state a previous sampling edge "
        "leaves), so no priming pulse is needed",
        f"- **Offset**: ``t_data - t_clk``, each deck's measured 50 % crossings; `up` is a "
        f"rising data edge, `down` a falling one, each the ring's {sw['edge_index']}-th edge "
        "of that kind after start-up",
        f"- **Sweep**: coarse {_ps(sw['lo_s'], 0)} to {_ps(sw['hi_s'], 0)} at "
        f"{_ps(sw['coarse_step_s'], 0)}, then {_ps(sw['fine_step_s'])} inside the two coarse "
        "intervals that bracket the window; the waveform is exported from "
        f"{clk['lead_s'] * 1e9:g} ns before to {clk['observe_s'] * 1e9:g} ns after the clock "
        f"pin's crossing on a {tr['tstep_s'] * 1e12:g} ps grid. The sweep stays inside half "
        "the loaded ring's period (check `sweep_inside_half_period`): past `T_0 / 2` the "
        "sampling edge would be nearer another edge of the same kind than the one swept. "
        "It also ends above the neighbouring opposite edge as the sampler sees it (check "
        "`sweep_clear_of_neighbouring_edge_<dir>`): the latch closes some delay past the clock "
        "pin's crossing, so a probe near `-T_0 / 2` is decided by the next edge, not the swept "
        "one -- which a sparse probe at -150 and -200 ps showed on this ring, and why the grid "
        "ends at -100 ps. The check estimates that delay as the window's first clean hold `h` "
        "and places the boundary at `-(T_0 / 2 - h)`: a screen, not proof that every probe saw "
        "the swept edge",
        f"- **Resolution criterion**: {CRITERION}.",
        f"- **Noise**: {NOISE_NOTE}",
        "- **Jitter load**: " + JITTER_NOTE,
        "- **Where each phase ran**: " + phase_lines(dispatches),
        f"- **Physical coverage**: {len(results)} PVT tuples, with "
        f"{sum(len(d['points']) for r in results for d in r['directions'].values())} "
        "offset-sweep decks and "
        f"{sum(len(ring['runs']) for r in results if r.get('jitter') for ring in (r['jitter']['bare'], r['jitter']['loaded']))} "
        "noise-on jitter trials of the bare and the loaded ring",
        f"- **Scope**: {SUBSET_REASON}.",
        "",
        "### Summary per tuple",
        "",
        "| Tuple | `T_0` loaded | `T_0` bare | loaded / bare | out rise / fall (10-90 %) | "
        "window `up` (ps) | `A_s` `up` | window `down` (ps) | `A_s` `down` | union window (ps) | "
        "`A_s` union | `T_0` / (2 `A_s`) union | vs margin 1.5 | nominal clk-to-Q `up` / `down` | "
        "tracking power | static power | data-pin load up / down | `E` toggle / hold | "
        "`E` per sample at 8.0 MHz |",
        "|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|",
    ]
    for r in results:
        lines.append(_summary_row(r))
    lines += [
        "",
        "Offsets and windows are ``t_data - t_clk`` in ps: data before the clock pin's "
        "crossing is negative. A window runs from the last offset that still captures the new "
        "value cleanly to the first that holds the old value cleanly; `A_s` is that span (an "
        "upper bound within one sweep step). The union of the two data directions is the "
        "aperture a ring output presents, since it carries both. `T_0` / (2 `A_s`) is compared "
        "with the sizing law's margin, `M` = 1.5: the constraint `T_0 >= 2 A_s M` holds when "
        "the ratio is at least the margin. Energy: the cell's supply charge of one sampling "
        "pulse (both clock edges) less the same interval of the reference deck without it. "
        "That difference is the pulse's own cost less the tracking energy it saves by holding "
        "the master while the clock is high, which varies with where the ring's edges fall in "
        "the window (about one ring edge's worth, a few fJ); toggle = the output changes, "
        "hold = it does not, each the mean over both data directions. Per sample at 8.0 MHz "
        "adds the tracking energy over one sample period, including leakage. Tracking power "
        "is measured with the clock parked low (the master transparent all of the time, an "
        "upper bound for a clock whose high time holds it). The output's 50 fF costs `C VDD^2` each time it "
        "charges, so a rising toggle costs more than a falling one.",
        "",
    ]
    lines += ["### Jitter load per tuple", "", JITTER_TABLE_NOTE, ""]
    lines.append(
        "| Tuple | `sigma_1` bare (ps) | 95 % interval | `sigma_1` loaded (ps) | 95 % interval | "
        "loaded / bare | ratio interval | `T_0` bare / loaded, noise decks (ps) | noise-off "
        "`sigma_1` bare / loaded (s) | amplitude (A) | trials per ring |"
    )
    lines.append("|---|---|---|---|---|---|---|---|---|---|---|")
    for r in results:
        lines.append(_jitter_row(r))
    lines.append("")
    for r in results:
        lines += _tuple_lines(r)
    lines += ["### Checks", ""]
    for c in (y for x in results for y in x["checks"]):
        lines.append(f"- {'PASS' if c['pass'] else '**FAIL**'} `{c['name']}`: {c['detail']}")
    lines.append("")
    return lines


def _summary_row(r: dict) -> str:
    ring, dirs = r["ring"], r["directions"]
    union, sizing, energy, load = r["union"], r["sizing"], r["energy"], r["load"]
    ap = {d: dirs[d]["aperture"] for d in DIRECTIONS}
    static = _nw(max(s["p_static_w"] for s in r["static"]))
    cells = [
        f"`{r['corner']}` / {r['temp_c']:g} C / {r['vdd']:.2f} V",
        _ps(ring["t0_loaded_s"], 2),
        _ps(ring["t0_bare_s"], 2),
        f"{ring['t0_ratio']:.3f}",
        (
            f"{_ps(ring['rise_slew_s'], 0)} / {_ps(ring['fall_slew_s'], 0)}"
            if ring["rise_slew_s"] is not None
            else "incomplete"
        ),
        _window_cell(ap["up"]),
        _width(ap["up"]),
        _window_cell(ap["down"]),
        _width(ap["down"]),
        f"[{_ps(union['start_s'])}, {_ps(union['end_s'])}]" if union else "n/a",
        _ps(union["aperture_s"], 2) if union else "n/a",
        f"{sizing['ratio_union']:.2f}" if sizing else "n/a",
        ("**holds**" if sizing["holds"] else "**fails**") if sizing else "n/a",
    ]
    if ap["up"] and ap["down"]:
        cells.append(
            f"{_ps(ap['up']['nominal_clk_to_q_s'], 0)} / "
            f"{_ps(ap['down']['nominal_clk_to_q_s'], 0)}"
        )
    else:
        cells.append("n/a")
    cells += [
        _uw(energy["p_tracking_w"]) if energy else "n/a",
        static,
        f"{_ff(load['c_up_f'])} / {_ff(load['c_down_f'])}" if load else "not run",
        f"{_fj(energy['e_toggle_j'])} / {_fj(energy['e_hold_j'])}" if energy else "n/a",
        _fj(energy["e_per_sample_at_fs_j"]) if energy else "n/a",
    ]
    return "| " + " | ".join(cells) + " |"


def _tuple_lines(r: dict) -> list[str]:
    ring, dirs, union, sizing, energy = (
        r["ring"], r["directions"], r["union"], r["sizing"], r["energy"],
    )
    static_max = _nw(max(s["p_static_w"] for s in r["static"]))
    complete = ring["rise_slew_s"] is not None and ring["fall_slew_s"] is not None
    slews = (
        f"10-90 % rise {_ps(ring['rise_slew_s'])}, fall {_ps(ring['fall_slew_s'])}"
        if complete
        else f"no complete 10-90 % transition (at most {ring['out_max_v'] / r['vdd']:.3f} of VDD)"
    )
    load = r["load"]
    out = [
        f"### Tuple `{r['tuple']}`: `{r['corner']}` / {r['temp_c']:g} C / {r['vdd']:.2f} V",
        "",
        f"- **Ring**: loaded `T_0` {_ps(ring['t0_loaded_s'], 3)} (bare ring "
        f"{_ps(ring['t0_bare_s'], 3)}, ratio {ring['t0_ratio']:.3f}); loaded output swing "
        f"{ring['out_min_v']:.3f} to {ring['out_max_v']:.3f} V, {slews}; {ring['n_edges']} rising "
        f"edges in the run; the swept edges are at "
        + ", ".join(f"{d} {_ps(ring['t_data_s'][d], 3)}" for d in DIRECTIONS)
        + f" after start-up (the ring's {ring['edge_index']}-th of each kind)",
        f"- **Cell at rest**: supply current "
        + " and ".join(
            f"{_sci(s['i_static_a'], 2)} A at data {i}" for i, s in enumerate(r["static"])
        )
        + f" (static power at most {static_max})"
        + (
            f"; with the clock parked and the master tracking the ring, "
            f"{_uw(energy['p_tracking_w'])}"
            if energy
            else ""
        ),
        f"- **Data-pin load**: charge per rising transition {_sci(load['q_up_c'], 3)} C "
        f"({_ff(load['c_up_f'])}), per falling transition {_sci(load['q_down_c'], 3)} C "
        f"({_ff(load['c_down_f'])}); the cell alone, its data pin driven at the loaded ring "
        "node's edge rates, clock parked (master transparent)"
        if load
        else "- **Data-pin load**: not measured: the cell-alone decks are driven at the loaded "
        "ring's edge rates, which this ring does not have",
    ]
    if energy:
        out.append(
            f"- **Energy**: one sampling pulse with the output toggling "
            f"{_fj(energy['e_toggle_j'])}, holding {_fj(energy['e_hold_j'])}; the 50 fF output "
            f"load alone is {_fj(energy['load_toggle_energy_j'])} per toggle; per sample at "
            f"{energy['fs_hz'] / 1e6:g} MHz with a balanced stream "
            f"{_fj(energy['e_per_sample_at_fs_j'])} (half toggle, half hold, plus tracking "
            "energy over one sample period; the tracking power is an upper bound, "
            "measured with the master transparent all of the time)"
        )
    if r.get("jitter"):
        out += _jitter_lines(r["jitter"], ring)
    for d in DIRECTIONS:
        out += _direction_lines(d, dirs[d])
    if union and sizing:
        out.append(
            f"- **Union window**: [{_ps(union['start_s'])}, {_ps(union['end_s'])}], "
            f"`A_s` {_ps(union['aperture_s'], 2)} (lower bound "
            f"{_ps(union['aperture_inner_s'], 2)}); "
            f"loaded `T_0` {_ps(ring['t0_loaded_s'], 2)} against 2 `A_s` margin = "
            f"{_ps(sizing['required_period_s'], 2)}: `T_0` / (2 `A_s`) = "
            f"{sizing['ratio_union']:.2f} against margin {sizing['margin']:g}, so the sizing "
            f"law's constraint 2 {'holds' if sizing['holds'] else 'fails'} at this tuple. "
            "Characterization, not acceptance."
        )
    elif r.get("searched", True):
        out.append("- **Union window**: not resolved; see the failed window check below.")
    else:
        out.append(f"- **Union window**: not searched: {NOT_SEARCHED}. No sampling clock was "
                   "swept at this tuple, so `A_s` is not measured for this ring and cell.")
    out.append("")
    return out


def _jitter_lines(j: dict, ring: dict) -> list[str]:
    bare, loaded = j["bare"], j["loaded"]
    return [
        f"- **Jitter load**: with the jitter-energy bench's calibrated sources on the ring's "
        f"nodes (amplitude {_sci(j['amplitude_a'], 3)} A, `nt` {j['nt_s'] * 1e12:g} ps, "
        f"target density {_sci(j['target_density_a2_hz'], 3)} A^2/Hz), `sigma_1` over "
        f"{j['trials']} trials bare {_ps(bare['sigma_1_s']['mean'], 3)} (95 % "
        f"{_ps(bare['sigma_1_s']['lo'], 3)} to {_ps(bare['sigma_1_s']['hi'], 3)}), loaded "
        f"{_ps(loaded['sigma_1_s']['mean'], 3)} (95 % {_ps(loaded['sigma_1_s']['lo'], 3)} to "
        f"{_ps(loaded['sigma_1_s']['hi'], 3)}): loaded / bare {j['sigma_1_ratio']:.3f}, a "
        f"conservative [{j['sigma_1_ratio_interval'][0]:.3f}, {j['sigma_1_ratio_interval'][1]:.3f}] "
        f"from the two intervals; period over the trials "
        f"bare {_ps(bare['period_s']['mean'], 2)}, loaded {_ps(loaded['period_s']['mean'], 2)} "
        f"(noise-free decks: {_ps(ring['t0_bare_s'], 2)} and {_ps(ring['t0_loaded_s'], 2)}); "
        f"noise-off `sigma_1` {_sci(bare['control_sigma_1_s'], 2)} s bare, "
        f"{_sci(loaded['control_sigma_1_s'], 2)} s loaded. The sources are calibrated against "
        "the delay cell and sit on the ring's own nodes, so both decks of a tuple carry the "
        "same noise; what moves is the ring's translation of it to `out`. Simulation "
        "estimates: trnoise exposes no seed, every trial is a fresh process."
    ]


JITTER_NOTE = (
    "the ring alone and with the sampler attached (its clock parked, the reference deck's "
    "stimulus) each run with the jitter-energy bench's calibrated noise sources on -- the "
    "same cell `.noise` / `.ac` calibration, the same one amplitude correction and the same "
    "delivered-density check, on this record's own decks -- for `trials` fresh runs and a "
    "noise-off control each, read as that bench reads a trial (`sigma_1`, the 95 % Student-t "
    "interval over the trials). The loaded / bare ratio states the change the sampler's load "
    "makes to the ring's period jitter; its interval puts each end of the loaded mean's "
    "interval against the other end of the bare mean's, so it is conservative."
)
JITTER_TABLE_NOTE = (
    "`sigma_1` in ps with 95 % Student-t intervals over the trials; the ratio's interval is "
    "conservative (see Jitter load above). The periods are the noise decks' own means."
)


def _jitter_row(r: dict) -> str:
    j = r.get("jitter")
    if not j:
        return f"| `{r['corner']}` / {r['temp_c']:g} C / {r['vdd']:.2f} V | not run | | | | | | | | |"
    bare, loaded = j["bare"], j["loaded"]
    lo, hi = j["sigma_1_ratio_interval"]
    cells = [
        f"`{r['corner']}` / {r['temp_c']:g} C / {r['vdd']:.2f} V",
        _ps(bare["sigma_1_s"]["mean"], 2),
        f"[{_ps(bare['sigma_1_s']['lo'], 2)}, {_ps(bare['sigma_1_s']['hi'], 2)}]",
        _ps(loaded["sigma_1_s"]["mean"], 2),
        f"[{_ps(loaded['sigma_1_s']['lo'], 2)}, {_ps(loaded['sigma_1_s']['hi'], 2)}]",
        f"{j['sigma_1_ratio']:.3f}",
        f"[{lo:.3f}, {hi:.3f}]",
        f"{_ps(bare['period_s']['mean'], 1)} / {_ps(loaded['period_s']['mean'], 1)}",
        f"{_sci(bare['control_sigma_1_s'], 2)} / {_sci(loaded['control_sigma_1_s'], 2)}",
        _sci(j["amplitude_a"], 3),
        str(j["trials"]),
    ]
    return "| " + " | ".join(cells) + " |"


def _direction_lines(direction: str, d: dict) -> list[str]:
    ap = d["aperture"]
    if ap is None:
        return [f"- **Window `{direction}`**: not resolved: {d['error']}"]
    setup = -ap["last_clean_capture_offset_s"]
    setup_bracket = sorted(-x for x in ap["capture_bracket_s"])
    hold = ap["first_clean_hold_offset_s"]
    hold_bracket = ap["hold_bracket_s"]
    lines = [
        f"- **Window `{direction}`** (a {'rising' if direction == 'up' else 'falling'} data "
        f"edge): last clean capture at offset {_ps(ap['last_clean_capture_offset_s'], 2)}, "
        f"first clean hold at {_ps(ap['first_clean_hold_offset_s'], 2)}; `A_s` "
        f"{_ps(ap['aperture_s'], 2)} (lower bound {_ps(ap['aperture_inner_s'], 2)}); nominal "
        f"clock-to-Q {_ps(ap['nominal_clk_to_q_s'])}, resolution limit "
        f"{_ps(ap['clk_to_q_limit_s'])}; {ap['n_inside']} offsets inside, "
        f"{len(ap['unresolved_offsets_s'])} never resolved; the largest disturbance of a held "
        f"value inside the window {ap['disturbance_max_v']:.3f} V, of any held value in the "
        f"sweep {ap['hold_disturbance_max_v']:.3f} V. "
        "Maximum loaded Q deviation from the old rail on clean holds: "
        f"{_or_na(ap['q_clean_hold_disturbance_max_v'], 1.0, 6)} V. "
        "Pin-referenced: setup time "
        f"{_ps(setup, 2)} (between {_ps(setup_bracket[0], 2)} and {_ps(setup_bracket[1], 2)}), "
        f"hold time {_ps(hold, 2)} (between {_ps(hold_bracket[0], 2)} and "
        f"{_ps(hold_bracket[1], 2)}); their sum is the width, whatever the clock buffer's "
        "delay does to the split",
    ]
    low = ap["last_clean_capture_offset_s"] - 60e-12
    high = ap["first_clean_hold_offset_s"] + 60e-12
    near = [p for p in d["points"] if low <= p["offset_s"] <= high]
    lines += [
        f"  Points within 60 ps of the window ({len(near)} of {len(d['points'])}; every point "
        "is in `evidence/sampler-aperture.json`):",
        "",
        "| offset (ps) | nominal (ps) | captured | clk-to-Q (ps) | pin-to-Q (ps) | "
        "slave disturbance (V) | Q disturbance (V) | Q valid | `E` sample (fJ) | clean |",
        "|---|---|---|---|---|---|---|---|---|---|",
    ]
    for p in near:
        bit = {None: "unresolved", 0: "0", 1: "1"}[p["captured_bit"]]
        lines.append(
            f"| {p['offset_s'] * 1e12:.2f} | {p['nominal_offset_s'] * 1e12:.0f} | {bit} | "
            + _or_na(p["clk_to_q_s"], 1e12, 1)
            + " | "
            + _or_na(p["q_delay_s"], 1e12, 1)
            + " | "
            + _or_na(p["disturbance_v"], 1.0, 3)
            + " | "
            + _or_na(p["q_disturbance_v"], 1.0, 6)
            + f" | {'yes' if p['q_valid'] else 'no'}"
            + f" | {p['energy_sample_j'] * 1e15:.2f} | {p['clean'] or 'inside'} |"
        )
    lines.append("")
    return lines


def _or_na(value, scale: float, digits: int) -> str:
    return f"{value * scale:.{digits}f}" if value is not None else "n/a"


def format_report(report: dict) -> str:
    if report.get("mode") == "mismatch":
        from . import sampler_mismatch

        return sampler_mismatch.format_campaign(report)
    lines = [f"== sg13cmos5l-trng sampler-aperture bench ({report['experiment']}) =="]
    if "reason" in report:
        lines.append(f"ERROR: {report['reason']}")
    elif "skipped" in report:
        lines.append(f"SKIP: {report['skipped']}")
    else:
        lines.append(f"PDK: {report['pdk']['variant']} {report['pdk']['version']}")
        lines.append(f"ngspice: {report['ngspice']}")
        if "scratch_workspace" in report:
            lines.append(f"scratch workspace: {report['scratch_workspace']}")
        for r in report.get("tuples", []):
            if "checks" not in r:
                continue
            union, ring = r["union"], r["ring"]
            a_s = _ps(union["aperture_s"], 2) if union else "n/a"
            ratio = f"{r['sizing']['ratio_union']:.2f}" if r["sizing"] else "n/a"
            lines.append(
                f"  {r['tuple']:<16} T0={_ps(ring['t0_loaded_s'], 1)} "
                f"up={_window_cell(r['directions']['up']['aperture'])} "
                f"down={_window_cell(r['directions']['down']['aperture'])} "
                f"As_union={a_s} T0/(2As)={ratio} "
                f"{'holds' if r['sizing'] and r['sizing']['holds'] else 'FAILS'}"
            )
            if r.get("jitter"):
                j = r["jitter"]
                lines.append(
                    f"  {'':<16} sigma_1 bare {_ps(j['bare']['sigma_1_s']['mean'], 2)} loaded "
                    f"{_ps(j['loaded']['sigma_1_s']['mean'], 2)} ratio {j['sigma_1_ratio']:.3f}"
                )
        for c in report.get("checks", []):
            lines.append(f"  {'PASS' if c['pass'] else 'FAIL'}  {c['name']}: {c['detail']}")
        if report.get("record"):
            lines.append(f"record: {report['record']} ({report['status']})")
    lines.append(f"RESULT: {report['status'].upper()}")
    return "\n".join(lines)


def main(argv: list[str] | None = None) -> int:
    return cli_main(
        argv,
        run_bench,
        format_report,
        prog="python3 -m sim.harness.sampler_aperture",
        description="sampler-aperture bench: run the loaded ring, sweep the data-to-clock "
        "offset for a rising and a falling data edge and extract the paired setup/hold "
        "resolution window at the fixed tuples, then measure the ring's period jitter "
        "bare and with the sampler attached.",
        timeout_s=DEFAULT_TIMEOUT_S,
        backends=("auto", "local", "batch"),
        options=(
            ("--resume", dict(type=Path, metavar="WORKSPACE",
                              help="continue from the original sampler scratch workspace")),
            (
                "--max-workers",
                dict(
                    type=int,
                    help="worker limit staged on every klt request (the fleet's batch pool)",
                ),
            ),
            (
                "--capacity-wait-s",
                dict(
                    type=float,
                    default=None,
                    help="seconds each fleet launch waits out a capacity refusal "
                    "(default 600)",
                ),
            ),
            (
                "--ring",
                dict(default=None, help="a starved-ring netlist to drive the sampler in place "
                "of the one bench.json names (a re-sizing candidate; it must be a candidate "
                "of the jitter-energy bench)"),
            ),
            (
                "--skip-jitter",
                dict(
                    action="store_true",
                    help="leave out the jitter phase (only with --no-write: a recorded run "
                    "measures the jitter load)",
                ),
            ),
            (
                "--mismatch",
                dict(
                    action="store_true",
                    help="run the mismatch mode (sg13g2-trng issue #68): seeded "
                    "local-mismatch draws of the sampler's devices, each window found by a "
                    "bracketing search",
                ),
            ),
            (
                "--draws",
                dict(
                    type=int,
                    help="mismatch mode: draws per tuple instead of bench.json's mismatch.draws",
                ),
            ),
            (
                "--max-units-per-job",
                dict(
                    type=int,
                    help="batch: split each phase's deck list into fleet jobs of at most "
                    "this many decks, so no job outlives the fleet's whole-job ceiling "
                    "(klt sim merges the shards into one report)",
                ),
            ),
            (
                "--max-concurrent-jobs",
                dict(
                    type=int,
                    help="batch, with --max-units-per-job: shards in flight at once "
                    "(each then waits for capacity on its own)",
                ),
            ),
        ),
    )


if __name__ == "__main__":
    sys.exit(main())
