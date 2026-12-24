"""Build a digest-pinned local release from committed Git blobs only."""
import hashlib
import io
import json
from pathlib import Path
import subprocess
import zipfile

ROOT=Path(__file__).resolve().parents[1]


def git(*args):
    return subprocess.check_output(["git",*args],cwd=ROOT)


def digest(b):
    return hashlib.sha256(b).hexdigest()


def package():
    if git("status","--porcelain"):
        raise SystemExit("commit intended project changes before packaging")
    rev=git("rev-parse","HEAD").decode().strip()
    with zipfile.ZipFile(io.BytesIO(git("archive","--format=zip",rev))) as source:
        files={n:source.read(n) for n in source.namelist()
               if n!="BRIEF.md" and not n.endswith("/")}
    for key in ("manifests/freeze.json","native/conformance.json"):
        info=json.loads(files[key])
        for path,want in {**info["files"],**info.get("checkpoints",{})}.items():
            if digest(files[path])!=want:
                raise ValueError("pin mismatch "+path)
    files["REVISION"]=(rev+"\n").encode()
    files["SHA256SUMS"]="".join(f"{digest(files[n])}  {n}\n" for n in sorted(files)).encode()
    out=ROOT/"dist"
    out.mkdir(exist_ok=True)
    target=out/f"LANTERN-v1-{rev[:8]}.zip"
    temp=io.BytesIO()
    with zipfile.ZipFile(temp,"w") as z:
        for n in sorted(files):
            entry=zipfile.ZipInfo("LANTERN/"+n,(2026,12,24,0,0,0))
            entry.create_system=3
            entry.external_attr=0o100644<<16
            z.writestr(entry,files[n],compress_type=zipfile.ZIP_DEFLATED,compresslevel=9)
    data=temp.getvalue()
    if target.exists() and target.read_bytes()!=data:
        raise ValueError("different release under the same revision")
    target.write_bytes(data)
    receipt=f"{digest(data)}  {target.name}\n"
    target.with_suffix(".zip.sha256").write_bytes(receipt.encode())
    print(len(files),"entries",len(data),"bytes",receipt)


if __name__=="__main__":
    package()
