"""Build the LNT2 CPU and freestanding web kernels, auditing stack and data."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import subprocess as sp
import sys

HERE = Path(__file__).resolve().parent
OUT = HERE/"build"
EXPORTS = ("state_size", "reset", "load", "step", "trace")
WIN = os.name == "nt"
DEFAULT = Path("C:/msys64/ucrt64/bin/gcc.exe")
LIB = "lantern2.dll" if WIN else "lantern2.so"


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def stacks(graph):
    costs, edges = {}, {}
    for line in graph.splitlines():
        if line.startswith("node:"):
            item = re.search(r'title: "([^"]+)".*\\n(\d+) bytes \(static\)', line)
            if not item:
                raise ValueError("unbounded or unknown stack entry "+line)
            costs[item[1]] = int(item[2])
        if line.startswith("edge:"):
            src, dst = re.findall(r'(?:source|target)name: "([^"]+)"', line)
            edges.setdefault(src, set()).add(dst)

    def possible(name, kind):
        fn = name.split(":")[-1].split(".")[0]
        if fn == "credit":
            return kind >= 7
        if fn == "slots":
            return kind <= 2
        if fn == "linear":
            return kind in (0, 1, 2, 3, 6)
        return True

    def size(fn, kind):
        return costs[fn] + max((size(c, kind) for c in edges.get(fn, ()) if possible(c, kind)),
                               default=0)

    return [max(size(fn, kind) for fn in EXPORTS) for kind in range(13)]


def native():
    compiler = shutil.which(os.environ.get("CC", str(DEFAULT) if WIN and DEFAULT.is_file() else "gcc"))
    if not compiler:
        raise SystemExit("GCC required. Put gcc and objdump on PATH or set CC.")
    env = dict(os.environ)
    env["PATH"] = str(Path(compiler).parent) + os.pathsep + env["PATH"]

    def run(*args):
        return sp.check_output(args, cwd=HERE, env=env, text=True).strip()

    flags = ["-std=c99", "-O2", "-Wall", "-Wextra", "-Werror", "-pedantic-errors",
             "-fno-tree-vectorize", "-fno-jump-tables", "-fno-tree-switch-conversion",
             "-fstack-usage", "-fcallgraph-info=su", "-fno-inline-functions-called-once",
             "-fno-builtin", "-fno-ident"]
    if int(run(compiler, "-dumpversion").split(".")[0]) >= 15:
        flags.append("-fno-optimize-crc")
    if not WIN:
        flags.extend(["-fPIC", "-fno-semantic-interposition", "-fno-stack-protector"])
    run(compiler, *flags, "-c", "engine.c", "-o", "build/engine.o")
    link = ["-Wl,--no-insert-timestamp", "-Wl,--export-all-symbols"] if WIN else []
    run(compiler, "-shared", "build/engine.o", *link, "-s", "-o", "build/"+LIB)
    objdump = shutil.which("objdump", path=env["PATH"])
    listing = run(objdump, "-h", "build/engine.o")
    sections = {k: int(n, 16) for k, n in re.findall(
        r"^\s*\d+\s+(\.\S+)\s+([0-9a-f]+)", listing, re.MULTILINE)}
    if not sections or any(v for k, v in sections.items() if k.startswith((".data", ".bss"))):
        raise ValueError("missing section audit or mutable global data")
    info = dict(cc=run(compiler, "--version").splitlines()[0], target=run(compiler, "-dumpmachine"),
                flags=flags, library=LIB, sha256=sha(OUT/LIB), bytes=(OUT/LIB).stat().st_size,
                stack=stacks((OUT/"engine.ci").read_text()), sections=sections,
                tables=sum(v for k, v in sections.items() if k.startswith((".rdata", ".rodata"))),
                source={n: sha(HERE/n) for n in ("engine.c", "engine.h", "build.py")})
    (OUT/"sizes.json").write_bytes((json.dumps(info, indent=2)+"\n").encode())
    print(json.dumps(info))


def wasm():
    args = [sys.executable, "-m", "ziglang", "cc", "-target", "wasm32-freestanding",
            "-std=c99", "-O2", "-fno-builtin", "-nostdlib", "-Wl,--no-entry",
            "-Wl,--export-memory", "-Wl,--initial-memory=131072",
            "-Wl,--max-memory=131072", "-Wl,-z,stack-size=8192", "-Wl,--strip-all"]
    sp.run([*args, *("-Wl,--export="+f for f in EXPORTS),
            "engine.c", "-o", "build/engine.wasm"], check=True, cwd=HERE)
    module = OUT/"engine.wasm"
    print(json.dumps(dict(wasm=module.stat().st_size, sha256=sha(module))))


if __name__ == "__main__":
    arg = argparse.ArgumentParser(description=__doc__)
    arg.add_argument("--wasm", action="store_true", help="also build WASM with python -m ziglang")
    opts = arg.parse_args()
    OUT.mkdir(exist_ok=True)
    native()
    if opts.wasm:
        wasm()
