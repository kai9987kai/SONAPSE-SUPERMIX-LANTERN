"""Differential checks for the exhaustive, per-mission signal loss scanner."""
from copy import deepcopy
import json
from math import comb
import subprocess

import pytest

from lantern2.design import ARMS, DECISIONS, FITS, HOME, ROOT
from lantern2.io import dumps
from lantern2.omissions import REPORT_LIMIT, branch, scan, verify_report
from lantern2.replay import DEFAULT, replay, verify_replay

EXAMPLES = HOME/"examples"


@pytest.fixture(scope="module")
def lost():
    return scan((EXAMPLES/"lost-key.json").read_bytes())


def test_lost_key_requires_both_same_tick_losses(lost):
    assert len(lost["signals"]) == 28
    assert len(lost["trials"]) == 406
    assert [i+1 for i, t in enumerate(lost["trials"]) if t["flipped"]] == [271]
    trial = lost["trials"][270]
    assert trial["minimal"] and trial["rerouted"] and trial["first"] == 17
    assert trial["drop"] == [11, 12]
    doc = branch(lost, 271)
    assert doc["edits"] == [dict(tick=8, side="A", kind="votes", value=[0, 0, 0])]
    assert doc["trace"]["B"] == lost["source"]["trace"]["B"]
    assert doc["trace"]["A"][:8] == lost["source"]["trace"]["A"][:8]
    assert verify_replay(dumps(doc))[1]["A"] == (14, 5, False)
    assert [lost["trials"][j]["win"] for j in trial["drop"]] == [True, True]
    for bad in (0, -1, 407, True, 1.5):
        with pytest.raises(ValueError):
            branch(lost, bad)


def test_burst_recovery_and_no_double_counting():
    r = scan((EXAMPLES/"burst-failure.json").read_bytes())
    assert r["baseline"] == dict(choices=13, hits=7, win=False)
    assert sum(t["flipped"] for t in r["trials"]) == 42
    assert sum(t["minimal"] for t in r["trials"]) == 6
    assert r["signals"][28] == dict(tick=25, key=0, port=2, value=1)
    doc = branch(r, 29)
    assert doc["tick"] == 35 and not r["trials"][28]["rerouted"]
    assert verify_replay(dumps(doc))[1]["A"] == (5, 15, True)
    # A combination of a vote and a feedback receipt must remain representable.
    trial = branch(r, 391)
    assert trial["edits"] == [dict(tick=5, side="A", kind="votes", value=[-1, 0, 1]),
                              dict(tick=21, side="A", kind="receipt", value=0)]
    assert verify_replay(dumps(trial))[1]["A"][2]


def test_empty_and_inserted_signals_on_silent_branch():
    c = dict(DEFAULT, panel="practice", mode="silent")
    empty = scan(dumps(replay(c, [], 12)[0]), "B")
    assert not empty["signals"] and not empty["trials"]
    edits = [dict(tick=14, side="B", kind="votes", value=[0, 1, -1]),
             dict(tick=15, side="A", kind="votes", value=[1, 1, 1]),
             dict(tick=15, side="B", kind="erase", value=1),
             dict(tick=17, side="B", kind="force", value=2),
             dict(tick=36, side="B", kind="votes", value=[-1, 1, -1])]
    doc = replay(c, edits, 15)[0]
    s = scan(dumps(doc), "B")
    assert len(s["signals"]) == 2 and len(s["trials"]) == 3
    assert [s["signals"][i]["port"] for i in range(2)] == [2, 3]
    result = branch(s, 3)
    assert result["edits"][0]["value"] == [0, 0, 0]
    assert result["edits"][1:] == edits[1:]
    assert result["trace"]["A"] == doc["trace"]["A"]
    assert result["tick"] == 14
    assert doc["edits"][0] == edits[0]


def test_erasures_and_receipt_reversals_are_not_overwritten():
    c = dict(DEFAULT, A="ECHO")
    edits = [dict(tick=8, side="A", kind="erase", value=0),
             dict(tick=20, side="A", kind="receipt", value=-1)]
    doc = replay(c, edits, 9)[0]
    result = scan(dumps(doc))
    assert result["blocked"] == 2
    assert all(s["tick"] != 8 for s in result["signals"])
    i = next(i for i, s in enumerate(result["signals"]) if s["tick"] == 20)
    muted = branch(result, i+1)
    assert muted["edits"] == [edits[0], dict(tick=20, side="A", kind="receipt", value=0)]
    kept = branch(result, 1)
    assert all(e in kept["edits"] for e in edits)
    assert len(kept["edits"]) == 3


def test_external_report_and_source_tampering_rejected(lost):
    assert verify_report(dumps(lost), use_native=False) == lost
    bad = deepcopy(lost)
    bad["trials"][-1]["minimal"] = True
    with pytest.raises(ValueError, match="disagrees"):
        verify_report(dumps(bad), use_native=False)
    bad["source"]["trace"]["A"][0][0] = "ff"
    with pytest.raises(ValueError, match="trajectory"):
        verify_report(dumps(bad), use_native=False)
    for raw in (b"{}", b"[]", b'{"schema":0,"schema":1}', b"a"*(REPORT_LIMIT+1)):
        with pytest.raises(ValueError):
            verify_report(raw)
    with pytest.raises(ValueError):
        scan(dumps(lost["source"]), "X")


def test_all_controllers_against_the_browser_and_native_code():
    # The JS implementation finds changes by inspecting live commands and keys.
    # Python reconstructs routes from the recorded public frames and packed choices.
    docs = []
    for i, arm in enumerate(ARMS):
        side = "A" if i % 2 else "B"
        c = dict(DEFAULT, index=4+i, fit=FITS[i % 5], load=i % 5+2, A=arm, B=arm)
        if i == 0:
            c.update(panel="practice", family="relay", mode="clean", load=6)
        elif i == 1:
            c.update(panel="valid", family="offset")
        elif i in (2, 8, 10):
            c.update(panel="sensitivity", family="switchyard", mode="mask13", load=4)
        elif i in (4, 6):
            c.update(panel="confirmation", family="switchyard")
        elif i in (3, 5, 7, 9, 11, 12):
            c.update(panel="stress", mode={3: "silent", 5: "permuted", 7: "blackout",
                                           9: "burst", 11: "volatile", 12: "invert"}[i])
        edits = []
        if i in (2, 5, 8, 12):
            edits = [dict(tick=3, kind="erase", side=side, value=0),
                     dict(tick=14, kind="votes", side=side, value=[-1, 1, -1]),
                     dict(tick=17, kind="force", side=side, value=2),
                     dict(tick=21, kind="receipt", side=side, value=-1),
                     dict(tick=24, kind="votes", side="B" if side == "A" else "A", value=[1, -1, 1])]
        doc = replay(c, edits, i)[0]
        docs.append(dict(source=doc, side=side))
    program = """
const fs=require('node:fs'),L=require('./v2/web/engine.js'),O=require('./v2/web/omissions.js');
const html=fs.readFileSync('v2/web/index.html','utf8');
const data=JSON.parse(html.split('<script id="bank" type="application/json">')[1].split('</script>')[0]);
const docs=JSON.parse(fs.readFileSync(0,'utf8'));
(async()=>{
 const bank=await L.Bank.open(data);
 const result=docs.map(({source,side})=>{
    const r=O.scan(bank,source.config,source.edits,source.tick,side);
    const n=r.trials.length,first=r.trials.findIndex(t=>t.minimal);
    const rows=Array.from(new Set([0,n-1,first].filter(i=>i>=0&&i<n)));
    return [r,rows.map(i=>[i+1,O.open(bank,r,i)])];
 });
 process.stdout.write(JSON.stringify(result));
})();
"""
    js = json.loads(subprocess.check_output(["node", "-e", program], cwd=ROOT, input=dumps(docs)))
    for src, (report, samples) in zip(docs, js, strict=True):
        assert src["source"] == report["source"] and src["side"] == report["side"]
        assert verify_report(dumps(report)) == report
        n = len(report["signals"])
        assert len(report["trials"]) == n+comb(n, 2)
        assert len({tuple(t["drop"]) for t in report["trials"]}) == len(report["trials"])
        for t in report["trials"]:
            if t["flipped"]:
                assert t["first"] in DECISIONS
            if t["minimal"] and len(t["drop"]) == 2:
                assert not any(report["trials"][j]["flipped"] for j in t["drop"])
        for i, sample in samples:
            assert branch(report, i) == sample
