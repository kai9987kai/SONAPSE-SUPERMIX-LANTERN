# SONAPSE × SUPERMIX · LANTERN

<!-- LANTERN2 BEGIN -->
## LANTERN 2 · memory and delayed feedback · v2.0.0

[Launch the workbench](https://huggingface.co/spaces/Kai9987kai/SONAPSE-SUPERMIX-LANTERN) · [Download the release](https://github.com/kai9987kai/SONAPSE-SUPERMIX-LANTERN/releases/tag/v2.0.0) · [65 controller files](https://huggingface.co/Kai9987kai/SONAPSE-SUPERMIX-LANTERN/tree/v2.0.0/v2/models) · [Paired evaluation data](https://huggingface.co/datasets/Kai9987kai/SONAPSE-SUPERMIX-LANTERN/tree/v2.0.0) · [GitLab release](https://gitlab.com/kai9987kai/SONAPSE-SUPERMIX-LANTERN/-/releases/v2.0.0)

[Open the offline workbench](v2/web/index.html) · [Run and replay](v2/README.md) · [Results and limitations](v2/RESULTS.md) · [Controller formats](v2/RUNTIME.md)

Open `v2/web/index.html` in a browser, or run `python -m lantern2 lab` and visit [the local lab](http://127.0.0.1:8795/). Start with **Lost key**, click the eviction time, then edit the requested record. **Results** opens individual wins and losses. **Reliability** lets you change the probabilities of stale and incorrect feedback. **Classic v1** contains the original application.

Try **Test signal loss** on the same mission. The lab reruns every single and paired loss of a delivered signal. Open **trial #271** to see how losing two votes together changes a later request. The [walkthrough](v2/README.md#test-signal-loss) includes a contrasting case in which dropping a vote helps.

On a new internal benchmark, packing four records into the original 12 bytes improved four-key success by **13.57 and 10.69 percentage points** across the two panels. ECHO, a learned feedback controller, beat the selected fixed rule by **2.01 and 2.51 points**. It lost by 4.31 points during correlated sensor bursts. The [locked v2 protocol](v2/PROTOCOL.md) uses new mechanisms and a wider address range. The v1 conclusion still applies to v1.

For a quick check use `python -m lantern2 smoke`. Use `python -m lantern2 full --workers 3` for a complete local rerun. The links and commands in the section below refer to the original release.

The [public implementation](https://github.com/kai9987kai/SONAPSE-SUPERMIX-LANTERN/tree/c1fd610dbd27a5430c4d6a923f8f5475548cd9c4) has the same Git tree as the tested local research revision `7739649427c85bc52539eee1812b817453b1bb73`. The release commit adds these links. The v2.0.0 dataset has 2,238,080 rows covering validation, both evaluation panels, stress and reliability. Use the `v2` configuration for these rows. The original data remain in the default configuration. To run the original lab, choose **Classic v1** in the workbench or open [the standalone Classic lab](https://huggingface.co/spaces/Kai9987kai/SONAPSE-SUPERMIX-LANTERN/resolve/v1.0.0/index.html).

## LANTERN 1 · released study

<!-- LANTERN2 END -->
**Not supported** · Internal experiment, 24 December 2026. Three slots with learned priority lost to four simple counters and a short buffer. The reference policy is **B5**. All 90 model files, including failed variants, are included.

[Launch the interactive lab](https://huggingface.co/spaces/Kai9987kai/SONAPSE-SUPERMIX-LANTERN) · [Trained controllers](https://huggingface.co/Kai9987kai/SONAPSE-SUPERMIX-LANTERN) · [Evaluation dataset](https://huggingface.co/datasets/Kai9987kai/SONAPSE-SUPERMIX-LANTERN) · [GitHub release](https://github.com/kai9987kai/SONAPSE-SUPERMIX-LANTERN/releases/tag/v1.0.0) · [GitLab](https://gitlab.com/kai9987kai/SONAPSE-SUPERMIX-LANTERN)

[Offline HTML source](web/index.html) · [Research report and failure traces](CLAIMS.md) · [Full result table](results/table.csv) · [Independent evaluation request](REPLICATION.md)

## Results

The target was at least +5 percentage points over a strong development-selected baseline on two structurally new mechanisms, replicated on fresh layouts. Both macros fell short. Each mixed panel contains two families × 1,024 layouts × five fits. The bootstrap pairs arms on the same layouts and resamples fits together. The clean baseline B1 won a prespecified tie. See the [seven gates](results/summary.json) and [pre-fit protocol](PROTOCOL.md).

| Panel | LANTERN | Selected baseline | Paired difference | Adjusted lower |
|---|---:|---:|---:|---:|
| Primary | 6,405 / 10,240 (62.55%) | B5 · 84.61% | −22.06 pp | −36.18 pp |
| Confirmation | 6,505 / 10,240 (63.53%) | B5 · 86.10% | −22.58 pp | −33.08 pp |
| Clean | 5,120 / 5,120 (100%) | B1 · 100% | 0.00 pp | −0.48 pp |

The clean mission gate passed. Neither family won on either transfer panel. C1 also used more working storage than B5. It beat FIFO in point estimates, but the family-resampled intervals include zero. These results concern the specified sensors, controller designs and synthetic transition rules. No independent behavioral reproduction has been performed.

## Try a mission

Open **web/index.html** directly in a modern browser. It embeds the WASM runtime and the models from fit 113. Pick a mission, noise condition and practice seed, then run, pause or step. Select a visited tick to review its recorded state. Try the 60-second challenge or export a local JSON replay. All 576 practice scenarios contain every legal branch. The controllers decide live. There are no network requests, uploads or sign-ins. The practice bank uses a separate seed range.

To inspect an actual frozen failure, use `python reproduce.py case`. Compare the second four-byte slot at ticks 6 and 10 with the key requested at tick 16. For an opposite outcome run `python reproduce.py case --example async/rescue`.

## Reproduction

From this directory, use Python 3.12, Node 24 and GCC with binutils. GCC can be on PATH, in the default MSYS2 UCRT64 location or specified via CC. The strict bitwise rerun was tested in the environment below. For a new environment install the packages in requirements.txt. The commands use no GPU or cloud service.

```powershell
python -m pip install -r requirements.txt
python reproduce.py smoke
python -m pytest -q
python reproduce.py full --workers 3
```

Smoke builds a local C library if needed, checks the freeze, compares 720 missions (17,820 ticks) in Python, C99 and WASM, verifies the embedded browser engine, then recomputes published panel totals from checked receipts. Measured time with the native library built was 1.64 s. The package contains its own SHA256SUMS and REVISION. Run `python reproduce.py hashes` for just the inventory and freeze check.

Full regenerates the split, fits, integer artifacts, trajectories, statistics and interventions into reproduction/. It resumes completed fits and shards by digest. Use a fresh extraction for a full second run. A fresh archived checkout completed in 102.90 s on the test machine. Allow several minutes under load. The original five fits took 61.69 s and the three-worker evaluation alone took 123.37 s. The first isolated replay took 123.22 s for evaluation. The project stayed below the 2 GB generated-data limit. The runner requires 500 MB of free space for scratch and retains compressed digests and scores instead of full traces. The full command does not replace the original validation timings. Never rerun the original development writer over the frozen result.

Optional source and platform checks require the tools in [NATIVE.md](NATIVE.md). For the UI check use Playwright 1.65.2 with its Chromium installation. The standalone HTML needs none of these tools.

```powershell
python native/build.py --wasm
python -m native.platforms --wasm
python -m web.build
node web/verify.cjs
python tests/browser_smoke.py
```

## Measured boundary

6,144 bytes was the single tested cap. We did not train a separate stretch-tier configuration. Sizes are measured deployments on the stated build, with the call-graph stack bound, numeric constants and public I/O included. The table reports amortized nanoseconds per step from 100 batches of the same 576 public frames on fit 113. Timing includes trace validation, reset and snapshot writes. Scheduling and emulation affect tail latency.

| Arm | Model | State | Stack bound | Constants + I/O | Total bytes | Median / p95 ns |
|---|---:|---:|---:|---:|---:|---:|
| C1 slots | 70 | 12 | 632 | 53 | 767 | 206.6 / 214.1 |
| B5 summary | 64 | 6 | 480 | 25 | 575 | 179.3 / 510.2 |
| B2 latch | 12 | 4 | 272 | 17 | 305 | 50.0 / 52.1 |
| B6 belief | 12 | 4 | 272 | 21 | 309 | 40.3 / 41.0 |

The complete shared DLL is 19,456 bytes. WASM is 7,631 bytes with fixed 131,072-byte linear memory. The 6 KiB comparison counts the controller's data and bounded working storage on the native build. It does not assert that the application or the WASM allocation fits in 6 KiB. Peak training process working set was 60,887,040 bytes and the largest evaluation worker peaked at 52,695,040. A 76-sample one-second replay window measured up to 15,598,272,512 of 16,756,944,896 visible system bytes unavailable, including unrelated applications. The latter is neither incremental project use nor a full-run maximum.

## Verification and limitations

- Snapdragon X Plus eight-core, Windows 11 ARM64 build 28120, x64 Python 3.12.10 under emulation, NumPy 2.4.3, psutil 7.2.2, pytest 8.4.2, Node 24.13.1, GCC 15.2.0, Zig 0.17.1, Clang 23.1.6. [Machine and replay receipt](results/verification.json).
- All 538,560 sealed runs matched exactly across Python, x64 C99 and WASM on all **10,316,160** action/state steps. Two clean local replays matched the original 47 raw shard and trace hashes, integer models, float C1 checkpoints, outcome tables and intervention results. These are repeated internal checks.
- [Conformance vectors](native/conformance.json) cover 90 trained models and 20 fixtures × 1,944 canonical frames. Native ARM64, emulated x64, WASM and sanitizer builds agreed on the same device. ASan printed three Windows interception warnings, limiting coverage. A second physical machine and an independent new family remain unverified.
- 25 pytest checks passed. The separate browser suite passed at desktop and mobile dimensions in offline Chromium 159. The embedded engine matched the native practice digest on 20,736 steps. The schedule probe identifies development versus transfer because the public number of decisions differs. Read the [leakage audit](CLAIMS.md) before interpreting transfer.

## Evidence map

| Artifact | Contents |
|---|---|
| [Research sources](PRIOR_ART.md) and [source register](manifests/sources.json) | Pinned repository evidence, versioned literature, provenance and scope |
| [Benchmark](BENCHMARK.md) and [integer contract](RUNTIME.md) | Generators, transitions, oracle, ABI and quantized updates |
| [Freeze](manifests/freeze.json) and [sealed roster](manifests/sealed.json) | Source and checkpoint SHA-256s, accepted and rejected identities |
| [Development](results/development.json) and [pilot](results/pilot.json) | Comparator selection, predictions, power, quantization, timing and sanity checks |
| [Outcomes](results/table.csv), [frontier](results/frontier.csv), [failures](results/failures.csv) | Every family, fit-aggregated arm, noise stratum, budget, latency, paired differences and causes |
| [Diagnostics](results/diagnostics.json) and [shards](results/shards) | Swaps, permutation, leakage probes, replayable examples, scores and trace hashes |

## Research and release history

The frozen receipts retain the original local revision IDs. The public lineage excludes the supplied brief and uses a public commit identity. Each corresponding stage preserves all other file bytes. The final release adds publication links and this mapping.

| Stage | Original research revision | Public revision |
|---|---|---|
| Pre-fit protocol and development roster | `c612dd63e58b1710e3a13a95a4d089331fac7ffd` | `654363f4c72a95e6d5619086d7153f3803f6d18d` |
| Models and comparator freeze | `72fd5100655d8db73e3098cbe3a6b4e5344a760d` | `d5fec2307da1ecd2241b5140e97ade4ed30d8039` |
| Sealed roster and runtime scorer | `71256a4d2a2e9945afaa4ea023a068b0225f31ce` | `8bdf0e423e856824fe72ddc3b315a8b68b669696` |
| Statistical implementation and diagnostics | `f3f8093b727e8d6d63261de7d52b7aec5f7e1809` | `cba14bc86fe210e642ae6d6a82d2f2c4ef1a2eff` |
| Results, replay commands and standalone lab | `995bc226349edbfe4ca298e047c22fbbba69c2f3` | `da4664eb909be04e8db176dcfc0ac559a51c1584` |
| Reproduction package | `68adb5751d23d2749580fb9dbaace4ded07c6179` | `db41b7ee8c34fe938fb656010081054756cd1fe5` |

The freeze SHA-256 is `285a2cca25ba4f6d2be33ece8a1f645ccd1f9d1caae90e33d4cfc1a18c0c282c`. The 90-model dictionary SHA-256 is `af85e24bcbfd50002c77a87843f72d4ef49010c192d817a287f001e39ebd1ae2`. The [verification receipt](results/verification.json) records the exact table, runtime, lab and trace digests. See [license scope](LICENSE) and [replication instructions](REPLICATION.md).
