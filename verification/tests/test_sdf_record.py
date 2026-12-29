"""The newest delay-annotated simulation record is of this tree, and passes.

Needs no PDK, klt or simulator. A change to the runner, the bench, the pins or
the place-and-route record without a new record (``python3 flow/sdf/run.py``)
fails here. Older records are history and are not checked.
"""

import hashlib
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]


def sha256(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def newest():
    return sorted((ROOT / "flow" / "sdf" / "records").iterdir())[-1]


def record():
    return json.loads((newest() / "record.json").read_text())


def test_record_is_of_this_tree():
    result = record()
    newest_par = sorted((ROOT / "flow" / "par" / "records").iterdir())[-1]
    assert result["par_record"] == newest_par.name
    # The runner, the routed netlist, DEF and SPEF, the bench and the pins.
    assert len(result["sha256"]) == 12
    for name, digest in result["sha256"].items():
        assert sha256(ROOT / name) == digest, name


def test_files_are_the_recorded_ones():
    files = record()["files_sha256"]
    assert set(files) == {p.name for p in newest().iterdir()} - {"record.json", "record.md"}
    for name, digest in files.items():
        assert sha256(newest() / name) == digest, name


def test_both_corners_pass_with_every_check_accounted_for():
    result = record()
    assert set(result["corners"]) == {"slow", "fast"}
    for name, corner in result["corners"].items():
        report = json.loads((newest() / f"sim-{name}.json").read_text())
        assert report["status"] == "pass"
        assert {t["name"] for t in report["tests"] if t["status"] == "passed"} == set(result["cases"])
        assert corner["declared"] == corner["evaluated"] + sum(corner["unevaluated"].values())
        assert corner["evaluated"] > 0 and corner["violated"] == 0
        assert report["environment"]["sdf"]["annotated"] is True


def test_control_fails_by_timing_and_only_with_delays():
    control = record()["control"]
    assert control["with_sdf"]["violated"] > 0
    assert "failed" in control["with_sdf"]["statuses"].values()
    assert set(control["without_sdf"]["statuses"].values()) == {"passed"}
