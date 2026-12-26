"""The public channel. No layout, clock, load, mode or generator identifier."""
from struct import Struct

TICK = Struct("<BbbbBBBb")
WAIT, CHOOSE = 1, 6
KEYS = 6


def decode(raw):
    if type(raw) is not bytes or len(raw) != 8:
        raise ValueError("expected exactly eight bytes")
    k, x, y, z, mask, legal, prev, r = out = TICK.unpack(raw)
    if (k >= KEYS or max(abs(x), abs(y), abs(z), abs(r)) > 1 or
            mask != abs(x) + 2*abs(y) + 4*abs(z) or legal not in (WAIT, CHOOSE) or prev > 2):
        raise ValueError("invalid public frame")
    return out


def frame(k, votes=(0, 0, 0), legal=WAIT, prev=0, reward=0):
    x, y, z = votes
    raw = TICK.pack(k, x, y, z, abs(x) + 2*abs(y) + 4*abs(z), legal, prev, reward)
    decode(raw)
    return raw
