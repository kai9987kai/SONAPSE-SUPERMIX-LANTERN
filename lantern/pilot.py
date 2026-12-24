"""Development-only fixture and B0-B2 checks."""
from collections import Counter
from . import envs
from .model import Policy, pack
from .common import dump, read
from .roster import episode


def roll(ep, policy):
    if policy:
        policy.reset()
    trace=[]
    while ep.frame is not None:
        a=policy.step(ep.frame) if policy else ep.oracle
        trace.append((ep.frame,a,policy.state() if policy else b''))
        ep.step(a)
    return int(ep.success),trace


def pilot():
    rows=read("manifests/development.json")["rows"]
    policies={"B0":Policy(pack(0,(213).to_bytes(4,'little'))),
              "B1_fixed":Policy(pack(2,bytes([0,1])+bytes(50))),
              "B2":Policy(pack(3)),"A0":None}
    out={}
    for row in rows:
        panel,f,mode=row[:3]
        if panel!="valid":
            continue
        ep=episode(row)
        stats=out.setdefault(f+"/"+mode,Counter())
        stats["n"]+=1
        for name,p in policies.items():
            stats[name]+=roll(ep.clone(),p)[0]
        assert stats["A0"]==stats["n"]
        if mode in ("clean","partial"):
            assert stats["B2"]==stats["n"]
    for mode in ("twins","ambiguous","no_signal","latch"):
        counts=Counter()
        for i in range(128):
            e=[envs.make("fork",i*2+j,mode) for j in range(2)]
            for arm,p in policies.items():
                pair=[roll(ep.clone(),p) for ep in e]
                counts[arm]+=sum(q[0] for q in pair)
                if p and mode in ("ambiguous","no_signal"):
                    assert pair[0][1][:-1]==pair[1][1][:-1]
                    assert sum(q[0] for q in pair)==1
            counts["n"]+=2
        assert counts["B2"]==(128 if mode in ("ambiguous","no_signal") else 256)
        out[mode]=counts
    dump("results/pilot.json",out)
    print(out)


if __name__=="__main__":
    pilot()
