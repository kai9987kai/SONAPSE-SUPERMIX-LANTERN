import itertools
import random
import pytest

from lantern import abi as old_abi
from lantern.model import Policy as Legacy
from lantern2.abi import CHOOSE, decode, frame
from lantern2.design import ARMS, DEV, FITS, HELD, LOADS, ROOT
from lantern2.model import Policy, baseline, credit, encode, pack, records, validate
from lantern2.world import DECISIONS, RECEIPTS, layout


def random_frames(limit, n, seed=9987):
    rng = random.Random(seed)
    for i in range(n):
        yield frame(rng.randrange(limit), tuple(rng.choices((-1, 0, 1), k=3)),
                    rng.choice([1, 6]), rng.randrange(3), rng.randrange(-1, 2))


@pytest.mark.parametrize("fit", FITS)
def test_legacy_projection(fit):
    for arm, old in zip(("S3", "NOW", "LAST", "SUM", "LEAK"), ("C1", "B1", "B2", "B6", "B5")):
        a = Legacy((ROOT/"models"/str(fit)/(old+".bin")).read_bytes())
        b = Policy(baseline(arm, fit))
        for raw in itertools.chain(random_frames(4, 777, fit), [frame(0)]*271):
            assert a.step(raw) == b.step(raw)
            assert a.prediction == b.prediction
            state = b.state()
            if arm in ("LAST", "SUM", "LEAK"):
                assert state[4:6] == b"\0\0"
                state = state[:4]+state[6:]
            assert a.state() == state


def test_public_contract():
    for k, x, y, z, legal, prev, reward in itertools.product(
            range(6), *[(-1, 0, 1)]*3, (1, 6), range(3), (-1, 0, 1)):
        raw = frame(k, (x, y, z), legal, prev, reward)
        assert len(raw) == 8
        assert decode(raw)[0] == k
        if k >= 4:
            with pytest.raises(ValueError):
                old_abi.decode(raw)
    for raw in [b"", bytearray(8), frame(0)*2, bytes(8)]:
        with pytest.raises(ValueError):
            decode(raw)


def test_capacity_equivalence_without_eviction():
    for count in LOADS:
        policies = [Policy(baseline(arm, 113)) for arm in ("S3", "P4", "P6")]
        for raw in itertools.chain(random_frames(count, 321), [frame(0)]*266):
            act = [p.step(raw) for p in policies]
            for p in policies:
                validate(p.arm, p.state())
            if count <= 4:
                start = int(count == 4)
                assert len(set(act[start:])) == 1
                assert len({p.prediction for p in policies[start:]}) == 1
                assert len({tuple((t, m, min(a, 15), i) for t, m, a, i in records(p.arm, p.state()) if t)
                            for p in policies[start:]}) == 1


def test_roundtrip_all_packed_words():
    for tag, m, age, imp in itertools.product(range(1, 7), range(-7, 8), range(16), range(32)):
        row = tag, m, age, imp
        assert next(records("P6", encode("P6", *row))) == row
        row = tag, m, age*17, imp
        assert next(records("P4", encode("P4", *row))) == row


def test_out_of_order_negative_credit():
    p = Policy(baseline("TRUST", 113))
    p.step(frame(5, legal=6), issued=1)
    p.step(frame(0, legal=6), issued=2)
    p.step(frame(0, reward=-1))
    assert credit(p.state(), 5)[3:5] == (-1, 0)
    assert credit(p.state(), 0)[3:5] == (0, -1)
    p.step(frame(5, reward=-1))
    assert credit(p.state(), 5)[3:5] == (0, 1)
    p.step(frame(5, reward=1))  # a duplicate has no pending command
    assert p.step(frame(0, legal=6)) == 1
    assert p.step(frame(5, legal=6)) == 2


def test_canonical_snapshots_and_corruption():
    malformed = {"S3": [7, 0, 0, 0], "P4": [129, 0, 0], "P6": [65, 0],
                 "TRUST": [0, 3], "LAST": [2], "SUM": [8], "LEAK": [0]*6+[7]}
    for arm in ARMS:
        blob = baseline(arm, 113) if arm in ARMS[:9] else pack(arm, bytes(range(16)))
        for i in range(len(blob)):
            b = bytearray(blob)
            b[i] ^= 1
            with pytest.raises(ValueError):
                Policy(bytes(b))
        a, b = Policy(blob), Policy(blob)
        for raw in random_frames(6, 89):
            b.load(a.state())
            assert a.step(raw) == b.step(raw)
            assert a.state() == b.state()
        snapshot = a.state()
        with pytest.raises(ValueError):
            a.load(snapshot+b"\0")
        if arm in malformed:
            with pytest.raises(ValueError):
                a.load(bytes(malformed[arm]).ljust(len(snapshot), b"\0"))
        assert a.state() == snapshot


@pytest.mark.parametrize("family", DEV+HELD)
def test_routes_and_receipts(family):
    for load in LOADS:
        for bits in range(16):
            world = layout("fixture", family, bits).project(load)
            seen = []

            class Script:
                def reset(self):
                    self.i = 0

                def step(self, raw):
                    seen.append(decode(raw))
                    if raw[5] != CHOOSE:
                        return 0
                    self.i += 1
                    return 1+((bits >> (self.i-1)) & 1)

            choices, hits, success = world.run(Script())
            assert bits == choices and len(seen) == 40
            assert tuple(t for t, f in enumerate(seen) if f[5] == 6) == DECISIONS
            assert tuple(t for t, f in enumerate(seen) if f[-1]) == RECEIPTS
            keys = [seen[t][0] for t in DECISIONS]
            assert keys[0] != keys[1] and keys[2] != keys[3]
            for t, j in zip(RECEIPTS, world.ack):
                assert seen[t][0] == keys[j]
                assert seen[t][-1] == (1 if hits & 1 << j else -1)
            signs = [1 if bits & 1 << j else -1 for j in range(4)]
            assert keys[2:] == [world.keys[o] for o in world.route(*signs[:2])]
            assert all(f[0] in world.keys for f in seen)
            assert success == world.success(hits)
