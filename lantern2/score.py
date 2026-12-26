"""Closed-loop public replay, paired interventions and deterministic score shards."""
from concurrent.futures import ProcessPoolExecutor
from dataclasses import dataclass
import gzip
import shutil
from time import perf_counter

import psutil

from .check import Audit, models
from .design import (ARMS, CONTROLS, DEV, FITS, HELD, HOME, HORIZON, LOADS, PANELS,
                     PROBE, ROOT, STRESS, TEST, VALID, VERSION)
from .io import digest, inventory, read, save
from .model import Policy, SLOTS, records
from .runtime import Native, record
from .world import DECISIONS, layout

BLOCK = 128
ROW = 4
MODES = ("mixed", *STRESS)


@dataclass(frozen=True, slots=True)
class Job:
    panel: str
    family: str
    mode: str
    start: int
    count: int

    @property
    def name(self):
        return f"{self.panel}-{self.family}-{self.mode}-{self.start:04d}"

    @property
    def episodes(self):
        return self.count*len(LOADS)*len(FITS)*len(ARMS)

    def paths(self, out):
        base = out/"evidence"/"shards"/self.name
        return base.with_suffix(".json"), base.with_suffix(".bin.gz")


def jobs(panel):
    if panel == "valid":
        return [Job(panel, f, "mixed", 0, VALID) for f in DEV]
    if panel == "stress":
        return [Job(panel, f, mode, 0, PROBE) for f in HELD for mode in MODES]
    if panel not in PANELS:
        raise ValueError("unknown panel")
    return [Job(panel, f, "mixed", i, min(BLOCK, TEST-i)) for i in range(0, TEST, BLOCK)
            for f in HELD]


def evaluate(mission, policy, native, blob, audit, deletion=None):
    """Emit choices, correctness, key presence, and flags (success, flip, deletion win)."""
    trace, tape = bytearray(), bytearray()
    present = 0
    alternate = None
    arm = policy.arm

    def before(j, key):
        nonlocal present, alternate
        state = policy.state()
        for slot, (tag, _, _, _) in enumerate(records(arm, state)):
            if tag == key+1:
                present |= 1 << j
                if deletion and j == 3:
                    offset = 3*slot
                    alternate = state[:offset]+bytes(3)+state[offset+3:]
                break

    def observe(tick, raw, action):
        trace.extend(record(policy, action))

    choices, hits, success = mission.run(policy, tape_out=tape,
                                         before_choice=before if arm in SLOTS else None,
                                         observe=observe)
    audit.append(blob, tape, trace, native)
    flags = int(success)
    if deletion:
        changed = 0
        if alternate is not None:
            f = bytes(tape[8*DECISIONS[3]:8*(DECISIONS[3]+1)])
            p, n, checks = deletion
            p.load(alternate)
            n.load(alternate)
            action = p.step(f)
            if record(p, action) != record(n, n.step(f)):
                raise ValueError("intervention mismatch")
            checks.snapshot(blob, alternate, f, record(p, action))
            changed = int(action != 1+(choices >> 3))
        flags |= changed << 1
        flags |= int(mission.success(hits ^ (changed << 3))) << 2
    return bytes((choices, hits, present, flags))


def worker(job, out, context):
    started = perf_counter()
    bundle = models(out)
    players = {key: (Policy(blob), Native(blob), blob) for key, blob in bundle.items()}
    interventions = Audit()
    clones = {fit: (Policy(bundle[fit, "P4"]), Native(bundle[fit, "P4"]), interventions)
              for fit in FITS}
    data, audit = bytearray(), Audit()
    for i in range(job.start, job.start+job.count):
        base = layout(job.panel, job.family, i)
        for load in LOADS:
            mission = base.project(load, job.mode)
            for fit in FITS:
                actions = {}
                for arm in ARMS:
                    deletion = clones[fit] if load == 4 and arm == "P4" else None
                    row = evaluate(mission, *players[fit, arm], audit, deletion)
                    actions[arm] = row[0]
                    data.extend(row)
                if ((load <= 3 and actions["S3"] != actions["P4"]) or
                        (load <= 4 and actions["P4"] != actions["P6"])):
                    raise ValueError("capacity identity failed")
    stats = audit.finish()
    if (stats["episodes"] != job.episodes or len(data) != job.episodes*ROW or
            stats["steps"] != job.episodes*HORIZON):
        raise ValueError("incomplete shard")
    receipt = {"job": job.name, "version": VERSION, "context": context, "scores": digest(data),
               "raw_bytes": len(data), "traces": stats, "interventions": interventions.finish()}
    meta, binary = job.paths(out)
    # The canonical hash covers decompressed bytes, independent of zlib's encoding.
    save(binary, gzip.compress(data, compresslevel=9, mtime=0))
    save(meta, receipt)
    rss = psutil.Process().memory_info()
    return receipt, round(perf_counter()-started, 3), getattr(rss, "peak_wset", rss.rss)


def load_shard(job, out, context=None):
    meta, binary = job.paths(out)
    receipt = read(meta)
    with gzip.open(binary, "rb") as stream:
        data = stream.read(job.episodes*ROW+1)
    if (receipt["version"] != VERSION or receipt["job"] != job.name or
            context is not None and receipt["context"] != context or
            receipt["traces"]["episodes"] != job.episodes or
            receipt["traces"]["steps"] != job.episodes*HORIZON or
            len(data) != job.episodes*ROW or receipt["raw_bytes"] != len(data) or
            digest(data) != receipt["scores"]):
        raise ValueError("shard integrity "+job.name)
    return data, receipt


def context_files(out):
    # Limit the lock to the experiment and dependencies, leaving room for analysis and UI.
    names = ("__init__", "design", "abi", "model", "world", "train", "io", "runtime",
             "check", "roster", "score", "seal")
    source = [ROOT/"lantern2"/(name+".py") for name in names]
    source += [HOME/"native"/p for p in ("engine.h", "engine.c", "portable.wasm", "verify.cjs", "build.py")]
    source += [HOME/"PROTOCOL.md", ROOT/"lantern"/"abi.py", ROOT/"lantern"/"model.py"]
    source += [ROOT/"models"/str(fit)/(arm+".bin") for fit in FITS for arm in ("C1", "B1", "B5")]
    weights = [out/"models"/str(fit)/name for fit in FITS
               for name in [*(a+".bin" for a in ARMS), "fit.json"]]
    return {"source": inventory(ROOT, source), "models": inventory(out, weights)}


def run(panels, out, context, workers=2, expected=None):
    if not 1 <= workers <= 4:
        raise ValueError("use 1 to 4 workers")
    if shutil.disk_usage(ROOT).free < 500_000_000:
        raise OSError("less than 500 MB free")
    started = perf_counter()
    schedule = [job for panel in panels for job in jobs(panel)]
    done, timings, peak = {}, {}, 0
    with ProcessPoolExecutor(max_workers=workers) as pool:
        pending = []
        for job in schedule:
            meta, binary = job.paths(out)
            if meta.is_file():
                _, receipt = load_shard(job, out, context)
                if expected is not None and receipt != expected[job.name]:
                    raise ValueError("stale receipt "+job.name)
                done[job.name] = receipt
            else:
                pending.append((job, pool.submit(worker, job, out, context)))
        for job, future in pending:
            receipt, elapsed, rss = future.result()
            if expected is not None and receipt != expected[job.name]:
                raise ValueError("replay mismatch "+job.name)
            peak = max(peak, rss)
            done[job.name], timings[job.name] = receipt, elapsed
            print(f"{len(done)}/{len(schedule)} {job.name} {elapsed:.2f}s "
                  f"parity {receipt['traces']['steps']:,} ticks", flush=True)
    return done, {"workers": workers, "wall_s": round(perf_counter()-started, 3),
                  "max_worker_bytes": peak, "new_shards_s": timings}


def select(out, context):
    totals = dict.fromkeys(ARMS, 0)
    for job in jobs("valid"):
        data, _ = load_shard(job, out, context)
        for j, arm in enumerate(ARMS):
            totals[arm] += sum(flags & 1 for flags in data[j*ROW+3::len(ARMS)*ROW])
    return {"wins": totals, "trials": VALID*len(DEV)*len(LOADS)*len(FITS),
            "selected": max(CONTROLS, key=totals.get)}
