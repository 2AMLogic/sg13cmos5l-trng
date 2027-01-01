"""Check the first campaign's published counts against its retained searches."""

import json
from collections import Counter
from pathlib import Path


def test_first_mismatch_campaign_readme_counts():
    root = Path(__file__).resolve().parents[2]
    evidence = (
        root / "sim/sampler-aperture/corners/20261231-020643-21a605d"
        / "evidence/sampler-aperture-mismatch.json"
    )
    campaign = json.loads(evidence.read_text())
    readme = (root / "design/sampler/README.md").read_text()
    rows = [
        [cell.strip() for cell in line.strip("|").split("|")]
        for line in readme.splitlines()
        if line.startswith("| ")
    ]

    directions = ("up", "down")
    tuple_labels = {"nominal": "nominal", "slow_hot_low": "slow hot", "fast_cold_high": "fast cold"}
    expected_draw_counts = {}
    expected_limit_counts = Counter()
    for result in campaign["tuples"]:
        label = tuple_labels[result["tuple"]]
        for direction in directions:
            windows = [draw[direction] for draw in result["draws"]]
            resolved = sum(window["resolved"] for window in windows)
            unresolved = len(windows) - resolved
            at_limit = sum(window["at_limit"] for window in windows)
            expected_draw_counts[label, f"`{direction}`"] = (resolved, unresolved, at_limit)
            expected_limit_counts["Main draws"] += at_limit

        for kind, windows in (
            ("Mismatch-off control", result["control"]["windows"].values()),
            ("Negative controls", result["negative_control"]["windows"]),
            ("Repeats", (pair["repeat"] for run in result["repeats"] for pair in run["directions"].values())),
        ):
            expected_limit_counts[kind] += sum(window["at_limit"] for window in windows)
    expected_limit_counts["Total"] = sum(expected_limit_counts.values())

    published_draw_counts = {
        (row[0], row[1]): tuple(map(int, row[2:5]))
        for row in rows
        if row[1] in ("`up`", "`down`")
    }
    assert published_draw_counts == expected_draw_counts
    assert {row[0]: int(row[1]) for row in rows if row[0] in expected_limit_counts} == expected_limit_counts
