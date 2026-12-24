"""One-shot verification or independent internal rerun from the project root."""
import argparse
import gzip
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
from time import perf_counter

os.environ["OPENBLAS_NUM_THREADS"]="1"
os.environ["OMP_NUM_THREADS"]="1"
os.chdir(Path(__file__).resolve().parent)

from lantern.common import read, sha, verify, canonical
from lantern.eval import bindings, packed, run_one, stream, validate_wasm
from lantern.freeze import review
from lantern.model import Policy
from lantern.runtime import Native,library
from lantern.roster import episode, records


def hashes():
    if Path("SHA256SUMS").exists():
        files={}
        for row in Path("SHA256SUMS").read_text(encoding="utf-8").splitlines():
            digest,name=row.split("  ",1)
            files[name]=digest
        verify(files)
        print("bundle SHA-256",len(files),"files")
    review()


def run(*args):
    subprocess.run(args,check=True)


def smoke():
    hashes()
    # One full mission for each mechanism + two distinct stresses, across all fits and arms.
    seen=set()
    tasks=[]
    for r in read("manifests/sealed.json")["rows"]:
        if r[1] not in seen or (r[2] in ("burst","x4") and r[2] not in seen):
            tasks.append(r)
            seen.update((r[1],r[2]))
    policies=bindings()
    pairs=[(Policy(blob),Native(blob)) for _,_,blob in policies]
    n=steps=0
    with tempfile.TemporaryDirectory() as tmp:
        path=Path(tmp)/"smoke.bin"
        with path.open("wb") as f:
            f.write(packed(policies))
            for row in tasks:
                ep=episode(row)
                for j,(p,native) in enumerate(pairs):
                    score,trace=run_one(p,native,ep.clone())
                    f.write(bytes([j,score[2]])+trace)
                    n+=1
                    steps+=score[2]
        validate_wasm(path,n,steps)
        print("smoke",n,"runs",steps,"ticks, three runtimes",sha(path.read_bytes()))
    run("node","web/verify.cjs")
    # Link every sealed score and trace digest to the preserved roster.
    totals={}
    for r in stream(Path("results/shards")):
        if r["panel"]=="stress":
            continue
        sub=totals.setdefault(r["panel"],{})
        sub[r["arm"]]=sub.get(r["arm"],0)+r["success"]
    for panel,p in read("results/summary.json")["panels"].items():
        if totals[panel]!=p["successes"]:
            raise ValueError("published count mismatch")
    print("all published primary, confirmation and clean counts match")


def analyze():
    from lantern.stats import analyze as compute
    root=Path("reproduction")
    compute(stream(root/"shards"),root)
    for name in ("summary.json","table.csv","frontier.csv","failures.csv"):
        if (root/name).read_bytes()!=(Path("results")/name).read_bytes():
            raise ValueError("statistical replay mismatch "+name)
    run(sys.executable,"-m","lantern.diagnostics","--replay")
    print("all tables and interventions matched")


def case(key):
    item=read("results/diagnostics.json")["examples"][key]
    ep=episode(item["row"])
    from lantern.diagnostics import simulate
    for arm in ("C1","B5"):
        record=simulate(ep.clone(),Policy(Path(f"models/113/{arm}.bin").read_bytes()))
        if canonical(record)!=canonical(item[arm]):
            raise ValueError("example mismatch")
        print(arm,record["failure"] or "success","(tick, chosen, oracle)",record["turns"])
        for i,(frame,a,state) in enumerate(record["trace"]):
            print(f"  {i:2d}  frame {frame}  action {a}  state {state}")


def full(workers):
    smoke()
    rows,rejected=records(test=True)
    orig=[read("manifests/"+name+".json") for name in ("development","sealed")]
    for name,value in (("rows",rows),("rejected",rejected)):
        if value!=orig[0][name]+orig[1][name]:
            raise ValueError("roster replay mismatch")
    run(sys.executable,"-m","lantern.train","--fresh")
    run(sys.executable,"-m","lantern.eval","--replay","--workers",str(workers))
    analyze()


if __name__=="__main__":
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument("mode",nargs="?",choices=["smoke","full","case","stats","hashes"],default="smoke")
    ap.add_argument("--workers",default=3,type=int,choices=(1,2,3,4))
    ap.add_argument("--example",default="resource/loss",
                    choices=("resource/loss","resource/rescue","async/loss","async/rescue"))
    args=ap.parse_args()
    start=perf_counter()
    if args.mode=="case":
        hashes()
        case(args.example)
    elif args.mode=="full":
        full(args.workers)
    else:
        {"smoke":smoke,"stats":analyze,"hashes":hashes}[args.mode]()
    print(f"{args.mode} passed in {perf_counter()-start:.2f} s")
