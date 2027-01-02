"""Jitter-energy bench: the parts that need neither ngspice nor the PDK."""

from __future__ import annotations

import hashlib
import json
import math
import shutil
from types import SimpleNamespace

import pytest

from sim.harness import corners, jitter, klt_request, regrade, report, ring_start, runner, toolchain
from sim.harness import jitter_energy as je
from sim.harness.pdk import Pdk

BENCH = je.SIM_DIR / "jitter-energy" / "testbench" / "bench.json"
TUPLES = [("tt", 25.0, 1.2), ("ss", 125.0, 1.08), ("ff", -40.0, 1.32)]


def _pdk(tmp_path) -> Pdk:
    return Pdk(
        name="sg13cmos5l",
        path=tmp_path / "ihp-sg13cmos5l",
        variant="ihp-sg13cmos5l",
        source="test",
        model_lib_rel="models/cornerMOSlv.lib",
        osdi_rel=("osdi/psp103.osdi",),
    )


def test_bench_measures_the_three_tuples_with_at_least_eight_trials():
    bench = je.load_bench(BENCH)
    assert [(t.corner, t.temp_c, t.vdd) for t in bench.tuples] == TUPLES
    assert bench.trials >= 8
    names = {c.name: c.nodes for c in bench.candidates}
    assert names["committed"] == 5 and names["l050-3s-ob"] == 3


def test_no_check_compares_with_another_process():
    assert je.first_record(je.load_bench(BENCH)) is None


def test_trial_decks_are_portable_and_distinct(tmp_path):
    bench = je.select_candidate(je.load_bench(BENCH), "l050-3s-ob")
    hook = je.design_hook([bench.design.read_text()])
    jobs = je.transient_jobs(bench, bench.tuples[0], 1e-7)
    staged = [
        runner.stage_point(j.tb, _pdk(tmp_path), j.point, tmp_path / "w", extra_subckts=hook)
        for j in jobs
    ]
    assert len({d.point.corner_id for d in staged}) == bench.trials + 1
    text = staged[1].deck_path.read_text()
    assert str(tmp_path) not in text
    assert '.lib "$PDK_ROOT/ihp-sg13cmos5l/models/cornerMOSlv.lib" mos_tt' in text
    assert "pre_osdi $PDK_ROOT/ihp-sg13cmos5l/osdi/psp103.osdi" in text
    assert '.include "frozen/ring.sp"' in text
    assert (tmp_path / "w" / "frozen" / "ring.sp").is_file()
    # Behind the output inverter `out` is outside the loop.
    assert ".ic v(xr.n1)=0" in text


def test_start_lines_only_for_a_ring_whose_out_is_not_a_loop_node():
    bench = je.load_bench(BENCH)
    assert ring_start.start_lines(bench.design.read_text()) == ()


def test_several_decks_go_to_the_fleet_and_one_stays_local():
    assert klt_request.route(1).backend == klt_request.LOCAL
    assert klt_request.route(2).backend == klt_request.BATCH


@pytest.fixture
def attached(tmp_path, monkeypatch):
    """A retained calibration phase, staged again, and its fleet report."""
    units = BENCH.parent.parent / "corners" / "20270101-214611-dfc68d2" / "units"
    report = json.loads((units / "cal-klt-report.json").read_bytes())
    request = tmp_path / "cal-klt-request.json"
    shutil.copyfile(units / request.name, request)
    for deck in json.loads(request.read_bytes())["decks"]:
        shutil.copyfile(units / deck["deck"], tmp_path / deck["deck"])
    shutil.copytree(units / "frozen", tmp_path / "frozen")
    job_id = report["environment"]["remote"]["job_id"]

    def collect(argv, **kwargs):
        assert argv[argv.index("--attach") + 1] == job_id
        assert "--wait-for-capacity" not in argv
        return SimpleNamespace(returncode=0, stdout=json.dumps(report))

    monkeypatch.setattr(klt_request.subprocess, "run", collect)
    options = dict(backend="batch", outdir=tmp_path / "klt", attach=job_id)
    return SimpleNamespace(
        report=report, stage=tmp_path, submit=lambda: klt_request.submit(request, **options)
    )


def test_attach_only_collects_the_requested_job(attached):
    assert attached.submit() == attached.report
    attached.report["environment"]["remote"]["job_id"] = "another-job"
    with pytest.raises(klt_request.KltReplayError, match="does not belong"):
        attached.submit()
    with pytest.raises(klt_request.KltReplayError, match="requires a batch job ID"):
        klt_request.submit("unused", backend="batch", outdir=attached.stage / "klt", attach="")


def test_attach_refuses_a_job_that_ran_another_stimulus(attached):
    # The deck names the include only by path, so its own digest still matches.
    cell = attached.stage / "frozen" / "cell.sp"
    text = cell.read_text()
    assert text.count("Lhold out hold 10") == 1
    cell.write_text(text.replace("Lhold out hold 10", "Lhold out hold 5"))
    with pytest.raises(klt_request.KltReplayError, match="include digest; staged frozen/cell.sp"):
        attached.submit()
    cell.write_text(text)
    assert attached.submit() == attached.report


@pytest.mark.parametrize("edit", [
    lambda unit, digest: unit.pop("include_sha256"),
    lambda unit, digest: unit.update(include_sha256=None),
    lambda unit, digest: unit["include_sha256"].clear(),
    lambda unit, digest: unit["include_sha256"].update({"frozen/cell.sp": "0" * 64}),
    lambda unit, digest: unit["include_sha256"].update({"frozen/ring.sp": digest}),
    lambda unit, digest: unit.update(include_sha256={"frozen/ring.sp": digest}),
], ids=["absent", "unknown", "empty", "other bytes", "extra path", "other path"])
def test_attach_refuses_missing_or_mismatched_include_digests(attached, edit):
    last = attached.report["units"][-1]
    edit(last, last["include_sha256"]["frozen/cell.sp"])
    with pytest.raises(klt_request.KltReplayError, match="include digest"):
        attached.submit()


def test_attach_refuses_missing_decks_and_digests(attached):
    first = attached.report["units"][0]
    digest = first.pop("deck_sha256")
    for value in (None, "0" * 64):
        first["deck_sha256"] = value
        with pytest.raises(klt_request.KltReplayError, match="deck digest"):
            attached.submit()
    first["deck_sha256"] = digest
    attached.report["units"].pop()
    with pytest.raises(klt_request.KltReplayError, match="not the requested decks"):
        attached.submit()


def test_a_sample_number_labels_the_point_only():
    point = corners.PvtPoint(corners.CORNERS["tt"], 25.0, 1.2, sample_seed=3)
    assert point.corner_id == "tt_25c_1.20v_seed3"


def test_jitter_arithmetic():
    # trnoise na over nt is white with one-sided density 2 na^2 nt.
    assert jitter.amplitude_for_density(2 * (1e-7) ** 2 * 2e-12, 2e-12) == pytest.approx(1e-7)
    kappa2 = jitter.random_walk_rate(1e-12, 1e-9)
    assert kappa2 == pytest.approx(1e-15)
    a = jitter.jitter_energy_constant(kappa2, 1e-5, 300.0)
    assert math.isclose(a, kappa2 * 1e-5 / (jitter.K_B * 300.0))


def test_noise_off_control_refuses_a_jittering_quiet_run():
    assert jitter.noise_off_control(1e-16, [1e-12] * 8, 0.05)["pass"]
    assert not jitter.noise_off_control(2e-13, [1e-12] * 8, 0.05)["pass"]


def test_repeated_trials_at_one_point_are_not_duplicate_results():
    points = [
        corners.PvtPoint(corners.CORNERS["tt"], 25.0, 1.2, sample_seed=i) for i in (1, 2)
    ]
    results = [runner.PointResult(point=p, status="ok") for p in points]
    assert report.reconcile_results(points, results)["complete"]
    twice = report.reconcile_results(points, [results[0], results[0]])
    assert not twice["complete"]


def _dispatch(variant="ihp-sg13cmos5l", install=None):
    pins = toolchain.load_pins()
    if install is None:
        install = next(iter(pins["worker_pdk_installs"]))
    pdk = {
        "variant": variant,
        "install": {"version": pins["pdk_version"], "sha256": install},
        "stamp_scope": "executed",
        "models_staged": False,
    }
    return {"resolved": klt_request.BATCH, "engine_version": "47", "worker_pdk": pdk}


def test_worker_must_report_the_pinned_variant_and_a_known_install():
    summary = {"pins": toolchain.load_pins()}

    def drift(dispatch):
        return [d.tool for d in je._worker_drift(summary, dispatch, "ihp-sg13cmos5l")]

    assert drift(_dispatch()) == []
    assert drift(_dispatch(variant="ihp-sg13g2")) == ["pdk_variant"]
    assert drift(_dispatch(install="0" * 64)) == ["pdk_install"]
    split = {**_dispatch(), "worker_pdks": [_dispatch()["worker_pdk"], None]}
    assert {"pdk_variant", "pdk_install"} <= set(drift(split))


@pytest.mark.parametrize(
    ("scope", "staged"), [("image", True), ("image", False), ("executed", True), (None, None)]
)
def test_worker_install_digest_must_cover_the_executed_models(scope, staged):
    dispatch = _dispatch()
    if scope is None:
        del dispatch["worker_pdk"]["stamp_scope"]
        del dispatch["worker_pdk"]["models_staged"]
    else:
        dispatch["worker_pdk"].update(stamp_scope=scope, models_staged=staged)
    summary = {"pins": toolchain.load_pins()}
    assert [d.tool for d in je._worker_drift(summary, dispatch, "ihp-sg13cmos5l")] == ["pdk_stamp"]


def test_flatness_sees_an_excursion_between_the_display_frequencies():
    z2 = [1.0] * 170
    density = [1.0] * 170
    density[97] = 2.0
    assert je.band_flatness(density, z2) == 2.0
    assert je.band_flatness(density, [0.0, *z2[1:]]) == math.inf


@pytest.mark.parametrize("failed", ["startup-noise", "startup-quiet"])
def test_startup_needs_both_decks_completed(failed):
    deck = {
        "error": None, "started": True, "first_edge_s": 1e-9, "n_edges": 9,
        "period_s": 1e-9, "high_fraction": 1.0, "low_fraction": 0.0,
    }
    still = {**deck, "started": False, "n_edges": 0}
    assert je.startup_check({"startup-noise": deck, "startup-quiet": still})["pass"]
    startup = {"startup-noise": deck, "startup-quiet": still}
    startup[failed] = {**startup[failed], "error": "timeout"}
    assert not je.startup_check(startup)["pass"]


def test_edges_digest_is_that_of_the_evidence_file(tmp_path):
    edges = [1.23456789012345e-8, 2.5000000004e-8]
    path = tmp_path / "edges.txt"
    path.write_text(je.edges_text(edges))
    assert je.edges_digest(edges) == hashlib.sha256(path.read_bytes()).hexdigest()
    assert je.edges_digest([float(x) for x in path.read_text().split()]) == je.edges_digest(edges)


def test_snapshot_precedes_publication_and_marker_survives_interruption(tmp_path, monkeypatch):
    run = je.BenchRun(je.EXPERIMENT, tmp_path, None, ValueError, je.run_decks, 1)
    run.record_id, run.bundle = report.reserve_record_id(
        tmp_path, run.experiment_dir, git={"short": "1234567"}
    )
    run.design_texts = ["* test ring\n"]

    def interrupted(record, experiment):
        assert (run.bundle / "design-snapshot.sp").read_text() == run.design_texts[0]
        raise OSError("interrupted")

    monkeypatch.setattr(report, "write_record", interrupted)
    with pytest.raises(OSError, match="interrupted"):
        run.publish({"record_id": run.record_id, "status": "characterized"})
    assert (run.bundle / report.INCOMPLETE_MARKER).exists()


def test_the_stimulus_is_the_one_captured_at_load(tmp_path):
    shutil.copytree(je.SIM_DIR.parent / "design", tmp_path / "design")
    shutil.copytree(BENCH.parent, tmp_path / "sim" / "jitter-energy" / "testbench")
    manifest = tmp_path / "sim" / "jitter-energy" / "testbench" / "bench.json"
    manifest_before = manifest.read_bytes()
    bench = je.load_bench(manifest)
    before = bench.ring_fragment.read_bytes()
    bench.ring_fragment.write_text("* edited after load\n")
    modified = json.loads(manifest_before)
    modified["trials"] *= 2
    manifest.write_text(json.dumps(modified))
    jobs = je.transient_jobs(bench, bench.tuples[0], 1e-7)
    assert len(jobs) == bench.trials + 1
    assert bench.trials == modified["trials"] // 2
    assert all(job.tb.manifest_bytes == manifest_before for job in jobs)
    assert all(job.tb.captured_netlist() == before for job in jobs)


@pytest.mark.parametrize("record_id", ["20261229-041611-b5d4a45", "20270101-214611-dfc68d2"])
def test_regrade_rejects_a_modified_manifest_even_with_unchanged_settings(tmp_path, record_id):
    experiment = tmp_path / "sim" / "jitter-energy"
    shutil.copytree(je.SIM_DIR.parent / "design", tmp_path / "design")
    shutil.copytree(BENCH.parent, experiment / "testbench")
    (experiment / "records").mkdir()
    shutil.copy(BENCH.parent.parent / "records" / f"{record_id}.md", experiment / "records")
    manifest = regrade._recorded_bench(experiment, record_id).source
    manifest.write_bytes(manifest.read_bytes() + b"\n")
    with pytest.raises(je.BenchError, match="bench manifest differs"):
        regrade._recorded_bench(experiment, record_id)


def test_regrade_rejects_an_edited_include_even_if_the_deck_matches(tmp_path):
    retained = tmp_path / "retained"
    staged = tmp_path / "staged"
    for root in (retained, staged):
        (root / "frozen").mkdir(parents=True)
        (root / "frozen" / "cell.sp").write_text("Vhold out 0 {vdd_val/2}\n")
        (root / "cal.spice").write_text('.include "frozen/cell.sp"\n')
    deck = staged / "cal.spice"
    digest = hashlib.sha256(deck.read_bytes()).hexdigest()
    (retained / "cal-klt-report.json").write_text(
        json.dumps({"units": [{"deck": deck.name, "deck_sha256": digest}]})
    )
    staged_decks = [SimpleNamespace(deck_path=deck, tb=SimpleNamespace(netlist=staged / "cell.sp"))]
    assert regrade._verify_stimulus(staged_decks, retained)["deck_sha256"] == {deck.name: digest}

    (staged / "frozen" / "cell.sp").write_text("Vhold out 0 {vdd_val/3}\n")
    with pytest.raises(je.BenchError, match="frozen/cell.sp: staged stimulus differs"):
        regrade._verify_stimulus(staged_decks, retained)


@pytest.mark.parametrize(("multiple", "passes"), [(1.0005, True), (1.002, False), (10, False)])
def test_regrade_checks_target_agreement_when_flatness_passes(multiple, passes):
    states = {state: {"band_flatness_ratio": 1.2, "band_samples": 170} for state in je.STATES}
    original = {"tuple": "nominal", "calibration": {"target_density_a2_hz": 1e-24, "states": states}}
    rerun = {"target_density_a2_hz": multiple * 1e-24, "states": states}
    target, flatness = regrade._compare_calibration(original, rerun, 1.5)
    assert all(check["pass"] for check in flatness)
    assert target["pass"] == passes


def test_a_relative_sim_dir_is_resolved(monkeypatch):
    monkeypatch.chdir(je.SIM_DIR.parent)
    run = je.BenchRun("jitter-energy", "sim", None, error=ValueError, run_decks=None, timeout_s=1)
    assert run.sim_dir == je.SIM_DIR
