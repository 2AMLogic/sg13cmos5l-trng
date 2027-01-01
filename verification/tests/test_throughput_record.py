"""Check the latest RATE measurement offline and exercise the bench with a local PDK."""

import json
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import throughput as tp


def latest():
    return json.loads(max(tp.RECORDS.glob("*.json")).read_text())


def check_counts(record):
    window = record["window_periods"]
    start = record["window_start_cycle"]
    assert start == record["first_word_cycle"] + 1
    total = start + window
    expected = record["model_words_in_window"]
    assert expected > 0

    assert [run["period_ns"] for run in record["runs"]] == [125, 25]
    for run, bound in zip(record["runs"], (2_000_000, 10_000_000)):
        assert run["period_measured_ns"] == run["period_ns"]
        assert run["ready_cycles"] == run["fed_cycles"] == total
        assert run["stall_cycles"] == 0
        assert run["first_difference_cycle"] is None
        assert run["accepted_handshakes"] == expected + 1
        assert run["accepted_in_window"] == expected
        assert run["final"] == {"fault": 0, "fault_src": 0, "trip_count": 0}
        duration_ns = window * run["period_ns"]
        assert run["words_per_s"] == expected * 10**9 / duration_ns
        assert run["bits_per_s"] == expected * 32 * 10**9 / duration_ns
        assert run["bound_bits_per_s"] == bound
        assert run["at_or_above_bound"] == (expected * 32 * 10**9 >= bound * duration_ns)

    control = record["negative_control"]
    assert control["caught"] and control["matches_stalled_model"]
    assert control["period_measured_ns"] == 125
    assert start <= control["stall_at"] <= control["first_difference_cycle"] < total
    assert control["stall_len"] == control["stall_cycles"] > 0
    assert control["stall_at"] + control["stall_len"] <= total
    assert control["fed_cycles"] == control["ready_cycles"] + control["stall_cycles"] == total
    assert control["final"] == {"fault": 0, "fault_src": 0, "trip_count": 0}
    assert control["accepted_handshakes"] == control["accepted_in_window"] + 1
    assert control["missing_words"] == expected - control["accepted_in_window"] > 0


def test_record_counts_and_provenance():
    record = latest()
    assert record["simulation"] == "zero-delay functional, no SDF"
    assert record["window_periods"] >= 10**6
    check_counts(record)

    hashes = record["sha256"]
    assert hashes[str(tp.NETLIST.relative_to(tp.ROOT))] == json.loads(
        (tp.NETLIST.parent / "synthesize.json").read_text()
    )["netlist_sha256"]
    for name, digest in hashes.items():
        assert tp.sha256(tp.ROOT / name) == digest, name

    inputs = json.loads((tp.NETLIST.parent / "inputs.json").read_text())
    assert record["pdk_commit"] == inputs["pdk_commit"]
    assert record["cell_models_sha256"] == {
        Path(name).name: digest for name, digest in inputs["sha256"].items()
        if Path(name).name in tp.netlist_sim.CELL_MODELS
    }
    assert set(record["cell_models_sha256"]) == set(tp.netlist_sim.CELL_MODELS)
    assert all(record["tools"][tool] for tool in ("iverilog", "vvp", "cocotb", "python"))


def test_short_window(tmp_path):
    try:
        record = tp.run(tmp_path, window=32 * tp.BLOCK)
    except tp.smoke.SmokeSkipped as exc:
        pytest.skip(exc.reason)
    assert record["window_periods"] == 4096
    check_counts(record)


def test_incomplete_control_is_not_a_detection():
    # The last word is missing after the stall, but the bench stopped one cycle early.
    expected = [(1, 10), (5, 20), (9, 30)]
    observed = {
        "period_measured_ns": 125, "fed_cycles": 9, "ready_cycles": 7, "stall_cycles": 2,
        "accepted_handshakes": 2, "final": {"fault": 0, "fault_src": 0, "trip_count": 0},
    }
    with pytest.raises(ValueError, match="fed_cycles"):
        tp.compare(observed, expected[:-1], expected, samples=10, period=125, stall_at=8, stall_len=2)


def test_same_count_with_a_wrong_word_fails():
    expected = [(1, 10), (5, 20)]
    observed = {
        "period_measured_ns": 25, "fed_cycles": 6, "ready_cycles": 6, "stall_cycles": 0,
        "accepted_handshakes": 2, "final": {"fault": 0, "fault_src": 0, "trip_count": 0},
    }
    with pytest.raises(ValueError, match="cycle 5"):
        tp.compare(observed, [(1, 10), (5, 21)], expected, samples=6, period=25)


@pytest.mark.parametrize(("period", "bound"), [(125, 2_000_000), (25, 10_000_000)])
def test_one_missing_word_falls_below_the_bound(period, bound):
    assert tp.rate(7813, 1_000_064, period, bound)["at_or_above_bound"]
    assert not tp.rate(7812, 1_000_064, period, bound)["at_or_above_bound"]
