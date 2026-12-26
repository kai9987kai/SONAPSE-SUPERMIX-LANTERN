"""Portable canonical artifacts. Never overwrite a committed result with a different one."""
from hashlib import sha256
import json
from pathlib import Path


def digest(data):
    return sha256(data).hexdigest()


def dumps(obj):
    return (json.dumps(obj, sort_keys=True, indent=2, allow_nan=False, ensure_ascii=True)+"\n").encode()


def read(path):
    return json.loads(Path(path).read_bytes())


def save(path, data):
    path = Path(path)
    if not isinstance(data, bytes):
        data = dumps(data)
    if path.exists():
        if path.read_bytes() != data:
            raise ValueError(f"conflict with existing artifact {path}")
        return
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix+".tmp")
    tmp.write_bytes(data)
    tmp.replace(path)


def inventory(folder, paths):
    return {path.relative_to(folder).as_posix(): digest(path.read_bytes()) for path in sorted(paths)}


def verify(folder, files):
    for rel, expected in files.items():
        p = (folder/rel).resolve()
        if not p.is_relative_to(folder.resolve()) or not p.is_file() or digest(p.read_bytes()) != expected:
            raise ValueError("file mismatch "+rel)
