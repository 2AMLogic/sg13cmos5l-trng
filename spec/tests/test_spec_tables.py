"""Check the spec index, target tables, and DR-0001 reproduction without a PDK."""

import json
import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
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
    validity = ("Only synchronized samples captured from the source in the current enabled interval "
                "count toward `L` or any test history.")
    for scope in (binding, fixed):
        assert rule in scope
        assert validity in scope
    assert "1076" not in binding and "1076" in pending
    assert "L = 1076 PROPOSED" in status
    assert "synchronizer fill" in still_open


def test_ttfv_excludes_synchronizer_fill_from_qualification():
    """Compare the required enable path with the recorded, zero-based first transfer."""
    _, cases = table_after(SPEC.read_text(), "### First transfer with zero settling time")
    timing = {
        (path, int(length)): (int(fresh), int(qualified), int(transfer))
        for path, length, fresh, qualified, transfer, _, _ in cases
    }
    record = ROOT / "verification/records/throughput/20261231-075843-9805bd95.json"
    measured = json.loads(record.read_text())["first_word_cycle"] + 1
    assert timing["Imported netlist", 1076] == (1074, 1076, measured)
    for length in (1024, 1069, 1076):
        assert timing["Required path", length] == (length, 2 + length, 2 + length + 128 + 1)
    assert timing["Required path", 1076][2] == measured + 2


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
