"""Deterministic exogenous layouts. Only encoded frames cross the policy boundary."""
from dataclasses import dataclass
from hashlib import sha256
from random import Random
from struct import pack

from .abi import CHOOSE, frame
from .design import DECISIONS, DEV, HELD, HORIZON, LOADS, STRESS, VERSION

RECEIPTS = (20, 21, 37, 39)
SLOTS = (*range(12), *range(22, 30))
BLANK = (0, 0, 0)


def seed(panel, family, index, label, fit=None):
    key = f"{VERSION}|{panel}|{family}|{fit}|{index}|{label}"
    return sha256(key.encode("ascii")).digest()


def layout(panel, family, index, fit=None):
    """Roll six latent objects once. Select nested subsets only at projection."""
    if family not in DEV+HELD or type(index) is not int or index < 0 or index >= 2**32:
        raise ValueError("unknown family or index")
    base = seed(panel, family, index, "world", fit)
    rng = Random(int.from_bytes(base, "little"))
    order = tuple(rng.sample(range(6), 6))
    signs = tuple(rng.choice((-1, 1)) for _ in order)
    drift = tuple(rng.randrange(1000) for _ in order)
    schedule = tuple(i for _ in range(3) for i in rng.sample(range(6), 6))
    schedule += tuple(rng.sample(range(6), 2))
    # Three independent drop/error draws and a shared fault draw per pulse.
    draws = tuple(tuple(rng.randrange(1000) for _ in range(7)) for _ in SLOTS)
    idle = tuple(rng.randrange(60) for _ in range(HORIZON))
    acknowledgements = tuple(i for p in (0, 2) for i in rng.sample([p, p+1], 2))
    return Layout(base, family, order, signs, drift, schedule, draws, idle, acknowledgements)


@dataclass(frozen=True, slots=True)
class Layout:
    uid: bytes
    family: str
    order: tuple
    signs: tuple
    drift: tuple
    schedule: tuple
    draws: tuple
    idle: tuple
    acknowledgements: tuple

    def fingerprint(self):
        """All realized base draws without seed, split, family or load."""
        numbers = (*self.order, *self.signs, *self.drift, *self.schedule,
                   *(v for row in self.draws for v in row), *self.idle, *self.acknowledgements)
        return sha256(pack(f"<{len(numbers)}h", *numbers)).digest()

    def project(self, load, mode="mixed"):
        if load not in LOADS or mode not in ("mixed", *STRESS):
            raise ValueError("unknown load or mode")
        keys = self.order[:load]
        if mode == "permuted":
            keys = tuple((k*5 + 3) % 6 for k in keys)
        change = {"clean": 0, "volatile": 700}.get(mode, 210)
        after = tuple(-s if d < change else s for s, d in zip(self.signs, self.drift))
        tape = [frame(keys[i % load]) for i in self.idle]
        for tick, obj, draws in zip(SLOTS, self.schedule, self.draws):
            if obj >= load:
                continue
            truth = self.signs[obj] if tick < 20 else after[obj]
            if mode == "clean":
                votes = (truth,) * 3
            elif mode == "silent":
                votes = BLANK
            else:
                # Common faults correlate sensors. A burst also persists across a sweep.
                shared = draws[6] < 85
                if mode == "burst":
                    shared = self.draws[0 if tick < 6 else 6 if tick < 12 else 12][6] < 375
                votes = tuple(
                    0 if draws[2*j] < 300 else
                    truth * (-1 if shared ^ (draws[2*j+1] < err) else 1)
                    for j, err in enumerate((85, 155, 245)))
            tape[tick] = frame(keys[obj], votes)
        link = 0 if mode in ("blackout", "silent") else -1 if mode == "invert" else 1
        return Mission(self.family, keys, self.signs[:load], after[:load], tuple(tape),
                       self.acknowledgements, link)


@dataclass(frozen=True, slots=True)
class Mission:
    family: str
    keys: tuple
    before: tuple
    after: tuple
    tape: tuple
    ack: tuple
    link: int

    def route(self, a, b):
        """Addresses in latent order. Both first actions have been issued."""
        n = len(self.keys)
        if self.family == "relay":
            return 0, 1
        if self.family == "offset":
            return 2 % n, 3 % n
        if self.family == "turntable":
            first = (1+a) % n
            return first, (first+b) % n
        if self.family == "switchyard":
            return (0, 1) if a == b else (1, 0)
        raise ValueError("no such mechanism")

    def success(self, correct):
        if self.family == "switchyard":
            return (correct & 12) == 12 and (correct & 3) != 0
        return correct.bit_count() >= 3 and (self.family != "turntable" or bool(correct & 8))

    def run(self, policy, *, tape_out=None, before_choice=None, observe=None):
        """Closed loop. Optional observer receives public history only. Always reset."""
        policy.reset()
        addresses = [0, 1]
        actions = []
        correct = choices = 0
        prev = d = receipt = 0
        for tick, default in enumerate(self.tape):
            decision = tick in DECISIONS
            if decision:
                obj = addresses[d]
                key = self.keys[obj]
                raw = frame(key, legal=CHOOSE, prev=prev)
                if before_choice is not None:
                    before_choice(d, key)
            elif tick in RECEIPTS:
                j = self.ack[receipt]
                receipt += 1
                feedback = self.link * (1 if correct & (1 << j) else -1)
                raw = frame(self.keys[addresses[j]], prev=prev, reward=feedback)
            elif prev:
                raw = default[:6] + bytes((prev, 0))
            else:
                raw = default
            action = policy.step(raw)
            if tape_out is not None:
                tape_out.extend(raw)
            if observe is not None:
                observe(tick, raw, action)
            if decision:
                if action not in (1, 2):
                    raise ValueError("illegal choice")
                signed = 2*action - 3
                actions.append(signed)
                choices |= (action - 1) << d
                target = (self.before if d < 2 else self.after)[obj]
                correct |= int(signed == target) << d
                d += 1
                if d == 2:
                    addresses.extend(self.route(*actions))
            elif action != 0:
                raise ValueError("illegal wait")
            prev = action
        return choices, correct, self.success(correct)
