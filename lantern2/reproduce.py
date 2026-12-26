"""Verify or regenerate the v2 archive without replacing the recorded evidence."""
import os
os.environ["OPENBLAS_NUM_THREADS"] = "1"
os.environ["OMP_NUM_THREADS"] = "1"

import shutil
import subprocess
from time import perf_counter

from . import reliability
from .analysis import analyze
from .audit import audit
from .check import conformance
from .design import HOME, ROOT
from .io import digest, dumps, read, save
from .roster import roster
from .runtime import library
from .score import context_files, jobs, load_shard, select
from .seal import evaluate_all, review, validate
from .sensitivity_stats import compute
from .train import train
from .web import WEB, render


def compare(value, path):
    expected = (HOME/path).read_bytes()
    raw = value if isinstance(value, bytes) else dumps(value)
    if raw != expected:
        raise ValueError(f"artifact mismatch {path}: {digest(raw)} vs {digest(expected)}")


def integrity():
    """Check packaged files when present plus the experiment's immutable inventories."""
    manifest = ROOT/"SHA256SUMS"
    if manifest.is_file():
        for line in manifest.read_text("utf8").splitlines():
            target, name = line.split("  ", 1)
            p = (ROOT/name).resolve()
            if not p.is_relative_to(ROOT) or digest(p.read_bytes()) != target:
                raise ValueError("package mismatch "+name)
    lock = review()
    verify = read(HOME/"evidence/receipts.json")
    from .design import PANELS
    for panel in ("valid", *PANELS, "stress"):
        for job in jobs(panel):
            _, receipt = load_shard(job, HOME, lock["context"])
            refs = lock["validation"] if panel == "valid" else verify
            if receipt != refs[job.name]:
                raise ValueError("score receipt mismatch "+job.name)
    if select(HOME, lock["context"]) != lock["selection"]:
        raise ValueError("validation result drift")
    experiment = read(HOME/"reliability/map.json")
    for mask, mode in enumerate(reliability.MODES):
        reliability.load(HOME, mask, experiment["traces"][mode])
    if digest((ROOT/"web/index.html").read_bytes()) != "e719c84c925fdd89564fc82fd5b9bdb27432281564ae63ab9f5cb1e6688e7643":
        raise ValueError("classic lab changed")
    print("Verified the main freeze, 66 score shards and original lab.", flush=True)
    return lock


def smoke():
    lock = integrity()
    if conformance() != lock["conformance"]:
        raise ValueError("conformance failure")
    print("Python / C99 / WASM public frames", lock["conformance"]["steps"], flush=True)
    compare(render(), "web/index.html")
    subprocess.run(["node", str(WEB/"verify.cjs")], check=True, cwd=ROOT)


def full(workers=3, destination=None):
    start = perf_counter()
    out = (destination or ROOT/"reproduction"/"v2").resolve()
    if (out == ROOT or out == HOME or out.is_relative_to(HOME) or ROOT.is_relative_to(out)):
        raise ValueError("choose a separate output directory")
    if shutil.disk_usage(ROOT).free < 500_000_000:
        raise OSError("at least 500 MB free required")
    lock = integrity()
    library()
    print("Replay output", out, flush=True)
    plan = roster()
    compare(plan, "roster.json")
    save(out/"roster.json", plan)
    train(out)
    files = {**context_files(out), "roster": digest(dumps(plan))}
    for k, v in files.items():
        if lock[k] != v:
            raise ValueError("pre-test replay drift in "+k)
    check, valid_timing = validate(out, workers, files, lock)
    for key in check:
        if key != "footprints" and check[key] != lock[key]:
            raise ValueError("validation mismatch "+key)
    if check["footprints"] != lock["footprints"]:
        print("Different compiler footprint. Replayed within the cap.", flush=True)
    receipts = read(HOME/"evidence/receipts.json")
    generated, timing = evaluate_all(out, workers, receipts)
    compare(generated, "evidence/receipts.json")
    save(out/"evidence/receipts.json", generated)
    result = analyze(out)
    compare(result, "evidence/summary.json")
    compare((out/"evidence/table.csv").read_bytes(), "evidence/table.csv")
    compare(audit(out), "evidence/audit.json")
    print("All outcomes, intervals, audits and interventions matched.", flush=True)
    risk = reliability.run(out, workers, read(HOME/"reliability/map.json"))
    compare(risk, "reliability/map.json")
    compare(compute(out), "reliability/uncertainty.json")
    compare(render(), "web/index.html")
    print("Replaying every browser scenario using the embedded model and exact draws.", flush=True)
    subprocess.run(["node", str(WEB/"verify.cjs"), "--full"], cwd=ROOT, check=True)
    stats = {"seconds": round(perf_counter()-start, 2), "workers": workers,
             "validation_fresh": len(valid_timing["new_shards_s"]),
             "test_fresh": len(timing["new_shards_s"]), "worker_max_bytes": timing["max_worker_bytes"],
             "episodes": result["parity"]["episodes"]+risk["episodes"],
             "steps": result["parity"]["steps"]+risk["steps"],
             "output_bytes": sum(p.stat().st_size for p in out.rglob("*") if p.is_file())}
    print("Matched the complete LANTERN 2 release.", stats, flush=True)
    return stats
