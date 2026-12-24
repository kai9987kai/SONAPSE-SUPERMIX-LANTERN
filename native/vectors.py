"""Conformance vectors covering all public frames and controller variants."""
import itertools
from pathlib import Path
import random
import struct

from lantern.abi import frame
from lantern.model import Policy, pack


def fixtures():
    rng = random.Random(888)
    yield pack(0, bytes.fromhex("01020304"))
    yield pack(1, b"\xff")
    yield pack(1, b"\x01")
    yield pack(2, rng.randbytes(52))
    yield pack(3)
    yield pack(4)
    yield pack(5, rng.randbytes(52))
    weights = rng.randbytes(58)
    for flag in range(8):
        yield pack(6, weights, flag)
    for kind, width in [(7, 1), (7, 24), (7, 32), (8, 1), (8, 8)]:
        yield pack(kind, bytes([width])+rng.randbytes(5+width*(width+18)))


def all_frames():
    frames = [frame(k, votes, legal, prev, reward)
              for k, votes, legal, prev, reward in itertools.product(
                  range(4), itertools.product((-1, 0, 1), repeat=3),
                  (1, 6), range(3), (-1, 0, 1))]
    random.Random(999).shuffle(frames)
    return frames


def record(blob, frames):
    policy = Policy(blob)
    records = bytearray()
    for f in frames:
        records.append(policy.step(f))
        records.extend(policy.state())
    return (struct.pack("<III", len(blob), len(policy.state()), len(frames))
            + blob + b"".join(frames) + records)


def vectors(models, frames):
    return (b"LTV1" + struct.pack("<I", len(models)) +
            b"".join(record(blob, frames) for blob in models))


if __name__ == "__main__":
    import argparse
    import hashlib
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--models", type=Path, help="also validate all .bin files in this directory tree")
    parser.add_argument("--output", type=Path, default=Path("native/build/full.bin"))
    args = parser.parse_args()
    models = list(fixtures())
    if args.models:
        models.extend(p.read_bytes() for p in sorted(args.models.rglob("*.bin")))
    frames = all_frames()
    data = vectors(models, frames)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_bytes(data)
    print(len(models), "models", len(frames)*len(models), "frames", hashlib.sha256(data).hexdigest())
