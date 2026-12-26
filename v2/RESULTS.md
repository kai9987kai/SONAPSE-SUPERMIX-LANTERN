# When more memory helps, and when old feedback hurts

**Internal synthetic study · 26 December 2026.** The two predeclared comparisons passed on both new panels. The first margin for the feedback controller was narrow. The original v1 result remains negative and B5 remains its reference.

The [interactive lab](web/index.html) contains every recorded example, including failures. The lab runs a freestanding integer controller on each public input. You can erase a record, replace a sensor reading or force a command and watch the subsequent route change.

## What changed

The [v1 study](../CLAIMS.md) observed that the original three-slot controller often lacked a requested key. The first new comparison changes the record encoding while holding the prediction heads, learned priority, input features, teacher history and arithmetic fixed. No v1 test layout was reused. S3, P4 and P6 all carry 12 persistent bytes.

The second comparison uses the two initial commands as probes. ECHO stores the pending sign per key, waits for the matching signed receipt, then combines that evidence with later observations. Its 16 integer coefficients were fitted from randomized public interactions. RULE uses a fixed two-vote weight for a confirmed sign. It won validation with 2,910 successes in 3,200 runs, ahead of ECHO at 2,868. All fit seeds are retained.

Both panels contain two named mechanisms with 1,024 new layouts each, five fits and five paired loads. At each load there are 10,240 paired runs per panel, with 51,200 across all loads. Commands can alter later addresses. Every contrast compares missions under identical exogenous draws and each side's own actions. Units for uncertainty are layouts and fit labels. The number of independent layouts in a panel is 2,048.

## A · Packing four records prevented a specific failure

| Four active keys | Primary | Confirmation |
|---|---:|---:|
| S3 successes | 6,125 / 10,240 | 6,350 / 10,240 |
| P4 successes | 7,515 / 10,240 | 7,445 / 10,240 |
| P4 only / S3 only | 1,870 / 480 | 1,640 / 545 |
| S3 held the final key | 7,735 | 7,660 |
| P4 held the final key | 10,220 | 10,215 |
| First different command | 4,220 | 4,250 |
| Of these, P4 had the key and S3 lacked it | 4,220 | 4,250 |

At two or three keys the two controllers always issued the same commands. The paired four-minus-three-key interaction in mission success therefore equals the four-key difference. When the controllers first differed, their entire command histories up to that decision still matched. In **all 8,470 such runs** P4 had the key and S3 did not. A stored record could still be stale or wrong.

The deletion intervention holds P4's own history fixed up to its final request. Removing the requested entry changed 5,110 commands on primary and 5,035 on confirmation. The resulting loss of success was 30.62 and 30.86 percentage points, after allowing 710 and 620 rescues. This demonstrates read dependence. It cannot assign a unique cause to every original failure.

**More records did not make the readout exceptional.** P4 trailed LEAK by 0.27 and 0.20 points at four keys. Both paired 95% intervals included zero. P6 exceeded P4 by 17.29 and 15.97 points at six keys, yet matched the six-byte LAST latch on every decision across both main panels. P6 has no eviction pressure on this address space. These experiments support the coverage explanation under these mechanics. They give no evidence of a learned-priority advantage over simpler full-coverage memory.

[Inspect the original](examples/lost-key.json) · [Delete key A](examples/key-erased.json) · [Mechanism counts](evidence/mechanisms.json)

## B · Delayed feedback helped on average

| Paired mission outcomes | Primary | Confirmation |
|---|---:|---:|
| ECHO | 39,496 / 51,200 (77.14%) | 38,777 / 51,200 (75.74%) |
| Selected RULE | 38,465 / 51,200 (75.13%) | 37,490 / 51,200 (73.22%) |
| ECHO only / RULE only | 3,704 / 2,673 | 3,917 / 2,630 |
| CUE, fitted without feedback | 38,027 (74.27%) | 37,379 (73.01%) |
| MUTE, ECHO weights with feedback withheld | 37,488 (73.22%) | 36,946 (72.16%) |
| LEAK, extended v1 B5 | 37,957 (74.13%) | 37,010 (72.29%) |

ECHO beat the strongest other arm, RULE, by 1,031 and 1,287 successes. At 51,200 runs the predeclared two-point minimum was 1,024. Primary cleared it by **seven successes**. The adjusted lower bounds exceeded zero but both were below two points. The study does not establish a population gain of at least two points.

The ECHO versus RULE differences were +2.07 and +1.67 points on Turntable, and +1.95 and +3.36 points on Switchyard. The first Switchyard marginal 95% interval included zero (−0.04 to +3.81 points). The protocol requires positive family point estimates and adjusted macro bounds. All five fits had positive macro differences in both panels.

### Why the feedback result changes with drift

ECHO and MUTE made identical pre-feedback decisions in all 102,400 paired main runs. They therefore visited the same later keys. The following descriptive breakdown counts individual post-feedback decisions. It uses the latent labels for analysis only.

| Requested key | Primary correct, ECHO / MUTE | Confirmation correct, ECHO / MUTE |
|---|---:|---:|
| New, no receipt | 16,655 / 16,655 of 19,794 | 16,296 / 16,296 of 19,368 |
| Returning, same sign | 60,081 / 56,393 of 65,024 | 60,014 / 56,623 of 64,393 |
| Returning, changed sign | 10,942 / 11,943 of 17,582 | 11,080 / 12,324 of 18,639 |

Old evidence helped for stable returns and hurt after a change. The comparison with CUE also includes a training difference. MUTE isolates withholding inference-time credit at the same weights. A matched control with a known sign-flip oracle was never available to the policy.

[Replay delayed credit](examples/delayed-credit.json) · [Replay a burst failure](examples/burst-failure.json) · [All 1,430 table rows](evidence/table.csv)

## The eight locked bounds

All effects and limits below are in percentage points. The adjusted lower limit uses the one-sided 0.05 / 8 quantile. The two-sided intervals are marginal. The 16,384 bootstrap draws resample layouts within each family and five fit labels jointly. All conditions and arms of a resampled layout stay paired. Equal weighting is conditional on the two named families.

| Panel | Comparison | Estimate | 95% interval | Adjusted lower |
|---|---|---:|---:|---:|
| Primary | P4 − S3 success interaction | +13.57 | +11.57 to +15.58 | +11.05 |
| Confirmation | P4 − S3 success interaction | +10.69 | +8.74 to +12.60 | +8.20 |
| Primary | Final key availability interaction | +24.27 | +22.41 to +26.12 | +21.92 |
| Confirmation | Final key availability interaction | +24.95 | +23.10 to +26.81 | +22.53 |
| Primary | ECHO − RULE | +2.01 | +0.73 to +3.26 | +0.35 |
| Confirmation | ECHO − RULE | +2.51 | +1.27 to +3.77 | +0.94 |
| Primary | ECHO − MUTE | +3.92 | +2.26 to +5.79 | +1.85 |
| Confirmation | ECHO − MUTE | +3.58 | +2.26 to +5.00 | +1.89 |

[Protocol](PROTOCOL.md) · [Freeze](freeze.json) · [Intervals, denominators and gates](evidence/summary.json)

## Stress and limitations

The same 128 additional layouts were replayed across all conditions. Each condition has 3,200 paired runs. These screens are descriptive.

| Condition | ECHO | RULE | MUTE | Interpretation |
|---|---:|---:|---:|---|
| Mixed | 2,510 | 2,475 | 2,395 | Small edge over the selected rule |
| Clean | 3,200 | 3,200 | 3,200 | Every selected-baseline success preserved |
| Missing receipts | 2,395 | 2,245 | 2,395 | Withholding the channel recovers MUTE |
| Reversed receipts | 1,970 | 1,240 | 2,395 | Less affected than RULE but worse than MUTE |
| Correlated sensor bursts | 1,362 | 1,500 | 1,319 | ECHO lost 4.31 points to RULE |
| Frequent sign changes | 1,899 | 1,520 | 1,977 | CUE was stronger at 2,213 |
| No cues or receipts | 860 | 860 | 860 | Ambiguity remains |
| Renamed keys | 2,510 | 2,475 | 2,395 | Decisions, hits and slot presence preserved |

The public schedule is identical across families. Active keys and traffic still reveal information about load. The [audit](evidence/audit.json) found no duplicate first-request prefix or full LAST trajectory across 28,160 mixed scenarios, including training. Random idle traffic also contributes to uniqueness, so this cannot establish absence of every shortcut. In 8,320 paired silent twins, opposite hidden signs produced identical visible histories, final states and actions. At most one twin could pass. The privileged oracle completed all 26,240 scored main scenarios. A separate route calculation verified the recorded correctness of all 1,705,600 main runs.

### Exploratory reliability map

After the stress screens, a [separate plan](RELIABILITY.md) fixed 512 fresh four-key Switchyard layouts. All 16 combinations of the two relevant sign changes and two possible receipt reversals ran under all fits and controllers. The map integrates each pattern with its exact probability assuming independent events. It keeps the mixed sensor noise and contains no refitting.

At a 21% chance of a sign change per returning key, ECHO minus MUTE was +4.53 points with accurate receipts, +1.68 at 10% receipt errors and −2.47 at 25%. Expected rates crossed at about **16% errors** on this finite sample. A descriptive crossed bootstrap over the same layouts and fits gave a wide 95% range from **7.64% to 29.88%** for that crossing. All 16,384 draws had one crossing. The separate 95% difference intervals at 10% and 25% each include zero. A deployment decision would require matched field data.

[Pattern counts and trace digests](reliability/map.json) · [Crossover uncertainty](reliability/uncertainty.json)

## Scope

Everything above concerns repeatable CPU experiments on synthetic mechanisms designed within one project. The study has no independent external evaluator. Five fits give limited information about fit variability. Reproducing the implementation on the same device checks engineering consistency. The next discriminating test would have an independent author specify a new routing mechanism with naturally delayed, sometimes missing acknowledgements and correlated sensor failures. Freeze the existing policies and compare ECHO, MUTE, RULE and LAST on that mechanism before considering broader use.
