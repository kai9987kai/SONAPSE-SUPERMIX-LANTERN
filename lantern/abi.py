"""The only channel from simulator to policy."""
import struct

TICK = struct.Struct('<BbbbBBBb')


def decode(data):
    if type(data) is not bytes or len(data) != 8:
        raise ValueError("frame length/type")
    k, x, y, z, mask, legal, prev, reward = t = TICK.unpack(data)
    if (k > 3 or x not in (-1,0,1) or y not in (-1,0,1) or z not in (-1,0,1)
            or mask != abs(x)+2*abs(y)+4*abs(z) or legal not in (1,6)
            or prev > 2 or reward not in (-1,0,1)):
        raise ValueError("invalid public frame")
    return t


def frame(key, votes, legal, prev, reward):
    x,y,z = votes
    data = TICK.pack(key,x,y,z,abs(x)+2*abs(y)+4*abs(z),legal,prev,reward)
    decode(data)
    return data
