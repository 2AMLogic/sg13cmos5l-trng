"""Continue a sampler run from its original scratch workspace.

klt owns sharding and collection. The journal records a phase *before* its
first submit so a stopped client cannot accidentally pay for it twice.
Every attempt stages independently and grades the original collected files.
"""

from __future__ import annotations

import fcntl
import hashlib
import json
import shutil
import sys
from collections import deque
from pathlib import Path

from . import klt_request as klt
from .strict_json import no_duplicate_keys


def _read(path: Path) -> dict:
    try:
        document = json.loads(path.read_bytes(), object_pairs_hook=no_duplicate_keys)
        if not isinstance(document, dict):
            raise TypeError("expected a JSON object")
        return document
    except (OSError, TypeError, ValueError) as exc:
        raise klt.KltReplayError(f"cannot read {path}: {exc}") from exc


def _save(path: Path, document: dict) -> None:
    temporary = path.with_suffix(".tmp")
    temporary.write_text(json.dumps(document, indent=2) + "\n")
    temporary.replace(path)


def _digest(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _job_ids(rows):
    jobs = [row["job_id"] for row in rows]
    if (
        not jobs
        or not all(isinstance(job, str) and job.strip() for job in jobs)
        or len(set(jobs)) != len(jobs)
    ):
        raise ValueError("missing or duplicate fleet job ID")
    return set(jobs)


def _receipt(outdir):
    for filename in ("batch-shards.json", "batch-receipt.json"):
        path = outdir / filename
        if path.exists():
            receipt = _read(path)
            try:
                return path, _job_ids(receipt.get("shards", [receipt]))
            except (AttributeError, KeyError, TypeError, ValueError) as exc:
                raise klt.KltReplayError(f"invalid fleet receipt {path}: {exc}") from exc
    return None, set()


def _outstanding(outdir):
    path, jobs = _receipt(outdir)
    if jobs:
        return f"check {path} (fleet jobs: {', '.join(sorted(jobs))})"
    return f"no fleet receipt found in {outdir}; the launch status is unknown"


def _toolchains(report, expected_ids, outdir):
    """Require each deck to belong to an identified job with a worker stamp."""
    env = report["environment"]
    remote = env["remote"]
    if remote.get("split"):
        shards = remote["shards"]
        if not shards or len(shards) != remote["shard_count"]:
            raise ValueError("incomplete shard list")
        ids = [unit_id for shard in shards for unit_id in shard["unit_ids"]]
        if sorted(ids) != sorted(expected_ids):
            raise ValueError("shards do not cover the requested decks")
    else:
        shards = [remote]
    jobs = _job_ids(shards)
    receipt, submitted = _receipt(outdir)
    if submitted and submitted != jobs:
        raise ValueError(f"fleet jobs differ from {receipt}")
    stamps = set()
    for shard in shards:
        worker = shard.get("remote", shard)
        observed = worker.get("worker_environment", {})
        pdk = shard.get("worker_pdk") or observed.get("pdk") or {}
        install = pdk.get("install") or {}
        simulator = observed.get("simulator") or {}
        binary = simulator.get("binary_sha256")
        version = worker.get("runner_klt_version")
        if not remote.get("split"):
            # A merged environment describes only the first worker.
            binary = binary or (env.get("engine_build") or {}).get("binary_sha256")
            version = version or env.get("klt_version")
        stamp = (
            version,
            env.get("engine_version"),
            binary,
            pdk.get("variant"),
            install.get("sha256"),
        )
        if not all(isinstance(value, str) and value.strip() for value in stamp):
            raise ValueError(f"incomplete worker toolchain for {shard['job_id']}")
        stamps.add((*stamp, worker.get("client_klt_version")))
    return stamps


def _collection_failed(unit):
    """A unit klt filled in for a job or shard whose results it did not get."""
    if unit["status"] == "pass":
        return False
    codes = [str(entry.get("code", "")) for entry in unit.get("diagnostics") or []]
    return any(code == "lost_shard" or code.startswith("batch_") for code in codes)


def _validate_report(report, request, inputs, outdir):
    """Check a collection is complete and its files match the report.

    Returns the worker toolchains and the digest of every collected file. Fleet
    reports can carry null content hashes, so the journal keeps these digests.
    """
    ids = [deck["id"] for deck in request["decks"]]
    if [unit["id"] for unit in report["units"]] != ids:
        raise ValueError("report units differ from the requested deck list")
    engine = report["environment"]["engine_version"]
    files = {}
    for deck, unit in zip(request["decks"], report["units"]):
        unit_id = deck["id"]
        if unit.get("resumed"):
            raise ValueError(f"{unit_id}: klt reused a cached unit of unknown job provenance")
        if unit.get("engine_version", engine) != engine:
            raise ValueError(f"{unit_id}: worker engine versions differ")
        if unit["deck_sha256"] != inputs[deck["deck"]]:
            raise ValueError(f"{unit_id}: reported deck digest differs")
        if unit["status"] not in ("pass", "error", "timeout"):
            raise ValueError(f"{unit_id}: unknown unit status")
        if _collection_failed(unit):
            raise ValueError(f"{unit_id}: the fleet job was not collected")
        if unit["status"] != "timeout" and type(unit.get("exit_code")) is not int:
            raise ValueError(f"{unit_id}: missing engine exit code")
        outputs = unit["outputs"]
        missing = unit.get("missing_outputs", [])
        if set(outputs) | set(missing) != set(deck.get("outputs", [])):
            raise ValueError(f"{unit_id}: outputs differ from the request")
        unit_dir = (outdir / unit_id).resolve()
        hashes = unit.get("output_sha256") or {}
        collected = [
            (outdir / unit["stdout"], unit.get("stdout_sha256")),
            (outdir / unit["stderr"], unit.get("stderr_sha256")),
        ]
        collected.extend(
            (unit_dir / name, hashes.get(name)) for name in outputs if name not in missing
        )
        for path, reported in collected:
            if not path.resolve().is_relative_to(unit_dir) or not path.is_file():
                raise ValueError(f"{unit_id}: invalid collected file {path}")
            files[path.relative_to(outdir).as_posix()] = digest = _digest(path.read_bytes())
            if reported is not None and reported != digest:
                raise ValueError(f"{unit_id}: collected file differs from the report: {path}")
    return _toolchains(report, ids, outdir), files


class Session:
    """A batch submitter backed by the ordered journal in the first workspace."""

    def __init__(self, run, root, state):
        self.workspace = run.workspace.resolve()
        self.root = root
        self.path = root / "sampler-session.json"
        self.state = state
        self.pending = deque(state["phases"])
        self.replayed = set()
        self.submit = run.submitter or klt.submit
        self.workers = set()

    def finish(self, dispatches):
        if self.pending:
            raise klt.KltReplayError(f"expected retained phase {self.pending[0]}")
        if self.root != self.workspace:
            for dispatch in dispatches:
                dispatch["replayed"] = dispatch["phase"] in self.replayed

    def _replay(self, phase, original, inputs, report_path):
        expected = self.pending.popleft()
        if expected != phase:
            raise klt.KltReplayError(f"expected retained phase {expected}, got {phase}")
        saved = self.state["phases"][phase]
        if not isinstance(saved, dict) or saved.get("inputs") != inputs:
            raise klt.KltReplayError(f"{phase}: composed request, decks or stimulus differ")
        for filename, digest in inputs.items():
            if _digest((original.parent / filename).read_bytes()) != digest:
                raise klt.KltReplayError(f"{phase}: retained {filename} differs")
        if not report_path.exists():
            raise klt.KltReplayError(
                f"{phase}: possibly in flight; {_outstanding(report_path.parent)}"
            )
        if "report_sha256" in saved and _digest(report_path.read_bytes()) != saved["report_sha256"]:
            raise klt.KltReplayError(f"{phase}: retained report changed: {report_path}")
        try:
            report = _read(report_path)
        except klt.KltReplayError as exc:
            raise klt.KltReplayError(f"{exc}; {_outstanding(report_path.parent)}") from exc
        self.replayed.add(phase)
        return report

    def collect(self, path, *, outdir, **kwargs):
        path = path.resolve()
        relative = path.relative_to(self.workspace)
        phase = relative.parts[0]
        original = self.root / relative
        artifacts = original.parent / klt.ARTIFACTS_DIRNAME
        report_path = artifacts / klt.REPORT_FILENAME
        request = _read(path)
        # The request itself contains filenames. Its identity includes the
        # portable deck bytes and all the staged .include files as well.
        files = [path, *(path.parent / deck["deck"] for deck in request["decks"])]
        files.extend((path.parent / "frozen").iterdir())
        inputs = {p.relative_to(path.parent).as_posix(): _digest(p.read_bytes()) for p in files}
        phases = self.state["phases"]
        if self.pending:
            report = self._replay(phase, original, inputs, report_path)
        else:
            if phase in phases or artifacts.exists():
                raise klt.KltReplayError(f"{phase}: unexpected prior submission in {artifacts}")
            if path != original:
                shutil.copytree(path.parent, original.parent, dirs_exist_ok=True)
            phases[phase] = {"inputs": inputs}
            _save(self.path, self.state)
            report = self.submit(original, outdir=artifacts, **kwargs)
            # klt uses --report-out. Injected submitters can return the report.
            if not report_path.exists():
                artifacts.mkdir(parents=True, exist_ok=True)
                _save(report_path, report)
            elif _read(report_path) != report:
                raise klt.KltReplayError(f"{phase}: saved report differs from submitted result")

        try:
            remote = report["environment"]["remote"]
            if remote.get("interrupted") or remote.get("unfinished_shards"):
                raise ValueError("partial fleet report")
            saved = phases[phase]
            checkpointed = "report_sha256" in saved
            # A report first seen on disk has only klt's receipt to show
            # that its jobs are the ones this workspace submitted.
            if path != original and not checkpointed and not _receipt(artifacts)[1]:
                raise ValueError("no fleet receipt ties this report to the submission")
            workers, files = _validate_report(report, request, inputs, artifacts)
            self.workers.update(workers)
            if len(self.workers) != 1:
                raise ValueError("fleet worker toolchains differ across jobs")
            if checkpointed and saved.get("files") != files:
                raise ValueError("collected files changed since they were checkpointed")
        except (AttributeError, KeyError, OSError, TypeError, ValueError) as exc:
            raise klt.KltReplayError(f"{report_path}: {exc}; {_outstanding(artifacts)}") from exc
        if not checkpointed:
            saved.update(report_sha256=_digest(report_path.read_bytes()), files=files)
            _save(self.path, self.state)
        if path != original:
            # Grade and retain through the ordinary attempt-local paths.
            outdir.symlink_to(artifacts, target_is_directory=True)
        return report


def run_session(run, resume, measure, *, mode, **options):
    """Hold exclusive ownership from phase replay through record publication."""
    root = Path(resume or run.workspace).resolve()
    run.report["resume_workspace"] = str(root)
    print(f"sampler resume workspace: {root}", file=sys.stderr, flush=True)
    bench = run.bench
    identity = {
        "mode": mode,
        "tuples": run.report["tuples"],
        "options": options,
        "draws": bench.mismatch.draws if mode == "mismatch" else None,
        "backend": run.backend,
        "timeout_s": run.timeout_s,
        "max_workers": run.max_workers,
        "max_units_per_job": run.max_units_per_job,
        "max_concurrent_jobs": run.max_concurrent_jobs,
        "capacity_wait_s": run.capacity_wait_s,
        "ngspice": run.ngspice,
        "python": sys.version.split()[0],
        "pdk": {
            key: run.report["pdk"][key] for key in ("name", "variant", "version", "osdi_sha256")
        },
        "toolchain": run.toolchain,
        "bench": _digest(bench.source.read_bytes()),
        "design": [_digest(text.encode()) for text in run.design_texts],
    }
    path = root / "sampler-session.json"
    try:
        if resume is not None and not path.is_file():
            raise klt.KltReplayError(f"missing session journal: {path}")
        with (root / ".sampler.lock").open("a") as lock:
            try:
                fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
            except BlockingIOError as exc:
                raise klt.KltReplayError(f"sampler workspace already in use: {root}") from exc
            if resume is None:
                state = {"identity": identity, "phases": {}}
                _save(path, state)
            else:
                state = _read(path)
                if not isinstance(state.get("phases"), dict):
                    raise klt.KltReplayError(f"invalid session journal: {path}")
                previous = state.get("identity")
                if previous != identity:
                    changed = [
                        key
                        for key in identity
                        if not isinstance(previous, dict) or previous.get(key) != identity[key]
                    ]
                    raise klt.KltReplayError(f"{path}: run identity differs ({', '.join(changed)})")
            session = Session(run, root, state)
            run.submitter = session.collect
            return measure(run, session, **options)
    except (klt.KltSimError, OSError) as exc:
        return run.aborted(exc)
