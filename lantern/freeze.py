"""Bind exact controller, evaluator, protocol and roster files before scoring."""
from pathlib import Path
from .common import sha, read, dump, canonical, inventory, verify
from .baselines import SEEDS, ARMS
from .runtime import Native

MANIFEST=Path("manifests/freeze.json")


def review():
    lock=read(MANIFEST)
    verify(lock["files"])
    rows=read("manifests/sealed.json")
    if sha(canonical(rows["rows"]))!=lock["roster"]:
        raise ValueError("roster")
    return lock


def freeze():
    if MANIFEST.exists():
        return review()
    dev=read("results/development.json")
    paths=["PROTOCOL.md","RUNTIME.md","BENCHMARK.md","PRIOR_ART.md","manifests/sources.json",
           "manifests/development.json","manifests/sealed.json","results/development.json",
           "native/lantern.c","native/lantern.h","native/build.py","native/portable.wasm",
           "tools/check_traces.js"]
    paths.extend(Path("evaluator").glob("*.py"))
    paths.extend(p for p in Path("lantern").rglob("*.py") if p.name not in {"stats.py","report.py","diagnostics.py"})
    paths.extend(p for p in Path("models").rglob("*") if p.is_file())
    for seed in SEEDS:
        root=Path("models")/str(seed)
        verify(read(root/"checkpoint.json")["files"])
        for name in ARMS:
            if Native((root/(name+".bin")).read_bytes()).size_info()!={
                    k:dev["profiles"][name][k] for k in ("model","state","stack","io","constants","total")}:
                raise ValueError("footprint drift")
    lock=dict(round=1,blind="internal",fits=SEEDS,arms=ARMS,cap=6144,
              fit_commit="72fd5100655d8db73e3098cbe3a6b4e5344a760d",
              files=inventory(paths),primary=dev["primary"],clean=dev["clean"],power=dev["power"],
              roster=read("manifests/sealed.json")["root"])
    dump(MANIFEST,lock)
    print("frozen",sha(MANIFEST.read_bytes()))
    return review()


if __name__=="__main__":
    freeze()
