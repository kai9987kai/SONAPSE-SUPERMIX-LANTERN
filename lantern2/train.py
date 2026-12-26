"""Fit the delayed credit and cue controls using only recorded public exchanges."""
import os
os.environ["OPENBLAS_NUM_THREADS"] = "1"
os.environ["OMP_NUM_THREADS"] = "1"

from hashlib import sha256
from random import Random
from itertools import product
from time import perf_counter
import numpy as np

from .abi import CHOOSE, decode
from .design import ARMS, DEV, FITS, HOME, LOADS, TRAIN
from .io import digest, save
from .model import Policy, WIDTH, baseline, pack, polarity
from .world import layout, seed


class Explore:
    """Independent fair signs from a stream separate from all environment draws."""
    def __init__(self, entropy):
        rng = Random(int.from_bytes(entropy, "little"))
        self.actions = [rng.choice((1, 2)) for _ in range(4)]

    def reset(self):
        self.remaining = iter(self.actions)

    def step(self, raw):
        return next(self.remaining) if raw[5] == CHOOSE else 0


class PublicPairs:
    def __init__(self):
        self.heads = [Policy(pack(a, bytes(WIDTH))) for a in ("CUE", "ECHO")]
        self.rows = []
        self.log = sha256()

    def begin(self):
        self.pending = {}
        for model in self.heads:
            model.reset()

    def observe(self, tick, raw, action):
        # No simulator reference, label lookup, mission ID or unobserved feedback.
        k, _, _, _, _, legal, _, r = decode(raw)
        self.log.update(raw + bytes((action,)))
        if r:
            if k not in self.pending:
                raise ValueError("orphan acknowledgement")
            pair, command = self.pending.pop(k)
            self.rows.append((*pair, r*command))
        for head in self.heads:
            head.step(raw, issued=action if action else None)
        if legal == CHOOSE:
            if k in self.pending:
                raise ValueError("ambiguous command")
            self.pending[k] = (tuple(h.features for h in self.heads), polarity(action))


def solve(x, y):
    x, y = np.asarray(x, dtype=np.float64), np.asarray(y, dtype=np.float64)
    # Integer inputs. Save the sufficient statistics to allow re-fitting without a simulator.
    gram = x.T @ x
    cross = x.T @ y
    weights = np.linalg.solve(gram+4*np.eye(WIDTH), cross)
    q = np.clip(np.rint(weights*64), -128, 127).astype("i1")
    return q.tobytes(), dict(gram=gram.astype(int).tolist(), cross=cross.astype(int).tolist(),
                             weights=weights.tolist(), quantized=q.tolist(),
                             float_train_mse=float(np.mean((x @ weights-y)**2)),
                             q6_train_mse=float(np.mean((x @ q/64-y)**2)))


def fit_once(fit, out):
    pairs = PublicPairs()
    streams = set()
    for family, index in product(DEV, range(TRAIN)):
        world = layout("train", family, index, fit)
        for load in LOADS:
            random_key = seed("train", family, index, f"command-{load}", fit)
            if random_key in streams:
                raise ValueError("repeated exploration seed")
            streams.add(random_key)
            pairs.begin()
            world.project(load).run(Explore(random_key), observe=pairs.observe)
            if pairs.pending:
                raise ValueError("missing receipt")
    if len(pairs.rows) != 4*TRAIN*len(DEV)*len(LOADS):
        raise ValueError("lost labels")
    xs, xe, y = zip(*pairs.rows)
    cue, c = solve(xs, y)
    echo, e = solve(xe, y)
    blobs = {a: baseline(a, fit) for a in ARMS[:9]}
    blobs.update({a: pack(a, cue if a == "CUE" else echo) for a in ARMS[9:]})
    doc = {"fit": fit, "episodes": len(streams), "labels": len(y), "positive": y.count(1),
           "public_stream": pairs.log.hexdigest(), "CUE": c, "ECHO": e,
           "files": {a+".bin": digest(blob) for a, blob in blobs.items()}}
    for arm, blob in blobs.items():
        save(out/"models"/str(fit)/(arm+".bin"), blob)
    save(out/"models"/str(fit)/"fit.json", doc)
    return doc


def train(out=HOME):
    started = perf_counter()
    for fit in FITS:
        row = fit_once(fit, out)
        print(f"fit {fit}: {row['labels']} public labels, stream {row['public_stream'][:12]} "
              f"({perf_counter()-started:.2f}s elapsed)", flush=True)


if __name__ == "__main__":
    train()
