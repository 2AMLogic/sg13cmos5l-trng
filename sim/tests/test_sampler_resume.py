"""Exercise the sampler entry point across independent runs without a PDK or fleet."""

import hashlib
import json
import shutil
from pathlib import Path

import pytest

from sim.harness import klt_request as klt
from sim.harness import sampler_aperture as sa
from sim.harness.pdk import Pdk


@pytest.fixture
def experiment(tmp_path):
    sim = tmp_path / "sim"
    for name in ("sampler-aperture", "jitter-energy"):
        shutil.copytree(sa.SIM_DIR / name / "testbench", sim / name / "testbench")
    shutil.copytree(sa.SIM_DIR.parent / "design", tmp_path / "design")
    pdk = Pdk("test", tmp_path / "pdk", "ihp-sg13cmos5l", "fixture", "models.lib")
    return {
        "sim_dir": sim,
        "workdir": tmp_path / "scratch",
        "backend": "batch",
        "tuples": "nominal",
        "which": lambda name: name,
        "pdk_finder": lambda _: pdk,
        "ngspice_version": lambda: "ngspice-47",
        "no_write": True,
        "skip_jitter": True,
    }


class Fleet:
    def __init__(self):
        self.jobs = []
        self.interrupt = True

    def __call__(self, path, *, outdir, backend, capacity_wait_s):
        phase = path.parent.parent.name
        self.jobs.append(phase)
        decks = json.loads(path.read_text())["decks"]
        units = []
        for deck in decks:
            directory = outdir / deck["id"]
            directory.mkdir(parents=True)
            for name in ("stdout.bin", "stderr.bin", *deck["outputs"]):
                (directory / name).write_text("")
            units.append(
                {
                    "id": deck["id"],
                    "deck": deck["deck"],
                    "status": "pass",
                    "exit_code": 0,
                    "deck_sha256": hashlib.sha256(
                        (path.parent / deck["deck"]).read_bytes()
                    ).hexdigest(),
                    "stdout": deck["id"] + "/stdout.bin",
                    "stderr": deck["id"] + "/stderr.bin",
                    "outputs": deck["outputs"],
                }
            )
        worker = {
            "variant": "ihp-sg13cmos5l",
            "install": {"version": "fixture", "sha256": "a" * 64},
        }
        worker_env = {"pdk": worker, "simulator": {"binary_sha256": "e" * 64}}
        remote = {
            "job_id": f"job-{phase}",
            "worker_environment": worker_env,
            "runner_klt_version": "fixture",
        }
        if phase == "ring":
            remote = {
                "split": True,
                "shard_count": 2,
                "shards": [
                    {
                        "job_id": "ring-1",
                        "worker_pdk": worker,
                        "remote": remote,
                        "unit_ids": [d["id"] for d in decks[:3]],
                    },
                    {
                        "job_id": "ring-2",
                        "worker_pdk": worker,
                        "remote": remote,
                        "unit_ids": [d["id"] for d in decks[3:]],
                    },
                ],
            }
        report = {
            "units": units,
            "environment": {"remote": remote, "engine_version": "47", "klt_version": "fixture"},
        }
        # klt records the job IDs in the output directory before launching.
        if phase == "ring":
            shards = [{"job_id": name} for name in ("ring-1", "ring-2")]
            (outdir / "batch-shards.json").write_text(json.dumps({"shards": shards}))
        else:
            receipt = {"job_id": f"job-{phase}"}
            (outdir / "batch-receipt.json").write_text(json.dumps(receipt))
        (outdir / klt.REPORT_FILENAME).write_text(json.dumps(report))
        if self.interrupt:
            self.interrupt = False
            raise KeyboardInterrupt
        return report


def short_baseline(monkeypatch):
    # Supply measured values at the waveform-reader boundary. Real deck staging,
    # routing, fleet grading, adaptive phase selection and evidence paths run.
    ref = {
        "t0_s": 1e-9,
        "out_min_v": 0,
        "out_max_v": 1.2,
        "rise_slew_s": 1e-10,
        "fall_slew_s": 1e-10,
        "t_data_s": 5e-9,
    }
    monkeypatch.setattr(sa, "read_ring", lambda *args: ref)
    monkeypatch.setattr(sa, "read_reference", lambda *args, **kwargs: ref)
    monkeypatch.setattr(sa, "read_static", lambda *args: {})
    monkeypatch.setattr(sa, "read_load", lambda *args: {})
    monkeypatch.setattr(sa, "read_sweep", lambda *args: (None, None))
    monkeypatch.setattr(sa, "direction_result", lambda *args, **kwargs: {"aperture": None})
    monkeypatch.setattr(sa, "tuple_result", lambda *args, **kwargs: {"checks": []})


def interrupted(options, fleet):
    with pytest.raises(KeyboardInterrupt):
        sa.run_bench(**options, submitter=fleet)
    return next(Path(options["workdir"]).glob("bench-*"))


def test_continue_baseline_records_every_job(experiment, monkeypatch):
    short_baseline(monkeypatch)
    fleet = Fleet()
    root = interrupted(experiment, fleet)
    report = sa.run_bench(**experiment, resume=root, submitter=fleet)
    assert report["exit"] == 0, report.get("reason")
    assert fleet.jobs == ["ring", "coarse-nominal"]
    ring, coarse = report["_dispatches"]
    assert ring["job_ids"] == ["ring-1", "ring-2"]
    assert coarse["job_id"] == "job-coarse-nominal"
    # The original workspace also contains the work done by the second process.
    again = sa.run_bench(**experiment, resume=root, submitter=fleet)
    assert [job["replayed"] for job in report["_dispatches"]] == [True, False]
    assert all(job["replayed"] for job in again["_dispatches"])
    assert fleet.jobs == ["ring", "coarse-nominal"]


@pytest.mark.parametrize(
    "change",
    [
        "timeout",
        "split",
        "deck",
        "include",
        "request",
        "report",
        "unit",
        "stream",
        "design",
        "host",
        "in-flight",
    ],
)
def test_reject_before_submit(experiment, monkeypatch, change):
    short_baseline(monkeypatch)
    fleet = Fleet()
    root = interrupted(experiment, fleet)
    staged = root / "ring" / "klt"
    outdir = staged / klt.ARTIFACTS_DIRNAME
    report = outdir / klt.REPORT_FILENAME
    if change == "timeout":
        experiment["timeout_s"] = 42
    elif change == "split":
        experiment["max_units_per_job"] = 2
    elif change == "deck":
        next(staged.glob("*.spice")).write_text("changed")
    elif change == "include":
        next((staged / "frozen").glob("*.sp")).write_text("changed")
    elif change == "request":
        (staged / klt.REQUEST_FILENAME).write_text("{}")
    elif change == "report":
        report.write_text("{")
    elif change == "unit":
        saved = json.loads(report.read_text())
        saved["units"].pop()
        report.write_text(json.dumps(saved))
    elif change == "stream":
        next(outdir.glob("*/stdout.bin")).unlink()
    elif change == "design":
        cell = experiment["sim_dir"].parent / "design" / "sampler" / "sampler.sp"
        cell.write_text(cell.read_text() + "\n* changed\n")
    elif change == "host":
        experiment["ngspice_version"] = lambda: "ngspice-48"
    elif change == "in-flight":
        report.unlink()
        (outdir / "batch-shards.json").unlink()
        (outdir / "batch-receipt.json").write_text(json.dumps({"job_id": "still-running"}))
    rejected = sa.run_bench(**experiment, resume=root, submitter=fleet)
    assert rejected["exit"] != 0
    assert rejected["reason"]
    if change == "in-flight":
        assert "still-running" in rejected["reason"]
    assert fleet.jobs == ["ring"]


def mismatch_bench(experiment, monkeypatch, window=(-2e-12, 2e-12), limit=(-12e-12, 12e-12)):
    from sim.harness import sampler_mismatch as mm

    sim = experiment["sim_dir"]
    manifest = sim / "sampler-aperture/testbench/bench.json"
    bench = json.loads(manifest.read_bytes())
    bench["mismatch"] = {
        "control_record": "fixture",
        "control_windows_s": {
            t["name"]: {d: list(window) for d in sa.DIRECTIONS} for t in bench["tuples"]
        },
        "draws": 1,
        "control_draws": 1,
        "repeat_draws": 0,
        "base_seed": 1,
        "prior_s": 4e-12,
        "coarse_step_s": 2e-12,
        "search_step_s": 1e-12,
    }
    manifest.write_text(json.dumps(bench))
    experiment.update(mismatch=True, skip_jitter=False, no_write=False)

    def reference(outcome, *args):
        return {
            "corner_id": outcome.job.point.corner_id,
            "t_data_s": {"up": 5e-9, "down": 6e-9},
            "search_limit_s": {"up": limit, "down": limit},
            "t0_loaded_s": 2e-9,
            "checks": {},
            "digest": "test",
            "ring_nominal": True,
            "n_sampler_cards": mm.SAMPLER_DEVICES,
        }

    monkeypatch.setattr(mm, "read_draw_reference", reference)
    return sim


def test_mismatch_publishes_replayed_and_new_jobs(experiment, monkeypatch):
    from sim.harness import sampler_mismatch as mm

    sim = mismatch_bench(experiment, monkeypatch)
    fleet = Fleet()
    root = interrupted(experiment, fleet)
    report = sa.run_bench(**experiment, resume=root, submitter=fleet)
    assert fleet.jobs == ["reference", "search1"]
    # The fake probes fail measurement grading. Their real append-only record
    # must retain both fleet identities and the failure verdict.
    assert report["status"] == "fail"
    bundle = sim / "sampler-aperture" / "corners" / report["record"]
    evidence = json.loads((bundle / "evidence" / mm.EVIDENCE_NAME).read_text())
    assert [phase["job_id"] for phase in evidence["dispatches"]] == ["job-reference", "job-search1"]
    for phase in fleet.jobs:
        saved = bundle / "units" / f"{phase}-{klt.REPORT_FILENAME}"
        assert json.loads(saved.read_text())["environment"]["remote"]["job_id"] == f"job-{phase}"
    record = (sim / "sampler-aperture" / "records" / f"{report['record']}.md").read_text()
    assert "job-reference" in record and "job-search1" in record


def test_a_control_window_outside_the_export_submits_nothing(experiment, monkeypatch):
    mismatch_bench(experiment, monkeypatch, window=(-800e-12, -799e-12))
    fleet = Fleet()
    fleet.interrupt = False
    report = sa.run_bench(**experiment, submitter=fleet)
    assert report["exit"] != 0 and "excludes the control" in report["reason"]
    assert fleet.jobs == []


def test_a_neighbour_limit_without_the_control_window_stops_before_searching(experiment, monkeypatch):
    mismatch_bench(experiment, monkeypatch, limit=(-12e-12, 1e-12))
    fleet = Fleet()
    fleet.interrupt = False
    report = sa.run_bench(**experiment, submitter=fleet)
    assert report["exit"] != 0 and "excludes the control" in report["reason"]
    assert fleet.jobs == ["reference"]


def test_collect_inflight_shards_then_continue(experiment, monkeypatch):
    short_baseline(monkeypatch)
    fleet = Fleet()
    root = interrupted(experiment, fleet)
    artifacts = root / "ring" / "klt" / klt.ARTIFACTS_DIRNAME
    final = artifacts / klt.REPORT_FILENAME
    collected = final.read_bytes()
    final.unlink()
    shards = [{"job_id": name} for name in ["ring-1", "ring-2"]]
    (artifacts / "batch-shards.json").write_text(json.dumps({"shards": shards}))
    pending = sa.run_bench(**experiment, resume=root, submitter=fleet)
    assert "ring-1" in pending["reason"] and "ring-2" in pending["reason"]
    assert fleet.jobs == ["ring"]

    foreign = json.loads(collected)
    foreign["environment"]["remote"]["shards"][0]["job_id"] = "other-run"
    final.write_text(json.dumps(foreign))
    refused = sa.run_bench(**experiment, resume=root, submitter=fleet)
    assert "fleet jobs differ" in refused["reason"]
    assert fleet.jobs == ["ring"]

    # The operator has now attached to the jobs in the original map.
    final.write_bytes(collected)
    finished = sa.run_bench(**experiment, resume=root, submitter=fleet)
    assert finished["exit"] == 0, finished.get("reason")
    assert fleet.jobs == ["ring", "coarse-nominal"]


def test_conflicting_shard_toolchains_refused_before_submit(experiment, monkeypatch):
    short_baseline(monkeypatch)
    fleet = Fleet()
    root = interrupted(experiment, fleet)
    path = root / "ring" / "klt" / klt.ARTIFACTS_DIRNAME / klt.REPORT_FILENAME
    report = json.loads(path.read_bytes())
    report["environment"]["remote"]["shards"][1]["worker_pdk"]["install"]["sha256"] = "b" * 64
    path.write_text(json.dumps(report))
    refused = sa.run_bench(**experiment, resume=root, submitter=fleet)
    assert "worker toolchains differ" in refused["reason"]
    assert fleet.jobs == ["ring"]


def test_later_damaged_report_never_resubmits(experiment, monkeypatch):
    short_baseline(monkeypatch)
    fleet = Fleet()
    fleet.interrupt = False
    first = sa.run_bench(**experiment, submitter=fleet)
    root = Path(first["resume_workspace"])
    path = root / "coarse-nominal" / "klt" / klt.ARTIFACTS_DIRNAME / klt.REPORT_FILENAME
    report = json.loads(path.read_bytes())
    report["environment"]["remote"]["job_id"] = "other-job"
    path.write_text(json.dumps(report))
    refused = sa.run_bench(**experiment, resume=root, submitter=fleet)
    assert "retained report changed" in refused["reason"]
    assert fleet.jobs == ["ring", "coarse-nominal"]


def test_concurrent_resume_refuses_before_submit(experiment, monkeypatch):
    import fcntl

    short_baseline(monkeypatch)
    fleet = Fleet()
    root = interrupted(experiment, fleet)
    with (root / ".sampler.lock").open() as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        refused = sa.run_bench(**experiment, resume=root, submitter=fleet)
    assert "already in use" in refused["reason"]
    assert fleet.jobs == ["ring"]


def ring_artifacts(root):
    return root / "ring" / "klt" / klt.ARTIFACTS_DIRNAME


def test_report_without_receipt_is_unresolved(experiment, monkeypatch):
    short_baseline(monkeypatch)
    fleet = Fleet()
    root = interrupted(experiment, fleet)
    (ring_artifacts(root) / "batch-shards.json").unlink()
    refused = sa.run_bench(**experiment, resume=root, submitter=fleet)
    assert "no fleet receipt ties this report" in refused["reason"]
    assert fleet.jobs == ["ring"]


@pytest.mark.parametrize("code", ["batch_error", "lost_shard"])
def test_failed_first_collection_is_not_checkpointed(experiment, monkeypatch, code):
    short_baseline(monkeypatch)
    fleet = Fleet()
    fleet.interrupt = False
    complete = {}

    def lossy(path, **kwargs):
        report = fleet(path, **kwargs)
        complete.update(json.loads(json.dumps(report)))
        unit = report["units"][-1]
        unit.update(status="error", exit_code=None, diagnostics=[{"code": code}])
        (kwargs["outdir"] / klt.REPORT_FILENAME).write_text(json.dumps(report))
        return report

    first = sa.run_bench(**experiment, submitter=lossy)
    assert "was not collected" in first["reason"]
    assert fleet.jobs == ["ring"]
    root = Path(first["resume_workspace"])
    journal = json.loads((root / "sampler-session.json").read_bytes())
    assert "report_sha256" not in journal["phases"]["ring"]

    # Attaching to the same jobs replaces the incomplete report.
    (ring_artifacts(root) / klt.REPORT_FILENAME).write_text(json.dumps(complete))
    finished = sa.run_bench(**experiment, resume=root, submitter=fleet)
    assert finished["exit"] == 0, finished.get("reason")
    assert fleet.jobs == ["ring", "coarse-nominal"]


@pytest.mark.parametrize("name", ["stdout.bin", "stderr.bin", "output"])
def test_changed_collected_file_is_refused(experiment, monkeypatch, name):
    short_baseline(monkeypatch)
    fleet = Fleet()
    fleet.interrupt = False
    first = sa.run_bench(**experiment, submitter=fleet)
    root = Path(first["resume_workspace"])
    report = json.loads((ring_artifacts(root) / klt.REPORT_FILENAME).read_bytes())
    unit = report["units"][0]
    if name == "output":
        name = unit["outputs"][0]
    (ring_artifacts(root) / unit["id"] / name).write_text("changed")
    refused = sa.run_bench(**experiment, resume=root, submitter=fleet)
    assert "collected files changed" in refused["reason"]
    assert fleet.jobs == ["ring", "coarse-nominal"]


def test_reported_output_hash_is_checked(experiment, monkeypatch):
    short_baseline(monkeypatch)
    fleet = Fleet()
    root = interrupted(experiment, fleet)
    path = ring_artifacts(root) / klt.REPORT_FILENAME
    report = json.loads(path.read_bytes())
    unit = report["units"][0]
    unit["output_sha256"] = {unit["outputs"][0]: "0" * 64}
    path.write_text(json.dumps(report))
    refused = sa.run_bench(**experiment, resume=root, submitter=fleet)
    assert "differs from the report" in refused["reason"]
    assert fleet.jobs == ["ring"]


def test_finish_partly_launched_split_phase(experiment, monkeypatch):
    short_baseline(monkeypatch)
    fleet = Fleet()
    root = interrupted(experiment, fleet)
    artifacts = ring_artifacts(root)
    final = artifacts / klt.REPORT_FILENAME
    attached = json.loads(final.read_bytes())

    # One shard collected, the other never launched.
    final.unlink()
    pending = sa.run_bench(**experiment, resume=root, submitter=fleet)
    assert "ring-1" in pending["reason"] and "ring-2" in pending["reason"]

    # ``klt sim --resume`` launches it and marks the harvested units resumed.
    harvested = json.loads(json.dumps(attached))
    for unit in harvested["units"][:3]:
        unit["resumed"] = True
    final.write_text(json.dumps(harvested))
    refused = sa.run_bench(**experiment, resume=root, submitter=fleet)
    assert "cached unit" in refused["reason"]
    assert fleet.jobs == ["ring"]

    # ``klt sim --attach <shard map>`` then reports both original jobs.
    final.write_text(json.dumps(attached))
    finished = sa.run_bench(**experiment, resume=root, submitter=fleet)
    assert finished["exit"] == 0, finished.get("reason")
    assert finished["_dispatches"][0]["job_ids"] == ["ring-1", "ring-2"]
    assert fleet.jobs == ["ring", "coarse-nominal"]
