#!/usr/bin/env python3
"""Fail if an imported file differs from its pinned upstream source.

``verification/upstream.json`` names the source commit and the git blob id of
every verbatim file. A blob id is a hash of the file's bytes, so the default
check needs no network. ``--upstream DIR`` additionally reads the ids from a
clone of the source repository at the pinned commit, which catches a manifest
edited together with a file.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import subprocess
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
MANIFEST = "verification/upstream.json"


def blob_id(data: bytes) -> str:
    return hashlib.sha1(b"blob %d\0" % len(data) + data).hexdigest()


def problems(root: Path = REPO_ROOT, upstream: Path | None = None) -> list[str]:
    manifest = json.loads((root / MANIFEST).read_text())
    files, commit = manifest["files"], manifest["commit"]
    found = []
    for rel, want in sorted(files.items()):
        path = root / rel
        if not path.is_file():
            found.append(f"{rel}: missing")
        elif blob_id(path.read_bytes()) != want:
            found.append(f"{rel}: differs from {manifest['repo']}@{commit[:7]}")
        if upstream is not None:
            done = subprocess.run(
                ["git", "-C", str(upstream), "rev-parse", "--verify", f"{commit}:{rel}"],
                capture_output=True, text=True, check=False,
            )
            if done.stdout.strip() != want:
                found.append(f"{rel}: manifest id {want[:12]} is not upstream's {done.stdout.strip()[:12] or 'absent'}")
    # Every RTL source here is imported: a new or renamed one is drift too.
    for path in sorted((root / "rtl").rglob("*")):
        rel = path.relative_to(root).as_posix()
        if path.suffix in (".v", ".sv", ".vh", ".svh") and rel not in files:
            found.append(f"{rel}: RTL that is not in {MANIFEST} (fix RTL upstream, then move the pin)")
    return found


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--upstream", type=Path, help="clone of the source repository")
    args = parser.parse_args(argv)
    found = problems(upstream=args.upstream)
    for line in found:
        print(f"FAIL {line}")
    if not found:
        print("PASS imported files match the pinned upstream")
    return 1 if found else 0


if __name__ == "__main__":
    sys.exit(main())
