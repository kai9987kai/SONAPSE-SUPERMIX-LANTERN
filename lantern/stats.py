"""Paired analysis locked by PROTOCOL.md. Input may be a one-pass shard stream."""
from collections import Counter
import csv
import io
from pathlib import Path

import numpy as np

from .baselines import ARMS, SEEDS, STRONG
from .common import dump, read, write
from .roster import design

REPLICATES = 32768
RNG_SEED = 241226
ALPHA = .05 / 7
CAP = 6144
NAMES = tuple(ARMS)
ARM = {name: i for i, name in enumerate(NAMES)}
FIT = {seed: i for i, seed in enumerate(SEEDS)}
CANDIDATE = ARM["C1"]
COMPONENTS = ("model", "state", "stack", "constants", "io")


def _collect(records, expected):
    """Validate the full Cartesian product, storing just binary outcomes by task."""
    cubes = {k: np.full((n, len(FIT), len(ARM)), -1, dtype=np.int8)
             for k, n in expected.items()}
    index = {k: {} for k in expected}
    owners, totals, failures = {}, {}, {}
    for r in records:
        key = (r["panel"], r["family"], r["mode"])
        seed, fit, arm = int(r["seed"]), int(r["fit"]), r["arm"]
        if key not in expected or arm not in ARM or fit not in FIT:
            raise ValueError("unknown stratum, fit or arm")
        if owners.setdefault(seed, key) != key:
            raise ValueError("reused task seed")
        order = index[key]
        j = order.setdefault(seed, len(order))
        cube = cubes[key]
        if j >= len(cube) or cube[j, FIT[fit], ARM[arm]] != -1:
            raise ValueError("extra task or duplicate paired outcome")
        y, steps, reward = int(r["success"]), int(r["steps"]), int(r["reward"])
        if y not in (0, 1) or steps <= 0:
            raise ValueError("invalid outcome")
        cube[j, FIT[fit], ARM[arm]] = y
        counter = totals.setdefault((key, arm), [0, 0])
        counter[0] += reward
        counter[1] += steps
        if not y:
            cause = r["failure"] or "unspecified"
            fail = failures.setdefault((*key, arm, cause), [0, (seed, fit)])
            fail[0] += 1
            fail[1] = min(fail[1], (seed, fit))
    for key, cube in cubes.items():
        if (cube < 0).any():
            raise ValueError(f"missing paired outcomes for {key}")
        # Canonical task order keeps the bootstrap independent of shard completion.
        cubes[key] = cube[np.argsort(list(index[key]))]
    failure_rows = [
        dict(panel=p, family=f, mode=m, arm=a, cause=c, count=count,
             example_seed=seed, example_fit=fit)
        for (p, f, m, a, c), (count, (seed, fit)) in sorted(failures.items())
    ]
    return cubes, totals, failure_rows


def _weights(rng, b, n):
    """Counts for b independent size-n samples with replacement."""
    draws = rng.integers(n, size=(b, n), dtype=np.int32)
    draws += np.arange(b, dtype=np.int32)[:, None] * n
    return np.bincount(draws.ravel(), minlength=b*n).reshape(b, n).astype(np.float32)


def _resample(rng, delta, fit_weights):
    # Sum exact small integers (absolute total <= 5,120). Non-BLAS reductions
    # avoid implicit thread pools. Never allocate replicates x tasks x fits.
    out = np.empty((len(fit_weights), len(ARM)), dtype=np.float32)
    for lo in range(0, len(out), 512):
        chunk = out[lo:lo+512]
        weights = _weights(rng, len(chunk), len(delta))
        sums = np.einsum("bn,nfa->bfa", weights, delta, optimize=False)
        chunk[:] = np.einsum("bf,bfa->ba", fit_weights[lo:lo+512], sums, optimize=False)
    return out


def _intervals(draws, denominator):
    # Work in paired count units until the final division to avoid rounding
    # an exact +0.05 into a failed threshold comparison.
    pct = np.quantile(draws, [ALPHA, .025, .975], axis=0, method="linear")
    return pct / denominator, np.ptp(draws, axis=0) == 0


def _bootstrap(rng, families):
    """Crossed fit/task bootstrap, then equal-family hierarchical macro."""
    if len({len(v) for v in families.values()}) != 1:
        raise ValueError("unequal family denominators")
    fits = _weights(rng, REPLICATES, len(FIT))
    multiplicity = _weights(rng, REPLICATES, len(families))
    macro = np.zeros((REPLICATES, len(ARM)), dtype=np.float32)
    result = {}
    for i, (family, cube) in enumerate(sorted(families.items())):
        delta = (cube[:, :, CANDIDATE, None] - cube).astype(np.float32)
        draws = _resample(rng, delta, fits)
        denominator = len(cube) * len(FIT)
        result[family] = _intervals(draws, denominator)
        keep = multiplicity[:, i] > 0
        macro[keep] += draws[keep]
        # Repeated family copies get fresh tasks but retain the same fit draw.
        for copy in range(1, len(families)):
            again = multiplicity[:, i] > copy
            if again.any():
                macro[again] += _resample(rng, delta, fits[again])
    result["macro"] = _intervals(macro, denominator * len(families))
    return result


def _row(panel, family, mode, arm, cube, interval, totals, profile):
    j = ARM[arm]
    success = cube[:, :, j]
    delta = cube[:, :, CANDIDATE] - success
    rescues, losses = int((delta > 0).sum()), int((delta < 0).sum())
    n = success.size
    wins = int(success.sum())
    reward, steps = totals
    q, constant = interval
    return dict(
        panel=panel, family=family, mode=mode, arm=arm, budget_bytes=CAP,
        tasks=len(cube), fits=len(FIT), successes=wins, runs=n,
        success_rate=wins/n, failures=n-wins, rescues=rescues, losses=losses,
        ties=n-rescues-losses, tasks_with_loss=int((delta < 0).any(axis=1).sum()),
        c1_minus_arm=(rescues-losses)/n, ci95_low=float(q[1,j]), ci95_high=float(q[2,j]),
        constant_bootstrap=bool(constant[j]), reward_sum=reward, mean_reward=reward/n,
        steps_sum=steps, mean_steps=steps/n, probes=0,
        **{k+"_bytes": profile[k] for k in COMPONENTS + ("total",)},
        median_ns=profile["median_ns"], p95_ns=profile["p95_ns"],
        estimated_run_ns=profile["median_ns"]*steps/n,
    )


def _gate(row, lower):
    clean = row["panel"] == "clean"
    macro = row["family"] == "macro"
    result = {k: row[k] for k in (
        "panel", "family", "tasks", "runs", "rescues", "losses", "tasks_with_loss",
        "c1_minus_arm", "ci95_low", "ci95_high", "constant_bootstrap")}
    result.update(comparator=row["arm"], comparator_wins=row["successes"],
                  c1_wins=row["successes"]+row["rescues"]-row["losses"],
                  adjusted_lower=float(lower), method="paired bootstrap")
    if clean and not row["failures"]:
        preserved = row["tasks_with_loss"] == 0
        # Bound on at least one loss across all five fits at a task conditional
        # on fitted models. Only use the zero-event formula when no loss occurred.
        bound = 1 - ALPHA ** (1 / row["tasks"]) if preserved else None
        result.update(method="clean ceiling, exact paired preservation",
                      zero_loss_upper=bound, adjusted_lower=-bound if preserved else None,
                      passed=preserved and bound < .01)
    else:
        result["passed"] = bool(not row["constant_bootstrap"] and
                                lower > (-.01 if clean else 0) and
                                (clean or not macro or row["c1_minus_arm"] >= .05))
    return result


def _frontier(group):
    """Success/byte frontier. Retain all exact ties, without a latency tiebreak."""
    return [r for r in group if not any(
        other["total_bytes"] <= r["total_bytes"] and other["successes"] >= r["successes"]
        and (other["total_bytes"] < r["total_bytes"] or other["successes"] > r["successes"])
        for other in group)]


def _csv(path, rows, fields=None):
    buf = io.StringIO(newline="")
    writer = csv.DictWriter(buf, fieldnames=fields or list(rows[0]), lineterminator="\n")
    writer.writeheader()
    writer.writerows(rows)
    write(path, buf.getvalue().encode("utf8"))


def analyze(records, outdir):
    """Write paired estimates and evidence gates. No conclusions about external replication."""
    dev = read("results/development.json")
    profiles = dev["profiles"]
    if any(dev[k] not in STRONG for k in ("primary", "clean")):
        raise ValueError("invalid validation comparator")
    for arm in ARM:
        p = profiles[arm]
        if p["total"] != sum(p[k] for k in COMPONENTS) or not 0 < p["total"] <= CAP:
            raise ValueError(f"invalid byte ledger for {arm}")
    expected = Counter((p, f, m) for p, f, m, _ in design(True))
    cubes, totals, failures = _collect(records, expected)
    rng = np.random.default_rng(RNG_SEED)
    rows, frontier, gates, panels = [], [], {}, {}
    for panel, mode in sorted({(p, m) for p, f, m in cubes}):
        families = {f: cube for (p, f, m), cube in cubes.items() if (p, m) == (panel, mode)}
        intervals = _bootstrap(rng, families)
        comparator = dev["clean" if panel == "clean" else "primary"]
        all_tasks = np.concatenate([families[k] for k in sorted(families)])
        for family in sorted(families) + ["macro"]:
            combined = family == "macro"
            cube = all_tasks if combined else families[family]
            group = []
            for arm in ARM:
                sums = [totals[((panel, f, mode), arm)]
                        for f in (families if combined else [family])]
                values = tuple(map(sum, zip(*sums)))
                row = _row(panel, family, mode, arm, cube, intervals[family], values,
                           profiles[arm])
                row["validation_comparator"] = arm == comparator
                is_gate = arm == comparator and (
                    panel in ("primary", "confirm") or (panel == "clean" and combined))
                gate = None
                if is_gate:
                    gate = _gate(row, intervals[family][0][0, ARM[arm]])
                    gates[panel + "/" + family] = gate
                row["adjusted_lower"] = gate["adjusted_lower"] if gate else None
                row["gate_passed"] = gate["passed"] if gate else None
                group.append(row)
            rows.extend(group)
            frontier.extend(_frontier(group))
            if combined and panel != "stress":
                panels[panel] = dict(
                    comparator=comparator, tasks=len(cube), runs=len(cube)*len(FIT),
                    successes={r["arm"]: r["successes"] for r in group},
                    c1_minus_comparator_by_fit={
                        str(seed): float((cube[:, i, CANDIDATE] -
                                          cube[:, i, ARM[comparator]]).mean())
                        for seed, i in FIT.items()},
                )
    if len(gates) != 7:
        raise ValueError("incomplete gate set")
    primary_bytes = profiles[dev["primary"]]["total"]
    candidate_bytes = profiles["C1"]["total"]
    summary = dict(
        primary=dev["primary"], clean=dev["clean"], panels=panels, gates=gates,
        statistical_pass=all(g["passed"] for g in gates.values()),
        cap_bytes=CAP, all_within_cap=True, c1_bytes=candidate_bytes,
        primary_comparator_bytes=primary_bytes,
        memory_pass=candidate_bytes <= primary_bytes,
        replicates=REPLICATES, seed=RNG_SEED, adjusted_alpha=ALPHA,
        power=dev.get("power"),
        scope="Statistical and memory checks only. Capability and replication require separate evidence.",
        units="Rates and differences are fractions. Rescues mean C1 wins and the row arm loses. "
              "Counts are task by fit. Estimates use task clusters crossed with jointly resampled fits. "
              "Macro also resamples families. Stress and 95% intervals are descriptive. "
              "Projected time is mean steps times measured median batch ns per step.",
    )
    outdir = Path(outdir)
    _csv(outdir / "table.csv", rows)
    _csv(outdir / "frontier.csv", frontier)
    _csv(outdir / "failures.csv", failures, [
        "panel", "family", "mode", "arm", "cause", "count", "example_seed", "example_fit"])
    dump(outdir / "summary.json", summary)
    return summary
