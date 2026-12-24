"""Readable, bit-exact integer reference. No simulator imports or global state."""
import struct
from zlib import crc32
from .abi import decode

HEADER = struct.Struct("<4sBBHI")


def pack(kind, payload=b"", flags=0):
    header = struct.pack("<4sBBH", b"LNT1", kind, flags, len(payload))
    return header + struct.pack("<I", crc32(header+payload)) + payload


def sign(x):
    return int(x > 0) - int(x < 0)


def signed(b):
    return b if b < 128 else b-256


def rand32(x):
    x ^= (x << 13) & 0xffffffff
    x ^= x >> 17
    return x ^ ((x << 5) & 0xffffffff)


def dot(w, x):
    return sum(a*b for a,b in zip(w,x))


def recurrent_input(frame):
    k,x,y,z,mask,l,prev,r = decode(frame)
    key = [int(i == k) for i in range(4)]
    s = sign(x+y+z)
    return key+[s*i for i in key]+[x,y,z,int(l==6),(2*prev-3 if prev else 0),r]


class Policy:
    def __init__(self, blob):
        if type(blob) is not bytes or len(blob)<12 or len(blob)>6144:
            raise ValueError("header")
        magic, kind, flag, length, check = HEADER.unpack_from(blob)
        raw = blob[12:]
        if (magic!=b"LNT1" or length!=len(raw) or crc32(blob[:8]+raw)!=check
                or kind>8 or flag>(7 if kind==6 else 0)):
            raise ValueError("model")
        w = struct.unpack(f"<{length}b", raw)
        h = w[0] if w else 0
        if kind>=7 and not 1<=h<=(32 if kind==7 else 8):
            raise ValueError("hidden width")
        if (length != (4,1,52,0,0,52,58,6+h*(h+18),6+h*(h+18))[kind]
                or (kind==1 and abs(h)!=1) or (kind==0 and not any(w))):
            raise ValueError("payload")
        self.kind, self.flag, self.w = kind, flag, w
        self.initial = (raw, b'', b'', bytes(4), bytes(4), bytes(6),
                        bytes(12)+(struct.pack('<I',7331) if flag==4 else b''),
                        bytes(max(0,h)),bytes(max(0,h)))[kind]
        if kind >= 7:
            self.rows = [w[1+i*(h+15):1+(i+1)*(h+15)] for i in range(h)]
            self.out = w[1+h*(h+15):]
        self.reset()

    def reset(self):
        self.mem = bytearray(self.initial)
        self.prediction = (0.,0.)
        self.features = None
        self.clash = False
        self.eviction = False

    def state(self):
        return bytes(self.mem)

    def load(self, snapshot):
        if type(snapshot) is not bytes or len(snapshot)!=len(self.initial):
            raise ValueError("snapshot length")
        t = self.kind
        a = list(map(signed,snapshot))
        ok = True
        if t==0:
            ok = any(a)
        elif t in (3,4,5):
            ok = all(abs(z)<=(1 if t==3 else 7) for z in a[:4]) and all(abs(z)<=4 for z in a[4:])
        elif t==6:
            tags = [z for z in a[:12:4] if z]
            ok = len(tags)==len(set(tags)) and (self.flag!=4 or any(a[12:]))
            for i in (0,4,8):
                ok &= (1<=a[i]<=4 and abs(a[i+1])<=7 and 0<=a[i+3]<=31) or not any(a[i:i+4])
        elif t>=7:
            ok = all(abs(z)<=16 and (t==7 or z%16==0) for z in a)
        if not ok:
            raise ValueError("invalid state")
        self.mem[:] = snapshot

    def _slots(self,k,v,n,d):
        f, b = self.flag, self.mem
        self.clash = self.eviction = False
        if f==2:
            b[:]=self.initial
        match = empty = None
        for i in (0,4,8):
            if b[i]:
                b[i+2] = min(255,b[i+2]+1)
                if b[i]==k+1:
                    match=i
            elif empty is None:
                empty=i
        if v and f!=3:
            new = match is None
            if new:
                match = empty
                if match is None:
                    self.eviction = True
                    if f in (1,5):
                        match=max((0,4,8),key=lambda i:b[i+2])
                    elif f==4:
                        x=rand32(int.from_bytes(b[12:],"little"))
                        b[12:] = x.to_bytes(4,"little")
                        match=4*(x%3)
                    else:
                        match=min((0,4,8),key=lambda i:2*b[i+3]+abs(signed(b[i+1]))-b[i+2])
                b[match:match+4]=bytes((k+1,0,0,0))
            i=match
            old=signed(b[i+1])
            self.clash = old*v<0
            importance = (0 if f in (1,4,5,7) else
                dot(self.w[52:],(1,n,abs(v),int(self.clash),abs(v-old),d)))
            b[i+1]=max(-7,min(7,(0 if self.clash and f!=6 else old)+v)) & 255
            b[i+3]=max(0,min(31,importance))
            if f!=1 or new:
                b[i+2]=0
        if match is None:
            return 0,0,0,0
        m=signed(b[match+1])
        c=sign(m)
        return m,c,c*min(15,b[match+2]),c*b[match+3]

    def step(self, frame):
        k,x,y,z,mask,l,prev,r = decode(frame)
        b,t,w = self.mem,self.kind,self.w
        v = x+y+z
        s,n,d,p = sign(v),mask.bit_count(),int(l==6),2*prev-3 if prev else 0
        m=c=h=a=0
        if t==0:
            q=rand32(int.from_bytes(b,'little'))
            b[:]=q.to_bytes(4,'little')
            score=1 if q&1 else -1
        elif t==1:
            score=w[0]
        elif t==3:
            if s:
                b[k]=s&255
            score=signed(b[k])
        elif t==4:
            score=max(-7,min(7,signed(b[k])+v))
            b[k]=score&255
        elif t>=7:
            X=recurrent_input(frame)
            inputs=[16*i for i in X]+list(map(signed,b))+[16]
            hidden=[]
            for row in self.rows:
                acc=dot(row,inputs)
                j=sign(acc)*min(16,abs(acc)//32)
                hidden.append(j if t==7 else (16*sign(j) if abs(j)>=8 else 0))
            b[:]=bytes(v&255 for v in hidden)
            h=len(hidden)
            score=dot(self.out,hidden+[16])
            u=(1 if score>=0 else -1)*d
            f=hidden+[16,16*u]
            self.prediction=(dot(self.out[h+1:],f)/512,dot(self.out[2*h+3:],f)/512)
        else:
            if t==6:
                m,c,h,a=self._slots(k,v,n,d)
            if t==5:
                if s:
                    q=signed(b[k])
                    b[k]=max(-7,min(7,sign(q)*(abs(q)//2)+v))&255
                    b[5]=b[4]
                    b[4]=(s*(k+1))&255
                m=signed(b[k])
                c=sign(m)
                h,a=(sign(j) if abs(j)==k+1 else 0 for j in map(signed,b[4:]))
            self.features=(1,v,s,x,y,z,n,d,p,r,m,c,h,a,m*d,s*d)
            score=dot(w,self.features)
            u=(1 if score>=0 else -1)*d
            feat=self.features+(u,m*u)
            self.prediction=(dot(w[16:34],feat)/64,dot(w[34:],feat)/64)
        return (2 if score>=0 else 1) if d else 0
