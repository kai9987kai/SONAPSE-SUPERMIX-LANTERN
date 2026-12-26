"""Package the committed v2 project, classic lab and both studies for offline use."""
import io
import json
from pathlib import Path
import subprocess
import zipfile

from lantern2.design import ROOT
from lantern2.io import digest, save
from lantern2.replay import verify_replay
from lantern2.reproduce import integrity
from lantern2.web import render


def git(*args):
    return subprocess.check_output(["git", *args], cwd=ROOT)


def bundle():
    if git("status", "--porcelain"):
        raise SystemExit("Commit intended changes before creating a release.")
    integrity()
    rev = git("rev-parse", "HEAD").decode().strip()
    with zipfile.ZipFile(io.BytesIO(git("archive", "--format=zip", rev))) as source:
        files = {n: source.read(n) for n in source.namelist() if not n.endswith("/")}
    for name in files:
        parts = Path(name).parts
        if (name.startswith(("/", "\\")) or "\\" in name or ".." in parts or
                set(parts) & {".git", ".env", "BRIEF.md", "build", "scratch", "reproduction", "dist"}):
            raise ValueError("unexpected artifact "+name)
        if name.startswith("v2/examples/"):
            verify_replay(files[name])
    if files["v2/web/index.html"] != render():
        raise ValueError("stale lab")
    for name in ("manifests/freeze.json", "native/conformance.json", "v2/freeze.json"):
        lock = json.loads(files[name])
        pins = {**lock.get("files", {}), **lock.get("checkpoints", {}), **lock.get("source", {})}
        if name == "v2/freeze.json":
            pins.update({"v2/"+path: h for path, h in lock["models"].items()})
        for path, expected in pins.items():
            if digest(files[path]) != expected:
                raise ValueError("commit lost frozen bytes for "+path)
    files["REVISION"] = (rev+"\n").encode()
    files["SHA256SUMS"] = "".join(f"{digest(files[p])}  {p}\n" for p in sorted(files)).encode()
    data = io.BytesIO()
    with zipfile.ZipFile(data, "w") as target:
        for path, raw in sorted(files.items()):
            info = zipfile.ZipInfo("LANTERN/"+path, (2026, 12, 26, 0, 0, 0))
            info.create_system = 3
            info.external_attr = 0o100644 << 16
            target.writestr(info, raw, compress_type=zipfile.ZIP_DEFLATED, compresslevel=9)
    with zipfile.ZipFile(data) as checked:
        if checked.testzip() is not None or len(checked.namelist()) != len(files):
            raise ValueError("bad ZIP")
        for path, raw in files.items():
            if checked.read("LANTERN/"+path) != raw:
                raise ValueError("bad ZIP member "+path)
    for suffix, payload in (("zip", data.getvalue()), ("html", files["v2/web/index.html"])):
        output = ROOT/"dist"/f"LANTERN-v2-{rev[:10]}.{suffix}"
        save(output, payload)
        checksum = f"{digest(payload)}  {output.name}\n"
        save(output.with_suffix(output.suffix+".sha256"), checksum.encode())
        print(output.name, len(payload), "bytes", digest(payload))
    print(len(files), "archive entries, revision", rev)


if __name__ == "__main__":
    bundle()
