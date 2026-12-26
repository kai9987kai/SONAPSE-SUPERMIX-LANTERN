"""Trace-level parity, including internal scores, forecast heads and every state byte."""
from hashlib import sha256
from itertools import product
import json
import random
import struct
import subprocess as sp

from .abi import frame
from .design import ARMS, FITS, HOME
from .io import digest
from .model import Policy
from .runtime import NATIVE, Native, record


def models(out=HOME):
    return {(fit, arm): (out/"models"/str(fit)/(arm+".bin")).read_bytes()
            for fit, arm in product(FITS, ARMS)}


class Audit:
    """The WASM host gets only the model and the realized public input tape."""
    def __init__(self):
        self.stream = bytearray()
        self.trace = sha256()
        self.steps = self.episodes = 0

    def append(self, blob, frames, reference, native):
        encoded = bytes(frames)
        checked = native.trace(encoded)
        if checked != reference:
            first = next((i for i, (x, y) in enumerate(zip(reference, checked)) if x != y), None)
            raise ValueError(f"C diverged from {native.arm}, episode {self.episodes}, byte {first}")
        ticks = len(encoded)//8
        self.stream.extend(struct.pack("<BI", len(blob), ticks))
        self.stream.extend(blob)
        self.stream.extend(encoded)
        self.trace.update(checked)
        self.steps += ticks
        self.episodes += 1

    def snapshot(self, blob, state, raw, expected):
        """Single-step intervention using a supplied pre-decision state."""
        self.stream.extend(struct.pack("<BI", len(blob) | 128, 1))
        self.stream.extend(blob+state+raw)
        self.trace.update(expected)
        self.steps += 1
        self.episodes += 1

    def finish(self):
        expected = dict(episodes=self.episodes, steps=self.steps, sha256=self.trace.hexdigest())
        check = sp.run(["node", str(NATIVE/"verify.cjs"), str(NATIVE/"portable.wasm")],
                       input=self.stream, stdout=sp.PIPE, check=True)
        got = json.loads(check.stdout)
        if got != expected:
            raise ValueError(f"WASM divergence {got} vs {expected}")
        return {**got, "input": digest(self.stream)}


def all_frames():
    return [frame(k, (x, y, z), l, prev, r)
            for k, x, y, z, l, prev, r in product(
                range(6), *[(-1, 0, 1)]*3, (1, 6), range(3), (-1, 0, 1))]


def conformance(out=HOME, vectors=None):
    frames = all_frames()
    random.Random(261226).shuffle(frames)
    frames += [frame(2)]*260
    encoded = b"".join(frames)
    suite = Audit()
    for blob in models(out).values():
        p, n = Policy(blob), Native(blob)
        buf = bytearray()
        for raw in frames:
            buf.extend(record(p, p.step(raw)))
        suite.append(blob, encoded, buf, n)
        if vectors is not None:
            vectors.extend(struct.pack("<BHH", len(blob), n.k, len(frames)))
            vectors.extend(blob)
            vectors.extend(encoded)
            vectors.extend(buf)
    result = suite.finish()
    return {**result, "unique_frames": len(frames)-260, "aging": 260}


if __name__ == "__main__":
    print(json.dumps(conformance(), indent=2))
