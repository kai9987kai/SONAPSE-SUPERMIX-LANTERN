"""Descriptive uncertainty for the prespecified ECHO versus MUTE crossing at p = .21."""
import numpy as np

from .analysis import weights
from .design import ARMS, FITS, HOME
from .io import read, save
from .reliability import load, roots, weight, N, MODES

SAMPLES = 16384
SEED = 20261226


def compute(out=HOME):
    report = read(out/"reliability"/"map.json")
    diff = []
    for mask, mode in enumerate(MODES):
        raw, _ = load(out, mask, report["traces"][mode])
        x = np.frombuffer(raw, dtype=np.int8).reshape(N, len(FITS), len(ARMS), 4)
        diff.append(x[..., ARMS.index("ECHO"), 3]-x[..., ARMS.index("MUTE"), 3])
    # All 16 masks remain paired within a draw of a layout and fit.
    array = np.moveaxis(np.stack(diff), 0, -1).astype(np.float32)
    rng = np.random.default_rng(SEED)
    fit = weights(rng, SAMPLES, len(FITS))
    deltas = np.empty((SAMPLES, 16), np.float64)
    for lo in range(0, SAMPLES, 256):
        counts = weights(rng, 256, N)
        tmp = np.einsum("bn,nfm->bfm", counts, array, optimize=False)
        deltas[lo:lo+256] = np.einsum("bf,bfm->bm", fit[lo:lo+256], tmp, optimize=False)
    probabilities = [0, .5, 1, .10, .25]
    w = np.array([[weight(i, .21, q) for q in probabilities] for i in range(16)])
    values = np.einsum("bm,mq->bq", deltas, w, optimize=False)/(N*len(FITS))
    crossings = [roots(*row[:3]) for row in values.tolist()]
    first = [v[0] for v in crossings if v]
    summary = {"replicates": SAMPLES, "seed": SEED, "p": .21,
               "identical": crossings.count(None), "no_root": crossings.count([]),
               "multiple": sum(bool(v and len(v) > 1) for v in crossings),
               "first_root_given_a_root": np.quantile(first, [.025, .5, .975]).tolist() if first else [],
               "contrasts": {str(q): np.quantile(values[:, i], [.025, .975]).tolist()
                             for i, q in enumerate(probabilities)}}
    save(out/"reliability"/"uncertainty.json", summary)
    return summary


if __name__ == "__main__":
    print(compute())
