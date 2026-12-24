"""Portable receipts. Canonical JSON, SHA-256 and exact file checks."""
import hashlib
import json
import os
from pathlib import Path


def sha(data):
    return hashlib.sha256(data).hexdigest()


def canonical(value):
    return json.dumps(value, sort_keys=True, separators=(',',':'), allow_nan=False).encode()


def write(path, data):
    p=Path(path)
    p.parent.mkdir(exist_ok=True,parents=True)
    tmp=p.with_suffix(p.suffix+".tmp")
    tmp.write_bytes(data)
    os.replace(tmp,p)


def dump(path, value):
    write(path,(json.dumps(value,sort_keys=True,indent=2,allow_nan=False)+"\n").encode())


def read(path):
    return json.loads(Path(path).read_bytes())


def inventory(paths):
    return {p.as_posix():sha(p.read_bytes()) for p in sorted(map(Path,paths))}


def verify(record):
    for path, expected in record.items():
        if sha(Path(path).read_bytes())!=expected:
            raise ValueError("artifact mismatch "+str(path))
