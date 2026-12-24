# Research report · 24 December 2026

**Verdict — Not supported.** Three learned-priority slots did use remembered evidence. In these two unseen mechanisms the smaller summary controller made many more successful decisions. Keep B5 as the validation-selected reference. The entire first round, including confirmation, is spent.

## What the experiment tested

C1 writes one of three object records when a nonzero vote arrives. A six-coefficient ridge model predicts the usefulness of retaining the write. Its label is future same-object agreement with an observable nonzero vote or the teacher's next choice, weighted more heavily for a choice. Training uses a per-key evidence history to form these features. Inference has only surviving records. Age and magnitude influence eviction. Contradictory readings reset accumulated evidence. A second pair of heads predicts next public majority sign and delivered reward given the issued action. These heads do not directly drive the policy. The agreement proxy drives priority. This is a limited test of predictive selection. It does not learn the counterfactual value of retaining an event end to end.

B5 has one leaky signed count for **every** key and a two-event buffer. The four distinct addresses and a shared polarity convention make this a serious comparator. The behavior teacher B2 is an even simpler last-sign latch. Its information ceiling and its inductive bias are shared across supervised fits. The different unseen transitions change which earlier facts matter, especially the need to recover the *executed* charge polarity. No hidden-state teacher, task labels, post-deployment training or controller-specific adapter was used. A0 alone reads the simulator's optimal decision and solved all 5,984 sealed tasks. The experiments measure short synthetic missions.

## First and only frozen round

One configuration per arm. We trained all five fits with 512 episodes each. Mixed validation favored B5 at 1,025/1,280 over B2 at 980 and C1 at 900. B1 won the prespecified tie on clean validation. Development discordance was 0.16015625. The approximate requirement was 695 paired layouts per family for a five-point effect with 80% power under that estimate, versus 4,334 in the worst case. We used 1,024 per family on each mixed panel. These assumptions do not imply reliable population inference from two families. See [protocol](PROTOCOL.md), [validation and timing](results/development.json) and [gates](results/summary.json).

The two families are equally weighted. Every mixed family row has 1,024 tasks × five fits. Counts include correlated fits. Intervals come from 32,768 paired bootstrap draws, resampling fits jointly and tasks within families. Macro draws also resample families. The adjusted lower bound uses one-sided alpha 0.05/7. All differences are C1 minus the validation-selected comparator, in percentage points.

| Panel and family | C1 | Comparator | Rescues / losses | Difference | Descriptive 95% interval | Adjusted lower |
|---|---:|---:|---:|---:|---:|---:|
| Primary resource | 3,255 / 5,120 | 5,004 | 2 / 1,751 | −34.16 | −37.09 to −31.25 | −37.83 |
| Primary async | 3,150 / 5,120 | 3,660 | 410 / 920 | −9.96 | −12.99 to −6.93 | −13.87 |
| **Primary macro** | **6,405 / 10,240** | **8,664** | **412 / 2,671** | **−22.06** | **−35.54 to −8.54** | **−36.18** |
| Confirmation resource | 3,440 / 5,120 | 5,032 | 5 / 1,597 | −31.09 | −33.95 to −28.30 | −34.69 |
| Confirmation async | 3,065 / 5,120 | 3,785 | 320 / 1,040 | −14.06 | −17.09 to −11.13 | −17.87 |
| **Confirmation macro** | **6,505 / 10,240** | **8,817** | **325 / 2,637** | **−22.58** | **−32.40 to −12.70** | **−33.08** |
| Clean development families vs B1 | 5,120 / 5,120 | 5,120 | 0 / 0 | 0.00 | ceiling | −0.48 |

The clean paired ceiling was preserved across all 1,024 tasks and all five fits. The exact upper bound on a task having any loss is 0.4814% conditional on these fits. Six transfer gates failed. C1 also required 192 more bytes than B5 under the same measured boundary. The stronger memory condition failed independently. Even the 309-byte B6 was ahead of B5 on primary at 8,760/10,240. Changing the selected baseline after seeing these runs would be inappropriate.

## What helped and what failed

| Arm or intervention | Primary successes / 10,240 | Confirmation / 10,240 | Measured bytes |
|---|---:|---:|---:|
| B0 seeded random | 3,846 | 3,786 | 329 |
| B0m training majority | 4,991 | 5,104 | 302 |
| B1 reactive | 4,991 | 5,104 | 561 |
| B2 keyed latch | 8,590 | 8,715 | 305 |
| B3 Elman | 4,899 | 4,786 | 1,683 |
| B4 ternary controller | 4,913 | 4,880 | 871 |
| B4p predictive initialization | 4,996 | 5,061 | 871 |
| B5 summary and buffer | 8,664 | 8,817 | 575 |
| B6 vote accumulation | 8,760 | 8,795 | 309 |
| C0 FIFO | 5,743 | 6,042 | 767 |
| **C1 predictive priority** | **6,405** | **6,505** | **767** |
| Clear each tick | 4,991 | 5,104 | 767 |
| Freeze writes | 4,991 | 5,104 | 767 |
| Random replacement | 5,732 | 5,937 | 771 |
| Least recently updated | 5,579 | 5,858 | 767 |
| Retain conflicting evidence | 6,613 | 6,571 | 767 |
| Remove predictive training | 5,725 | 6,035 | 767 |
| Shuffle cue associations | 3,902 | 3,818 | 767 |

C1 beat FIFO by 6.46 and 4.52 points, but the descriptive macro intervals (−1.19 to 13.90 and −5.99 to 15.48) include zero. Removing the contradiction reset **increased** point estimates on both panels. This also has intervals spanning zero. Removing predictive learning disabled both agreement-based priority and forecast fitting. These fitted variants are whole-policy comparisons, so their differences do not identify a single causal coefficient. In particular, the shared observation teacher favors explicit keyed methods. One tuning setting and an Elman comparator do not establish what a well-tuned GRU could do. The fixed random and random-replacement streams restart each episode. They are descriptive checks.

### A concrete failure

On primary resource 243665002609872706, training fit 113, both controllers selected negative charge at zero-based tick 6. At tick 10 C1 reused the slot for object 1 to write object 0. Both chose an inefficient route at tick 11, but retained enough energy. At tick 16 C1 had lost object 1 and chose positive discharge. B5 still held the negative sign and finished. Replay with `python reproduce.py case`. On async 1132242957879065968 C1 instead kept the right polarity while B5 sent a wrong request and repeated it on retry. Replay with `python reproduce.py case --example async/rescue`.

Across the two resource panels for fit 113, 671 of 672 B5-only wins had an absent C1 key at one or more choices, and 665 had a wrong final choice. But 801 of 1,336 mutual wins also had an absent key. Absence includes never-written or tied readings. This association alone cannot establish that eviction caused each loss. The detailed [diagnostics](results/diagnostics.json) retain register bytes and decisions for the first win and loss in each family. Aggregate [failure counts](results/failures.csv) include 1,725 primary polarity mismatches versus 140 energy failures, and 1,835 async commit rejections versus 135 unserved objects for C1.

### Prediction and quantization

On the same 65,280 validation transitions, conditioned on the same teacher commands, C1 improved next-reward MSE from B1's 0.03502 to 0.02668. Next-sign MSE got slightly worse (0.79448 to 0.79535). B5 scored 0.78916 and 0.02760 respectively. B3 had the best next-sign MSE of these four (0.77832), yet only 4,899 primary successes. The predictive metrics do not support transfer superiority.

Float C1 used discrete evidence with floating priority and readout. Its clean score and quantized score were both 1,280/1,280, with zero action-trace disagreements. On mixed validation the fixed-point export dropped from 909 to 900, a 0.70-point reduction with 79 changed action traces. Partial dropped from 1,225 to 1,220. Only the integer models were scored on the sealed panels.

### Stress and intervention checks

Each stress total is 48 layouts × two families × five fits. All nine strata are descriptive. The paired rotation experiment below is separate from the independently sampled permute stratum.

| Stratum | C1 / 480 | B5 / 480 |
|---|---:|---:|
| Reliable delayed cues | 310 | 480 |
| Burst faults | 155 | 205 |
| Conflicting sensors | 470 | 480 |
| Dense distractors | 315 | 390 |
| Erasure of second cue | 300 | 305 |
| Cyclic sensor permutation | 330 | 400 |
| Random delivered rewards | 275 | 415 |
| Twice the horizon | 275 | 425 |
| Four times the horizon | 210 | 415 |

At a fixed twin decision frame, swapping pre-choice states changed 620 of 1,280 C1 decisions. Correct decisions fell from 950 to 330. B5 fell from 1,280 to zero. Swapping states on indistinguishable histories never changed an action and every controller achieved exactly 640/1,280, the balanced ceiling. This demonstrates dependence on history, with no guarantee of a particular latent interpretation. Paired channel rotation on 48 primary layouts per family × five fits changed zero C1 actions in 480 runs. The recurrent and ternary models did change some decisions.

## Leakage and limits

We rejected 3 duplicate development identities and 12 more when sealing evaluation. The exact checks cover layouts, latent assignment, schedules, seed and a canonical B2 public trajectory. They cannot rule out shared subgraphs or equivalent histories under another action sequence. The ABI and narrow integer module have no identifier or privileged field. Rejection tests cover malformed frames, state, manifest data, seed and action. A simple categorical probe fit on alternating tasks within each group scored 1,001/2,048 for primary versus confirmation and 1,045/2,048 for unseen family from the reset frame. Its first-choice-frame outcome accuracy equaled the constant predictor (1,277/2,048). Reset votes do carry desired first-action information (1,311/2,048), as designed.

**Development versus transfer is identifiable from the full public decision schedule** (256/256), because there are two versus three turns. The reset metadata probe also scored 145/256 for this split. Schedule is a lawful consequence of different mechanisms, and is unavailable in advance. These probes do not establish indistinguishability or exclude all possible shortcuts. No learned policy was handed schedules, and training contains no held trajectories. The fixed public vocabulary and only two selected mechanism families limit interpretation.

## One next experiment

Freeze an equal-12-byte state comparison of three four-byte slots against four three-byte records, compressing age and priority into one byte. Hold the readout, teacher, arithmetic and training budget fixed. Have another evaluator generate fresh tasks that vary concurrent object count from two to six. Predeclare the interaction of controller and object count on paired success, alongside final-choice key availability. A sharp reversal at four objects would implicate coverage. A persistent loss even with every key present would challenge the predictive objective. No testing of this hypothesis on the spent rosters.
