"""Exact integration over two independent drift events and two receipt reversals."""
from concurrent.futures import ProcessPoolExecutor
from dataclasses import replace
from hashlib import sha256
import gzip
import math
from time import perf_counter

from .audit import expected
from .check import Audit, models
from .design import ARMS, FITS, HOME
from .io import digest, dumps, read, save
from .model import Policy
from .runtime import Native
from .score import evaluate
from .seal import review
from .world import layout

N = 512
ROOT_DIGEST = "7c049a0b1b4884e3412d950e9cbf309ba34fab0dc4fac850516d7aa734b510b8"
MODES = tuple(f"mask{i:02}" for i in range(16))
BANK = "sensitivity"
STAGE = "switchyard"
CONTROL = ("S3", "P4", "P6", "NOW", "LAST", "SUM", "LEAK", "CUE", "MUTE")


def base_layouts():
    base = [layout(BANK, STAGE, i) for i in range(N)]
    if digest(b"".join(x.uid+x.fingerprint() for x in base)) != ROOT_DIGEST:
        raise ValueError("sensitivity draw drift")
    return base


class Scenario:
    def __init__(self, base, mask):
        if base.family != STAGE or type(mask) is not int or not 0 <= mask < 16:
            raise ValueError("invalid reliability cell")
        drift = (0 if mask & 1 else 999, 0 if mask & 2 else 999, *base.drift[2:])
        self.mission = replace(base, drift=drift).project(4)
        self.mask = mask

    def run(self, policy, *, tape_out=None, before_choice=None, observe=None):
        mission, mask = self.mission, self.mask

        class Channel:
            def reset(self):
                policy.reset()
                self.t = 0

            def step(self, raw):
                t = self.t
                self.t += 1
                if t in (20, 21):
                    # Index the command, never the position in the delivery queue.
                    j = mission.keys.index(raw[0])
                    if j not in (0, 1):
                        raise ValueError("bad input receipt")
                    if mask & (4 << j):
                        raw = raw[:-1]+bytes(((-raw[-1]) & 255,))
                command = policy.step(raw)
                if tape_out is not None:
                    tape_out.extend(raw)
                if observe is not None:
                    observe(t, raw, command)
                return command

        return mission.run(Channel(), before_choice=before_choice)


def paths(out, mask):
    parent = out/"reliability"
    return parent/(MODES[mask]+".bin.gz"), parent/(MODES[mask]+".json")


def worker(mask, out, context):
    raw, audit = bytearray(), Audit()
    players = [(Policy(b), Native(b), b) for b in models(out).values()]
    for base in base_layouts():
        mission = Scenario(base, mask)
        hits = [expected(mission.mission, i) for i in range(16)]
        for player in players:
            row = evaluate(mission, *player, audit)
            if hits[row[0]] != row[1] or int((row[1] & 12) == 12 and row[1] & 3 != 0) != row[3]:
                raise ValueError("outcome mismatch")
            raw.extend(row)
    stats = audit.finish()
    receipt = {"mask": mask, "context": context, "scores": digest(raw), "traces": stats}
    data, meta = paths(out, mask)
    save(data, gzip.compress(raw, compresslevel=9, mtime=0))
    save(meta, receipt)
    return receipt


def context_digest():
    return digest(dumps({"main": digest((HOME/"freeze.json").read_bytes()), "roster": ROOT_DIGEST,
                         "plan": digest((HOME/"RELIABILITY.md").read_bytes()),
                         "implementation": digest((HOME.parents[0]/"lantern2/reliability.py").read_bytes())}))


def load(out, mask, ref=None):
    binary, meta = paths(out, mask)
    receipt = read(meta)
    n = N*len(FITS)*len(ARMS)
    with gzip.open(binary, "rb") as f:
        raw = f.read(n*4+1)
    if (receipt["context"] != context_digest() or receipt["mask"] != mask or
            len(raw) != n*4 or digest(raw) != receipt["scores"] or receipt["traces"]["steps"] != 40*n or
            receipt["traces"]["episodes"] != n or ref is not None and receipt != ref):
        raise ValueError("sensitivity receipt mismatch")
    return raw, receipt


def weight(mask, p, q):
    if not (0 <= p <= 1 and 0 <= q <= 1) or mask not in range(16):
        raise ValueError("invalid probability or mask")
    d, e = (mask & 3).bit_count(), (mask >> 2).bit_count()
    return p**d*(1-p)**(2-d)*q**e*(1-q)**(2-e)


def rates(table, p, q):
    return {arm: math.fsum(n*weight(mask, p, q) for mask, n in enumerate(totals))/(N*len(FITS))
            for arm, totals in table.items()}


def roots(x0, xhalf, x1):
    """All distinct real roots on [0,1]. None denotes identical curves."""
    a = 2*(x1+x0-2*xhalf)
    b = x1-x0-a
    if abs(a)+abs(b)+abs(x0) < 1e-12:
        return None
    if abs(a) < 1e-12:
        values = [] if abs(b) < 1e-12 else [-x0/b]
    else:
        disc = b*b-4*a*x0
        if disc < -1e-12:
            return []
        sqrt = math.sqrt(max(0., disc))
        values = [(-b+sqrt)/(2*a), (-b-sqrt)/(2*a)]
    return sorted({round(max(0., min(1., x)), 10) for x in values if -1e-12 <= x <= 1+1e-12})


def threshold(table, p, a="ECHO", b="MUTE"):
    data = [rates(table, p, q) for q in (0, .5, 1)]
    return roots(*(r[a]-r[b] for r in data))


def summarize(out=HOME):
    import numpy as np
    rows, receipts = [], {}
    for mask in range(16):
        raw, receipt = load(out, mask)
        receipts[MODES[mask]] = receipt
        rows.append(np.frombuffer(raw, dtype=np.uint8).reshape(N, len(FITS), len(ARMS), 4))
    x = np.stack(rows)
    if np.any((x[..., :2] & 3) != (x[0, ..., :2] & 3)):
        raise ValueError("change propagated backwards in time")
    for mask in range(16):
        for arm in CONTROL:
            j = ARMS.index(arm)
            if not np.array_equal(x[mask, :, :, j, :], x[mask & 3, :, :, j, :]):
                raise ValueError("control used receipt")
        if not np.array_equal(x[mask, :, :, ARMS.index("ECHO")],
                              x[mask ^ 12, :, :, ARMS.index("INVERT")]):
            raise ValueError("reversal symmetry failed")
    totals = {arm: x[..., j, 3].sum(axis=(1, 2)).tolist() for j, arm in enumerate(ARMS)}
    report = {"n": N*len(FITS), "layouts": N, "roster": ROOT_DIGEST, "by_mask": totals,
              "traces": receipts, "episodes": int(x.size//4), "steps": int(x.size*10),
              "crossings": {str(p): threshold(totals, p/100) for p in range(101)},
              "examples": {f"{p},{q}": rates(totals, p/100, q/100)
                           for p in (0, 21, 50, 70, 100) for q in (0, 10, 25, 50, 100)}}
    save(out/"reliability"/"map.json", report)
    return report


def run(out=HOME, workers=3, expected_map=None):
    if not 1 <= workers <= 4:
        raise ValueError("use 1 to 4 workers")
    review(out)
    start = perf_counter()
    context = context_digest()
    with ProcessPoolExecutor(max_workers=workers) as pool:
        running = []
        for mask in range(16):
            if paths(out, mask)[1].is_file():
                target = expected_map["traces"][MODES[mask]] if expected_map else None
                load(out, mask, target)
            else:
                running.append(pool.submit(worker, mask, out, context))
        for fn in running:
            r = fn.result()
            if expected_map and r != expected_map["traces"][MODES[r["mask"]]]:
                raise ValueError("unexpected new sensitivity result")
            print(f"Mask {r['mask']:02} matched {r['traces']['steps']:,} steps", flush=True)
    report = summarize(out)
    if expected_map and report != expected_map:
        raise ValueError("sensitivity table mismatch")
    print("Elapsed", round(perf_counter()-start, 2), "s")
    return report


if __name__ == "__main__":
    result = run()
    print("ECHO vs MUTE q roots at p = .21", result["crossings"]["21"])
