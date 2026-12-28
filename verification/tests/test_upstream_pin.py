"""The drift check passes on this tree and fails on a changed or extra file."""

import json
import shutil

import check_upstream as cu


def copy(tmp_path):
    manifest = json.loads((cu.REPO_ROOT / cu.MANIFEST).read_text())
    for rel in [cu.MANIFEST, *manifest["files"]]:
        (tmp_path / rel).parent.mkdir(parents=True, exist_ok=True)
        shutil.copy(cu.REPO_ROOT / rel, tmp_path / rel)
    return tmp_path


def test_tree_matches_the_pin():
    assert cu.problems() == []


def test_a_changed_byte_fails(tmp_path):
    root = copy(tmp_path)
    (root / "rtl" / "trng_digital.v").write_bytes((root / "rtl" / "trng_digital.v").read_bytes() + b"\n")
    assert any(line.startswith("rtl/trng_digital.v: differs") for line in cu.problems(root))


def test_a_missing_file_fails(tmp_path):
    root = copy(tmp_path)
    (root / "verification" / "digital_model.py").unlink()
    assert cu.problems(root) == ["verification/digital_model.py: missing"]


def test_unlisted_rtl_fails(tmp_path):
    root = copy(tmp_path)
    (root / "rtl" / "extra.v").write_text("module extra; endmodule\n")
    assert any(line.startswith("rtl/extra.v:") for line in cu.problems(root))
