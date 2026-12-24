"""Two internal transfer families. No development task construction or policy."""

from dataclasses import dataclass
from random import Random

from lantern.abi import frame
from lantern.envs.base import Episode, MODES, fingerprint

FAMILIES = ("resource", "async")
VERSION = 1


@dataclass(frozen=True, slots=True)
class Script:
    horizon: int
    turns: tuple
    stations: tuple
    needs: tuple
    acknowledgements: tuple
    events: tuple
    full_view: bool
    random_pay: tuple
    hashes: tuple


class Resource(Episode):
    """Signed charge, path-dependent toll and final inverter discharge."""

    def _reset(self):
        self._units = self._polarity = 0

    def _packet(self):
        if self._t == self._plan.turns[2] and self._plan.full_view:
            return frame(self._plan.stations[0], (2 * self._polarity - 3,) * 3, 6, 0, 0)
        return self._plan.events[self._t]

    @property
    def oracle(self):
        if self.frame is None or self.frame[5] == 1:
            return 0
        return self._plan.needs[self._n] if self._n < 2 else self._polarity

    def _transition(self, action):
        if not action:
            return 0
        efficient = action == self.oracle
        if self._n == 0:
            self._units = 3 if efficient else 2
            self._polarity = action
        elif self._n == 1:
            self._units -= 1 if efficient else 2
        else:
            if not self._units:
                self.failure = "power_exhausted"
                return -1
            self._units -= 1
            if not efficient:
                self.failure = "polarity_mismatch"
        return 1 if efficient else -1


class Async(Episode):
    """Two in-flight requests with independent delays. One final service slot."""

    def _reset(self):
        self._requests = [0, 0]
        self._accepted = [False, False]
        self._service = None

    def _packet(self):
        p = self._plan
        if self._t == p.turns[2]:
            # Prioritize the earliest rejected request. If both are accepted,
            # the most recently acknowledged object still needs a commit.
            order = sorted((0, 1), key=p.acknowledgements.__getitem__)
            i = self._service = order[0] if not self._accepted[order[0]] else order[1]
            val = 2 * p.needs[i] - 3 if p.full_view else 0
            return frame(p.stations[i], (val,) * 3, 6, 0, 0)
        return p.events[self._t]

    @property
    def oracle(self):
        if self.frame is None or self.frame[5] == 1:
            return 0
        return self._plan.needs[self._n if self._n < 2 else self._service]

    def _transition(self, action):
        if action:
            if self._n == 2:
                self._accepted[self._service] = action == self.oracle
                if not all(self._accepted):
                    self.failure = ("unserved_object" if not self._accepted[1 - self._service]
                                    else "commit_rejected")
                return -1 if self.failure else 1
            self._requests[self._n] = action
        p = self._plan
        for i in (0, 1):
            if self._t + 1 == p.acknowledgements[i]:
                self._accepted[i] = self._requests[i] == p.needs[i]
                return 1 if self._accepted[i] else -1
        return 0


def make(family, seed, mode="mixed"):
    """Build a separate internal task. Stochastic events are action independent."""
    if family not in FAMILIES or mode not in MODES:
        raise ValueError((family, mode))
    rng = Random(seed)
    length = {"x2": 36, "x4": 72}.get(mode, 18)
    scale = length // 18
    a = rng.randint(6 * scale, 7 * scale)
    b = rng.randint(10 * scale, 11 * scale)
    c = length - 2
    left, right, d0, d1 = rng.sample(range(4), 4)
    devices = (left, right)
    needs = (rng.randint(1, 2), rng.randint(1, 2))
    first = rng.randint(0, scale)
    if family == "resource":
        second = rng.randint(a + 1, b - 2)
        ack = ()
    else:
        second = rng.randint(3 * scale, 4 * scale)
        x = rng.choice([t for t in range(a + 2, c - 1) if t != b])
        y = rng.choice([t for t in range(b + 2, c) if t != x])
        ack = (x, y)

    # The evaluator has its own two-packet telemetry and fault process.
    unreliable = rng.randrange(3)
    bad_interval = rng.randrange(2)
    events, layout, latent, schedule = [], [], [], []
    for tick in range(length):
        sign = 1
        if tick in (a, b, c):
            obj = int(tick == b)
            k, sign, kind = devices[obj], 2 * needs[obj] - 3, 2
            observations = (sign if mode == "clean" else 0,) * 3
        elif tick in ack:
            k, kind = devices[ack.index(tick)], 3
            observations = (0, 0, 0)
        elif tick in (first, first + 1, second, second + 1):
            obj = int(tick >= second)
            k, sign, kind = devices[obj], 2 * needs[obj] - 3, 1
            bad = (unreliable + obj) % 3
            if mode in ("clean", "partial"):
                mask = rng.choice((3, 5, 6, 7))
                observations = tuple(sign if mask & (1 << j) else 0 for j in range(3))
            elif mode == "erase" and obj:
                observations = (0, 0, 0)
            elif mode == "conflict":
                observations = tuple(-sign if j == bad else sign for j in range(3))
            else:
                mask = rng.choice((1, 2, 3, 4, 5, 6, 7, 7, 7))
                common = rng.random() < .09 or (mode == "burst" and obj == bad_interval)
                observations = tuple(
                    (sign * (-1 if common ^ (rng.random() < (.38 if j == bad else .06))
                             else 1)) if mask & (1 << j) else 0
                    for j in range(3)
                )
        else:
            k, kind = rng.choice((d0, d1)), 0
            mask = rng.randrange(1 if mode == "dense" else 0, 8)
            sign = rng.choice((-1, 1))
            observations = tuple(sign if mask & (1 << j) else 0 for j in range(3))
        if mode == "permute":
            observations = observations[1:] + observations[:1]
        events.append(frame(k, observations, 6 if kind == 2 else 1, 0, 0))
        # The final object and reading are functions of earlier actions, not
        # new random draws. Include the branch-generating data in the hashes.
        layout.append((k if tick != c else -1, kind))
        latent.append((k if tick != c else -1, sign))
        schedule.append(tuple(sign * v for v in observations))
    pay = tuple(rng.choice((-1, 1)) for _ in range(3)) if mode == "random_reward" else ()
    hashes = (fingerprint([layout]), fingerprint([latent]), fingerprint([schedule]))
    spec = Script(length, (a, b, c), devices, needs, ack, tuple(events), mode == "clean", pay, hashes)
    return (Resource if family == "resource" else Async)(spec)
