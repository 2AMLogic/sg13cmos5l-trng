"""The newest synthesis record is of the RTL and requests in this tree.

Needs no PDK and no simulator. A change to either without a new record
(``python3 flow/run.py``) fails here. Older records are history and are not
checked.
"""

import hashlib
import json
from pathlib import Path

import health_faults
import netlist_sim

ROOT = Path(__file__).resolve().parents[2]


def sha256(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def newest():
    return sorted((ROOT / "flow" / "records").iterdir())[-1]


def test_record_is_of_this_tree():
    inputs = json.loads((newest() / "inputs.json").read_text())["sha256"]
    expected = [*(ROOT / "rtl").glob("*.v"), *(ROOT / "flow").glob("*-request.json")]
    for path in expected:
        assert inputs.get(path.relative_to(ROOT).as_posix()) == sha256(path), path.name


def test_netlist_is_the_one_the_reports_name():
    record = newest()
    digest = sha256(record / "trng_digital_synth.v")
    assert json.loads((record / "synthesize.json").read_text())["netlist_sha256"] == digest
    assert json.loads((record / "sta.json").read_text())["provenance"]["input"]["content_hash"] == f"sha256:{digest}"


def test_each_seeded_fault_has_one_site_and_the_netlist_control_plants():
    for name in health_faults.FAULTS:
        assert health_faults.planted_text(name) != health_faults.FAULTS[name][0].rtl.read_text()
    netlist_sim.plant((newest() / "trng_digital_synth.v").read_text())
