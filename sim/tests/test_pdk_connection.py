"""PDK connection tests that need no PDK and no simulator (run in CI)."""

import json
import re
from pathlib import Path

import pytest

from sim.harness import klt_request, pdk as pdk_mod, regrade
from sim.harness.corners import CORNERS, FAMILIES, build_grid, resolve_corners
from sim.harness.runner import compose_deck
from sim.harness.testbench import load
from sim.harness.toolchain import check, load_pins

SIM = Path(__file__).resolve().parents[1]
CONFIG = json.loads((SIM / "pdk.json").read_text())
COMMIT = CONFIG["source"]["commit"]


@pytest.fixture
def install(tmp_path, monkeypatch):
    """A fake install: empty model files and both trees at the pinned commit."""
    for var in ("PDK", "PDK_ROOT", "SG13CMOS5L_PDK_PATH"):
        monkeypatch.delenv(var, raising=False)
    monkeypatch.setattr(pdk_mod, "BUILTIN_SEARCH_ROOTS", ())
    root = tmp_path / "root"
    for tree in (CONFIG["default_variant"], CONFIG["sibling"]):
        (root / tree).mkdir(parents=True)
        (root / tree / ".pdk-commit").write_text(COMMIT + "\n")
    for rel in CONFIG["model_libs"].values():
        path = root / CONFIG["default_variant"] / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.touch()
    monkeypatch.setenv("PDK_ROOT", str(root))
    return root


def drifts(pdk):
    return check(pdk.version, "ngspice-47", "3.12.0", load_pins(SIM))


def test_pins_agree():
    assert load_pins(SIM)["pdk_version"] == COMMIT
    assert COMMIT in CONFIG["source"]["tarball_url"]


@pytest.mark.parametrize("record_id", [
    "20261229-041611-b5d4a45", "20261229-041714-b5d4a45",  # DR-0002
    "20270101-214429-dfc68d2", "20270101-214611-dfc68d2",  # expanded candidate list
])
def test_regrade_matches_retained_calibration_before_submission(install, monkeypatch, record_id):
    class Verified(Exception):
        pass

    def stop_at_submission(request_path, **kwargs):
        assert len(json.loads(request_path.read_bytes())["decks"]) == 12
        raise Verified

    monkeypatch.setattr(klt_request, "submit", stop_at_submission)
    with pytest.raises(Verified):
        regrade.regrade(record_id)


def test_sections_are_the_pdk_names():
    assert FAMILIES == ("mos", "res", "cap")
    for name, corner in CORNERS.items():
        assert corner.sections == (f"mos_{name}", "res_typ", "cap_typ")


def test_deck_loads_one_file_per_family_and_osdi_inside_control(install):
    pdk = pdk_mod.find_pdk(SIM)
    tb = load(SIM / "ring-smoke")
    point = build_grid(resolve_corners(["tt"]), [27.0], [1.2])[0]
    deck = compose_deck(tb, pdk, point)
    libs = re.findall(r'^\.lib "(.+)" (\S+)$', deck, re.MULTILINE)
    assert [(Path(f).name, s) for f, s in libs] == [
        ("cornerMOSlv.lib", "mos_tt"),
        ("cornerRES.lib", "res_typ"),
        ("cornerCAP.lib", "cap_typ"),
    ]
    control = deck.split("\n.control\n")[1].split("\n.endc")[0]
    assert re.findall(r"^pre_osdi .*/(\w+)\.osdi$", control, re.MULTILINE) == CONFIG["osdi"]
    assert "pre_osdi" not in deck.split("\n.control\n")[0]


def test_pinned_install_has_no_drift(install):
    assert drifts(pdk_mod.find_pdk(SIM)) == []


@pytest.mark.parametrize("marker", ["0.3.0", None])
def test_sibling_from_another_revision_is_refused(install, marker):
    path = install / CONFIG["sibling"] / ".pdk-commit"
    if marker is None:
        path.unlink()
    else:
        path.write_text(marker)
    pdk = pdk_mod.find_pdk(SIM)
    assert pdk.version.startswith("split install:")
    assert [d.tool for d in drifts(pdk)] == ["pdk"]


def test_fleet_store_marker_is_read(tmp_path):
    (tmp_path / ".pdk-store.json").write_text('{"version": "abc"}')
    assert pdk_mod.tree_revision(tmp_path) == "abc"


def test_another_variant_is_refused(install, monkeypatch):
    other = install / CONFIG["sibling"]
    for rel in CONFIG["model_libs"].values():
        (other / rel).parent.mkdir(parents=True, exist_ok=True)
        (other / rel).touch()
    monkeypatch.setenv("PDK", CONFIG["sibling"])
    assert [d.tool for d in drifts(pdk_mod.find_pdk(SIM))] == ["pdk"]


def test_missing_model_file_means_not_found(install):
    (install / CONFIG["default_variant"] / CONFIG["model_libs"]["cap"]).unlink()
    # The repo's own pdks/ may hold a real install; look only at the fake one.
    with pytest.raises(pdk_mod.PdkNotFound):
        pdk_mod.find_pdk(_sim_dir_without_search_roots(install.parent))


def _sim_dir_without_search_roots(tmp_path):
    sim_dir = tmp_path / "sim"
    sim_dir.mkdir()
    (sim_dir / "pdk.json").write_text(json.dumps({**CONFIG, "search_roots": []}))
    return sim_dir
