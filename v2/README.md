# LANTERN 2 · memory workbench

A standalone instrument for comparing what tiny controllers remember, where they disagree and what happens if you change a decision.

[Workbench](web/index.html) · [Results](RESULTS.md) · [Runtime and byte layouts](RUNTIME.md) · [Locked protocol](PROTOCOL.md) · [Sensitivity design](RELIABILITY.md) · [Original v1](../web/index.html)

## First minute

Open `v2/web/index.html` directly in a current browser with WebAssembly and gzip decompression. The single file includes the original Classic lab, every model used by v2, the public simulator, the recorded cases and all the charts. No downloads, sign-in or server are needed. On a source-hosting site, download the HTML before opening it.

1. Choose **Lost key**. At tick 12, key A is needed. P4 retained −3. S3 has an empty reading for A. Follow the **tick 11** link to see what replaced it.
2. Return to the first decision. Choose **Edit this tick**, clear key A from the left controller and run the branch. Both sides now choose positive. Look at how the next two commands affect later requests. **Clear edits** restores the exact original trace.
3. Choose **Delayed credit**. Follow the receipt link from the third request. Compare ECHO's combination of new votes and old feedback against RULE's fixed two-vote prior. Open **Inspect bytes and model scores** to see each raw input, state, action proposal and readout.
4. Choose **Burst failure** to see both controllers reach the final request with three correct commands and only RULE finish successfully.
5. Open **Results**. Select a key count on the plot. The A-only and B-only buttons open real disagreements at the first different command. Returning to the comparison cycles through examples. **Save table** downloads all 13 rows of the selected cohort.
6. Open **Reliability**. With the sign-change probability set to 21%, move receipt errors from 0% to 25%. The comparison with muted feedback changes sign. Inspect the bootstrap range, then choose a particular pattern of errors. The map averages probabilities. Each replay is one concrete pattern.

The cyan and amber labels identify controller sides. The letters A through F in the dial identify objects. The center can show two keys when the commands steer the controllers down different routes. Each meter grows left for negative evidence or right for positive evidence. A dashed meter is absent. A signed zero in a fixed-address controller is a real stored value. The controller receives only the eight public bytes. The lab can show correctness for inspection after a decision.

On phones, **Configure** reveals the panel, mechanism, key count, signals, layout and fit. On a keyboard, use Space to play or pause, the arrow keys to step, Home and End to jump, D for the next disagreement, E to edit and Escape to close dialogs. Keyboard shortcuts apply outside native controls.

## What runs where

| Panel | Mechanisms | Layouts | Conditions |
|---|---|---:|---|
| Validation | Relay, Offset | 64 each | Mixed |
| Primary | Turntable, Switchyard | 1,024 each | Mixed |
| Confirmation | Turntable, Switchyard | 1,024 each | Mixed |
| Stress | Turntable, Switchyard | 64 each | Eight matched variants |
| Reliability | Switchyard | 512 | Four keys, 16 sign-change and receipt-error patterns |
| Practice | All four | 128 each | Eight variants, unscored |

For the main panels, 26,240 layout, load and condition combinations × five fits × 13 arms give 1,705,600 runs. The separate sensitivity extension adds 532,480. The archive includes 2,238,080 scored runs or 89,523,200 steps. Layouts persist across key counts, fits and matched perturbations. These totals measure replay coverage. Statistical sample sizes are much smaller.

Practice provides another 20,480 interactive combinations before selecting fits and controllers. Results and Reliability always use the archived unedited runs. The eight conditions are mixed, clean, absent receipts, reversed receipts, correlated bursts, rapidly changing signs, no cues or receipts, and renamed keys. Choose **Classic v1** for the unchanged v1 tasks and 60-second challenge.

## Local commands

Run commands from the project root. The bundled browser file requires none of the following packages. For the Python tools use Python 3.12 and [the pinned dependencies](../requirements.txt). For native checks use GCC with binutils, either on PATH, at the MSYS2 UCRT64 default location or via CC. Node 24 runs the standalone WASM checks. Building a new WASM file additionally requires ziglang. Automated browser tests require Playwright with installed Chromium.

```powershell
python -m pip install -r requirements.txt
python -m lantern2 lab --port 8795
```

The optional loopback server returns only the [workbench](http://127.0.0.1:8795/) and [classic lab](http://127.0.0.1:8795/classic). A port of 0 requests an available local port. Stop the process with Ctrl+C. All application state and replay edits stay in the browser until you export.

```powershell
python -m lantern2 hashes
python -m lantern2 smoke
python -m pytest -q
python tests/browser_v2.py
python tests/browser_smoke.py
python -m lantern2 full --workers 3
python reproduce.py full --workers 2
```

**Hashes** checks the source, stored models, scores, validation choice, and the 262-file v1 release inventory. It also checks SHA256SUMS in a packaged extraction. **Smoke** adds exhaustive canonical public-frame tests with aging, a byte-for-byte HTML rebuild check and a sample from each of the 66 score batches. **Full** regenerates weights, all scores, all matched action, state and diagnostic traces, statistics, mechanism audits, reliability estimates and the entire browser replay. Use a separate empty directory for a fresh run, such as `python -m lantern2 full --workers 3 --out reproduction/check-2`. Existing matching batches resume. A mismatched artifact stops the run. The reference output stays in `v2/`.

The defaults allow one to four workers, require 500 MB free for scratch, and use no GPU or external compute. Allow several minutes for a complete run. A different floating-point library can change the saved training coefficients. The strongest bitwise replay check targets the recorded environment. The main native footprint figures are compiler-specific. For a build from source and additional cross-platform checks, see [RUNTIME.md](RUNTIME.md).

## Share or verify a branch

```powershell
python -m lantern2 case --export scratch/lost.json
python -m lantern2 case --family switchyard --a ECHO --b RULE --index 5 --tick 30
python -m lantern2 case --panel stress --mode burst --load 5 --a ECHO --b RULE --index 3 --tick 35
python -m lantern2 case --panel sensitivity --mode mask06 --a ECHO --b MUTE
python -m lantern2 verify scratch/lost.json
```

**Import** accepts JSON from either the command line or the workbench. A branch can replace a sensor triple, erase a keyed record, drop or reverse a receipt or override a legal command. Edits are applied at their original ticks before later choices are recomputed. A forced command changes the pending sign and the route. One edit is available per side per tick. Changing a scenario clears temporary edits. Export first to retain them.

Try the saved examples for [a missing key](examples/lost-key.json), [the erased branch](examples/key-erased.json), [delayed credit](examples/delayed-credit.json) and [a correlated burst](examples/burst-failure.json). To replay all four in Python and C, use the following command from PowerShell.

```powershell
Get-ChildItem v2/examples/*.json | ForEach-Object { python -m lantern2 verify $_.FullName }
```

Each `LNT2-replay/1` file binds the experiment digest, selectors, tick, ordered edits and two 40-row traces. Each row holds the public frame in hex, proposed action, issued action, resulting state in hex, integer score and two diagnostic dots. Import regenerates both sides, compares every row and rejects unknown versions, invalid values, excessive size or changed traces. Replay consistency does not establish the author's identity. v1 retains its own separate export format.

## Source navigation

- [Missions](../lantern2/world.py), [public ABI](../lantern2/abi.py), [Python policy](../lantern2/model.py), [public-label training](../lantern2/train.py)
- [C99](native/engine.c), [WASM](native/portable.wasm), [native checks](../lantern2/platforms.py), [browser parity](web/verify.cjs)
- [Roster](roster.json), [freeze](freeze.json), [main receipts](evidence/receipts.json), [sensitivity results](reliability/map.json)
- [Full table](evidence/table.csv), [paired intervals](evidence/summary.json), [score audit](evidence/audit.json), [mechanism checks](evidence/mechanisms.json)
- [Replay commands](../lantern2/__main__.py), [replay format](../lantern2/replay.py), [interactive simulator](web/engine.js), [browser tests](../tests/browser_v2.py)
