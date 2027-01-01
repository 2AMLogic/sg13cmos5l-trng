"""Check the spec index, target tables, and DR-0001 reproduction without a PDK."""

import json
import re
import subprocess
import sys
from collections import deque
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "verification"))
import digital_model as dm  # noqa: E402

SPEC = ROOT / "spec" / "target-spec.md"
README = ROOT / "README.md"
DR = ROOT / "spec" / "decision-records" / "DR-0001-target-spec.md"
IDS = ["VDD", "ENT-SRC", "H-RAW", "RAW-TAP", "COND", "H-COND", "HT", "TTFV", "RATE", "INJ", "PWR", "AREA"]
ROW_HEADER = ["ID", "Parameter", "Target", "Stretch", "Min", "Typ", "Max", "Kind", "Partition", "Source",
              "Binding corner (expected, unverified)"]


def table_after(text, heading):
    """The first markdown table under ``heading``: its header and its body cells."""
    lines = text[text.index(heading):].splitlines()[1:]
    rows = []
    for line in lines:
        if line.startswith("|"):
            rows.append(line)
        elif rows:
            break
    def split(row):
        return [cell.strip().strip("`") for cell in row.strip().strip("|").split("|")]
    return split(rows[0]), [split(row) for row in rows[2:]]


def test_spec_index_links_the_spec_and_its_first_two_decisions():
    spec_dir = SPEC.parent
    index = (spec_dir / "README.md").read_text()
    ring_decision = DR.with_name("DR-0002-ring-cell-and-count.md")
    for document in (SPEC, DR, ring_decision):
        assert document.is_file(), document
        link = document.relative_to(spec_dir).as_posix()
        assert f"]({link})" in index, f"Missing link to {link} in spec/README.md"


def test_readme_table_is_the_spec_row_table():
    header, rows = table_after(SPEC.read_text(), "## Row table")
    assert header == ROW_HEADER
    assert [row[0] for row in rows] == IDS
    _, status_rows = table_after(SPEC.read_text(), "## Row status")
    status = {row[0]: row[1] for row in status_rows}
    assert list(status) == IDS
    readme_header, readme_rows = table_after(README.read_text(), "## Target specification")
    assert readme_header == ["ID", "Parameter", "Target", "Stretch", "Source", "Status"]
    assert [row[0] for row in readme_rows] == IDS
    for row, readme_row in zip(rows, readme_rows):
        assert readme_row == [row[0], row[1], row[2], row[3], row[9], status[row[0]]]


def test_row_statuses_agree_with_the_record_status():
    _, status_rows = table_after(SPEC.read_text(), "## Row status")
    for row_id, status, _, _ in status_rows:
        assert status.startswith(("PROPOSED", "RATIFIED")), (row_id, status)
    record = DR.read_text()
    record_status = re.search(r"^status: (\S+)", record, re.M).group(1)
    assert record_status == "RATIFIED", "a ratified row needs a ratified record"
    _, scope = table_after(record, "### 12. Ratified scope")
    ratified = [row[0] for row in status_rows if row[1].startswith("RATIFIED")]
    assert ratified == [row[0] for row in scope] == ["VDD", "ENT-SRC", "RAW-TAP", "COND", "HT"]


def scope_and_status(row_id):
    """Return the decision and spec cells for the same partially ratified row."""
    _, scope = table_after(DR.read_text(), "### 12. Ratified scope")
    _, statuses = table_after(SPEC.read_text(), "## Row status")
    decision = next(row[1:] for row in scope if row[0] == row_id)
    status = next(row[1:] for row in statuses if row[0] == row_id)
    return decision, status


def test_ring_sizing_constraints_stay_proposed():
    """The topology binds independently of the injection-tolerance sizing constraints."""
    (binding, pending), (status, _, _) = scope_and_status("ENT-SRC")
    assert status.startswith("RATIFIED (topology only)") and "PROPOSED" in status
    for constraint in ("non-integer nominal frequency ratios", "one supply branch per ring"):
        assert constraint not in binding.lower()
        assert constraint in pending.lower() and constraint in status.lower()


def test_qualification_rule_binds_but_its_value_is_provisional():
    (binding, pending), (status, fixed, still_open) = scope_and_status("HT")
    rule = "L = max(W, C_RCT, max_i C_LIVE[i])"
    validity = ("A sample counts toward `L` or any test history only if its sampler captured it from the ring in "
                "the current enabled interval and it has passed both synchronizer stages.")
    for scope in (binding, fixed):
        assert rule in scope
        assert validity in scope
    assert "1076" not in binding and "1076" in pending
    assert "L = 1076 PROPOSED" in status
    assert "track sample validity from the sampler" in still_open


N = dm.DEFAULTS["n"]
STALE = 0b1111  # every ring and the raw bit high before enable
# How each start-up begins: from reset, or after this many disabled clocks in an already running block.
STARTS = {"reset": None, "one-clock disable": 1, "three-clock disable": 3}


def histories(model):
    """The qualification count and every test history length: raw RCT, APT and each ring's liveness RCT."""
    return (model.qual_count, model.rct.run, model.apt.index, *(test.run for test in model.live))


def start_up(length, n_samp, start, track_validity):
    """Run the pinned model from enable to its first transfer, with every sample tagged by its source capture.

    ``n_samp`` = 1 puts a rising-edge sampler ahead of the core: it has no reset, and its Q changes after the
    edge. ``n_samp`` = 0 presents each sample before its edge. ``track_validity`` applies the required rule by
    holding the tests idle until the first sample captured since enable leaves the second synchronizer stage.
    """
    live = length if length > dm.DEFAULTS["w"] else 1000
    model = dm.DigitalPartition(c_live=(live,) * N)
    assert model.length == length
    fresh = dm.uniform_samples(35, length + 200, N)
    fresh[0] = 0  # differs from the stale value, so the first capture is visible at the tap
    sampler_q = STALE

    def edge(word, enable):
        nonlocal sampler_q
        core_input, sampler_q = (sampler_q, word) if n_samp else (word, word)
        return model.cycle(dm.Inputs.sample(core_input, N, enable=enable, data_ready=1))

    if STARTS[start] is not None:
        for enable in [1] * 6 + [0] * STARTS[start]:
            edge(STALE, enable)
    before = 0 if STARTS[start] is None else STALE & 1
    # Raw bit and source-capture edge in each stage. Edge 0 marks a reset value or a capture from before enable.
    stages = deque([(before, 0)] * dm.SYNC_STAGES + [(STALE & 1, 0)] * n_samp)
    seen = {"stale": [], "first": None, "valid": 0, "qualified": None}
    for number, word in enumerate(fresh, 1):
        raw, captured = stages.popleft()
        stages.append((word & 1, number))
        if track_validity and not captured:
            assert not any(histories(model)), (number, histories(model))
        pins, transferred = edge(word, int(bool(captured) or not track_validity))
        assert pins.raw_bit == raw, number
        assert pins.trip_count == 0, number
        if captured and seen["first"] is None:
            seen["first"] = number
            if track_validity:
                assert set(histories(model)) == {1}, histories(model)
        if not captured:
            seen["stale"].append(raw)
            if track_validity:
                assert not any(histories(model)), (number, histories(model))
        if seen["qualified"] is None:
            seen["valid"] += bool(captured)
            if model.qualified:
                seen["qualified"] = number
        if transferred:
            return seen | {"transfer": number}
    raise AssertionError("no transfer")


@pytest.mark.parametrize("start", STARTS)
def test_start_up_counts_only_samples_captured_since_enable(start):
    """The spec's edges must match a traced start-up, with and without a sampler, from reset and re-enable."""
    spec = SPEC.read_text()
    _, paths = table_after(spec, "### Qualification length and failure policy")
    first_valid = {int(row[1]): int(re.fullmatch(r"edge (\d+)", row[-1]).group(1)) for row in paths}
    assert set(first_valid) == {0, 1}
    _, cases = table_after(spec, "### First transfer with zero settling time")
    for path, n_samp, length, valid, qualified, transfer, _, _ in cases:
        required = {"Required path": True, "Imported core": False}[path]
        trace = start_up(int(length), int(n_samp), start, required)
        assert (trace["valid"], trace["qualified"], trace["transfer"]) == (int(valid), int(qualified), int(transfer)), (
            path, n_samp, length)
        assert trace["first"] == first_valid[int(n_samp)]
        if int(n_samp):
            assert trace["stale"][-1] == STALE & 1, "edge 3 presents the sampler's old Q"


def test_upstream_acceptance_edges_match_the_start_up_trace():
    """Open item 9 asks for the same edges, for both sample paths, after both kinds of disable."""
    item = SPEC.read_text().split("9. **Sample validity in the imported core.**", 1)[1]
    table = "\n".join(line.strip() for line in item.splitlines())
    _, rows = table_after("item" + table, "item")
    assert len(rows) == 2
    for n_samp, (_, first, qualified, transfer) in enumerate(rows):
        by_length = {length: start_up(length, n_samp, "reset", True) for length in (1024, 1076)}
        assert first == f"edge {by_length[1076]['first']}"
        assert qualified == f"{by_length[1024]['qualified']} / {by_length[1076]['qualified']}"
        assert int(transfer) == by_length[1076]["transfer"]
    prose = " ".join(item.split())
    for check in ("after reset and after disables of one clock and of three or more clocks", "sampler's old Q",
                  "the raw RCT, the APT, every ring's liveness history and the qualification count must stay empty"):
        assert check in prose, check


def test_ttfv_reports_clock_counts_and_elapsed_time_separately():
    """Counts include the start edge; elapsed time is one 125 ns period less, as in the recorded transfer."""
    spec = SPEC.read_text()
    _, cases = table_after(spec, "### First transfer with zero settling time")
    record = json.loads((ROOT / "verification/records/throughput/20261231-075843-9805bd95.json").read_text())
    assert record["runs"][0]["period_ns"] == 125.0
    recorded = next(case for case in cases if case[:3] == ["Imported core", "0", "1076"])
    assert int(recorded[5]) == record["first_word_cycle"] + 1
    for *_, transfer, margin, elapsed in cases:
        left = 1200 - int(transfer)
        assert margin.strip("*") == (f"{left} left" if left >= 0 else f"{-left} over"), transfer
        assert elapsed == f"{(int(transfer) - 1) * 0.125:.3f} µs", transfer
    largest = max(int(case[2]) for case in cases if case[1] == "1" and int(case[5]) <= 1200)
    for document in (spec, DR.read_text()):
        limits = re.findall(r"L \+ n_settle ≤ (\d+)", document)
        assert limits and set(limits) == {str(largest)}, limits


def test_external_raw_access_stays_proposed():
    """SP 800-90B 3.2.1(5): the core's raw_bit is the bit the conditioner admits, so only the internal tap binds."""
    (binding, pending), (status, fixed, still_open) = scope_and_status("RAW-TAP")
    assert "inside the block" in binding and "xternal" not in binding, binding
    assert "External raw access is proposed" in pending, pending
    assert status.startswith("RATIFIED (internal never-gated tap only). External raw access"), status
    assert "inside the block" in fixed and "external raw access" in still_open, (fixed, still_open)
    spec = SPEC.read_text()
    _, ports = table_after(spec, "**Ports**")
    port = next(row for row in ports if row[0].startswith("raw_bit"))
    assert "outside the block is **PROPOSED**" in port[2], port
    assert "### Raw validation access\n\n**PROPOSED" in spec


def test_dr0001_approval_evidence_names_the_current_head():
    """Only the verdicts and reviewer independence need proof under the shared fleet identity."""
    index = (SPEC.parent / "README.md").read_text()
    verification = index.split("## Verifying DR-0001", 1)[1]
    assert "https://github.com/2AMLogic/loom/issues/17858" in verification
    assert "trusted comment markers are the default" in verification
    _, checks = table_after(index, "## Verifying DR-0001")
    for check, evidence in checks:
        assert "current head" in f"{check} {evidence}", check
    approvals, sessions = (evidence for _, evidence in checks)
    assert "GATE: PASS" in approvals and "RATIFY-KEY" in approvals
    for role in ("ee", "market"):
        assert f"reviewer=ratification-{role}" in approvals
        assert f"role-ratification-{role}.log" in sessions
    assert "session id:" in sessions and "Builder" in sessions and "Doctor" in sessions
    assert "restarts both checks" in verification


def test_dr0001_reproduction_runs_clean():
    block = re.search(r"```python\n(.*?)\n```", DR.read_text(), re.S).group(1)
    run = subprocess.run([sys.executable, "-c", block], capture_output=True, text=True, timeout=120)
    assert run.returncode == 0, run.stderr
    assert "0x2275A9DD" in run.stdout
