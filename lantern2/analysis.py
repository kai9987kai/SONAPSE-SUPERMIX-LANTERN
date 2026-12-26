"""Paired, fixed-family inference. No independent trials inferred from repeated fits."""
import os
os.environ["OPENBLAS_NUM_THREADS"] = "1"
os.environ["OMP_NUM_THREADS"] = "1"

import csv
import io
from itertools import product
import numpy as np

from .design import ARMS, DEV, FITS, HELD, HOME, LOADS, PANELS, PROBE, TEST, VALID
from .io import digest, dumps, read, save
from .model import SLOTS
from .score import MODES, ROW, jobs, load_shard
from .seal import review

A = {name: i for i, name in enumerate(ARMS)}
L = {load: i for i, load in enumerate(LOADS)}
COPIES, RNG, ALPHA = 16384, 261226, .05/8
POPS = np.array([i.bit_count() for i in range(16)], dtype=np.int8)


def count(a):
    return int(np.count_nonzero(a))


def load_panel(panel, out, lock, receipts):
    """Map (family, mode) to [layout, load, fit, arm, field]. Fail on incomplete data."""
    n = VALID if panel == "valid" else PROBE if panel == "stress" else TEST
    families = DEV if panel == "valid" else HELD
    modes = MODES if panel == "stress" else ("mixed",)
    result = {(family, mode): np.full((n, len(LOADS), len(FITS), len(ARMS), ROW), -1, dtype=np.int8)
              for family, mode in product(families, modes)}
    for job in jobs(panel):
        raw, receipt = load_shard(job, out, lock["context"])
        if receipt != receipts[job.name]:
            raise ValueError("unrecognized receipt "+job.name)
        buf = result[job.family, job.mode][job.start:job.start+job.count]
        if np.any(buf != -1):
            raise ValueError("duplicate results")
        buf[:] = np.frombuffer(raw, dtype=np.uint8).reshape(buf.shape)
        if np.any((buf < 0) | (buf >= 16)):
            raise ValueError("invalid score field")
        hits, flags = buf[..., 1], buf[..., 3]
        if (np.any(buf[..., len(SLOTS):, 2]) or np.any(flags > 7) or
                np.any(flags[:, :, :, np.arange(len(ARMS)) != A["P4"]] > 1) or
                np.any(flags[:, np.arange(len(LOADS)) != L[4]] > 1)):
            raise ValueError("unexpected flag")
        won = criterion(job.family, hits)
        if not np.array_equal(won, flags & 1):
            raise ValueError("incorrect outcome bit")
        chosen = flags[:, L[4], :, A["P4"]]
        alt = hits[:, L[4], :, A["P4"]] ^ ((chosen & 2) << 2)
        if not np.array_equal(criterion(job.family, alt), (chosen >> 2) & 1):
            raise ValueError("counterfactual bit")
        if count(buf[:, L[4], :, A["P4"], 2] & 8) != receipt["interventions"]["steps"]:
            raise ValueError("missing deletion trace")
        if (not np.array_equal(buf[:, :2, :, A["S3"], :2], buf[:, :2, :, A["P4"], :2])
                or not np.array_equal(buf[:, :3, :, A["P4"], :2], buf[:, :3, :, A["P6"], :2])):
            raise ValueError("load identity violation")
    if any(np.any(x < 0) for x in result.values()):
        raise ValueError("missing score")
    return result


def criterion(family, hits):
    if family == "switchyard":
        return ((hits & 12) == 12) & ((hits & 3) != 0)
    if family == "turntable":
        return (POPS[hits] >= 3) & ((hits & 8) != 0)
    if family not in DEV:
        raise ValueError("bad mechanism")
    return POPS[hits] >= 3


def pair(wins, i, j):
    x, y = wins[..., A[i]], wins[..., A[j]]
    return {"wins": count(x > y), "losses": count(x < y), "ties": count(x == y),
            "n": x.size, "delta": float((x-y).mean())}


def deletion(cube):
    flags = cube[:, L[4], :, A["P4"], 3]
    observed, erased = flags & 1, (flags >> 2) & 1
    return {"trials": flags.size, "present": count(cube[:, L[4], :, A["P4"], 2] & 8),
            "flips": count(flags & 2), "wins_original": count(observed),
            "wins_erased": count(erased), "lost": count(observed > erased),
            "rescued": count(observed < erased)}


def table_rows(panel, family, mode, cube, baseline):
    for load in LOADS:
        slab = cube[:, L[load]]
        wins = slab[..., 3] & 1
        for arm in ARMS:
            values = slab[..., A[arm], :]
            hits, present = values[..., 1], values[..., 2]
            challenge = pair(wins, arm, baseline)
            slots = arm in SLOTS
            yield dict(panel=panel, family=family, mode=mode, load=load, arm=arm,
                       trials=hits.size, successes=count(values[..., 3] & 1),
                       correct=int(POPS[hits].sum()), decisions=4*hits.size,
                       first_pair=int(POPS[hits & 3].sum()), second_pair=int(POPS[hits >> 2].sum()),
                       final_correct=count(hits & 8),
                       any_miss=count(present != 15) if slots else "",
                       final_present=count(present & 8) if slots else "",
                       final_wrong_present=count((present & 8) & ~hits) if slots else "",
                       reference=baseline, rescues=challenge["wins"], regressions=challenge["losses"])


def effects(cube, baseline):
    """Integer numerator per layout and fit. Loads remain paired in the bootstrap."""
    won = cube[..., 3] & 1
    seen = (cube[..., 2] >> 3) & 1

    def diff(x, i, j, load):
        return x[:, L[load], :, A[i]] - x[:, L[load], :, A[j]]

    def inter(x):
        return diff(x, "P4", "S3", 4) - diff(x, "P4", "S3", 3)

    def macro(i, j):
        return (won[..., A[i]]-won[..., A[j]]).sum(axis=1)

    flags = cube[:, L[4], :, A["P4"], 3]
    return {
        "capacity": (inter(won), 1),
        "presence": (inter(seen), 1),
        "feedback": (macro("ECHO", baseline), len(LOADS)),
        "credit": (macro("ECHO", "MUTE"), len(LOADS)),
        "cue": (macro("ECHO", "CUE"), len(LOADS)),
        "six": (diff(won, "P6", "P4", 6), 1),
        "erase": ((flags & 1) - ((flags >> 2) & 1), 1),
        "remaining": (diff(won, "P4", "LEAK", 4), 1),
        "simple": (macro(baseline, "LEAK"), len(LOADS))
    }


def weights(rng, copies, n):
    draws = rng.integers(n, size=(copies, n), dtype=np.int32)
    draws += n*np.arange(copies, dtype=np.int32)[:, None]
    return np.bincount(draws.ravel(), minlength=copies*n).reshape(copies, n).astype(np.float32)


def bootstrap(families, baseline, copies=COPIES):
    """One fit vector per replicate shared across families, one task vector per family."""
    arrays = [effects(cube, baseline) for cube in families]
    labels = list(arrays[0])
    values = [np.stack([x[0] for x in a.values()], axis=-1).astype(np.float32) for a in arrays]
    n, f, m = values[0].shape
    if any(x.shape != (n, f, m) for x in values):
        raise ValueError("unequal family panels")
    scales = np.array([x[1] for x in arrays[0].values()]) * n*f
    draws = np.zeros((len(values), copies, m), dtype=np.float32)
    rng = np.random.default_rng(RNG)
    fit = weights(rng, copies, f)
    for j, records in enumerate(values):
        for lo in range(0, copies, 512):
            chunk = draws[j, lo:lo+512]
            tasks = weights(rng, len(chunk), n)
            # These integer totals fit exactly even in float32. Do not construct
            # a giant replicates x tasks x fits x contrast array.
            sums = np.einsum("bn,nfm->bfm", tasks, records, optimize=False)
            chunk[:] = np.einsum("bf,bfm->bm", fit[lo:lo+len(chunk)], sums, optimize=False)
    result = {}
    for j, name in enumerate((*HELD, "macro")):
        is_macro = j == len(values)
        den = scales * (len(values) if is_macro else 1)
        counts = (sum(a.sum(axis=(0, 1)) for a in values) if is_macro else
                  values[j].sum(axis=(0, 1)))
        samples = draws.sum(axis=0) if is_macro else draws[j]
        q = np.quantile(samples, [ALPHA, .025, .975], axis=0, method="linear")
        result[name] = {}
        for i, label in enumerate(labels):
            result[name][label] = dict(
                numerator=int(counts[i]), denominator=int(den[i]), delta=float(counts[i]/den[i]),
                low=float(q[1, i]/den[i]), high=float(q[2, i]/den[i]),
                adjusted_low=float(q[0, i]/den[i]) if is_macro and i < 4 else None,
                degenerate=bool(np.ptp(samples[:, i]) == 0))
    return result


def summary_panel(cubes, baseline):
    families = [cubes[f, "mixed"] for f in HELD]
    all_rows = np.concatenate(families, axis=0)
    wins = all_rows[..., 3] & 1
    totals = {arm: count(wins[..., A[arm]]) for arm in ARMS}
    best_other = max((a for a in ARMS if a != "ECHO"), key=totals.get)
    return {"intervals": bootstrap(families, baseline), "totals": totals,
            "best_other": best_other, "n": wins[..., 0].size,
            "by_fit": {str(fit): {arm: count(wins[:, :, j, A[arm]]) for arm in ARMS}
                       for j, fit in enumerate(FITS)},
            "capacity": pair(wins[:, L[4]], "P4", "S3"),
            "six": pair(wins[:, L[6]], "P6", "P4"),
            "feedback": pair(wins, "ECHO", baseline),
            "credit": pair(wins, "ECHO", "MUTE"),
            "cue": pair(wins, "ECHO", "CUE"),
            "simple": pair(wins, baseline, "LEAK"),
            "deletion": deletion(all_rows),
            "versus_leak": {str(load): pair(wins[:, L[load]], "P4", "LEAK") for load in LOADS}}


def screens(stress, baseline):
    summary = {}
    for mode in MODES:
        block = np.concatenate([stress[f, mode] for f in HELD])
        wins = block[..., 3] & 1
        summary[mode] = {"trials": wins[..., 0].size,
                         "totals": {a: count(wins[..., A[a]]) for a in ARMS},
                         "feedback": pair(wins, "ECHO", baseline)}
    for f in HELD:
        mix = stress[f, "mixed"]
        if not np.array_equal(mix, stress[f, "permuted"]):
            raise ValueError("relabeling changed a decision, outcome or presence")
        for mode, counterpart in (("blackout", "MUTE"), ("invert", "INVERT")):
            if not np.array_equal(mix[..., A[counterpart], :], stress[f, mode][..., A["ECHO"], :]):
                raise ValueError("feedback intervention failed")
    return summary


def gates(panels, stress, lock):
    passed_a, passed_b = {}, {}
    for name, panel in panels.items():
        intervals = panel["intervals"]
        macro = intervals["macro"]
        for label in ("capacity", "presence"):
            r = macro[label]
            passed_a[name+"_"+label] = r["delta"] > 0 and r["adjusted_low"] > 0
        r = macro["feedback"]
        passed_b[name+"_difference"] = (r["numerator"]*50 >= r["denominator"] and
                                         r["adjusted_low"] > 0)
        passed_b[name+"_credit"] = macro["credit"]["adjusted_low"] > 0
        for fam in HELD:
            passed_b[name+"_"+fam] = intervals[fam]["feedback"]["delta"] > 0
    passed_b["clean_preserved"] = stress["clean"]["feedback"]["losses"] == 0
    passed_b["cap"] = max(v["total"] for v in lock["footprints"].values()) <= 6144
    return {"A": passed_a, "B": passed_b, "capacity_supported": all(passed_a.values()),
            "feedback_supported": all(passed_b.values())}


def analyze(out=HOME):
    lock = review(out)
    reference = lock["selection"]["selected"]
    receipts = read(out/"evidence"/"receipts.json")
    if sorted(receipts) != sorted(j.name for panel in (*PANELS, "stress") for j in jobs(panel)):
        raise ValueError("unexpected or missing receipts")
    reports, rows = {}, []
    for panel in ("valid", *PANELS, "stress"):
        cubes = load_panel(panel, out, lock, lock["validation"] if panel == "valid" else receipts)
        for (family, mode), cube in cubes.items():
            rows.extend(table_rows(panel, family, mode, cube, reference))
        if panel in PANELS:
            reports[panel] = summary_panel(cubes, reference)
        if panel == "stress":
            stress = screens(cubes, reference)
    all_records = list(receipts.values()) + list(lock["validation"].values())
    parity = {key: sum(r["traces"][key] for r in all_records) for key in ("steps", "episodes")}
    parity["deletions"] = sum(r["interventions"]["steps"] for r in all_records)
    parity["shards"] = len(all_records)
    summary = {"lock": digest(dumps(lock)), "reference": reference, "panels": reports,
               "stress": stress, "gates": gates(reports, stress, lock), "parity": parity,
               "bootstrap": {"copies": COPIES, "alpha": ALPHA, "seed": RNG}}
    buf = io.StringIO()
    writer = csv.DictWriter(buf, fieldnames=list(rows[0]), lineterminator="\n")
    writer.writeheader()
    writer.writerows(rows)
    save(out/"evidence"/"table.csv", buf.getvalue().encode())
    save(out/"evidence"/"summary.json", summary)
    return summary


if __name__ == "__main__":
    result = analyze()
    print(result["gates"], result["parity"])
    for key, panel in result["panels"].items():
        print(key, panel["totals"])
        for label, row in panel["intervals"]["macro"].items():
            print(label, f"{row['delta']*100:+.3f}", row["adjusted_low"])
