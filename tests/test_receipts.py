from pathlib import Path
import json
import gzip
from collections import Counter
import pytest
from lantern.eval import shards,stream
from lantern.common import read,sha
from lantern.freeze import review
from lantern.baselines import SEEDS,ARMS
from lantern.model import Policy
from lantern.roster import episode
from lantern.diagnostics import simulate


def test_frozen_inputs_and_published_coverage():
    review()
    root=Path("results/shards")
    runs=ticks=tasks=0
    for i,rows,_,digest in shards(root):
        m=read(root/f"{i:03}.json")
        assert m["freeze"]==digest and m["equal"]==["python","c99","wasm"]
        data=(root/f"{i:03}.jsonl.gz").read_bytes()
        assert sha(data)==m["gzip"] and sha(gzip.decompress(data))==m["raw"]
        assert m["oracle_successes"]==len(rows)
        assert m["n"]==len(rows)*len(SEEDS)*len(ARMS)
        runs+=m["n"]
        ticks+=m["steps"]
        tasks+=len(rows)
    assert (runs,ticks,tasks)==(538560,10316160,5984)


def test_corrupt_receipt_is_rejected(tmp_path):
    for suffix in (".json",".jsonl.gz"):
        data=Path("results/shards/000"+suffix).read_bytes()
        (tmp_path/("000"+suffix)).write_bytes(data if suffix==".json" else data[:-1])
    with pytest.raises(ValueError):
        next(stream(tmp_path))


def test_serialized_failure_examples_are_regenerable():
    for entry in read("results/diagnostics.json")["examples"].values():
        for arm in ("C1","B5"):
            p=Policy(Path("models/113/"+arm+".bin").read_bytes())
            result=simulate(episode(entry["row"]),p)
            assert json.loads(json.dumps(result))==entry[arm]


def test_reproducible_ambiguity():
    for tally in read("results/diagnostics.json")["swaps"].values():
        assert tally["ambiguous_base"]*2==tally["ambiguous_n"]
        assert tally["ambiguous_flips"]==0
