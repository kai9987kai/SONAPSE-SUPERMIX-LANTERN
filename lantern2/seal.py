"""Create a once-only internal pre-test lock. Validation runs before any held score."""
import argparse
import json

from .check import conformance, models
from .design import FITS, HOME, PANELS, ROOT, VERSION
from .io import digest, dumps, read, save, verify
from .roster import roster
from .runtime import Native
from .score import context_files, jobs, load_shard, run, select


def review(out=HOME, *, regenerate=False):
    lock = read(HOME/"freeze.json")
    if lock["version"] != VERSION:
        raise ValueError("wrong experiment")
    verify(ROOT, lock["source"])
    verify(out, lock["models"])
    if digest(dumps(read(HOME/"roster.json"))) != lock["roster"]:
        raise ValueError("roster mismatch")
    if regenerate and digest(dumps(roster())) != lock["roster"]:
        raise ValueError("draw drift")
    if lock["context"] != digest(dumps({k: lock[k] for k in ("source", "models", "roster")})):
        raise ValueError("context mismatch")
    return lock


def validate(out, workers, files, reference=None):
    context = digest(dumps(files))
    parity = conformance(out)
    receipts, timing = run(("valid",), out, context, workers,
                           reference["validation"] if reference else None)
    result = select(out, context)
    footprints = {a: Native(b).footprint() for (fit, a), b in models(out).items() if fit == FITS[0]}
    print(json.dumps(result), flush=True)
    return {**files, "version": VERSION, "context": context, "validation": receipts,
            "selection": result, "conformance": parity, "footprints": footprints}, timing


def freeze(workers):
    if (HOME/"freeze.json").is_file():
        return review(regenerate=True)
    if any(path.exists() for panel in (*PANELS, "stress") for j in jobs(panel) for path in j.paths(HOME)):
        raise ValueError("a held run already exists")
    plan = roster()
    print("unique latent layouts", plan["unique_full_draws"], flush=True)
    files = {**context_files(HOME), "roster": digest(dumps(plan))}
    lock, timing = validate(HOME, workers, files)
    verify(ROOT, files["source"])
    verify(HOME, files["models"])
    save(HOME/"roster.json", plan)
    save(HOME/"evidence"/"validation-time.json", timing)
    save(HOME/"freeze.json", lock)
    return review()


def evaluate_all(out, workers, reference=None):
    lock = review(out, regenerate=True)
    for job in jobs("valid"):
        if load_shard(job, out, lock["context"])[1] != lock["validation"][job.name]:
            raise ValueError("validation receipt mismatch")
    if select(out, lock["context"]) != lock["selection"]:
        raise ValueError("validation selection mismatch")
    receipts, timing = run((*PANELS, "stress"), out, lock["context"], workers, reference)
    review(out)
    return receipts, timing


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--workers", type=int, default=2)
    parser.add_argument("--score", action="store_true")
    args = parser.parse_args()
    if args.score:
        evidence = HOME/"evidence"
        ref = read(evidence/"receipts.json") if (evidence/"receipts.json").exists() else None
        results, timing = evaluate_all(HOME, args.workers, ref)
        save(evidence/"receipts.json", results)
        if timing["new_shards_s"]:
            save(evidence/"evaluation-time.json", timing)
    else:
        print("frozen", digest(dumps(freeze(args.workers))))
