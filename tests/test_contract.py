import ast
from pathlib import Path
import pytest
from lantern.abi import frame,decode
from lantern.common import read,sha,verify
from lantern.roster import episode
from lantern.model import Policy, pack


def test_manifest_fail_closed(tmp_path):
    row=read("manifests/development.json")["rows"][0]
    row[3]+=1
    with pytest.raises(ValueError):
        episode(row)
    p=tmp_path/"model"
    p.write_bytes(b"broken")
    with pytest.raises(ValueError):
        verify({p:sha(b"real")})


def test_boundary_and_corruption():
    for path in ("lantern/model.py","lantern/abi.py"):
        for node in ast.walk(ast.parse(Path(path).read_bytes())):
            if isinstance(node,ast.ImportFrom):
                assert node.module in {"zlib","abi"}
            if isinstance(node,ast.Import):
                assert all(alias.name=="struct" for alias in node.names)
    p=Policy(pack(6,bytes(58)))
    f=frame(0,(1,0,-1),1,0,0)
    for i,bad in enumerate((4,2,2,2,0,7,3,3)):
        with pytest.raises(ValueError):
            p.step(f[:i]+bytes([bad])+f[i+1:])
    assert p.state()==bytes(12)
    with pytest.raises(ValueError):
        decode(f[:-1])
    for bad in (b"",pack(6,bytes(58))[:-1],pack(3)+b"bad",pack(9),pack(8,bytes(10000))):
        with pytest.raises(ValueError):
            Policy(bad)


def test_slots_swap_reset_saturation():
    p=Policy(pack(6,bytes(11)+b"\x01"+bytes(46)))
    for k in range(4):
        for _ in range(300):
            p.step(frame(k,(1,1,1),1,0,0))
        assert len(p.state())==12
    assert 1 not in p.state()[::4] and 7 in p.state()[1::4]
    snap=p.state()
    f=frame(3,(-1,-1,-1),6,0,0)
    assert p.step(f)==1 and p.clash
    after=p.state()
    p.reset()
    assert p.state()==bytes(12)
    p.load(snap)
    assert p.step(f)==1 and p.state()==after
    with pytest.raises(ValueError):
        p.load(bytes([5])*12)
    assert Policy(pack(2,bytes(52))).step(f)==2
