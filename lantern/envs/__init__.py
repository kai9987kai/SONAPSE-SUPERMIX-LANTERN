"""Development-only tasks. No evaluator generator is imported here."""

from dataclasses import dataclass
from random import Random

from lantern.abi import frame
from .base import Episode, FIXTURES, MODES, fingerprint

FAMILIES = ("fork", "switch", "sensor", "binding")
VERSION = 1


@dataclass(frozen=True, slots=True)
class Plan:
    family: str
    horizon: int
    turns: tuple
    paths: tuple
    signs: tuple
    random_pay: tuple
    hashes: tuple


def _choice(sign):
    return 2 if sign == 1 else 1


class Development(Episode):
    def _reset(self):
        self._path = self._first = 0

    def _packet(self):
        return self._plan.paths[self._path][self._t]

    @property
    def oracle(self):
        if self.frame is None or self.frame[5] == 1:
            return 0
        signs = self._plan.signs
        if not self._n:
            return _choice(signs[0])
        if self._plan.family == "binding":
            # The first selection physically sets the polarity of the lock.
            return _choice(signs[1] * signs[0] * self._first)
        return _choice(signs[1 + self._path])

    def _transition(self, action):
        if not action:
            return 0
        family = self._plan.family
        right = action == self.oracle
        if not self._n:
            self._first = 2 * action - 3
            if family == "fork":
                self._path = action - 1
            if family == "binding":
                return 0  # No acknowledgement until both selections are made.
        if family == "binding":
            if self._first != self._plan.signs[0]:
                self.failure = "wrong_binding"
            elif not right:
                self.failure = "lock_closed"
            return -1 if self.failure else 1
        if not right and not self.failure:
            self.failure = {
                "fork": ("dead_end", "missed_exit"),
                "switch": ("initial_rule", "final_rule"),
                "sensor": ("no_link", "link_lost"),
                "fixture": ("wrong_bit",),
            }[family][self._n]
        return 1 if right else -1


def _pack(key, votes, turn=False):
    return frame(key, votes, 6 if turn else 1, 0, 0)


def _fixture(seed, mode):
    rng = Random(seed // 2)
    key, sign = rng.randrange(4), 1 if seed & 1 else -1
    cue = rng.randrange(4)
    others = [k for k in range(4) if k != key]
    packets, context = [], []
    for t in range(18):
        k, bit = rng.choice(others), rng.choice((-1, 1))
        mask = rng.randrange(8)
        if t == cue:
            k, bit, mask = key, sign, 7 if mode in ("twins", "latch") else 0
        if t == 16:
            k, bit, mask = key, sign, 0
        context.append((k, bit))
        packets.append(_pack(k, tuple(bit if mask & (1 << i) else 0 for i in range(3)), t == 16))
    hashes = (fingerprint(cue, [p[0] for p in packets]),
              fingerprint(context), fingerprint([p[4] for p in packets]))
    return Development(Plan("fixture", 18, (16,), (tuple(packets),), (sign,), (), hashes))


def _read(rng, sign, ranking, mode, phase, invert):
    """A hidden, changing reliability order with common and local errors."""
    masks = (3, 5, 6, 7)
    if mode in ("clean", "partial"):
        mask = rng.choice(masks)
        return tuple(sign if mask & (1 << i) else 0 for i in range(3))
    if mode == "conflict":
        return tuple(sign if i != ranking[-1] else -sign for i in range(3))
    # Draw all three local disturbances even when a channel is offline.
    rank = [0, 0, 0]
    for index, sensor in enumerate(ranking):
        rank[sensor] = index
    mask = rng.randrange(1, 8) if rng.random() < .55 else 7
    common = invert or rng.random() < (.12 if phase == "sensor" else .055)
    out = []
    for i in range(3):
        flipped = rng.random() < (.02, .10, .31)[rank[i]]
        val = -sign if (flipped ^ common) else sign
        out.append(val if mask & (1 << i) else 0)
    return tuple(out)


def make(family, seed, mode="mixed"):
    """Generate one episode, drawing *all* disturbances before any action."""
    if family not in FAMILIES or mode not in MODES + FIXTURES:
        raise ValueError((family, mode))
    if mode in FIXTURES:
        return _fixture(seed, mode)
    rng = Random(seed)
    scale = {"x2": 2, "x4": 4}.get(mode, 1)
    end = 18 * scale
    a, b = rng.randrange(7 * scale, 10 * scale), end - 2
    keys = rng.sample(range(4), 4)
    signs = [rng.choice((-1, 1)) for _ in range(3 if family == "fork" else 2)]
    if family in ("switch", "sensor"):
        keys[1] = keys[0]
    if family == "switch":
        signs[1] = -signs[0] if rng.random() < .75 else signs[0]

    # Binding presents both elements before the first decision. The other
    # tasks create the second observation only after entering the next state.
    starts = [rng.randrange(0, 2 * scale),
              rng.randrange(3 * scale, 4 * scale + 1) if family == "binding"
              else a + rng.randrange(1, 2 * scale + 1)]
    rank = rng.sample(range(3), 3)
    ranks = (rank, rank[1:] + rank[:1])
    burst_stage = rng.randrange(2)
    roles = {start + j: (phase, j) for phase, start in enumerate(starts)
             for j in range(3)}

    layouts, hidden, schedules, paths = [], [], [], []
    # In the fork both continuations share the exact same prefix.
    for branch in range(2 if family == "fork" else 1):
        packets, shape, latent, schedule = [], [], [], []
        if branch:
            packets.extend(paths[0][:a + 1])
            shape.extend(layouts[0][:a + 1])
            latent.extend(hidden[0][:a + 1])
            schedule.extend(schedules[0][:a + 1])
        for t in range(len(packets), end):
            turn = t in (a, b)
            if turn or t in roles:
                phase, j = ((int(t == b), -1) if turn else roles[t])
                target = (1 + branch) if phase else 0
                k, bit = keys[target], signs[target]
                if turn:
                    votes = (bit,) * 3 if mode == "clean" else (0,) * 3
                elif mode == "erase" and phase == 1:
                    votes = (0,) * 3
                else:
                    invert = mode == "burst" and phase == burst_stage and j >= 1
                    votes = _read(rng, bit, ranks[phase], mode, family, invert)
                role = 2 if turn else 1
            else:
                # No distractor shares an outstanding object's address.
                pool = (keys[2:] if family == "binding" else
                        [x for x in range(4) if x != keys[0 if t <= a else 1 + branch]])
                k, bit = rng.choice(pool), rng.choice((-1, 1))
                mask = rng.randrange(1 if mode == "dense" else 0, 8)
                votes = tuple(bit if mask & (1 << i) else 0 for i in range(3))
                role = 0
            if mode == "permute":
                votes = votes[1:] + votes[:1]
            packet = _pack(k, votes, turn)
            packets.append(packet)
            shape.append((k, role))
            latent.append((k, bit))
            schedule.append(tuple(bit * value for value in votes))
        paths.append(tuple(packets))
        layouts.append(shape)
        hidden.append(latent)
        schedules.append(schedule)
    pay = tuple(rng.choice((-1, 1)) for _ in range(2)) if mode == "random_reward" else ()
    hashes = (fingerprint(layouts), fingerprint(hidden), fingerprint(schedules))
    return Development(Plan(family, end, (a, b), tuple(paths), tuple(signs), pay, hashes))
