# LANTERN 2 · runtime contract

The [Python reference](../lantern2/model.py), [C99 source](native/engine.c) and [WASM binary](native/portable.wasm) use the LNT2 contract. The original [LNT1 runtime](../RUNTIME.md) is a separate, unchanged implementation. The v2 controller has no access to the simulator, clock, family, panel, layout number, active key count, future rewards or latent signs. The browser is a host and includes the scenario draws needed to simulate the environment locally. It does not enforce a secret test boundary.

## One tick

Send eight bytes, little-endian `<BbbbBBBb`. Bytes interpreted as signed use two's complement.

| Byte | Meaning |
|---:|---|
| 0 | Public key 0 through 5 |
| 1–3 | Three signed readings, each −1, 0 or +1. Zero means absent |
| 4 | Channel mask, bit i set exactly when reading i is nonzero |
| 5 | Legal mask 1 for wait, 6 for a signed choice |
| 6 | Actual previous action 0 for wait, 1 for negative or 2 for positive |
| 7 | Receipt −1 for incorrect, +1 for correct or 0 for no receipt, subject to the named fault condition |

At every legal decision, a nonnegative raw score selects action 2 and a negative score selects action 1. Wait always emits 0. Exposed diagnostics contain three little-endian signed 32-bit integers, the action score and two raw Q6 prediction dots. Arms without the two prediction heads emit zeros for those dots. Diagnostic outputs do not enter the next tick.

The 12-byte model header is `<4sBBHI`. It contains magic LNT2, kind, zero reserved byte, payload length and CRC32 over the first eight header bytes followed by the signed int8 payload. CRC checks accidental corruption. SHA-256 pins the recorded artifacts. The format contains no executable code.

## Memory record formats

All records begin zeroed. Slots use tags 1 through 6 for keys 0 through 5. Tag zero denotes an all-zero empty record. Duplicate tags and invalid ranges fail load. Evidence saturates at ±7. The −8 nibble is invalid.

| Kind | Arm | Layout and update |
|---:|---|---|
| 0 | S3 | Three records of tag, signed byte evidence, unsigned byte age, priority 0–31 |
| 1 | P4 | Four records. First byte has tag in bits 0–2 and signed evidence in 3–6. Bit 7 is zero. Remaining bytes hold full age and priority |
| 2 | P6 | Six little-endian 16-bit records. Tag in bits 0–2, signed evidence in 3–6, age in 7–10 and priority in 11–15 |
| 3 | NOW | No persistent bytes. Original B1 linear head |
| 4 | LAST | Six signed latches. A nonzero majority replaces the keyed sign |
| 5 | SUM | Six saturating sums. Add the current vote total |
| 6 | LEAK | Six leaky sums and two signed recent tags. On a nonzero write, truncate the old value divided by two toward zero, then add the votes |
| 7–12 | TRUST, RULE, CUE, ECHO, MUTE, INVERT | Six two-byte keyed credit records |

The three slot arms reuse the v1 C1 payload for each seed. Age increments on occupied records at the start of every tick. A nonzero vote total writes the matching tag or the first empty record. If full, evict the lowest score `2 × priority + absolute evidence − age`, preferring the first slot on a tie. An opposite sign resets prior evidence before adding this vote. Priority is the same six-coefficient v1 function of a constant, sensor count, absolute vote total, sign conflict, absolute change and decision indicator. A write resets age to zero.

P4 keeps the original 255-tick age range. P6 caps age at 15, which is the existing readout limit. P6 fits every possible tag, so age beyond 15 cannot affect eviction. S3, P4, P6, NOW and LEAK use the original linear readouts and forecast heads. The replicated key-range projection is tested across all five original fits, including saturation.

### Credit records

Byte 0 holds the signed total evidence in its low nibble and evidence since a matched receipt in its high nibble. Byte 1 stores four two-bit fields from low to high. These are the last nonzero sign, the pending command, the confirmed sign and a capped write count. Signs use 0 for unknown, 1 for negative and 2 for positive. The count saturates at three.

A nonzero receipt for a pending sign recovers `pending × receipt`. Write the confirmed sign, clear the new evidence and count, and retire the pending command. Ignore unmatched receipts. The benchmark permits at most one unresolved command per key. New nonzero readings increment the count and update the last sign, total and, once confirmed, the post-receipt sum. At a decision, store the actual issued sign. In an edited branch a forced command replaces the proposal for this purpose. No timestamp, global register or uncharged mutable state is needed.

TRUST takes the confirmed sign when present. RULE uses `2 × confirmed + post` with a confirmation. Both default to total evidence before confirmation. ECHO uses the exact [16-feature basis](../lantern2/model.py). For total evidence m, new evidence u, confirmed sign a, last sign l and write count n, the two mutually exclusive blocks are

- Unconfirmed, first six coefficients applied to `sign(m), m, l, l·n, sign(m)·n, m·n`.
- Confirmed, last ten coefficients applied to `a, u, sign(u), l if n else 0, a·n, a·abs(u), sign(m), m, sign(u)·n, u·n`.

Unused features are zero. CUE fits the same basis with receipt updates suppressed. MUTE suppresses those updates with the original ECHO weights. INVERT reverses the reward sign inside the credit rule. These controls still record issued commands.

Each fit used 1,280 exploration missions and 5,120 public labels. [Training](../lantern2/train.py) samples command signs independently of the environment. It stores a feature vector at each request and resolves its label only when the receipt arrives. The ridge solution has penalty 4, Q6 rounding to nearest with ties to even and signed int8 saturation. Each `models/<fit>/fit.json` contains the feature Gram matrix, target cross-products, float and integer weights, stream hash and model hashes. Training uses no test feedback.

## Generator and scoring

The first two public requests always address the first two objects of a random permutation. A load takes a prefix of length two to six. Ticks 0–11 are two shuffled sweeps of the six possible objects. Inactive transmissions become blank waits. Ticks 12 and 17 request commands. Ticks 20 and 21 return both keyed receipts, in sampled order. Ticks 22–29 contain a shuffled sweep and two extra opportunities. Ticks 30 and 35 request two distinct outputs. Ticks 37 and 39 return their receipts. No early termination occurs.

In mixed conditions each channel has a 30% erasure probability. Conditional on availability, independent error chances are 8.5%, 15.5% and 24.5%, with an additional shared 8.5% sign inversion per pulse. The second phase changes each latent sign independently with probability 21%. Bursts substitute a shared inversion draw with probability 37.5% over a sweep or the final eight opportunities. Volatile uses 70% sign changes. Clean removes changes and sensor faults. Silent removes sensor and receipt signs. Blackout removes only signed receipts. Invert negates them. Permuted replaces every key k by (5k + 3) modulo six.

For Turntable, start at position one in the active list. Move one place per initial sign, wrapping around. These are the two output addresses. A pass needs three correct including the last. For Switchyard, equal commands keep the inputs in order, unlike commands swap them. Both outputs and one or both inputs must be correct. Development Relay repeats its inputs and Offset visits positions two and three modulo load. Both require at least three correct commands. All ticks and indices start at zero.

The main gzip score files are laid out in order of layout, ascending load, [fit and arm](../lantern2/design.py). A row has four bytes. The first three are four-bit masks for positive commands, correct commands and pre-choice tag presence (slots only). Bit zero denotes the first request. The last byte carries success in bit zero. For the four-key P4 intervention, bit one records a changed last command and bit two the outcome after deletion. Separate reliability files have one load and one mask each. Each receipt hashes uncompressed scores, the public input stream and every action, post-step state and diagnostic byte.

## Deployment boundary

Measured on the recorded GCC 15.2.0 x86-64 Windows build under ARM64 emulation. Native data includes the model header, payload, persistent state, worst static call-path stack, immediate numeric algorithm constants, read-only tables and 21 public I/O bytes. Trace archives, host buffers, executable code and the simulator are outside that data budget. The shared native library is 19,968 bytes. The WASM module is 6,261 bytes with a fixed 131,072-byte memory. A 6,144-byte native data cap does not describe the footprint of the entire application.

| Arm | Model B | State B | Stack B | Constants + I/O B | Total B | Median / p95 ns |
|---|---:|---:|---:|---:|---:|---:|
| S3 | 70 | 12 | 528 | 41 | 651 | 144.79 / 156.98 |
| P4 | 70 | 12 | 528 | 41 | 651 | 148.18 / 199.27 |
| P6 | 70 | 12 | 528 | 37 | 647 | 161.35 / 210.94 |
| LAST | 12 | 6 | 208 | 21 | 247 | 26.98 / 27.19 |
| LEAK | 64 | 8 | 416 | 29 | 517 | 121.46 / 166.67 |
| RULE | 12 | 12 | 352 | 33 | 409 | 46.98 / 47.50 |
| ECHO | 28 | 12 | 352 | 29 | 421 | 64.90 / 65.73 |

These are 100 warmed batches of the same 960 public frames, timing the native trace API including validation, one batch reset, per-frame snapshots and diagnostics. Timing varies with machine load and emulation. The [full profiles](evidence/profiles.json) include all arms, compiler flags, object sections and platform checks. ECHO used 12 more total data bytes than RULE and had higher median latency. They have the same persistent state size.

## Building and checking

```powershell
python v2/native/build.py --wasm
python -m lantern2.check
python -m lantern2.platforms
python -m lantern2.web
node v2/web/verify.cjs --full
```

The build writes into `v2/native/build/`. The browser embeds the pinned `v2/native/portable.wasm`. Check their SHA-256 equality before comparing a locally rebuilt module. The optional `python -m lantern2.platforms --arm64 --sanitize` command is for the documented Windows ARM64 environment with Zig and local sanitizer runtimes, as described in [the original platform notes](../NATIVE.md). The v2 command makes no downloads. It checks 65 artifacts on all 2,916 canonical frames plus 260 consecutive waits per artifact. All three native builds matched 206,440 steps and snapshot continuations. ASan emitted three Windows interception warnings, which limit sanitizer coverage. All platforms were checked on the same physical device.
