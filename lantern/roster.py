"""Deterministic disjoint clusters. The evaluation generator is imported only on seal/run."""
from pathlib import Path
from . import envs
from .model import Policy, pack
from .common import sha, canonical, dump, read
from .baselines import SEEDS

STRESS=("partial","burst","conflict","erase","dense","x2","x4","permute","random_reward")
ROOT=Path("manifests")
TRAIN=("partial","mixed","mixed","clean","burst","conflict","dense","erase")


def constructs(panel):
    if panel in ("primary","confirm","stress"):
        import evaluator
        return evaluator
    return envs


def design(test=False):
    if not test:
        for i in SEEDS:
            for f in envs.FAMILIES:
                for j in range(128):
                    yield f"train{i}",f,TRAIN[j%len(TRAIN)],j
        for f in envs.FAMILIES:
            for mode in ("mixed","clean","partial"):
                for j in range(64):
                    yield "valid",f,mode,j
    else:
        held=constructs("primary").FAMILIES
        for panel in ("primary","confirm"):
            for f in held:
                for j in range(1024):
                    yield panel,f,"mixed",j
        for f in envs.FAMILIES:
            for j in range(256):
                yield "clean",f,"clean",j
        for f in held:
            for mode in STRESS:
                for j in range(48):
                    yield "stress",f,mode,j


def trajectory(ep):
    # Canonical public path for exact-duplicate rejection. No labels enter the policy.
    p=Policy(pack(3))
    public=bytearray()
    while ep.frame is not None:
        public.extend(ep.frame)
        a=p.step(ep.frame)
        public.append(a)
        ep.step(a)
    return sha(public)


def records(test=False):
    seen=set()
    result=[]
    rejected=[]
    iterator = list(design()) + (list(design(True)) if test else [])
    for panel,f,mode,j in iterator:
        module=constructs(panel)
        for attempt in range(1000):
            seed=int(sha(canonical(["LNT-v1",panel,f,mode,j,attempt]))[:15],16)
            ep=module.make(f,seed,mode)
            ids=dict(seed=seed,**ep.identity,trajectory=trajectory(ep))
            collision=[name for name,val in ids.items() if (name,val) in seen]
            if not collision:
                break
            rejected.append([panel,f,mode,j,attempt,collision])
        else:
            raise RuntimeError("insufficient diversity")
        seen.update(ids.items())
        result.append([panel,f,mode,seed,sha(canonical(ids))])
    return result,rejected


def build(test=False):
    rows,rejected=records(test)
    if test:
        dev=read(ROOT/"development.json")
        if rows[:len(dev["rows"])]!=dev["rows"]:
            raise ValueError("development drift")
        rows=rows[len(dev["rows"]):]
        rejected=rejected[len(dev["rejected"]):]
    path=ROOT/("sealed.json" if test else "development.json")
    value=dict(rows=rows,rejected=rejected,root=sha(canonical(rows)))
    if path.exists() and read(path)!=value:
        raise ValueError("refuse to change roster")
    dump(path,value)
    print(path, len(rows),"accepted,",len(rejected),"rejected,",value["root"])


def episode(row):
    panel,f,mode,seed,expected=row
    ep=constructs(panel).make(f,seed,mode)
    actual=sha(canonical(dict(seed=seed,**ep.identity,trajectory=trajectory(ep.clone()))))
    if actual!=expected:
        raise ValueError("seed/trajectory mismatch")
    return ep


if __name__=="__main__":
    import sys
    build("--seal" in sys.argv)
