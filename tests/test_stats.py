"""Synthetic only. No held-out behavioral records or fitted checkpoints are read."""
import csv
import json

import numpy as np
import pytest

from lantern import stats
from lantern.baselines import ARMS, SEEDS


def test_shared_fit_draw_and_paired_family_resampling(monkeypatch):
    monkeypatch.setattr(stats, "REPLICATES", 2048)
    # One exceptional fit. A tick bootstrap would dramatically shrink this CI.
    a = np.zeros((256, 5, len(ARMS)), dtype=np.int8)
    a[:, 0, stats.CANDIDATE] = 1
    a[:, :, stats.ARM["C0"]] = a[:, :, stats.CANDIDATE]
    b = a.copy()
    b[:, :, [stats.CANDIDATE, stats.ARM["B2"]]] = a[:, :, [stats.ARM["B2"], stats.CANDIDATE]]
    result = stats._bootstrap(np.random.default_rng(7), {"a": a, "b": b})
    q, constant = result["a"]
    assert constant[stats.ARM["C0"]]
    assert q[1, stats.ARM["B2"]] == 0
    assert q[2, stats.ARM["B2"]] >= .6
    mq = result["macro"][0]
    # Both signs must be present despite opposite family effects.
    assert mq[1, stats.ARM["B2"]] < 0 < mq[2, stats.ARM["B2"]]


def test_resampling_keeps_task_together_across_fits():
    # Exactly two tasks with opposite differences in every fit.
    x = np.ones((2, len(SEEDS), len(ARMS)), dtype=np.float32)
    x[1] = -1
    draws = stats._resample(np.random.default_rng(3), x, np.ones((128, 5)))
    assert set(draws.flat) == {-10, 0, 10}
    assert np.all(draws == draws[:, :1])


def test_ceiling_uses_tasks_not_fit_replicates():
    row = dict(panel="clean", family="macro", arm="B2", tasks=1024, runs=5120,
               successes=5120, failures=0, rescues=0, losses=0, tasks_with_loss=0,
               c1_minus_arm=0, ci95_low=0, ci95_high=0, constant_bootstrap=True)
    g = stats._gate(row, 0)
    assert g["passed"] and g["zero_loss_upper"] == pytest.approx(1-(.05/7)**(1/1024))
    g = stats._gate(dict(row, losses=1, tasks_with_loss=1), -.0001)
    assert not g["passed"] and g["adjusted_lower"] is None
    row.update(panel="primary", c1_minus_arm=.05, constant_bootstrap=False)
    assert stats._gate(row, .001)["passed"]
    assert not stats._gate(row, 0)["passed"]
    assert not stats._gate(dict(row, c1_minus_arm=.04999), .001)["passed"]


def _record(**kwargs):
    return dict(dict(panel="clean", family="a", mode="clean", seed=1, fit=113,
                     arm="B2", success=1, reward=0, steps=2, failure=""), **kwargs)


def test_partial_duplicate_and_reused_task_rejected():
    expected = {("clean", "a", "clean"): 2, ("clean", "b", "clean"): 2}
    with pytest.raises(ValueError, match="missing"):
        stats._collect([_record()], expected)
    with pytest.raises(ValueError, match="duplicate"):
        stats._collect([_record(), _record()], expected)
    with pytest.raises(ValueError, match="reused"):
        stats._collect([_record(), _record(family="b")], expected)


def test_generator_to_tables_and_repeatable_analysis(tmp_path, monkeypatch):
    monkeypatch.setattr(stats, "REPLICATES", 128)
    plan = [(p, f, m, i) for p, m in (
        ("primary", "mixed"), ("confirm", "mixed"), ("stress", "x2"), ("clean", "clean"))
        for f in ("a", "b") for i in range(12)]
    monkeypatch.setattr(stats, "design", lambda test: iter(plan))
    profiles = {a: dict(model=12, state=2, stack=5, constants=4, io=17, total=40,
                        median_ns=10, p95_ns=20) for a in ARMS}
    profiles["C1"].update(model=32, total=60)
    dev = dict(primary="B2", clean="B6", profiles=profiles)
    monkeypatch.setattr(stats, "read", lambda name: dev)
    records = []
    for seed, (p, f, m, i) in enumerate(plan):
        for arm in ARMS:
            success = int(i < (8 if arm == "C1" else 3))
            for fit in SEEDS:
                records.append(_record(panel=p, family=f, mode=m, seed=seed, fit=fit, arm=arm,
                                       success=success, failure="" if success else "timeout"))
    summary = stats.analyze(iter(records), tmp_path)
    assert len(summary["gates"]) == 7
    assert summary["gates"]["clean/macro"]["comparator"] == "B6"
    assert not summary["memory_pass"]
    assert json.loads((tmp_path / "summary.json").read_text()) == summary

    def read_table(name):
        with (tmp_path / name).open(newline="") as src:
            return list(csv.DictReader(src))

    rows = read_table("table.csv")
    r = next(r for r in rows if r["arm"] == "B2" and r["family"] == "macro"
             and r["panel"] == "primary")
    assert (r["runs"], r["successes"], r["rescues"], r["losses"]) == ("120", "30", "50", "0")
    assert float(r["c1_minus_arm"]) == pytest.approx(5/12)
    assert r["estimated_run_ns"] == "20.0"
    assert {r["arm"] for r in read_table("frontier.csv")} == set(ARMS)
    assert sum(int(r["count"]) for r in read_table("failures.csv")) == sum(
        1 - r["success"] for r in records)
    before = {p.name: p.read_bytes() for p in tmp_path.iterdir()}
    stats.analyze(reversed(records), tmp_path)
    assert {p.name: p.read_bytes() for p in tmp_path.iterdir()} == before


def test_frontier_keeps_ties_and_removes_dominated():
    a, b, c, d = [dict(total_bytes=size, successes=wins)
                  for size, wins in ((10, 1), (12, 1), (15, 3), (15, 3))]
    assert stats._frontier([a, b, c, d]) == [a, c, d]
