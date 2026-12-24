# C99 deployment and checks

The C implementation in [native/lantern.c](native/lantern.c) and the Python implementation in [lantern/model.py](lantern/model.py) independently implement [RUNTIME.md](RUNTIME.md). Inference uses integer arithmetic. The C module has no heap allocator, writable globals, simulator handles, file access or external tables. The test driver in `native/check.c` reads public fixtures and owns all its allocations.

## Reproduce locally

From the project root, with GCC and binutils on PATH or the MSYS2 UCRT64 installation at its default Windows location, run the following. The optional WebAssembly build needs the installed Python package `ziglang==0.17.1`. Omit `--wasm` to build only the native library.

```powershell
python native/build.py --wasm
python -m unittest discover -s tests -p test_native.py
node native/check.js
python -m native.platforms --wasm
```

The compiler creates a shared library, link map, section listing, stack report, call graph and sizes.json in `native/build/`. The ctypes host checks the source and binary hashes against the local build record before use. Build before parallel execution. The linker cannot replace a Windows DLL in use. Different toolchains or build paths can change binary digests. The canonical comparison is the action and raw state transcript under the pinned model and frame bytes.

The recorded run used GCC 15.2.0 (MSYS2 UCRT64 x86-64), Zig 0.17.1 targeting Windows ARM64 and wasm32, Clang 23.1.6 targeting Windows x86-64, and Node v24.13.1. Windows on ARM runs the x86-64 binaries under emulation. All checks ran on the same physical host.

## Interface and scope

Use [native/lantern.h](native/lantern.h) with separate caller-owned buffers. Model bytes remain immutable for a session. The model header contains a CRC32 over the first eight bytes and payload. Verify the pinned artifact SHA-256 outside the controller before activation. The CRC detects format damage and has no authentication role. The ABI accepts 8-bit bytes and 32-bit or wider C int. Integer fields are assembled from individual little-endian bytes. Every legal frame produces action 0, 1 or 2.

- `model_size(m,n)` and `state_size(m,n)` validate model shape, version, flag, length and CRC. Errors return −1. For success they return the byte counts n and k.
- `reset(m,n,s,k)` initializes the complete state. `step(m,n,s,k,f,8)` checks the full model and frame before updating s and returning an action. The host can use `advance` after validation when retaining the identical immutable bytes. It rechecks shape, frame and state, skips the CRC and optionally returns two signed 32-bit prediction dots. The diagnosis is output only. A rejected call leaves s unchanged.
- `save` and `load` use the exact raw k-byte state and validate lengths and numerical ranges. They have no hidden cursor. Keep model identity, episode and tick alongside snapshots in the caller. Two same-shape checkpoints cannot be distinguished by raw state alone.
- `trace(m,n,s,k,frames,byte_count,out,out_bytes)` validates an entire stream, resets, then emits contiguous one-byte action plus k-byte post-tick state records. This replay API does not feed future frames into a policy update. Simulator-generated decisions must come from single ticks or a valid precomputed public stream.
- The WASM module exports these six checked entry points plus `trace` and fixed memory. There are no imports. Place the model at 16384, state at 24576 and frame at 32768. The Node checker verifies the export set, refused growth and exact transcript. The module is 7,631 bytes and reserves 131,072 bytes of linear memory, including an 8,192-byte stack region. Browser process overhead is separate.

## Byte accounting

The table describes the loaded x86-64 inference path in [results/development.json](results/development.json). One model instance operates directly on the serialized bytes. There is no expanded weight copy. Each row includes 17 bytes of public I/O for one input frame, one action and two int32 prediction outputs, even when diagnostics are discarded. External archives, the trace recorder and simulator cannot be used as controller storage.

| Arm | Model | Mutable state | Stack bound | Immediates | I/O | Total bytes |
|---|---:|---:|---:|---:|---:|---:|
| B0 | 16 | 4 | 280 | 12 | 17 | 329 |
| B0m | 13 | 0 | 272 | 0 | 17 | 302 |
| B1 | 64 | 0 | 480 | 0 | 17 | 561 |
| B2 | 12 | 4 | 272 | 0 | 17 | 305 |
| B3 | 1026 | 24 | 608 | 8 | 17 | 1683 |
| B4, B4p | 226 | 8 | 608 | 12 | 17 | 871 |
| B5 | 64 | 6 | 480 | 8 | 17 | 575 |
| B6 | 12 | 4 | 272 | 4 | 17 | 309 |
| C0, C1 and deterministic slot ablations | 70 | 12 | 632 | 36 | 17 | 767 |
| Random eviction | 70 | 16 | 632 | 36 | 17 | 771 |

The 6,144-byte ceiling is shared. C1 uses more actual bytes than the latch and reactive policies. A fit below 1 KiB does not constitute a separate, matched 1 KiB experiment.

The runtime queries model and state lengths in C. The compiler emits static stack frames and a directed call graph. `native/build.py` sums simultaneously active frames on the longest reachable path across every exported call, including validation and reset, pruning paths only when excluded by model type. For example, C1's upper bound includes step (96), advance (80), tick (96), linear (208), slots (144) and random32 (8). The random eviction branch is conservatively retained for all type-6 models. This is a compiler-derived upper bound, with no dynamic stack allocation. The canary tests also surround writable state and replay buffers and check their extents. No secondary scratch arena exists.

The object inspection found zero writable data, BSS or read-only table bytes. Compiler CRC-table conversion and jump tables are disabled. In addition to model coefficients, [lantern/runtime.py](lantern/runtime.py) charges four bytes per algorithm-specific immediate. Type 6 includes the eviction multiplier, evidence, age and importance caps, readout age cap, optional random seed and three shift magnitudes. Format offsets, common CRC polynomial, loop indices and action encodings belong to common code. The complete DLL is 19,456 bytes including all arms and platform glue. Its object text occupies 6,080 bytes. Neither complete program fits the 6 KiB policy-data allowance.

The timing method uses three warmups and repeated batches of identical frames. Median and p95 describe amortized nanoseconds per tick across batches. Each batch includes one ctypes call, full frame validation, a reset including CRC, prediction calculations and trace writes. It excludes setup, memory allocation, simulation and training. The p95 is a batch statistic and cannot establish worst-case real-time latency.

## Additional conformance run

[The receipt](native/conformance.json) records all model and source hashes, test executable hashes, versions, exit status and warnings. The stream visits all 1,944 valid frames once per controller in a deterministic shuffled order. Each of 90 trained artifact paths and 20 additional fixtures produces an independent transcript from reset. Fixture types include boundary hidden widths, every slot mode and both constant policies. All four builds matched the Python actions and post-step state bytes on **213,840 model-frame pairs per build**. Some paths share identical checkpoints. This confirms implementation agreement on these streams. It neither covers every possible history nor constitutes independent mission replication.

The compact [reference.bin](native/reference.bin) contains 16 frames for each of 20 fixtures. Its format starts with ASCII LTV1 and a uint32 record count. Each record begins with three uint32 lengths n, k and ticks, followed by n model bytes, 8 × ticks frame bytes and (1 + k) × ticks expected action/state bytes. All integer lengths are little-endian. To regenerate full vectors locally and compare, run the commands below.

```powershell
python -m native.vectors --models models
node native/check.js native/build/full.bin
```

The complete recorded platform run uses these additional options on Windows ARM64.

```powershell
python -m native.platforms --wasm --arm64 --sanitize
```

This builds separate test programs without modifying the deployment DLL. The Windows sanitizer build expects LLVM in its default installation directory and MSYS2 UCRT64. If required, add `--fetch-runtime` once to retrieve about 1.3 MB of SHA-256-pinned [MSYS2 clang64](https://repo.msys2.org/mingw/clang64/) runtime archives under the ignored build directory. The archive hashes in the script and receipt came from the local MSYS2 package database. No package installation or network access occurs during default validation. The optional artifacts are not redistributed. On Linux with GCC and Clang, omit `--arm64` and use the system sanitizer runtime.

Windows ASan and UBSan trap instrumentation completed all checks with exit code zero. **ASan reported three interception warnings at startup**. Some Windows runtime calls may lack coverage. The receipt preserves the warnings. Another sanitizer run on a supported native Linux host would provide additional coverage. The Python suite also verifies malformed and truncated inputs, exhausted cap, reset, snapshot resume, illegal masks, long-run saturation and exact integer prediction outputs.
