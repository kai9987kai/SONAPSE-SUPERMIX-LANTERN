import struct
import pytest

from lantern2.abi import frame
from lantern2.check import Audit, models
from lantern2.design import ARMS
from lantern2.model import Policy, encode
from lantern2.runtime import Native, record


@pytest.mark.parametrize("arm", ARMS)
def test_single_step_atomic_load_and_trace(arm):
    blob = models()[113, arm]
    p, n = Policy(blob), Native(blob)
    trace = Audit()
    frames = [frame(i % 6, (1, 1, -1), 6 if i % 2 else 1, i % 3, i % 3-1) for i in range(66)]
    frames += [frame(5, (-1, 0, 0)), frame(3), frame(2, legal=6)]
    expected = bytearray()
    for raw in frames:
        n.load(p.state())
        expected.extend(record(p, p.step(raw)))
        assert record(n, n.step(raw)) == expected[-13-n.k:]
    trace.append(blob, b"".join(frames), expected, n)
    state = n.state()
    for i, bad in enumerate((6, 2, 254, 128, 7, 2, 3, 2)):
        b = bytearray(frame(0))
        b[i] = bad
        for call in (lambda: n.step(bytes(b)), lambda: n.trace(frame(0)+bytes(b))):
            with pytest.raises(ValueError):
                call()
            assert n.state() == state
    bad_states = [state+b"\0"]
    if n.k:
        bad_states.append(bytes([127])*n.k)  # 0xff encodes a valid -1 counter.
    if arm in ("S3", "P4", "P6"):
        bad_states.append((encode(arm, 1, 1, 0, 0)*2).ljust(12, b"\0"))
    for bad in bad_states:
        with pytest.raises(ValueError):
            p.load(bad)
        with pytest.raises(ValueError):
            n.load(bad)
        assert n.state() == state
    for i in range(len(blob)):
        bad = bytearray(blob)
        bad[i] ^= 1
        with pytest.raises(ValueError):
            Native(bytes(bad))
    with pytest.raises(ValueError):
        n.trace(bytes(7))
    assert n.trace(b"") == b"" and n.state() == bytes(n.k)


def test_all_models_wasm_trace():
    suite = Audit()
    for blob in models().values():
        model, native = Policy(blob), Native(blob)
        frames = [frame(k % 6, (1, 0, -1 if k % 3 else 1), 6 if k % 5 else 1, k % 3, 1)
                  for k in range(20)]
        expected = b"".join(record(model, model.step(f)) for f in frames)
        suite.append(blob, b"".join(frames), expected, native)
    assert suite.finish()["steps"] == 65*20


def test_invalid_header_with_recomputed_crc():
    from zlib import crc32
    for kind in (0, 2, 3, 8, 13, 255):
        start = b"LNT2"+bytes((kind, 0, 1, 0))
        raw = start+struct.pack("<I", crc32(start+b"\0"))+b"\0"
        for cls in (Policy, Native):
            with pytest.raises(ValueError):
                cls(raw)
