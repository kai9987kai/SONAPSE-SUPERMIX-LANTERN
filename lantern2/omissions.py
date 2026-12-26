"""Enumerate every single and paired omission on one verified replay branch."""
from itertools import combinations

from .abi import decode
from .check import models
from .design import DECISIONS
from .io import dumps, save
from .replay import Branch, LIMIT, SIDES, replay, scenario, strict_json, verify_replay

SCHEMA = "LNT2-omissions/1"
REPORT_LIMIT = 2 * 1024 * 1024


def eligible(doc, side):
    """Inputs that can be removed with the current one-edit-per-tick grammar."""
    occupied = {e["tick"] for e in doc["edits"] if e["side"] == side and e["kind"] == "erase"}
    signals, blocked = [], 0
    for tick, row in enumerate(doc["trace"][side][:DECISIONS[-1]]):
        frame = decode(bytes.fromhex(row[0]))
        for port in (1, 2, 3, 7):
            if not frame[port]:
                continue
            if tick in occupied:
                blocked += 1
            else:
                signals.append(dict(tick=tick, key=frame[0], port=port, value=frame[port]))
    return signals, blocked


def omit(doc, side, signals, drop):
    """Compose edits on the current branch, merging simultaneous channel losses."""
    by_tick = {}
    for i in drop:
        at, port = signals[i]["tick"], signals[i]["port"]
        if port == 7:
            by_tick[at] = dict(tick=at, side=side, kind="receipt", value=0)
        else:
            if at not in by_tick:
                votes = list(decode(bytes.fromhex(doc["trace"][side][at][0]))[1:4])
                by_tick[at] = dict(tick=at, side=side, kind="votes", value=votes)
            by_tick[at]["value"][port-1] = 0
    other = [e for e in doc["edits"] if e["side"] != side or e["tick"] not in by_tick]
    return sorted(other+list(by_tick.values()), key=lambda e: (e["tick"], e["side"]))


def scan(raw, side="A", *, use_native=True):
    if side not in SIDES:
        raise ValueError("choose controller A or B")
    doc, original = verify_replay(raw, use_native)
    config = doc["config"]
    mission = scenario(config)
    blob = models()[config["fit"], config[side]]
    signals, blocked = eligible(doc, side)
    base, hits, won = original[side]
    singles, rows = set(), []
    for size in (1, 2):
        for drop in combinations(range(len(signals)), size):
            edits = omit(doc, side, signals, drop)
            agent = Branch(blob, [e for e in edits if e["side"] == side], use_native)
            choices, correct, win = mission.run(agent)
            first = next((t for i, t in enumerate(DECISIONS) if (choices ^ base) & 1 << i), None)
            reroute = any(agent.rows[t][0][:2] != doc["trace"][side][t][0][:2] for t in DECISIONS)
            flip = win != won
            minimal = flip and singles.isdisjoint(drop)
            if size == 1 and flip:
                singles.add(drop[0])
            rows.append(dict(drop=list(drop), choices=choices, hits=correct, win=win, first=first,
                             rerouted=reroute, flipped=flip, minimal=minimal))
    return dict(schema=SCHEMA, source=doc, side=side, signals=signals, blocked=blocked,
                baseline=dict(choices=base, hits=hits, win=won), trials=rows)


def verify_report(raw, *, use_native=True):
    if type(raw) is not bytes or len(raw) > REPORT_LIMIT:
        raise ValueError("omission report limit 2 MiB")
    obj = strict_json(raw)
    if not isinstance(obj, dict) or obj.get("schema") != SCHEMA or "source" not in obj or "side" not in obj:
        raise ValueError("invalid omission report")
    try:
        result = scan(dumps(obj["source"]), obj["side"], use_native=use_native)
        if dumps(obj) != dumps(result):
            raise ValueError("omission report disagrees with recomputation")
    except RecursionError as exc:
        raise ValueError("invalid omission report") from exc
    return result


def branch(report, number, *, use_native=True):
    if type(number) is not int or not 1 <= number <= len(report["trials"]):
        raise ValueError("trial number outside this scan")
    row, doc, side = report["trials"][number-1], report["source"], report["side"]
    edits = omit(doc, side, report["signals"], row["drop"])
    at = row["first"] or report["signals"][row["drop"][0]]["tick"]
    export, result = replay(doc["config"], edits, at, use_native)
    if result[side] != (row["choices"], row["hits"], row["win"]):
        raise ValueError("omission outcome changed")
    return export


def command(args):
    if (args.trial is None) != (args.export is None):
        raise ValueError("use --trial NUMBER with --export BRANCH.json")
    if args.verify and args.side is not None:
        raise ValueError("the report already specifies a side")
    cap = REPORT_LIMIT if args.verify else LIMIT
    with args.file.open("rb") as f:
        raw = f.read(cap+1)
    result = verify_report(raw) if args.verify else scan(raw, args.side or "A")
    selected = branch(result, args.trial) if args.trial is not None else None
    if args.out:
        save(args.out, result)
    if selected:
        save(args.export, selected)
    trials = result["trials"]
    minimal = [i+1 for i, row in enumerate(trials) if row["minimal"]]
    n = len(result["signals"])
    singles = sum(row["flipped"] for row in trials[:n])
    pairs = sum(row["flipped"] for row in trials[n:])
    print("Side", result["side"], "started with", "PASS" if result["baseline"]["win"] else "FAIL")
    print(f"{n} signals, {result['blocked']} excluded by manual erasures, {len(trials)} trials")
    print(f"{singles} single flips, {pairs} pair flips, {len(minimal)-singles} require both omissions")
    if minimal:
        print("First minimal trial numbers", *minimal[:10])
