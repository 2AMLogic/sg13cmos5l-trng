"""Smoke ring and its negative control on the real PDK and simulator.

Skips, saying why, unless the pinned PDK, its compiled models and a usable
ngspice are present (scripts/setup-env.sh).
"""

import sys

import pytest

from sim.harness import cli
from sim.harness.pdk import PdkNotFound, find_pdk
from sim.harness.runner import NgspiceMissing, ngspice_version
from sim.harness.toolchain import check, load_pins

RING = str(cli.SIM_DIR / "ring-smoke")


def _why_not() -> str | None:
    try:
        pdk = find_pdk(cli.SIM_DIR)
        ngspice = ngspice_version()
    except (PdkNotFound, NgspiceMissing) as exc:
        return str(exc).splitlines()[0]
    missing = [p.name for p in pdk.osdi if not p.is_file()]
    if missing:
        return f"OSDI models not built: {', '.join(missing)}"
    drift = check(pdk.version, ngspice, sys.version.split()[0], load_pins(cli.SIM_DIR))
    return "; ".join(f"{d.tool}: found {d.found}" for d in drift) or None


REASON = _why_not()
pytestmark = pytest.mark.skipif(
    REASON is not None, reason=f"no pinned PDK toolchain (run scripts/setup-env.sh): {REASON}"
)


def test_smoke_ring_oscillates(tmp_path, capsys):
    assert cli.main(["run", RING, "--no-write", "--workdir", str(tmp_path)]) == 0
    assert "1/1 points ok" in capsys.readouterr().out


def test_wrong_section_names_fail(tmp_path, capsys):
    assert cli.main(["control", RING, "--workdir", str(tmp_path)]) == 0
    out = capsys.readouterr().out
    assert out.count("got=failed") == 3
    assert "section definition tt not found" in out
