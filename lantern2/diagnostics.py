"""Descriptive mechanism audit. Scores and routing are fixed before stratification."""
from collections import Counter

import numpy as np

from .analysis import A, L, count, load_panel
from .design import HELD, HOME, LOADS, PANELS
from .io import read, save
from .seal import review
from .world import layout


def compare_credit(panel, cubes):
    categories = {label: Counter() for label in ("new_key", "stable_return", "changed_return")}
    for family in HELD:
        cube = cubes[family, "mixed"]
        for index, block in enumerate(cube):
            base = layout(panel, family, index)
            for load, slab in zip(LOADS, block):
                m = base.project(load)
                for row in slab.tolist():
                    a, b = row[A["ECHO"]], row[A["MUTE"]]
                    if ((a[0]^b[0]) & 3) or ((a[1]^b[1]) & 3):
                        raise ValueError("unmatched pre-feedback trajectory")
                    addresses = m.route(1 if a[0] & 1 else -1, 1 if a[0] & 2 else -1)
                    for j, key in enumerate(addresses, 2):
                        label = ("new_key" if key > 1 else "stable_return"
                                 if m.after[key] == m.before[key] else "changed_return")
                        bin_ = categories[label]
                        x, y = (a[1] >> j) & 1, (b[1] >> j) & 1
                        bin_["decisions"] += 1
                        bin_["echo_correct"] += x
                        bin_["mute_correct"] += y
                        bin_["only_echo_correct"] += int(x > y)
                        bin_["only_mute_correct"] += int(x < y)
    return {key: dict(values) for key, values in categories.items()}


def first_split(x):
    """After a different command the route may differ. Count only the first disagreement."""
    a, b = x[:, L[4], :, A["P4"]], x[:, L[4], :, A["S3"]]
    diff = (a[..., 0]^b[..., 0]).astype(np.int16)
    flag = diff & -diff
    got_a, got_b = (a[..., 2]&flag) != 0, (b[..., 2]&flag) != 0
    return {
        "trials": diff.size, "different": count(diff),
        "by_choice": [count(flag == (1 << j)) for j in range(4)],
        "only_P4": count(got_a & ~got_b), "only_S3": count(got_b & ~got_a),
        "both": count(got_a & got_b), "neither": count((diff != 0) & ~got_a & ~got_b),
        "same_success_bit": count((diff != 0) & (((a[..., 3]^b[..., 3]) & 1) == 0))
    }


def study(out=HOME):
    lock = review(out)
    receipts = read(out/"evidence/receipts.json")
    report = {}
    for panel in PANELS:
        cubes = load_panel(panel, out, lock, receipts)
        x = np.concatenate([cubes[f, "mixed"] for f in HELD])
        report[panel] = {
            "first_split_4": first_split(x),
            "P6_LAST_choice_disagreements": count(x[..., A["P6"], 0] != x[..., A["LAST"], 0]),
            "echo_mute_first_pair_same": x[..., 0, 0].size,
            "echo_mute_after_pair": compare_credit(panel, cubes)
        }
    save(out/"evidence/mechanisms.json", report)
    return report


if __name__ == "__main__":
    print(study())
