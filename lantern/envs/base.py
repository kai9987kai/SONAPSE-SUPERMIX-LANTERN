"""Shared wire transport only. No transition rule or RNG lives here."""

from hashlib import sha256
from json import dumps
from operator import index

MODES = (
    "clean", "partial", "mixed", "burst", "conflict", "erase", "dense",
    "x2", "x4", "permute", "random_reward",
)
FIXTURES = ("latch", "twins", "ambiguous", "no_signal")


def fingerprint(*parts):
    return sha256(dumps(parts, separators=(",", ":")).encode("ascii")).hexdigest()


class Episode:
    """One mutable run. Subclasses own transition logic and private state.

    Cloning always starts at reset, sharing only an immutable plan. Callers
    must send frame bytes alone across the controller boundary.
    """

    def __init__(self, plan):
        self._plan = plan
        self._t = self._n = self._r = self.total_reward = 0
        self.success = False
        self.failure = ""
        self._reset()
        self.frame = self._packet()

    @property
    def identity(self):
        return dict(zip(("template", "latent", "schedule"), self._plan.hashes))

    def clone(self):
        return type(self)(self._plan)

    def step(self, action):
        if self.frame is None:
            raise RuntimeError("episode is over")
        if isinstance(action, bool):
            raise ValueError("illegal command")
        action = index(action)
        if (not 0 <= action <= 2
                or not self.frame[5] & (1 << action)):
            raise ValueError("illegal command")
        reward = self._transition(action)
        if self._plan.random_pay and reward:
            reward = self._plan.random_pay[self._r]
            self._r += 1
        self.total_reward += reward
        self._n += bool(action)
        self._t += 1
        if self._t == self._plan.horizon:
            self.frame = None
            self.success = not self.failure
            return
        raw = self._packet()
        self.frame = raw[:6] + bytes((action, reward & 255)) if action or reward else raw
