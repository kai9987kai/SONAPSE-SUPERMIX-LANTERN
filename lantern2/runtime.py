"""Checked native host and reference trace encoding for LNT2."""
import ctypes as ct
from functools import lru_cache
import math
import statistics
import struct
import subprocess as sp
import sys
from time import perf_counter_ns

from .design import ARMS, HOME
from .io import digest, read, verify

NATIVE = HOME/"native"
OUT = NATIVE/"build"
DIAG = struct.Struct("<iii")
CAP = 6144
# Conservative counts of 32-bit numeric algorithm constants. Format and indices are code.
CONSTANTS = ((2, 7, 15, 31, 255), (2, 7, 15, 31, 255), (2, 7, 15, 31),
             (), (), (7,), (2, 7), (3, 7), (2, 3, 7), (3, 7), (3, 7), (3, 7), (3, 7))


def record(policy, action):
    x, y = policy.prediction
    return bytes((action,)) + policy.state() + DIAG.pack(policy.score, int(64*x), int(64*y))


@lru_cache(maxsize=1)
def library():
    if not (OUT/"sizes.json").exists():
        sp.run([sys.executable, str(NATIVE/"build.py")], check=True)
    info = read(OUT/"sizes.json")
    verify(NATIVE, info["source"])
    path = OUT/info["library"]
    if digest(path.read_bytes()) != info["sha256"]:
        raise ValueError("stale native binary")
    lib = ct.CDLL(str(path))
    for name, n in (("state_size", 1), ("reset", 2), ("load", 3), ("step", 4), ("trace", 4)):
        fn = getattr(lib, name)
        fn.argtypes = [ct.c_void_p, ct.c_uint32]*n
        fn.restype = ct.c_int
    return lib, info


def size(b):
    if type(b) is not bytes or len(b) > 0xffffffff:
        raise ValueError("immutable byte string required")
    return len(b)


def check(x):
    if x < 0:
        raise ValueError("C99 rejected model, state or frame")
    return x


class Native:
    def __init__(self, blob):
        self.lib, self.info = library()
        self.k = check(self.lib.state_size(blob, size(blob)))
        self.state_buffer = (ct.c_uint8*self.k)()
        self.args = (blob, len(blob), self.state_buffer, self.k)
        self.diag = (ct.c_uint8*12)()
        self.arm = ARMS[blob[4]]
        if self.footprint()["total"] > CAP:
            raise ValueError("native data budget")
        self.reset()

    def footprint(self):
        i = self.args[0][4]
        parts = dict(model=self.args[1], state=self.k, stack=self.info["stack"][i],
                     constants=self.info["tables"]+4*len(CONSTANTS[i]), io=8+1+12)
        return dict(**parts, total=sum(parts.values()))

    def reset(self):
        check(self.lib.reset(*self.args))
        self.diag[:] = bytes(12)

    def state(self):
        return bytes(self.state_buffer)

    def load(self, raw):
        check(self.lib.load(*self.args, raw, size(raw)))
        self.diag[:] = bytes(12)

    def step(self, raw):
        return check(self.lib.step(*self.args, raw, size(raw), self.diag, 12))

    @property
    def score(self):
        return DIAG.unpack(self.diag)[0]

    @property
    def prediction(self):
        _, x, y = DIAG.unpack(self.diag)
        return x/64, y/64

    def _batch(self, frames):
        n = size(frames)
        out = n//8*(13+self.k)
        if n % 8 or out > 0xffffffff:
            raise ValueError("trace length")
        return (*self.args, frames, n, (ct.c_uint8*out)(), out)

    def trace(self, frames):
        args = self._batch(frames)
        check(self.lib.trace(*args))
        data = bytes(args[-2])
        self.diag[:] = data[-12:] if data else bytes(12)
        return data

    def timing(self, frames, repeats=100):
        args = self._batch(frames)
        steps = len(frames)//8
        if not steps or repeats < 1:
            raise ValueError("empty benchmark")
        run = self.lib.trace
        for _ in range(12):
            check(run(*args))
        ns = []
        for _ in range(repeats):
            start = perf_counter_ns()
            check(run(*args))
            ns.append((perf_counter_ns()-start)/steps)
        self.diag[:] = bytes(args[-2])[-12:]
        return {"median_ns": round(statistics.median(ns), 2),
                "p95_ns": round(sorted(ns)[math.ceil(.95*repeats)-1], 2)}
