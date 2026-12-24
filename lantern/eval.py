"""Run paired episodes, check Python/C/WASM, retain append-only compressed shards."""
import argparse
from concurrent.futures import ProcessPoolExecutor
import gzip
import hashlib
import json
from pathlib import Path
import shutil
import struct
import subprocess
import tempfile
from time import perf_counter
import psutil
from .model import Policy
from .runtime import Native,library
from .common import sha,read,dump,canonical,write
from .baselines import SEEDS,ARMS
from .roster import episode
from .freeze import review,MANIFEST

SHARD=128


def bindings():
    return [(seed,name,(Path("models")/str(seed)/(name+".bin")).read_bytes())
            for seed in SEEDS for name in ARMS]


def packed(instances):
    return bytes([len(instances)])+b"".join(
        struct.pack("<H",len(blob))+blob for _,_,blob in instances)


def run_one(p,native,ep):
    # The only policy input is immutable bytes. Stack/state checked separately.
    p.reset()
    public=bytearray()
    expected=bytearray()
    while ep.frame is not None:
        f=ep.frame
        public.extend(f)
        a=p.step(f)
        expected.append(a)
        expected.extend(p.state())
        ep.step(a)
    public=bytes(public)
    if native.trace(public)!=expected:
        raise RuntimeError("C parity failed")
    steps=len(public)//8
    return [int(ep.success),ep.total_reward,steps,ep.failure],public+expected


def validate_wasm(path,records,steps):
    check=json.loads(subprocess.check_output(["node","tools/check_traces.js",str(path)]))
    if check!={"records":records,"steps":steps}:
        raise RuntimeError("incomplete WASM comparison")


def work(args):
    ix,rows,root,freeze_hash=args
    base=root/f"{ix:03}"
    receipt=base.with_suffix(".json")
    compressed=base.with_suffix(".jsonl.gz")
    if receipt.exists():
        saved=read(receipt)
        if (saved["freeze"]!=freeze_hash or saved["roster"]!=sha(canonical(rows))
                or sha(compressed.read_bytes())!=saved["gzip"]):
            raise ValueError("conflicting existing receipt")
        return ix,"verified",saved["steps"]
    start=perf_counter()
    policies=bindings()
    pairs=[(Policy(blob),Native(blob)) for _,_,blob in policies]
    steps=records=0
    data=bytearray()
    scratch=Path("scratch")
    scratch.mkdir(exist_ok=True)
    with tempfile.TemporaryDirectory(dir=scratch) as directory:
        path=Path(directory)/"trace.bin"
        with path.open("wb") as file:
            file.write(packed(policies))
            for row in rows:
                initial=episode(row)
                oracle=initial.clone()
                while oracle.frame is not None:
                    oracle.step(oracle.oracle)
                if not oracle.success:
                    raise ValueError("oracle failure")
                scores=[]
                path_hash=hashlib.sha256()
                for idx,(p,cpp) in enumerate(pairs):
                    outcome,trace=run_one(p,cpp,initial.clone())
                    message=bytes([idx,outcome[2]])+trace
                    file.write(message)
                    path_hash.update(message)
                    scores.append(outcome)
                    steps+=outcome[2]
                    records+=1
                data.extend(canonical([row[:4],scores,path_hash.hexdigest()])+b"\n")
        validate_wasm(path,records,steps)
        trace_hash=sha(path.read_bytes())
    zipped=gzip.compress(bytes(data),compresslevel=6,mtime=0)
    write(compressed,zipped)
    mem=psutil.Process().memory_info()
    duration=perf_counter()-start
    dump(receipt,dict(freeze=freeze_hash,roster=sha(canonical(rows)),shard=ix,
                      model_root=sha(packed(policies)),native=library()[1]["sha256"],
                      gzip=sha(zipped),raw=sha(data),trace=trace_hash,oracle_successes=len(rows),
                      n=records,steps=steps,equal=["python","c99","wasm"],seconds=duration,
                      peak_process_bytes=getattr(mem,"peak_wset",mem.rss)))
    return ix,round(duration,2),steps


def shards(root):
    rows=read("manifests/sealed.json")["rows"]
    digest=sha(MANIFEST.read_bytes())
    return [(i//SHARD,rows[i:i+SHARD],root,digest) for i in range(0,len(rows),SHARD)]


def stream(root):
    review()
    keys=[(s,a) for s in SEEDS for a in ARMS]
    for ix,rows,_,digest in shards(root):
        meta=read(root/f"{ix:03}.json")
        data=(root/f"{ix:03}.jsonl.gz").read_bytes()
        if (meta["freeze"]!=digest or meta["roster"]!=sha(canonical(rows)) or sha(data)!=meta["gzip"]
            or meta["model_root"]!=sha(packed(bindings()))):
            raise ValueError("receipt mismatch")
        raw=gzip.decompress(data)
        if sha(raw)!=meta["raw"]:
            raise ValueError("content mismatch")
        for row,line in zip(rows,raw.splitlines(),strict=True):
            info,scores,_=json.loads(line)
            if info!=row[:4]:
                raise ValueError("task identity")
            for (fit,arm),(ok,reward,steps,failure) in zip(keys,scores,strict=True):
                yield dict(panel=row[0],family=row[1],mode=row[2],seed=row[3],arm=arm,
                           fit=fit,success=ok,reward=reward,steps=steps,failure=failure)


def main():
    parser=argparse.ArgumentParser()
    parser.add_argument("--workers",type=int,default=3,choices=[1,2,3,4])
    parser.add_argument("--replay",action="store_true")
    args=parser.parse_args()
    review()
    root=Path("reproduction/shards" if args.replay else "results/shards")
    root.mkdir(exist_ok=True,parents=True)
    jobs=shards(root)
    start=perf_counter()
    if shutil.disk_usage(".").free<500_000_000:
        raise RuntimeError("insufficient scratch space")
    with ProcessPoolExecutor(max_workers=args.workers) as pool:
        for ix,duration,n in pool.map(work,jobs):
            print(f"{ix+1}/{len(jobs)} {duration} s, {n} ticks",flush=True)
            if args.replay:
                before=read(Path("results/shards")/f"{ix:03}.json")
                after=read(root/f"{ix:03}.json")
                for field in ("trace","raw","roster","model_root","steps","n"):
                    if before[field]!=after[field]:
                        raise ValueError(f"replay divergence in {ix} {field}")
    review()
    print("validated",len(jobs),"shards, elapsed",perf_counter()-start)


if __name__=="__main__":
    main()
