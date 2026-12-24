"""Compile the C99 oracle and derive per-arm stack bounds from GCC's call graph."""
from pathlib import Path
import argparse
import hashlib
import json
import os
import re
import shutil
import subprocess as sp
import sys

HERE = Path(__file__).resolve().parent
OUT = HERE / "build"
WIN = os.name == "nt"
LIB = "lantern.dll" if WIN else "lantern.so"
MSYS = Path("C:/msys64/ucrt64/bin")
EXPORTS = "step model_size state_size reset save load trace".split()


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def stack_bounds(graph):
    """Maximum simultaneous bytes from dispatch through leaf. Disjoint calls
    cannot overlap. Keep all branches unless the model kind excludes a call."""
    sizes, edges = {}, {}
    for line in graph.splitlines():
        if line.startswith('node:'):
            item = re.search(r'title: "([^"]+)".*\\n(\d+) bytes \(static\)', line)
            if not item:
                raise RuntimeError(f"Unknown stack cost: {line}")
            sizes[item[1]] = int(item[2])
        elif line.startswith("edge:"):
            src, dst = re.findall(r'(?:source|target)name: "([^"]+)"', line)
            edges.setdefault(src, set()).add(dst)

    def path(src, kind):
        def possible(target):
            fn = target.rsplit(":", 1)[-1].split(".")[0]
            if fn == "linear":
                return kind in (2, 5, 6)
            if fn == "slots":
                return kind == 6
            if fn == "recurrent":
                return kind in (7, 8)
            if fn == "random32":
                return kind in (0, 6)
            return True

        return sizes[src] + max((path(dst, kind) for dst in edges.get(src, ())
                                 if possible(dst)), default=0)
    return [max(path(fn, kind) for fn in EXPORTS+["advance"]) for kind in range(9)]


def native():
    default = MSYS / "gcc.exe" if WIN and MSYS.is_dir() else "gcc"
    compiler = shutil.which(os.environ.get("CC", str(default)))
    if not compiler:
        raise SystemExit("Install GCC with binutils or point CC at gcc")
    env = dict(os.environ)
    env["PATH"] = str(Path(compiler).parent) + os.pathsep + env["PATH"]

    def run(*args):
        return sp.check_output(args, env=env, cwd=HERE, text=True).strip()

    flags = ["-std=c99", "-O2", "-Wall", "-Wextra", "-pedantic-errors", "-Werror",
             "-fno-tree-vectorize", "-fno-jump-tables", "-fno-tree-switch-conversion",
             "-fstack-usage", "-fcallgraph-info=su", "-fno-inline-functions-called-once",
             "-fno-builtin", "-fno-ident"]
    if int(run(compiler, "-dumpversion").split(".")[0]) >= 15:
        flags += ["-fno-optimize-crc"]
    if not WIN:
        flags += ["-fPIC", "-fno-semantic-interposition", "-fno-stack-protector"]
    run(compiler, *flags, "-c", "lantern.c", "-o", "build/lantern.o")
    link = ["-Wl,--no-insert-timestamp", "-Wl,--export-all-symbols"] if WIN else []
    run(compiler, "-shared", "build/lantern.o", *link,
        "-Wl,-Map,build/lantern.map", "-s", "-o", "build/"+LIB)
    sections = run(shutil.which("objdump", path=env["PATH"]), "-h", "build/lantern.o")
    (OUT / "sections.txt").write_text(sections+"\n", encoding="utf8")
    allocation = {name: int(size, 16) for name, size in re.findall(
        r"^\s*\d+\s+(\.[^\s]+)\s+([0-9a-f]+)", sections, re.MULTILINE)}
    if not allocation or any(allocation.get(name) for name in (".data", ".bss")):
        raise RuntimeError("Unexpected mutable data or missing sections")
    data = sum(v for name, v in allocation.items() if name.startswith((".rodata", ".rdata")))
    info = {"cc": run(compiler, "--version").splitlines()[0], "flags": flags,
            "target": run(compiler, "-dumpmachine"),
            "stack": stack_bounds((OUT / "lantern.ci").read_text()),
            "tables": data, "sections": allocation, "library": LIB,
            "binary_bytes": (OUT / LIB).stat().st_size, "sha256": sha(OUT / LIB),
            "source": {name: sha(HERE / name) for name in ("lantern.c", "lantern.h", "build.py")}}
    (OUT / "sizes.json").write_text(json.dumps(info, indent=2)+"\n", encoding="utf8")
    print(json.dumps(info))


def wasm():
    args = [sys.executable, "-m", "ziglang", "cc", "-target", "wasm32-freestanding",
            "-std=c99", "-O2", "-fno-builtin", "-nostdlib", "-Wl,--no-entry",
            "-Wl,--export-memory", "-Wl,--initial-memory=131072",
            "-Wl,--max-memory=131072", "-Wl,-z,stack-size=8192", "-Wl,--strip-all"]
    args += ["-Wl,--export="+fn for fn in EXPORTS]
    sp.run([*args, "lantern.c", "-o", "build/lantern.wasm"], check=True, cwd=HERE)
    module = OUT / "lantern.wasm"
    print(json.dumps({"wasm": module.stat().st_size, "sha256": sha(module)}))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--wasm", action="store_true", help="also build browser WASM with ziglang")
    parser.add_argument("--wasm-only", action="store_true")
    opts = parser.parse_args()
    OUT.mkdir(exist_ok=True)
    if not opts.wasm_only:
        native()
    if opts.wasm or opts.wasm_only:
        wasm()
