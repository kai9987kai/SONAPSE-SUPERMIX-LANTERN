"""Rebuild ordered digests of all latent draws and public projection data."""
from hashlib import sha256

from .design import DEV, HELD, FITS, LOADS, PANELS, PROBE, STRESS, TEST, TRAIN, VALID, VERSION
from .world import layout


def groups():
    for fit in FITS:
        for family in DEV:
            yield "train", family, TRAIN, fit
    for family in DEV:
        yield "valid", family, VALID, None
    for family in HELD:
        for panel in PANELS:
            yield panel, family, TEST, None
        yield "stress", family, PROBE, None


def roster():
    ids, realized, parts = set(), set(), {}
    for panel, family, length, fit in groups():
        root = sha256()
        for i in range(length):
            w = layout(panel, family, i, fit)
            raw = w.fingerprint()
            if raw in realized or w.uid in ids:
                raise ValueError("duplicated full draw vector or seed")
            ids.add(w.uid)
            realized.add(raw)
            root.update(w.uid+raw)
            for mode in (("mixed", *STRESS) if panel == "stress" else ("mixed",)):
                for load in LOADS:
                    m = w.project(load, mode)
                    root.update(bytes(m.keys+m.ack+(m.link+1,)))
                    root.update(bytes(s+1 for s in m.before+m.after))
                    root.update(b"".join(m.tape))
        name = f"{panel}-{family}" + (f"-{fit}" if fit else "")
        parts[name] = {"layouts": length, "digest": root.hexdigest()}
    return {"version": VERSION, "ordered": parts, "unique_seeds": len(ids),
            "unique_full_draws": len(realized)}
