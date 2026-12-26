"""Assemble a static offline workbench from checked experiment artifacts."""
from base64 import b64encode
import gzip
import json
import struct

from .check import models
from .design import (ARMS, DEV, FITS, HELD, HOME, LOADS, PROBE, ROOT, TEST,
                     VALID)
from .io import digest, read
from .score import MODES, jobs, load_shard
from . import reliability as risk
from .seal import review
from .world import layout

WEB = HOME/"web"
DRAW = struct.Struct("<6B6b6H20B140H40B4B")
PRACTICE = 128


def b64(data):
    return b64encode(data).decode("ascii")


def compressed(data):
    # Use a fixed gzip header so identical uncompressed inputs produce portable bundles.
    raw = bytearray(gzip.compress(data, compresslevel=9, mtime=0))
    raw[9] = 255
    return {"size": len(data), "hash": digest(data), "data": b64(raw)}


def bank():
    lock = review()
    receipts = {**lock["validation"], **read(HOME/"evidence"/"receipts.json")}
    draws, scores, decks = bytearray(), bytearray(), {}
    for panel, families, n in (("primary", HELD, TEST), ("confirmation", HELD, TEST),
                               ("stress", HELD, PROBE), ("valid", DEV, VALID),
                               ("practice", HELD+DEV, PRACTICE)):
        decks[panel] = {}
        for family in families:
            desc = {"count": n, "draw": len(draws), "modes": {}}
            decks[panel][family] = desc
            for i in range(n):
                x = layout(panel, family, i)
                draws.extend(DRAW.pack(*x.order, *x.signs, *x.drift, *x.schedule,
                                       *(j for sample in x.draws for j in sample),
                                       *x.idle, *x.acknowledgements))
            for mode in (MODES if panel in ("practice", "stress") else ("mixed",)):
                desc["modes"][mode] = -1 if panel == "practice" else len(scores)
                if panel != "practice":
                    for job in jobs(panel):
                        if job.family == family and job.mode == mode:
                            data, receipt = load_shard(job, HOME, lock["context"])
                            if receipts[job.name] != receipt:
                                raise ValueError("mismatched score index")
                            scores.extend(data)
    if DRAW.size != 368:
        raise ValueError("layout encoding drift")
    summary = read(HOME/"evidence"/"summary.json")
    if len(scores) != summary["parity"]["episodes"]*4:
        raise ValueError("incomplete score index")
    path = HOME/"reliability"/"map.json"
    report = read(path)
    desc = {"count": risk.N, "draw": len(draws), "fixed": 4, "modes": {}}
    decks[risk.BANK] = {risk.STAGE: desc}
    for x in risk.base_layouts():
        draws.extend(DRAW.pack(*x.order, *x.signs, *x.drift, *x.schedule,
                               *(j for sample in x.draws for j in sample),
                               *x.idle, *x.acknowledgements))
    for mask, mode in enumerate(risk.MODES):
        desc["modes"][mode] = len(scores)
        raw, _ = risk.load(HOME, mask, report["traces"][mode])
        scores.extend(raw)
    if len(scores) != (summary["parity"]["episodes"]+report["episodes"])*4:
        raise ValueError("incomplete sensitivity index")
    return {
        "risk": {"n": report["n"], "totals": report["by_mask"], "episodes": report["episodes"],
                 "uncertainty": read(HOME/"reliability"/"uncertainty.json"),
                 "lock": digest(path.read_bytes())},
        "version": 2, "lock": summary["lock"], "arms": ARMS, "fits": FITS, "loads": LOADS,
        "decks": decks, "wasm": b64((HOME/"native"/"portable.wasm").read_bytes()),
        "blobs": {f"{fit}/{arm}": b64(blob) for (fit, arm), blob in models().items()},
        "draws": compressed(draws), "scores": compressed(scores), "summary": summary,
        "sizes": lock["footprints"], "timing": read(HOME/"evidence"/"profiles.json")["timing"],
        "classic": compressed((ROOT/"web"/"index.html").read_bytes()),
    }


def render():
    data = json.dumps(bank(), separators=(",", ":"), allow_nan=False)
    template = (WEB/"template.html").read_text(encoding="utf8")
    for key in ("style.css", "risk.html", "engine.js", "charts.js", "risk.js", "omissions.js",
                "loss-panel.js", "app.js"):
        marker = "{{"+key+"}}"
        if template.count(marker) != 1:
            raise ValueError("missing include "+key)
        template = template.replace(marker, (WEB/key).read_text(encoding="utf8"))
    if template.count("{{bank}}") != 1 or "</script" in data:
        raise ValueError("invalid bank")
    return template.replace("{{bank}}", data).encode("utf8")


if __name__ == "__main__":
    document = render()
    (WEB/"index.html").write_bytes(document)
    print("standalone HTML", len(document), "bytes", digest(document))
