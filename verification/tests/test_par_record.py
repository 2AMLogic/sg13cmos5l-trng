"""The newest place-and-route record is of the flow in this tree, and passes.

Needs no PDK, klt or OpenROAD. Only the DR-0001 report wording below
differs from the first record's inputs. Further changes under ``flow/par/``
need a new record (``python3 flow/par/run.py``).
"""

import hashlib
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
PAR = ROOT / "flow" / "par"


def sha256(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def newest():
    return max((PAR / "records").iterdir())


def load(name):
    return json.loads((newest() / f"{name}.json").read_text())


def test_record_is_of_this_tree():
    recorded = load("inputs")["sha256"]
    for path in [*PAR.glob("*.py"), *PAR.glob("*.json")]:
        data = path.read_bytes()
        if newest().name == "20261229-021601-6ac3c36" and path == PAR / "run.py":
            # Verify the exact new literal, then reconstruct the original bytes for the recorded hash.
            # Any other edit, even elsewhere in summary(), still requires a new run.
            current = "DR-0001 §12 fixes K = 4 and W = 1024. The bench uses provisional N = 3,".encode()
            original = b"**Bench parameters, not ratified numbers:** N = 3, K = 4, W = 1024,"
            assert data.count(current) == 1
            data = data.replace(current, original)
        assert recorded.get(path.relative_to(ROOT).as_posix()) == hashlib.sha256(data).hexdigest(), path.name
    netlists = [name for name in recorded if name.endswith("trng_digital_synth.v")]
    assert len(netlists) == 1 and recorded[netlists[0]] == sha256(ROOT / netlists[0])


def test_artifacts_are_the_recorded_ones():
    artifacts = load("inputs")["artifacts_sha256"]
    assert len(artifacts) == 5
    for name, digest in artifacts.items():
        assert sha256(newest() / name) == digest, name
    assert load("drc-pdk")["gds_sha256"] == artifacts["trng_digital.gds"]


def test_verdicts_and_controls():
    lvs = load("lvs")
    assert lvs["status"] == "match" and lvs["power_connectivity"]["status"] == "match"
    assert load("drc-klt")["status"] == "clean" and load("drc-pdk")["passed"]
    assert load("rows")["status"] == "pass" and not load("layers")["absent_layers_drawn"]
    erc = load("erc")
    assert not erc["erc_findings"] and [n["matched_islands"] for n in erc["nets"]] == [1, 1]
    controls = load("controls")
    for name in ("all_vdd_straps_removed", "one_rail_vias_removed"):
        assert controls[name]["rows"]["status"] == "fail", name
    assert controls["one_rail_vias_removed"]["lvs"]["power"] == "mismatch"
    assert controls["lvs_wrong_reference_gate"]["status"] == "mismatch"


def test_timing_has_three_corners_and_only_asynchronous_input_hold_violations():
    corners = load("sta")["corners"]
    assert len(corners) == 3
    for corner in corners:
        assert not corner["setup_violation_count"], corner["corner"]
        hold = corner["violating_endpoints"]["hold"]
        assert len(hold) == corner["hold_violation_count"], corner["corner"]
        for path in hold:
            assert path["startpoint"] == "raw_in" or path["startpoint"].startswith("ring_in["), path
