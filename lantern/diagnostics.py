"""Descriptive interventions only. No training and no use in selection."""
from collections import Counter,defaultdict
from pathlib import Path
import sys
from .common import dump,read,sha
from .model import Policy,pack
from .eval import bindings
from .roster import episode
from . import envs
from .runtime import Native
from .freeze import review
from .abi import decode


def swaps(policies):
    counts=defaultdict(Counter)
    for mode in ("twins","ambiguous"):
        for j in range(128):
            paths=[]
            for q in (0,1):
                ep=envs.make("fork",2*j+q,mode)
                prefix=b""
                while ep.frame[5]==1:
                    prefix+=ep.frame
                    ep.step(0)
                paths.append((prefix,ep.frame,ep.oracle))
            assert paths[0][1]==paths[1][1] and paths[0][2]!=paths[1][2]
            assert (paths[0][0]==paths[1][0])==(mode=="ambiguous")
            for fit,name,p in policies:
                before=[]
                originals=[]
                for prefix,f,truth in paths:
                    trace=p.trace(prefix)
                    before.append((p.save(),trace))
                    originals.append(p.step(f))
                if mode=="ambiguous":
                    assert before[0]==before[1] and originals[0]==originals[1]
                for q in (0,1):
                    p.load(before[1-q][0])
                    changed=p.step(paths[q][1])
                    tally=counts[name]
                    tally[mode+"_n"]+=1
                    tally[mode+"_base"]+=int(originals[q]==paths[q][2])
                    tally[mode+"_swapped"]+=int(changed==paths[q][2])
                    tally[mode+"_flips"]+=int(changed!=originals[q])
    return counts


def run(ep,p):
    p.reset()
    choices=[]
    while ep.frame is not None:
        a=p.step(ep.frame)
        choices.append(a)
        ep.step(a)
    return int(ep.success),choices


def rotation(rows,policies):
    import evaluator
    out=defaultdict(Counter)
    for f in evaluator.FAMILIES:
        for row in [r for r in rows if r[0]=="primary" and r[1]==f][:48]:
            base=episode(row)
            rotated=evaluator.make(f,row[3],"permute")
            for fit,arm,p in policies:
                a,u=run(base.clone(),p)
                b,v=run(rotated.clone(),p)
                t=out[f+"/"+arm]
                t["n"]+=1
                t["base"]+=a
                t["permuted"]+=b
                t["actions_changed"]+=int(u!=v)
                t["outcome_changed"]+=int(a!=b)
    return out


def simulate(case,p):
    p.reset()
    frames=[]
    turns=[]
    misses=evictions=clashes=0
    while case.frame is not None:
        f=case.frame
        before=p.state()
        a=p.step(f)
        frames.append([f.hex(),a,p.state().hex()])
        if p.kind==6:
            evictions+=int(p.eviction)
            clashes+=int(p.clash)
        if a:
            if p.kind==6:
                misses+=int(f[0]+1 not in before[:12:4])
            turns.append((len(frames)-1,a,case.oracle))
        case.step(a)
    return dict(success=int(case.success),failure=case.failure,turns=turns,trace=frames,
                no_key=misses,evictions=evictions,contradictions=clashes)


def lookup(dataset):
    """Exact categorical lookup trained on even positions within each group."""
    tab=defaultdict(Counter)
    prior=Counter()
    test=[]
    for bucket in dataset:
        for i,(key,label) in enumerate(bucket):
            if i%2:
                test.append((key,label))
            else:
                tab[key][label]+=1
                prior[label]+=1
    def predict(count):
        return (count or prior).most_common(1)[0][0]
    return dict(n=len(test),correct=sum(predict(tab[k])==label for k,label in test),
                majority=sum(predict(prior)==label for _,label in test),
                unknown=sum(not tab[k] for k,_ in test))


def inspect(rows):
    base=Path("models/113")
    p=Policy((base/"C1.bin").read_bytes())
    b=Policy((base/"B5.bin").read_bytes())
    examples={}
    detail=defaultdict(Counter)
    probes=defaultdict(list)
    access=Counter()
    for r in rows:
        panel,f,mode,seed,_=r
        if panel not in ("primary","confirm","valid") or mode!="mixed":
            continue
        case=episode(r)
        c=simulate(case.clone(),p)
        other=simulate(case.clone(),b)
        hits=c["success"]
        turns=[t[0] for t in c["turns"]]
        wire=[bytes.fromhex(q[0]) for q in c["trace"]]
        for packet in wire:
            decode(packet)
            access[packet[5]]+=1
        first=wire[turns[0]]
        keys=dict(reset=wire[0],first_choice=first,choice_schedule=tuple(turns),
                  reset_metadata=wire[0][4:],first_metadata=first[4:])
        probes[panel,f].append((keys,hits,c["turns"][0][2]))
        if panel=="valid":
            continue
        outcome=("rescue" if hits else "loss") if hits!=other["success"] else ("both_win" if hits else "both_fail")
        key=f+"/"+outcome
        tally=detail[key]
        tally["missions"]+=1
        tally["at_least_one_absent_key"]+=int(c["no_key"]>0)
        for k in ("no_key","evictions","contradictions"):
            tally[k]+=c[k]
        tally["wrong_last_choice"]+=int(c["turns"][-1][1]!=c["turns"][-1][2])
        if outcome in ("loss","rescue") and key not in examples:
            examples[key]=dict(row=r,C1=c,B5=other)
    findings={}
    for feature in ("reset","first_choice","choice_schedule","reset_metadata","first_metadata"):
        groups=defaultdict(list)
        for (panel,f),lst in probes.items():
            bucket=lambda label:[(k[feature],label) for k,_,_ in lst]
            if panel in ("primary","confirm"):
                groups["primary_vs_confirmation"].append(bucket(panel))
                groups["unseen_family"].append(bucket(f))
                groups["C1_outcome"].append([(k[feature],success) for k,success,_ in lst])
                groups["first_optimal_action"].append([(k[feature],truth) for k,_,truth in lst])
            if panel=="valid":
                groups["dev_vs_held"].append(bucket(0))
            if panel=="primary":
                groups["dev_vs_held"].append(bucket(1)[:128])
        findings[feature]={name:lookup(g) for name,g in groups.items()}
    return dict(examples=examples,paired=detail,probes=findings,validated_frames=access)


def main():
    review()
    rows=read("manifests/sealed.json")["rows"]
    policies=[(s,name,Native(blob)) for s,name,blob in bindings()]
    output=inspect(rows+read("manifests/development.json")["rows"])
    output.update(swaps=swaps(policies),rotation=rotation(rows,policies))
    target=Path("reproduction" if "--replay" in sys.argv else "results")/"diagnostics.json"
    dump(target,output)
    if "--replay" in sys.argv:
        assert sha(target.read_bytes())==sha(Path("results/diagnostics.json").read_bytes())
    print(output["paired"],output["swaps"]["C1"])


if __name__=="__main__":
    main()
