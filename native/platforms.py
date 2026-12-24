"""Additional offline C and WASM conformance checks on generated public vectors.

Build the deployment library separately, then run python -m native.platforms.
A separate explicit option allows obtaining small, SHA-pinned Windows sanitizer
dependencies under the ignored build directory. Never touches system packages.
"""
from pathlib import Path
from hashlib import sha256
import argparse
import json
import os
import shutil
import subprocess as sp
import sys

from native.vectors import all_frames, fixtures, vectors

OUT = Path("native/build")
WINDOWS = os.name == "nt"
MSYS = Path("C:/msys64")
CLANG = Path("C:/Program Files/LLVM/bin/clang.exe")
RT = OUT / "clang64"
LIB = RT / "lib/clang/23/lib/windows"
# MSYS2 clang64.db package records for LLVM 23.1.6, build 2.
PACKAGES = {
    "compiler-rt": ("e3b88cfab3c14acbc0e61ef4999e751933716ec45a41d381718c325a9f752e11",
                    ["bin/libclang_rt.asan_dynamic-x86_64.dll",
                     "lib/clang/23/lib/windows/libclang_rt.asan_dynamic-x86_64.dll.a",
                     "lib/clang/23/lib/windows/libclang_rt.asan_dynamic_runtime_thunk-x86_64.a"]),
    "libc++-runtime": ("959e157e201d521fb23e5ce60d72b948fa37eb0d9a101f52405d4b8de7d98304",
                       ["bin/libc++.dll"]),
    "libunwind": ("d505026a0cbc05a67d194b523bc109cfbc476c706b136329c6498a814843aeeb",
                  ["bin/libunwind.dll"]),
}


def dependencies():
    import urllib.request
    for component, (digest, members) in PACKAGES.items():
        package = f"mingw-w64-clang-x86_64-{component}-23.1.6-2-any.pkg.tar.zst"
        with urllib.request.urlopen("https://repo.msys2.org/mingw/clang64/"+package,
                                    timeout=30) as response:
            data = response.read(2_000_000)
        if sha256(data).hexdigest() != digest:
            raise RuntimeError("Dependency checksum mismatch for "+package)
        archive = OUT/package
        archive.write_bytes(data)
        sp.run([MSYS/"usr/bin/bsdtar.exe", "-xf", archive, "-C", OUT,
                *["clang64/"+member for member in members]], check=True)


def run(cmd, env):
    return sp.run(cmd, env=env, check=True, text=True, capture_output=True)


def sha(path):
    return sha256(Path(path).read_bytes()).hexdigest()


def check(args):
    OUT.mkdir(exist_ok=True)
    if args.fetch_runtime:
        if not WINDOWS or not args.sanitize:
            raise ValueError("Select --sanitize on Windows for --fetch-runtime")
        dependencies()
    env = dict(os.environ)
    if WINDOWS:
        env["PATH"] = os.pathsep.join([str((RT/"bin").resolve()), str(MSYS/"ucrt64/bin"),
                                        str(CLANG.parent), env["PATH"]])
    gcc = shutil.which("gcc", path=env["PATH"])
    if not gcc:
        raise RuntimeError("GCC missing")
    cases = sorted(Path("models").rglob("*.bin"))
    models = list(fixtures()) + [path.read_bytes() for path in cases]
    frames = all_frames()
    file = OUT / "platforms.bin"
    file.write_bytes(vectors(models, frames))
    receipt = {"format": "LTV1", "scope": "canonical public frames, not missions",
               "models": len(models), "trained_paths": len(cases), "frames": len(frames),
               "model_frame_pairs": len(frames)*len(models),
               "vectors_sha256": sha(file), "checkpoints": {p.as_posix(): sha(p) for p in cases},
               "files": {f: sha(f) for f in (
                   "native/lantern.c", "native/lantern.h", "native/check.c", "native/check.js",
                   "native/vectors.py", "native/platforms.py", "native/reference.bin",
                   "lantern/model.py", "lantern/abi.py")},
               "programs": {}}
    suffix = ".exe" if WINDOWS else ""
    src = ["native/check.c", "native/lantern.c"]

    def record(name, program, command):
        result = run([*command, file], env)
        receipt["programs"][name] = {"result": result.stdout.strip(), "exit": result.returncode,
                                    "bytes": program.stat().st_size, "sha256": sha(program),
                                    "warnings": result.stderr.strip().splitlines()}
        print(name, result.stdout.strip(), result.stderr.strip(), flush=True)

    normal = OUT/("normal"+suffix)
    sp.run([gcc, "-std=c99", "-Wall", "-Wextra", "-pedantic-errors", "-O2", *src,
            "-o", normal], env=env, check=True)
    receipt["gcc"] = run([gcc, "--version"], env).stdout.splitlines()[0]
    record("gcc", normal, [normal])
    if args.wasm:
        receipt["node"] = run(["node", "--version"], env).stdout.strip()
        record("wasm", OUT/"lantern.wasm", ["node", "native/check.js"])
    if args.arm64:
        if not WINDOWS:
            raise ValueError("--arm64 is for Windows on ARM64")
        env["ZIG_GLOBAL_CACHE_DIR"] = str((OUT/"zig-cache").resolve())
        arm = OUT/"arm64.exe"
        zig = [sys.executable, "-m", "ziglang"]
        sp.run([*zig, "cc", "-target", "aarch64-windows-gnu", "-std=c99", "-O2", *src,
                "-o", arm], env=env, check=True)
        receipt["zig"] = run([*zig, "version"], env).stdout.strip()
        record("arm64_windows", arm, [arm])
    if args.sanitize:
        sanitizer = OUT/("sanitize"+suffix)
        flags = ["-std=c99", "-g", "-O1", "-fsanitize=address,undefined",
                 "-fsanitize-trap=undefined", "-fno-omit-frame-pointer"]
        if WINDOWS:
            if not LIB.is_dir():
                raise RuntimeError("MSYS2 sanitizer runtime missing. See NATIVE.md.")
            receipt["clang"] = run([CLANG, "--version"], env).stdout.splitlines()[0]
            receipt["sanitizer_packages"] = {name: item[0] for name,item in PACKAGES.items()}
            compiler = [CLANG, "--target=x86_64-w64-windows-gnu",
                        "--sysroot="+(MSYS/"ucrt64").as_posix()]
            obj = []
            for name in src:
                obj.append(OUT/(Path(name).stem+".san.o"))
                sp.run([*compiler, *flags, "-c", name, "-o", obj[-1]], env=env, check=True)
            libgcc = Path(run([gcc, "-print-libgcc-file-name"], env).stdout.strip()).resolve()
            sp.run([*compiler, "-fuse-ld=lld", "-L"+libgcc.parent.as_posix(), *obj,
                    "-L"+LIB.as_posix(), "-Wl,--whole-archive",
                    "-lclang_rt.asan_dynamic_runtime_thunk-x86_64", "-Wl,--no-whole-archive",
                    "-lclang_rt.asan_dynamic-x86_64", "-o", sanitizer], env=env, check=True)
        else:
            sp.run(["clang", *flags, *src, "-o", sanitizer], env=env, check=True)
        record("asan_ubsan_trap", sanitizer, [sanitizer])
    (OUT/"platforms.json").write_text(json.dumps(receipt, indent=2)+"\n", encoding="utf8")


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--wasm", action="store_true")
    p.add_argument("--arm64", action="store_true")
    p.add_argument("--sanitize", action="store_true")
    p.add_argument("--fetch-runtime", action="store_true")
    check(p.parse_args())
