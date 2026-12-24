"""CPU-only, deterministic per-fit checkpoints. No evaluator or hidden supervision."""
import os
os.environ["OPENBLAS_NUM_THREADS"]="1"
os.environ["OMP_NUM_THREADS"]="1"
from pathlib import Path
from time import perf_counter
import sys
import numpy as np
import psutil
from .baselines import SEEDS, ARMS, SLOT_FLAGS
from .abi import decode
from .model import Policy, pack, sign, recurrent_input
from .common import read, write, dump, verify, inventory, sha, canonical
from .roster import episode


def teacher_path(ep):
    p=Policy(pack(3))
    frames=[]
    commands=[]
    while ep.frame is not None:
        frames.append(ep.frame)
        a=p.step(ep.frame)
        commands.append(2*a-3 if a else 0)
        ep.step(a)
    return frames,commands


def targets(frames):
    y=[]
    for f in frames[1:]:
        _,x,b,z,_,_,_,r=decode(f)
        y.append((sign(x+b+z),r))
    return y


def fit(x,y):
    x=np.asarray(x,dtype=np.float64)
    return np.linalg.solve(x.T@x+np.eye(x.shape[1]),x.T@np.asarray(y))


def priority(paths):
    # Counterfactual proxy versus predicting zero. Labels are from PUBLIC futures only.
    design=[]
    truth=[]
    for frames,commands in paths:
        e=[0]*4
        last={}
        for f,u in zip(frames,commands):
            k,x,y,z,mask,_,_,_=decode(f)
            v=x+y+z
            if (u or v) and k in last:
                index,s=last.pop(k)
                truth[index]=10+(15 if u else 8)*s*(u or sign(v))
            if v:
                last[k]=len(design),sign(v)
                clash=int(e[k]*v<0)
                design.append([1,mask.bit_count(),abs(v),clash,abs(v-e[k]),int(bool(u))])
                truth.append(0)
                e[k]=max(-7,min(7,(0 if clash else e[k])+v))
    return fit(design,truth)


def quantized(w,scale):
    return np.clip(np.rint(np.asarray(w)*scale),-127,127).astype(np.int8).tobytes()


class FloatSlots(Policy):
    """Float head and priority over the same discrete evidence and eviction rule."""
    def __init__(self,coeff):
        super().__init__(pack(6,bytes(58)))
        self.w=tuple(coeff)

    def reset(self):
        super().reset()
        self.mem=list(self.mem)


def linear(kind,flag,paths,priority_weights):
    weights=priority_weights if kind==6 and flag not in (1,4,5,7) else np.zeros(6)
    p=FloatSlots([0]*52+list(weights)) if kind==6 and flag==0 else Policy(
        pack(kind,bytes(52)+(quantized(weights,1) if kind==6 else b""),flag))
    decisions,labels,features,forecast=[],[],[],[]
    for frames,commands in paths:
        p.reset()
        forecast.extend(targets(frames))
        for i,(f,u) in enumerate(zip(frames,commands)):
            p.step(f)
            row=p.features
            if u:
                decisions.append(row)
                labels.append(u)
            if i+1<len(frames):
                features.append(row+(u,row[10]*u))
    policy=fit(decisions,labels)
    pred=fit(features,forecast).T.flatten() if flag!=7 else np.zeros(36)
    coeff=np.concatenate([policy,pred])
    model=pack(kind,quantized(coeff,64)+(quantized(weights,1) if kind==6 else b""),flag)
    return model,np.concatenate([coeff,weights]).tolist()


def scrambled(paths,rng):
    """Associate a different episode's cue values with the original decisions."""
    from .abi import frame
    result=[]
    for (frames,actions),j in zip(paths,rng.permutation(len(paths))):
        inputs=[]
        for f,g in zip(frames,paths[j][0]):
            k,_,_,_,_,l,p,r=decode(f)
            votes=decode(g)[1:4] if l==1 else decode(f)[1:4]
            inputs.append(frame(k,votes,l,p,r))
        result.append((inputs,actions))
    return result


def recurrence(paths,seed,arm):
    """BPTT through hard tanh, Adam, straight-through ternary projection."""
    h=24 if arm=="B3" else 8
    rng=np.random.default_rng(seed)
    x=np.asarray([[recurrent_input(f) for f in fs] for fs,_ in paths],float)
    u=np.asarray([a for _,a in paths],float)
    y=np.asarray([targets(fs) for fs,_ in paths],float)
    w=rng.normal(0,.18,(h,h+15))
    w[:,14:14+h]=np.eye(h)*.74+rng.normal(0,.06,(h,h))
    out=rng.normal(0,.12,(h+1,))
    pred=rng.normal(0,.1,(2,h+2))
    params=[w,out,pred]
    first=[np.zeros_like(p) for p in params]
    second=[np.zeros_like(p) for p in params]
    step=0
    losses=[]
    for epoch in range(24):
        loss=np.zeros(2)
        for batch in rng.permutation(len(paths)).reshape(-1,64):
            step+=1
            hidden=np.zeros((64,h))
            seq=[]
            gw,go,gp=[np.zeros_like(p) for p in params]
            for t in range(x.shape[1]):
                inp=np.column_stack([x[batch,t],hidden,np.ones(64)])
                act=inp@w.T
                hidden=np.clip(act,-1,1)
                if h==8:
                    hidden=np.sign(hidden)*(np.abs(hidden)>=.5)
                z=np.column_stack([hidden,np.ones(64)])
                label=u[batch,t]
                err=(z@out-label)*np.abs(label)
                loss[0]+=err@err
                if arm=="B4p" and epoch<6:
                    err*=0
                go+=err@z
                grad=err[:,None]*out[:h]
                if t+1<x.shape[1]:
                    aux=np.column_stack([z,label])
                    de=aux@pred.T-y[batch,t]
                    loss[1]+=np.sum(de**2)
                    gp+=.1*de.T@aux
                    grad+=.1*de@pred[:,:h]
                seq.append((inp,act,grad))
            back=0
            for inp,act,grad in reversed(seq):
                delta=(grad+back)*(np.abs(act)<1)
                gw+=delta.T@inp
                back=delta@w[:,14:14+h]
            for j,(a,g) in enumerate(zip(params,[gw,go,gp])):
                g=np.clip(g/64,-2,2)
                first[j]=.9*first[j]+.1*g
                second[j]=.999*second[j]+.001*g*g
                a-=.01*(first[j]/(1-.9**step))/(np.sqrt(second[j]/(1-.999**step))+1e-8)
        losses.append((loss/len(paths)).tolist())
    return pack(7 if h==24 else 8,bytes([h])+b''.join(quantized(p,32) for p in params)),losses


def train(seed,base):
    start=perf_counter()
    rows=[r for r in read("manifests/development.json")["rows"] if r[0]==f"train{seed}"]
    if len(rows)!=512:
        raise ValueError("training split")
    paths=[teacher_path(episode(r)) for r in rows]
    majority=1 if sum(sum(u) for _,u in paths)>=0 else -1
    models=dict(B0=pack(0,seed.to_bytes(4,"little")),B0m=pack(1,bytes([majority&255])),
                B2=pack(3),B6=pack(4))
    weights=priority(paths)
    for name,kind in (("B1",2),("B5",5)):
        models[name],_=linear(kind,0,paths,weights)
    for name,flag in SLOT_FLAGS.items():
        data=scrambled(paths,np.random.default_rng(seed)) if name=="shuffle" else paths
        models[name],coeff=linear(6,flag,data,priority(data) if name=="shuffle" else weights)
        if name=="C1":
            dump(base/"float.json",coeff)
    losses={}
    for name in ("B3","B4","B4p"):
        models[name],losses[name]=recurrence(paths,seed,name)
    assert set(models)==set(ARMS)
    for name,blob in models.items():
        Policy(blob)
        write(base/(name+".bin"),blob)
    mem=psutil.Process().memory_info()
    receipt=dict(seed=seed,n=len(rows),split=sha(canonical(rows)),priority=weights.tolist(),
                 elapsed=perf_counter()-start,peak_rss=getattr(mem,"peak_wset",mem.rss),
                 epochs_sse_per_episode=losses,files=inventory(list(base.glob("*.bin"))+[base/"float.json"]))
    dump(base/"checkpoint.json",receipt)
    print(seed,receipt["elapsed"],weights,flush=True)


if __name__=="__main__":
    root=Path("reproduction/models" if "--fresh" in sys.argv else "models")
    for i in SEEDS:
        base=root/str(i)
        if (base/"checkpoint.json").exists():
            verify(read(base/"checkpoint.json")["files"])
            print("verified completed fit",i)
        else:
            train(i,base)
        if "--fresh" in sys.argv:
            for name in list(ARMS)+["float"]:
                leaf=name+(".bin" if name in ARMS else ".json")
                if (base/leaf).read_bytes()!=(Path("models")/str(i)/leaf).read_bytes():
                    raise ValueError("fit mismatch "+leaf)
