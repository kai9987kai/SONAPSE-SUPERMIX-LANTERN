"""Pre-freeze calibration, footprint, validation and paired power check."""
from collections import defaultdict
import math
from pathlib import Path
from statistics import NormalDist
from time import perf_counter
from .baselines import ARMS,SEEDS,STRONG
from .model import Policy, signed
from .runtime import Native,library
from .roster import episode
from .train import teacher_path,targets,FloatSlots
from .common import read, dump, verify
import numpy as np


def outcome(ep,p):
    p.reset()
    trace=bytearray()
    while ep.frame is not None:
        f=ep.frame
        a=p.step(f)
        trace.append(a)
        ep.step(a)
    return int(ep.success),bytes(trace)


def forecasts(blob,p,frames,commands):
    """Condition each predictor on B2's actual issued command, holding history fixed."""
    p.reset()
    w=list(map(signed,blob[12:]))
    t=blob[4]
    error=np.zeros(2)
    for f,u,truth in zip(frames,commands,targets(frames)):
        act=p.step(f)
        delta=u-(2*act-3 if act else 0)
        pred=list(p.prediction)
        if delta:
            if t>=7:
                pred[0]+=delta*w[-w[0]-3]/32
                pred[1]+=delta*w[-1]/32
            else:
                b=p.state()
                if t==6:
                    m=next((signed(b[i+1]) for i in (0,4,8) if b[i]==f[0]+1),0)
                elif t==5:
                    m=signed(b[f[0]])
                else:
                    m=0
                for i in range(2):
                    j=32+i*18
                    pred[i]+=delta*(w[j]+w[j+1]*m)/64
        error+=(np.array(pred)-truth)**2
    return error


def calibrate():
    start=perf_counter()
    rows=[r for r in read("manifests/development.json")["rows"] if r[0]=="valid"]
    cases=[episode(r) for r in rows]
    teacher=[teacher_path(e.clone()) for e in cases]
    bench=b"".join(f for frames,_ in teacher[:32] for f in frames)
    results={}
    profiles={}
    predictions=defaultdict(lambda:np.zeros(2))
    per_mode={}
    for seed in SEEDS:
        root=Path("models")/str(seed)
        verify(read(root/"checkpoint.json")["files"])
        scores={}
        trace_lists={}
        for name in [*ARMS,"float"]:
            if name=="float":
                p=FloatSlots(read(root/"float.json"))
            else:
                blob=(root/(name+".bin")).read_bytes()
                p=Native(blob)
                if seed==SEEDS[0]:
                    profiles[name]=dict(**p.size_info(),**p.timing(bench,100))
                if name in ["B1","B3","B4","B4p","B5","C0","C1","nopred"]:
                    for frames,commands in teacher:
                        predictions[name]+=forecasts(blob,p,frames,commands)
                # Independent integer validation on every validation trajectory
                # for C1. Check all other arms on common vectors before freeze.
                ref=Policy(blob)
                for frames,_ in teacher[:12]:
                    ref.reset()
                    expected=b''.join(bytes([ref.step(f)])+ref.state() for f in frames)
                    assert p.trace(b''.join(frames))==expected
            runs=[outcome(e.clone(),p) for e in cases]
            scores[name]=np.array([v for v,_ in runs])
            trace_lists[name]=[v for _,v in runs]
            if name=="C1":
                assert trace_lists[name]==[outcome(e.clone(),ref)[1] for e in cases]
        results[seed]=scores
        per_mode[seed]={}
        for mode in ("mixed","clean","partial"):
            idx=[i for i,r in enumerate(rows) if r[2]==mode]
            per_mode[seed][mode]={k:int(v[idx].sum()) for k,v in scores.items()}
            per_mode[seed][mode]["action_trace_disagreements"]=sum(
                trace_lists["float"][i]!=trace_lists["C1"][i] for i in idx)
        print(seed,per_mode[seed]["mixed"],flush=True)
    sums={mode:{k:sum(per_mode[s][mode][k] for s in SEEDS) for k in per_mode[SEEDS[0]][mode]}
          for mode in ("mixed","clean","partial")}
    primary=max(STRONG,key=lambda a:sums["mixed"][a])
    clean=max(STRONG,key=lambda a:sums["clean"][a])
    idx=[i for i,r in enumerate(rows) if r[2]=="mixed"]
    discord=float(np.mean([abs(v["C1"][idx]-v[primary][idx]) for v in results.values()]))
    z=NormalDist().inv_cdf
    nfactor=(z(1-.05/7)+z(.8))**2/.05**2
    power=dict(q=discord,required=math.ceil(nfactor*discord),worst=math.ceil(nfactor),
               underpowered=nfactor*discord>1024)
    n=sum(len(fs)-1 for fs,_ in teacher)*len(SEEDS)
    forecast={k:(v/n).tolist() for k,v in predictions.items()}
    result=dict(primary=primary,clean=clean,per_fit=per_mode,successes=sums,
                runs_per_mode=len(idx)*len(SEEDS),power=power,mse=forecast,
                mse_n=n,profiles=profiles,build=library()[1],elapsed=perf_counter()-start)
    dump("results/development.json",result)
    print(primary,clean,power,sums,flush=True)


if __name__=="__main__":
    calibrate()
