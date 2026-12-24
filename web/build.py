"""Compile a standalone offline lab from the actual transition rules and models."""
import base64
import hashlib
import json
from pathlib import Path

import evaluator
from lantern import envs
from lantern.baselines import ARMS, STRONG
from lantern.runtime import Native

ROOT = Path(__file__).resolve().parents[1]
WEB = ROOT / "web"
# Primary and development seeds use 60-bit digests. Practice is disjoint.
OFFSET = 1 << 60
COUNT = 32
MODES = ("mixed", "clean", "burst")
FAMILIES = envs.FAMILIES + evaluator.FAMILIES


def tree(episode, choices=()):
    """Compile every legal branch, without any recorded policy decisions."""
    ep = episode.clone()
    used = 0
    frames = bytearray()
    while ep.frame:
        frames.extend(ep.frame)
        if ep.frame[5] == 6:
            if used == len(choices):
                return [frames.hex(), tree(episode, choices + (1,)), tree(episode, choices + (2,))]
            action = choices[used]
            used += 1
            frames.clear()
        else:
            action = 0
        ep.step(action)
    return [frames.hex(), ep.success, ep.total_reward, ep.failure]


def encoded(raw):
    return dict(sha256=hashlib.sha256(raw).hexdigest(),
                bytes=len(raw), data=base64.b64encode(raw).decode("ascii"))


def update_receipt(digest, episode, machine):
    """Practice-only integration reference, independent of JS tree traversal."""
    ep = episode.clone()
    machine.reset()
    while ep.frame:
        action = machine.step(ep.frame)
        digest.update(ep.frame + bytes([action]) + machine.state())
        ep.step(action)
    digest.update(bytes((ep.success, ep.total_reward & 255)))
    digest.update(ep.failure.encode() + b"\0")


def build():
    baseline = json.loads((ROOT / "results/development.json").read_text())["primary"]
    if baseline not in STRONG:
        raise ValueError("unknown comparator")
    wasm = encoded((ROOT / "native/build/lantern.wasm").read_bytes())
    models, machines = [], []
    for arm in ("C1", baseline):
        raw = (ROOT / "models/113" / (arm + ".bin")).read_bytes()
        native = Native(raw)
        machines.append(native)
        models.append(dict(arm=arm, label=ARMS[arm], size=native.size_info(), **encoded(raw)))
    receipt = hashlib.sha256()
    trees = {}
    for family in FAMILIES:
        make = envs.make if family in envs.FAMILIES else evaluator.make
        for mode in MODES:
            bank = []
            for seed in range(OFFSET, OFFSET + COUNT):
                episode = make(family, seed, mode)
                bank.append(tree(episode))
                for machine in machines:
                    update_receipt(receipt, episode, machine)
            trees[f"{family}/{mode}"] = bank
    payload = dict(models=models, wasm=wasm, practice=trees,
                   offset=str(OFFSET), count=COUNT, steps=18,
                   reference=receipt.hexdigest(), trainingSeed=113,
                   sources={f: hashlib.sha256((ROOT / f).read_bytes()).hexdigest()
                            for f in ("lantern/envs/base.py", "lantern/envs/__init__.py",
                                      "evaluator/__init__.py", "lantern/abi.py")})
    page = (WEB / "template.html").read_text(encoding="utf8")
    for name in ("style.css", "engine.js", "app.js"):
        page = page.replace("{{" + name + "}}", (WEB / name).read_text(encoding="utf8"))
    page = page.replace("{{bank}}", json.dumps(payload, separators=(",", ":")))
    (WEB / "index.html").write_text(page, encoding="utf8", newline="\n")
    print("web/index.html", len(page.encode()), "bytes", baseline, "practice digest", receipt.hexdigest())


if __name__ == "__main__":
    build()
