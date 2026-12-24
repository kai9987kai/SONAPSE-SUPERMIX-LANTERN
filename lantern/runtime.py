"""Thin ctypes host for the independent C99 implementation."""
from functools import lru_cache
from hashlib import sha256
from pathlib import Path
from time import perf_counter_ns
import ctypes as ct
import json
import math
import statistics
import subprocess
import sys

SOURCE = Path(__file__).resolve().parents[1] / "native"
BUILD = SOURCE / "build"
CAP = 6144

# Immediate 32-bit coefficients counted in addition to any object data.
# Structural indices and CRC are common format code. See NATIVE.md.
COEFFICIENTS = ((13, 17, 5), (), (), (), (7,), (2, 7),
                (2, 7, 15, 31, 255, 7331, 13, 17, 5), (16, 32), (16, 32, 8))


@lru_cache(maxsize=1)
def library():
    path = BUILD / "sizes.json"
    if not path.is_file():
        subprocess.run([sys.executable, str(SOURCE / "build.py")], check=True)
    info = json.loads(path.read_text(encoding="utf8"))
    dll = BUILD / info["library"]
    for file, expected in [(dll, info["sha256"])] + [
            (SOURCE/name, h) for name, h in info["source"].items()]:
        if not file.is_file() or sha256(file.read_bytes()).hexdigest() != expected:
            raise RuntimeError(f"Stale build for {file.name}. Run python native/build.py --wasm")
    lib = ct.CDLL(str(dll))
    pair = [ct.c_void_p, ct.c_uint32]
    for name, count in dict(model_size=1, state_size=1, reset=2, step=3, advance=3,
                            save=3, load=3, trace=4).items():
        func = getattr(lib, name)
        func.argtypes = pair * count + ([ct.c_void_p] if name == "advance" else [])
        func.restype = ct.c_int
    return lib, info


def checked(result):
    if result < 0:
        raise ValueError("invalid C99 model, state or frame")
    return result


def byte_count(buf):
    if type(buf) is not bytes or len(buf) > 0xffffffff:
        raise ValueError("expected an immutable, uint32-sized byte string")
    return len(buf)


class Native:
    def __init__(self, blob):
        self.lib, self.info = library()
        n = byte_count(blob)
        self.n = checked(self.lib.model_size(blob, n))
        self.k = checked(self.lib.state_size(blob, n))
        self.kind = blob[4]
        if self.size_info()["total"] > CAP:
            raise ValueError("deployment cap exceeded")
        self._state = (ct.c_uint8 * self.k)()
        self._args = (blob, n, self._state, self.k)
        self._diag = (ct.c_int32 * 2)()
        self.reset()

    def size_info(self):
        record = dict(model=self.n, state=self.k, stack=self.info["stack"][self.kind],
                      constants=4*len(COEFFICIENTS[self.kind])+self.info["tables"],
                      io=8+1+8)
        record["total"] = sum(record.values())
        return record

    def reset(self):
        checked(self.lib.reset(*self._args))
        self._diag[0] = self._diag[1] = 0

    def state(self):
        return bytes(self._state)

    def save(self):
        raw = (ct.c_uint8 * self.k)()
        checked(self.lib.save(*self._args, raw, self.k))
        return bytes(raw)

    def load(self, snapshot):
        checked(self.lib.load(*self._args, snapshot, byte_count(snapshot)))
        self._diag[0] = self._diag[1] = 0

    def step(self, frame):
        return checked(self.lib.advance(*self._args, frame, byte_count(frame), self._diag))

    @property
    def prediction(self):
        scale = 512 if self.kind >= 7 else 64
        return tuple(x / scale for x in self._diag)

    def _trace_args(self, frames):
        n = byte_count(frames)
        length = n//8 * (self.k+1)
        if n%8 or length > 0xffffffff:
            raise ValueError("invalid trace length")
        return (*self._args, frames, n, (ct.c_uint8 * length)(), length)

    def trace(self, frames):
        """Reset and replay concatenated frames. Returns (action | state) records."""
        args = self._trace_args(frames)
        checked(self.lib.trace(*args))
        self._diag[0] = self._diag[1] = 0
        return bytes(args[-2])

    def timing(self, frames, repeats=30):
        """Median and p95 of amortized ns per step, including batched validation,
        reset, snapshots and one ctypes call per batch, excluding buffer allocation."""
        args = self._trace_args(frames)
        n = len(frames)//8
        if not n or repeats < 1:
            raise ValueError("empty timing panel")
        times = []
        run = self.lib.trace
        for i in range(repeats+3):
            start = perf_counter_ns()
            result = run(*args)
            elapsed = perf_counter_ns() - start
            checked(result)
            if i >= 3:
                times.append(elapsed/n)
        self._diag[0] = self._diag[1] = 0
        return dict(median_ns=statistics.median(times),
                    p95_ns=sorted(times)[math.ceil(.95*repeats)-1],
                    samples=repeats, batch_steps=n)
