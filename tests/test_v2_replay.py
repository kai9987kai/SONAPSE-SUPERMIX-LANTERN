import copy
import random

import pytest

from lantern2.classic import classic
from lantern2.design import ARMS, FITS, HOME
from lantern2.io import dumps, read
from lantern2.reliability import MODES, N, rates, roots, threshold, weight
from lantern2.replay import DEFAULT, erase, replay, verify_replay


def test_all_v1_files_match():
    assert classic() == 262


def test_guided_example_and_erasure_branch():
    doc, outcomes = replay(DEFAULT, [], 12)
    assert outcomes["A"] == (12, 15, True)
    assert outcomes["B"] == (9, 2, False)
    assert verify_replay(dumps(doc)) == (doc, outcomes)
    change = dict(tick=12, side="A", kind="erase", value=0)
    branch, outcomes2 = replay(DEFAULT, [change], 12)
    assert branch["trace"]["A"][12][2] == 2
    assert branch["trace"]["B"] == doc["trace"]["B"]
    assert outcomes2["B"] == outcomes["B"]
    assert branch["trace"]["A"][:12] == doc["trace"]["A"][:12]
    assert erase("LEAK", bytes([1, 2, 3, 4, 5, 6, 255, 4]), 0) == bytes([0, 2, 3, 4, 5, 6, 0, 4])


def test_replay_rejects_untrusted_data():
    doc, _ = replay(DEFAULT, [], 0)
    for key, value in (("schema", "old"), ("lock", "unknown"), ("tick", -1),
                       ("tick", True), ("tick", 41), ("edits", [None]), ("extra", 0)):
        with pytest.raises(ValueError):
            verify_replay(dumps({**doc, key: value}))
    for key, value in (("panel", "other"), ("index", -1), ("fit", 114), ("index", 1024),
                       ("B", "C1"), ("mode", "burst"), ("load", 7), ("load", 2.0)):
        with pytest.raises(ValueError):
            replay({**DEFAULT, key: value}, [], 0)
    for j in range(7):
        modified = copy.deepcopy(doc)
        modified["trace"]["B"][23][j] = "invalid"
        with pytest.raises(ValueError):
            verify_replay(dumps(modified))
    for raw in (b"[]", b"{", b" " * 65537, b'{"x":1,"x":1}', b"\xff"):
        with pytest.raises(ValueError):
            verify_replay(raw)
    edit = dict(tick=21, side="B", kind="receipt", value=-1)
    for changes in [[edit, edit], [{**edit, "kind": "force"}], [{**edit, "tick": 22}],
                    [{**edit, "side": "C"}], [{**edit, "value": True}]]:
        with pytest.raises(ValueError):
            replay(DEFAULT, changes, 0)


@pytest.mark.parametrize("arm", ARMS)
def test_replay_for_every_model(arm):
    cmd = dict(DEFAULT, A=arm, B="ECHO", fit=557, index=15)
    edits = [dict(tick=0, side="A", kind="votes", value=[1, -1, 0]),
             dict(tick=12, side="A", kind="force", value=2),
             dict(tick=17, side="B", kind="force", value=1),
             dict(tick=20, side="A", kind="receipt", value=0),
             dict(tick=21, side="B", kind="receipt", value=-1)]
    if arm != "NOW":
        edits.append(dict(tick=30, side="A", kind="erase", value=4))
    obj, outcome = replay(cmd, edits, 22)
    assert verify_replay(dumps(obj), use_native=False) == (obj, outcome)
    assert obj["trace"]["B"][17][2] == 1
    assert bytes.fromhex(obj["trace"]["A"][13][0])[6] == 2


def test_integration_probabilities_and_independence():
    data = read(HOME/"reliability/map.json")
    totals = data["by_mask"]
    assert sum(weight(i, .5, .5) for i in range(16)) == 1
    for a, b, mask in [(0, 0, 0), (0, 1, 12), (1, 0, 3), (1, 1, 15)]:
        x = rates(totals, a, b)
        for arm in ARMS:
            assert x[arm] == totals[arm][mask]/(N*len(FITS))
    rng = random.Random(5621)
    for _ in range(25):
        p, q = rng.random(), rng.random()
        assert sum(weight(i, p, q) for i in range(16)) == pytest.approx(1)
        assert rates(totals, p, q)["MUTE"] == pytest.approx(rates(totals, p, 0)["MUTE"])
        assert rates(totals, p, q)["INVERT"] == pytest.approx(rates(totals, p, 1-q)["ECHO"])
    q, = threshold(totals, .21)
    assert .16 < q < .161
    row = rates(totals, .21, q)
    assert row["ECHO"] == pytest.approx(row["MUTE"])
    for p, q in [(-.1, .2), (1.1, 0), (0, float("nan"))]:
        with pytest.raises(ValueError):
            rates(totals, p, q)


def test_quadratic_linear_and_degenerate_cases():
    assert roots(0, 0, 0) is None
    assert roots(1, 1, 1) == []
    assert roots(.25, 0, .25) == [.5]
    assert roots(0, 1, 0) == [0, 1]
    assert roots(-.25, .25, .75) == [.25]
    assert roots(.1875, -.0625, .1875) == [.25, .75]


def test_each_reliability_mask_and_out_of_order_receipts():
    original = None
    for i, mode in enumerate(MODES):
        config = dict(DEFAULT, panel="sensitivity", family="switchyard", mode=mode, A="ECHO", B="RULE")
        doc, outcomes = replay(config, [], 20)
        assert verify_replay(dumps(doc)) == (doc, outcomes)
        records = doc["trace"]["A"]
        if i == 0:
            original = records
        for t in (20, 21):
            raw = bytes.fromhex(records[t][0])
            zero = bytes.fromhex(original[t][0])
            index = [bytes.fromhex(r[0])[0] for r in (records[12], records[17])].index(raw[0])
            assert (raw[7] != zero[7]) == bool(i & (4 << index))
        assert records[:20] == original[:20]
