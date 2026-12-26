"""Independent integer reference for the LNT2 ABI. All persistent state is serialized."""
import struct
from zlib import crc32

from .abi import CHOOSE, decode
from .design import ARMS, ROOT

HEADER = struct.Struct("<4sBBHI")
WIDTH = 16
LENGTH = (58, 58, 58, 52, 0, 0, 52, 0, 0, WIDTH, WIDTH, WIDTH, WIDTH)
STATES = (12, 12, 12, 0, 6, 6, 8, 12, 12, 12, 12, 12, 12)
SLOTS = ("S3", "P4", "P6")
CREDIT = ARMS[7:]


def pack(arm, payload=b""):
    kind = ARMS.index(arm)
    if len(payload) != LENGTH[kind]:
        raise ValueError("wrong weight count")
    head = struct.pack("<4sBBH", b"LNT2", kind, 0, len(payload))
    return head + struct.pack("<I", crc32(head + payload)) + payload


def baseline(arm, fit):
    """Reuse the exact v1 payloads. Only the new address range and format differ."""
    from lantern.model import Policy as Legacy
    source = {"NOW": "B1", "LEAK": "B5"}.get(arm, "C1" if arm in SLOTS else None)
    if source is None:
        return pack(arm)
    raw = (ROOT / "models" / str(fit) / (source+".bin")).read_bytes()
    old = Legacy(raw)
    if old.flag or old.kind != {"B1": 2, "B5": 5, "C1": 6}[source]:
        raise ValueError("unexpected v1 source")
    return pack(arm, raw[12:])


def sign(x):
    return (x > 0) - (x < 0)


def clip(m):
    return max(-7, min(7, m))


def signed(x):
    return x if x < 128 else x-256


def nibble(m):
    return (m & 7) - (m & 8)


def polarity(bits):
    return 2*bits-3 if bits else 0


def dot(w, xs):
    return sum(a*b for a, b in zip(w, xs))


def records(arm, state):
    """Decode (tag, evidence, age, priority) in slot order. Tag zero means empty."""
    stride = {"S3": 4, "P4": 3, "P6": 2}[arm]
    for i in range(0, 12, stride):
        b = state[i]
        if stride == 4:
            yield b, signed(state[i+1]), state[i+2], state[i+3]
        elif stride == 3:
            yield b & 7, nibble(b >> 3), state[i+1], state[i+2]
        else:
            q = b | state[i+1] << 8
            yield q & 7, nibble(q >> 3), (q >> 7) & 15, q >> 11


def encode(arm, tag, m, age, importance):
    if arm == "S3":
        return bytes((tag, m & 255, age, importance))
    a = tag | ((m & 15) << 3)
    if arm == "P4":
        return bytes((a, age, importance))
    return (a | (age << 7) | (importance << 11)).to_bytes(2, "little")


def credit(state, key):
    x, y = state[2*key:2*key+2]
    return (nibble(x), nibble(x >> 4), polarity(y & 3), polarity((y >> 2) & 3),
            polarity((y >> 4) & 3), y >> 6)


def basis(m, post, last, ack, count):
    """Odd features. The two halves describe evidence before and after credit."""
    if not ack:
        return (sign(m), m, last, last*count, sign(m)*count, m*count) + (0,)*10
    return (0,)*6 + (ack, post, sign(post), last if count else 0, ack*count,
                     ack*abs(post), sign(m), m, sign(post)*count, post*count)


def validate(arm, state):
    if type(state) is not bytes or len(state) != STATES[ARMS.index(arm)]:
        raise ValueError("snapshot length or type")
    if arm in SLOTS:
        tags = set()
        for tag, m, age, imp in records(arm, state):
            if not tag:
                if m or age or imp:
                    raise ValueError("nonempty untagged record")
            elif tag in tags or tag > 6 or abs(m) > 7 or imp > 31:
                raise ValueError("invalid record")
            tags.add(tag)
        if arm == "P4" and any(x & 128 for x in state[::3]):
            raise ValueError("reserved bit")
    elif arm in CREDIT:
        for k in range(6):
            m, post, last, pending, ack, count = credit(state, k)
            if (abs(m) > 7 or abs(post) > 7 or max(last, pending, ack) > 1 or
                    (post and (not ack or not count)) or (count and not last)):
                raise ValueError("invalid keyed credit")
    else:
        if (any(abs(signed(i)) > (1 if arm == "LAST" else 7) for i in state[:6])
                or any(abs(signed(i)) > 6 for i in state[6:])):
            raise ValueError("invalid counter")


class Policy:
    def __init__(self, blob):
        if type(blob) is not bytes or len(blob) < HEADER.size:
            raise ValueError("header")
        magic, kind, reserved, n, check = HEADER.unpack_from(blob)
        raw = blob[HEADER.size:]
        if (magic != b"LNT2" or kind >= len(ARMS) or reserved or n != len(raw)
                or n != LENGTH[kind] or check != crc32(blob[:8]+raw)):
            raise ValueError("invalid model")
        self.arm = ARMS[kind]
        self.w = struct.unpack(f"<{n}b", raw)
        self.initial = bytes(STATES[kind])
        self.reset()

    def reset(self):
        self.mem = bytearray(self.initial)
        self.features = None
        self.score = 0
        self.prediction = (0., 0.)

    def state(self):
        return bytes(self.mem)

    def load(self, snapshot):
        validate(self.arm, snapshot)
        self.reset()
        self.mem[:] = snapshot

    def _slots(self, k, v, n, d):
        arm, b = self.arm, self.mem
        cap = 15 if arm == "P6" else 255
        rows = [(t, m, min(cap, a+1) if t else 0, i)
                for t, m, a, i in records(arm, b)]
        match = next((j for j, r in enumerate(rows) if r[0] == k+1), None)
        if v:
            old = 0
            if match is None:
                match = next((j for j, r in enumerate(rows) if not r[0]), None)
                if match is None:
                    match = min(range(len(rows)), key=lambda j:
                                2*rows[j][3] + abs(rows[j][1]) - rows[j][2])
            else:
                old = rows[match][1]
            clash = int(old*v < 0)
            imp = dot(self.w[52:], (1, n, abs(v), clash, abs(v-old), d))
            rows[match] = (k+1, clip(v if clash else old+v), 0, max(0, min(31, imp)))
        b[:] = b"".join(encode(arm, *row) for row in rows)
        if match is None:
            return 0, 0, 0, 0
        _, m, age, imp = rows[match]
        c = sign(m)
        return m, c, c*min(15, age), c*imp

    def _credit(self, k, v, r, d, issued):
        b, arm = self.mem, self.arm
        m, post, last, pending, ack, count = credit(b, k)
        if r and pending:
            if arm not in ("MUTE", "CUE"):
                ack = pending*r*(-1 if arm == "INVERT" else 1)
                post = count = 0
            pending = 0
        if v:
            last, m, count = sign(v), clip(m+v), min(3, count+1)
            if ack:
                post = clip(post+v)
        self.features = basis(m, post, last, ack, count)
        if arm == "TRUST":
            score = ack or m
        elif arm == "RULE":
            score = 2*ack + post if ack else m
        else:
            score = dot(self.w, self.features)
        if d:
            pending = polarity(issued) if issued is not None else (1 if score >= 0 else -1)
        b[2*k] = (m & 15) | ((post & 15) << 4)
        b[2*k+1] = ((last+3)//2 if last else 0) | (((pending+3)//2 if pending else 0) << 2)
        b[2*k+1] |= (((ack+3)//2 if ack else 0) << 4) | (count << 6)
        return score

    def step(self, raw, *, issued=None):
        """'issued' records an exploratory action during offline supervision only."""
        k, x, y, z, mask, legal, prev, r = decode(raw)
        arm, b, w = self.arm, self.mem, self.w
        v = x+y+z
        s, n, d = sign(v), mask.bit_count(), int(legal == CHOOSE)
        if issued is not None and (not d or issued not in (1, 2) or arm not in CREDIT):
            raise ValueError("invalid exploratory command")
        if arm in CREDIT:
            score = self._credit(k, v, r, d, issued)
        elif arm in ("LAST", "SUM"):
            score = (s or signed(b[k])) if arm == "LAST" else clip(signed(b[k])+v)
            b[k] = score & 255
        else:
            m = c = h = a = 0
            if arm in SLOTS:
                m, c, h, a = self._slots(k, v, n, d)
            if arm == "LEAK":
                if s:
                    q = signed(b[k])
                    b[k] = clip(sign(q)*(abs(q)//2)+v) & 255
                    b[7], b[6] = b[6], (s*(k+1)) & 255
                m = signed(b[k])
                c = sign(m)
                h, a = (sign(j) if abs(j) == k+1 else 0 for j in map(signed, b[6:]))
            self.features = (1, v, s, x, y, z, n, d, polarity(prev), r, m, c, h, a, m*d, s*d)
            score = dot(w, self.features)
            u = (1 if score >= 0 else -1)*d
            feat = self.features+(u, m*u)
            self.prediction = (dot(w[16:34], feat)/64, dot(w[34:], feat)/64)
        self.score = score
        if issued is not None:
            return issued
        return (2 if score >= 0 else 1) if d else 0
