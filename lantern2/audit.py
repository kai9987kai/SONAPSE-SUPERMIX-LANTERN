"""Independent checks on score semantics, observation ambiguity and exposure."""
from collections import Counter
from dataclasses import replace
from hashlib import sha256
from itertools import product

from .analysis import A, load_panel
from .check import models
from .design import ARMS, FITS, HELD, HOME, LOADS, PANELS, PROBE
from .io import read, save
from .model import Policy
from .roster import groups
from .score import MODES
from .seal import review
from .world import DECISIONS, layout


def expected(m, bits):
    """Separate route implementation using public commands to index latent labels."""
    n = len(m.keys)
    if m.family == "relay":
        paths = 0, 1
    elif m.family == "offset":
        paths = 2 % n, 3 % n
    elif m.family == "turntable":
        first = 2 % n if bits & 1 else 0
        paths = first, (first+(1 if bits & 2 else -1)) % n
    elif m.family == "switchyard":
        paths = (0, 1) if bits & 3 in (0, 3) else (1, 0)
    else:
        raise ValueError("unknown world")
    signs = (*m.before[:2], m.after[paths[0]], m.after[paths[1]])
    target = sum((s == 1) << i for i, s in enumerate(signs))
    return 15 ^ (target ^ bits)


class Script:
    """For a ceiling only. The sequence is chosen with privileged information."""
    def __init__(self, bits):
        self.bits = bits

    def reset(self):
        self.j = 0

    def step(self, raw):
        if raw[5] == 1:
            return 0
        bit = (self.bits >> self.j) & 1
        self.j += 1
        return bit+1


def ambiguity(out):
    heads = {a: Policy(b) for (fit, a), b in models(out).items() if fit == FITS[0]}
    policy = heads["LAST"]
    prefixes, histories = {}, {}
    repeats = Counter()
    for panel, family, n, fit in groups():
        for index in range(n):
            base = layout(panel, family, index, fit)
            for load in LOADS:
                mission = base.project(load)
                tape = bytearray()
                choices, _, _ = mission.run(policy, tape_out=tape)
                first = sha256(tape[:8*(DECISIONS[0]+1)]).digest()
                full = sha256(tape+bytes([choices])).digest()
                repeats["mixed"] += 1
                if first not in prefixes:
                    prefixes[first] = [panel, 0, 0]
                row = prefixes[first]
                repeats["cross_panel_prefix"] += int(row[0] != panel)
                row[1+(mission.before[0] > 0)] += 1
                if full in histories:
                    repeats["cross_panel_full"] += int(histories[full] != panel)
                histories[full] = panel
    # Exact observational twins. Invert latent signs without changing blank public
    # traffic or routing. Deterministic choices and states must remain identical.
    total = successes = 0
    for family, index, load in product(HELD, range(PROBE), LOADS):
        m = layout("twins", family, index).project(load, "silent")
        twin = replace(m, before=tuple(-s for s in m.before), after=tuple(-s for s in m.after))
        for head in heads.values():
            left, right = bytearray(), bytearray()
            c1, h1, y1 = m.run(head, tape_out=left)
            snap = head.state()
            c2, h2, y2 = twin.run(head, tape_out=right)
            if (left != right or c1 != c2 or h1 ^ h2 != 15 or y1+y2 > 1 or snap != head.state()):
                raise ValueError("indistinguishable twin failure")
            total += 2
            successes += y1+y2
    return {"all_mixed": repeats["mixed"], "first_prefix_unique": len(prefixes),
            "first_repeats": repeats["mixed"]-len(prefixes),
            "ambiguous_prefix_groups": sum(min(row[1:]) > 0 for row in prefixes.values()),
            "first_unavoidable_mistakes": sum(min(row[1:]) for row in prefixes.values()),
            "cross_panel_prefix_after_first": repeats["cross_panel_prefix"],
            "full_LAST_unique": len(histories), "full_LAST_repeats": repeats["mixed"]-len(histories),
            "cross_panel_full_after_first": repeats["cross_panel_full"],
            "silent_twin_pairs_fit_113": total//2, "silent_successes": successes,
            "silent_runs": total, "twin_ceiling": 0.5}


def audit(out=HOME):
    lock = review(out)
    receipts = read(out/"evidence"/"receipts.json")
    checked = oracle = 0
    for panel in ("valid", *PANELS, "stress"):
        cubes = load_panel(panel, out, lock, lock["validation"] if panel == "valid" else receipts)
        for (family, mode), cube in cubes.items():
            for index, block in enumerate(cube):
                base = layout(panel, family, index)
                for load, rows in zip(LOADS, block):
                    m = base.project(load, mode)
                    answers = [expected(m, bits) for bits in range(16)]
                    if answers.count(15) != 1 or m.run(Script(answers.index(15)))[1:] != (15, True):
                        raise ValueError("oracle path failure")
                    oracle += 1
                    for bits, hits in rows[..., :2].reshape(-1, 2).tolist():
                        if answers[bits] != hits:
                            raise ValueError("recorded choices give different correctness")
                        checked += 1
    doc = {"oracle_paths": oracle, "oracle_successes": oracle, "rechecked_missions": checked,
           "observations": ambiguity(out)}
    save(out/"evidence"/"audit.json", doc)
    return doc


if __name__ == "__main__":
    print(audit())
