"""Interchange with the offline lab. Rebuild the entire trajectory from public edits."""
import json

from .abi import decode, frame
from .check import models
from .design import ARMS, DECISIONS, DEV, FITS, HELD, HOME, LOADS, PROBE, TEST, VALID
from .io import digest, dumps
from .model import CREDIT, SLOTS, Policy, records
from .runtime import Native, record
from .score import MODES
from .web import PRACTICE
from .world import RECEIPTS, layout
from . import reliability as risk

CONFIG = {"panel", "family", "mode", "fit", "load", "index", "A", "B"}
SIDES = ("A", "B")
LIMIT = 65536
DEFAULT = dict(panel="primary", family="turntable", mode="mixed", load=4, fit=113, index=18,
               A="P4", B="S3")


def validate(config, edits, tick):
    if (type(config) is not dict or set(config) != CONFIG or type(tick) is not int or
            tick not in range(40) or not isinstance(edits, list) or len(edits) > 80):
        raise ValueError("invalid replay structure")
    if any(type(config[k]) is not int for k in ("fit", "load", "index")):
        raise ValueError("integer scenario fields required")
    panel = config["panel"]
    family = config["family"]
    limits = {"valid": VALID, "primary": TEST, "confirmation": TEST,
              "stress": PROBE, "practice": PRACTICE, risk.BANK: risk.N}
    if panel == risk.BANK and (family != risk.STAGE or config["load"] != 4):
        raise ValueError("sensitivity requires four-key Switchyard")
    modes = risk.MODES if panel == risk.BANK else MODES if panel in ("practice", "stress") else ("mixed",)
    if (type(panel) is not str or panel not in limits or
            family not in (DEV if panel == "valid" else HELD+DEV if panel == "practice" else HELD) or
            config["mode"] not in modes or
            config["fit"] not in FITS or config["load"] not in LOADS or
            config["index"] not in range(limits[panel]) or any(config[s] not in ARMS for s in SIDES)):
        raise ValueError("unknown scenario")
    used = set()
    for e in edits:
        if type(e) is not dict or set(e) != {"tick", "side", "kind", "value"}:
            raise ValueError("invalid change fields")
        t, s, kind, value = (e[k] for k in ("tick", "side", "kind", "value"))
        if (type(t) is not int or t not in range(40) or s not in SIDES or (s, t) in used):
            raise ValueError("invalid or duplicate change")
        valid = (kind == "votes" and t not in DECISIONS+RECEIPTS and isinstance(value, list) and
                 len(value) == 3 and all(type(x) is int and x in (-1, 0, 1) for x in value))
        if type(value) is int:
            valid = ((kind == "erase" and config[s] != "NOW" and value in range(6)) or
                     (kind == "receipt" and t in RECEIPTS and value in (-1, 0)) or
                     (kind == "force" and t in DECISIONS and value in (1, 2)))
        if not valid:
            raise ValueError("invalid intervention")
        used.add((s, t))


def erase(arm, state, key):
    b = bytearray(state)
    if arm in SLOTS:
        width = {"S3": 4, "P4": 3, "P6": 2}[arm]
        for i, (tag, *_) in enumerate(records(arm, state)):
            if tag == key+1:
                b[i*width:i*width+width] = bytes(width)
    elif arm in CREDIT:
        b[2*key:2*key+2] = bytes(2)
    elif arm != "NOW":
        b[key] = 0
        for j in range(6, len(b)):
            if b[j] in (key+1, 255-key):
                b[j] = 0
    return bytes(b)


class Branch:
    def __init__(self, blob, edits, use_native=True):
        self.ref = Policy(blob)
        self.native = Native(blob) if use_native else None
        self.edits = {e["tick"]: (e["kind"], e["value"]) for e in edits}

    def reset(self):
        self.ref.reset()
        if self.native:
            self.native.reset()
        self.rows = []

    def restore(self, state):
        self.ref.load(state)
        if self.native:
            self.native.load(state)

    def step(self, raw):
        k, _, _, _, _, legal, prev, r = decode(raw)
        kind, value = self.edits.get(len(self.rows), (None, None))
        if kind == "erase":
            self.restore(erase(self.ref.arm, self.ref.state(), value))
        if kind == "votes":
            raw = frame(k, value, legal, prev, r)
        if kind == "receipt":
            raw = frame(k, legal=legal, prev=prev, reward=r*value)
        old = self.ref.state()
        proposal = self.ref.step(raw)
        if self.native and record(self.native, self.native.step(raw)) != record(self.ref, proposal):
            raise ValueError("native branch mismatch")
        score = self.ref.score
        forecast = [int(64*x) for x in self.ref.prediction]
        actual = value if kind == "force" else proposal
        if proposal != actual and self.ref.arm in CREDIT:
            # Recompute using the exploratory-command API, independently of the browser patch.
            self.ref.load(old)
            self.ref.step(raw, issued=actual)
            if self.native:
                self.native.load(self.ref.state())
        self.rows.append([raw.hex(), proposal, actual, self.ref.state().hex(), score, *forecast])
        return actual


def scenario(c):
    base = layout(c["panel"], c["family"], c["index"])
    if c["panel"] == risk.BANK:
        return risk.Scenario(base, risk.MODES.index(c["mode"]))
    return base.project(c["load"], c["mode"])


def replay(config, edits, tick, use_native=True):
    validate(config, edits, tick)
    c = config
    sensitive = c["panel"] == risk.BANK
    m = scenario(c)
    blobs = models()
    trace, outcomes = {}, {}
    for side in SIDES:
        agent = Branch(blobs[c["fit"], c[side]], [e for e in edits if e["side"] == side], use_native)
        outcomes[side] = m.run(agent)
        trace[side] = agent.rows
    lock = HOME/"reliability"/"map.json" if sensitive else HOME/"freeze.json"
    export = {"schema": "LNT2-replay/1", "lock": digest(lock.read_bytes()),
              "config": c, "edits": edits, "tick": tick, "trace": trace}
    return export, outcomes


def strict_json(raw):
    def unique(pairs):
        obj = dict(pairs)
        if len(obj) != len(pairs):
            raise ValueError("duplicate JSON key")
        return obj

    try:
        return json.loads(raw.decode("utf8"), object_pairs_hook=unique)
    except RecursionError as exc:
        raise ValueError("JSON nested too deeply") from exc


def verify_replay(raw, use_native=True):
    if type(raw) is not bytes or len(raw) > LIMIT:
        raise ValueError("replay limit 64 KiB")
    try:
        obj = strict_json(raw)
        expected, scores = replay(obj["config"], obj["edits"], obj["tick"], use_native)
        if dumps(obj) != dumps(expected):
            raise ValueError("replay disagrees with recomputed trajectory or lock")
        return expected, scores
    except (KeyError, TypeError, RecursionError) as exc:
        raise ValueError("invalid JSON replay") from exc


def show(result):
    obj, scores = result
    c = obj["config"]
    print(c["panel"], c["family"], c["mode"], "layout", c["index"],
          "load", c["load"], "fit", c["fit"], "edits", len(obj["edits"]))
    for side in SIDES:
        _, hits, ok = scores[side]
        print(f"{side} {c[side]}: {hits.bit_count()}/4, {'PASS' if ok else 'FAIL'}")
        for i, row in enumerate(obj["trace"][side]):
            if i not in DECISIONS+RECEIPTS and i != obj["tick"]:
                continue
            raw, proposal, actual, state, score, *_ = row
            k, x, y, z, _, _, _, r = decode(bytes.fromhex(raw))
            print(f"  {i:02} {'ABCDEF'[k]} votes {x:+}{y:+}{z:+} reward {r:+} "
                  f"command {'.-+'[actual]} score {score:+} state {state}")
