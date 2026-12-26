import gzip
import itertools
import shutil
import numpy as np
import pytest

from lantern2.analysis import A, L, bootstrap, criterion, effects, weights
from lantern2.audit import expected, Script
from lantern2.design import ARMS, DEV, FITS, HELD, HOME, LOADS
from lantern2.io import read
from lantern2.score import jobs, load_shard, select
from lantern2.seal import review
from lantern2.train import PublicPairs
from lantern2.world import layout


def test_frozen_validation_rank_and_identity():
    lock = review()
    assert lock["selection"] == select(HOME, lock["context"])
    for fit in FITS:
        path = HOME/"models"/str(fit)
        head = (path/"ECHO.bin").read_bytes()[12:]
        assert (path/"MUTE.bin").read_bytes()[12:] == head
        assert (path/"INVERT.bin").read_bytes()[12:] == head
        assert read(path/"fit.json")["labels"] == 5120


def test_shard_tamper_rejected(tmp_path):
    job = jobs("valid")[0]
    original, _ = load_shard(job, HOME)
    meta, binary = job.paths(tmp_path)
    meta.parent.mkdir(parents=True)
    shutil.copyfile(job.paths(HOME)[0], meta)
    for data in (original[:-1], original+b"\0", b"\xff"+original[1:]):
        binary.write_bytes(gzip.compress(data))
        with pytest.raises(ValueError):
            load_shard(job, tmp_path)


def test_independent_score_reconstruction():
    for family, load, i in itertools.product(DEV+HELD, LOADS, range(10)):
        m = layout("example", family, i).project(load)
        for bits in range(16):
            choices, hits, success = m.run(Script(bits))
            assert expected(m, bits) == hits and choices == bits
            assert success == criterion(family, hits)


def test_exploration_cannot_use_hidden_labels():
    from lantern2.abi import frame
    x = PublicPairs()
    x.begin()
    x.observe(12, frame(2, legal=6), 1)
    x.observe(17, frame(5, legal=6), 2)
    assert not x.rows
    x.observe(20, frame(5, reward=1), 0)
    x.observe(21, frame(2, reward=1), 0)
    assert [row[-1] for row in x.rows] == [1, -1]
    with pytest.raises(ValueError):
        x.observe(22, frame(5, reward=1), 0)


def test_paired_resampling_conserves_cluster_sizes_and_identity():
    w = weights(np.random.default_rng(8), 344, 17)
    assert (w.sum(axis=1) == 17).all()
    shape = (9, len(LOADS), len(FITS), len(ARMS), 4)
    x = np.zeros(shape, np.int8)
    x[:, L[4], :, A["P4"], 3] = 1
    x[:, L[4], :, A["P4"], 2] = 8
    x[:, :, :, A["ECHO"], 3] = 1
    y = x.copy()
    y[:, :, :, A["ECHO"], 3] = 0
    report = bootstrap([x, y], "RULE", copies=100)
    macro = report["macro"]
    assert macro["capacity"]["adjusted_low"] == 1
    assert macro["presence"]["low"] == 1
    assert macro["feedback"]["delta"] == .5 and macro["feedback"]["degenerate"]
    # Reuse a single fit vector across families. Opposite effects cancel exactly.
    x[:, :, 0, A["ECHO"], 3] = 0
    y[:, :, 0, A["ECHO"], 3] = 1
    assert bootstrap([x, y], "RULE", copies=100)["macro"]["feedback"]["degenerate"]
