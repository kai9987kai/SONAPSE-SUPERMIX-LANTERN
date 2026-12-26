"""Optional same-device cross-architecture and sanitizer checks. Never downloads."""
import argparse
import os
from pathlib import Path
import re
import shutil
import subprocess as sp
import sys

from native.platforms import CLANG, LIB, MSYS, RT, WINDOWS
from .check import conformance, models
from .design import FITS, HOME, ROOT
from .io import digest, dumps, read, save
from .runtime import NATIVE, OUT, Native
from .world import layout
from .model import Policy


def timing():
    bank = models()
    policy = Policy(bank[FITS[0], "LAST"])
    frames = bytearray()
    for i in range(24):
        world = layout("timing", "relay", i).project(2+i % 5)
        world.run(policy, tape_out=frames)
    return {"frames": len(frames)//8, "input": digest(frames), "batches": 100,
            "profiles": {arm: Native(blob).timing(bytes(frames)) for (fit, arm), blob in bank.items()
                         if fit == FITS[0]}}


def check(arm64=False, sanitize=False):
    OUT.mkdir(exist_ok=True)
    buf = bytearray()
    parity = conformance(vectors=buf)
    if parity != read(HOME/"freeze.json")["conformance"]:
        raise ValueError("conformance drift")
    reference = OUT/"vectors.bin"
    reference.write_bytes(buf)
    env = dict(os.environ)
    if WINDOWS:
        env["PATH"] = os.pathsep.join([str((ROOT/RT/"bin").resolve()), str(MSYS/"ucrt64/bin"),
                                        str(CLANG.parent), env["PATH"]])
    cc = shutil.which(os.environ.get("CC", "gcc"), path=env["PATH"])
    if not cc:
        raise RuntimeError("compiler unavailable")
    targets = {}

    def run(args):
        return sp.run(args, check=True, env=env, cwd=NATIVE, text=True, capture_output=True)

    def run_check(label, binary):
        result = run([binary, reference])
        expected = f"{parity['episodes']} models, {parity['steps']} steps and snapshot continuations matched"
        if result.stdout.strip() != expected:
            raise ValueError("wrong platform test count")
        # The exact addresses and PIDs in Windows interception messages are unrelated to parity.
        warnings = [re.sub(r"==\d+==|0x[0-9a-fA-F]+", "...", w) for w in result.stderr.splitlines()]
        print(label, expected, warnings, flush=True)
        targets[label] = {"exit": result.returncode, "output": expected, "warnings": warnings}

    suffix = ".exe" if WINDOWS else ""
    sources = ["engine.c", "check.c"]
    native = OUT/("host"+suffix)
    sp.run([cc, "-std=c99", "-O2", "-Wall", "-Wextra", "-pedantic-errors", "-Werror",
            *sources, "-o", native], cwd=NATIVE, env=env, check=True)
    run_check("gcc", native)
    if arm64:
        if not WINDOWS:
            raise RuntimeError("the ARM target is Windows ARM64")
        env["ZIG_GLOBAL_CACHE_DIR"] = str(ROOT/"native/build/zig-cache")
        arm = OUT/"arm64.exe"
        sp.run([sys.executable, "-m", "ziglang", "cc", "-target", "aarch64-windows-gnu",
                "-std=c99", "-O2", *sources, "-o", arm], cwd=NATIVE, env=env, check=True)
        run_check("windows-arm64", arm)
    if sanitize:
        instrumented = OUT/("sanitize"+suffix)
        flags = ["-std=c99", "-g", "-O1", "-fsanitize=address,undefined",
                 "-fsanitize-trap=undefined", "-fno-omit-frame-pointer"]
        if WINDOWS:
            runtime = (ROOT/LIB).resolve()
            if not runtime.is_dir():
                raise RuntimeError("local Windows sanitizer libraries required, see NATIVE.md")
            compiler = [CLANG, "--target=x86_64-w64-windows-gnu",
                        "--sysroot="+(MSYS/"ucrt64").as_posix()]
            objects = []
            for src in sources:
                obj = OUT/(src+".o")
                sp.run([*compiler, *flags, "-c", src, "-o", obj], env=env, cwd=NATIVE, check=True)
                objects.append(obj)
            gccdir = Path(run([cc, "-print-libgcc-file-name"]).stdout.strip()).resolve().parent
            linker = [*compiler, "-fuse-ld=lld", "-L"+gccdir.as_posix(), *objects,
                      "-L"+runtime.as_posix(), "-Wl,--whole-archive",
                      "-lclang_rt.asan_dynamic_runtime_thunk-x86_64", "-Wl,--no-whole-archive",
                      "-lclang_rt.asan_dynamic-x86_64"]
        else:
            linker = ["clang", *flags, *sources]
        sp.run([*linker, "-o", instrumented], cwd=NATIVE, check=True, env=env)
        run_check("asan-ubsan", instrumented)
    return {"vectors": digest(buf), "conformance": parity, "targets": targets,
            "wasm_bytes": (NATIVE/"portable.wasm").stat().st_size,
            "wasm_memory": 131072, "build": read(OUT/"sizes.json"),
            "timing": timing()}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--arm64", action="store_true")
    parser.add_argument("--sanitize", action="store_true")
    args = parser.parse_args()
    result = check(args.arm64, args.sanitize)
    (OUT/"profiles.json").write_bytes(dumps(result))
    print(result["timing"])
