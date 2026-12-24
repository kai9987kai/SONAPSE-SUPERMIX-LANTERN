# What a mission measures

All tasks are deterministic given the generator version, seed, mode and executed commands. They model discrete interactions with four addressed synthetic objects. All randomness is consumed before reset. Each policy receives only the eight bytes in [RUNTIME.md](RUNTIME.md). A request names a public object, three sensors report signed polarity if available, and the legal mask allows either a mandatory wait or a choice of negative/positive terminal. A wait consumes a tick. The next observation shows the previous command and any reward delivered now. Delayed rewards can arrive after a wait. There are no free actions, probes or privileged reliability flags.

A run lasts 18 ticks including the last reward delivery, or 36/72 in horizon stress. Failed missions keep the same clock. Commands one and two select minus and plus. The signal is a recommendation about the currently useful polarity, which can be wrong. No inference API receives the desired action, hidden charge, queue, packet role, clock, seed or family name. The displayed oracle uses the simulator and is excluded from comparisons.

## Four development mechanisms

- **Fork.** The first route command determines which branch, sensor stream and second object are visited. A dead end cannot be rescued even if the second exit is correctly selected.
- **Switch.** Both switches must activate the same object under its current polarity. With probability 0.75 the polarity reverses after the first command. A new burst of readings supplies the evidence for a possible change.
- **Sensor.** Two stages establish and retain a link. The required polarity and channel reliability change over time. Each stage has a hidden channel ranking, independent flips and a stronger common disturbance. The highest-ranked source rotates for stage two.
- **Binding.** Two object codes arrive before the first turn. Choosing the first polarity sets the lock orientation for the second turn. Both must be valid. Only the joint result is acknowledged, after the second command.

Every development mission has two consequential turns. An unbounded history teacher for the resolvable clean and partial modes can simply record each object's latest nonzero majority and choose its sign on demand. The unit suite tests this rule. The benchmark deliberately allows this strong shortcut. On noisy tasks it is a heuristic.

## Two internal transfer mechanisms

The independent evaluator package shares the transport and wire contract. Its layout, fault process and transition code are separate. It generates three consequential turns per mission.

**Resource.** The selected terminal gives three charge units when efficient and two otherwise. The chosen polarity remains on the capacitor. A route through a second object costs one unit when efficient and two otherwise. The final inverter needs at least one unit and the actual charging polarity, including when the first command was suboptimal. An ineffective acquisition or a costly route can each be survived, while both together exhaust the supply. The first two rewards indicate efficiency, the third mission completion.

**Async.** Two objects receive requests, each evaluated only at its own delayed acknowledgement. An acknowledgement identifies the object and delivers a signed reward. The order can reverse. The last service slot addresses the earliest rejected request, or the later acknowledgement when both succeeded. The requested object needs its original polarity for a retry or final commit. Both objects must be accepted by termination. Two rejections leave insufficient service capacity. The last object selection is a public consequence of history.

These are synthetic transfer tasks with shared sensor semantics, distinct action effects and short horizons. A family can sometimes be inferred from lawful history, e.g. turn count. Neither success nor sensor memorization demonstrates general navigation or arbitrary hidden-model control. The evaluated mechanisms were designed within the project and are visible in source. They do not constitute independent blinded replication.

## Observation and perturbation contract

| Mode | Change |
|---|---|
| clean | Reliable measurements are also present on the turn itself, including the charged polarity on final discharge. |
| partial | Error-free delayed cues. No current reading at a turn. |
| mixed | Latent local and common-mode channel errors, missing votes, random distractors. |
| dense | Mixed faults with a reading at every distractor tick. |
| burst | In one stage a common reversal spans two consecutive cue ticks, with remaining local errors. |
| conflict | Every cue has one dissenting channel. |
| erase | All second-stage evidence is blank. Prior rules, observations or delayed feedback may still help. |
| x2, x4 | Longer gaps and more intervening events at fixed choice count. |
| permute | Rotate the three channels of a mixed run, recomputing validity. A same-seed test checks exact correspondence. |
| random_reward | Replace nonzero deliveries with independent signs, preserving timing and mission dynamics. |

Development emits three packets per cue, the transfer generator two. The generators use separate noise laws. The labels identify strata within each family, not equal corruption probabilities across families. All arms see the same exogenous events up to action-dependent branches. After a fork or service decision the branches can legitimately differ.

## Identifiability fixtures and leakage checks

For development fixtures only, pair seeds 2i and 2i+1. Each pair has opposite required polarities and one choice on tick 16 (zero based). In **twins** a transient reading changes while the turn observation is identical. In **ambiguous** the reading is also erased. Equal actions on both ambiguous runs attain exactly one success, which is the balanced 50% attainable ceiling for a deterministic observation-only agent. The final feedback arrives after the choice. **Latch** and **no_signal** are explicit aliases of twins and ambiguous, respectively. Do not count them as extra independent cases.

Each normal task exposes three SHA-256 identities to the evaluator only. Template hashes cover object addresses and event roles, latent hashes cover the address and hidden bit stream, and schedule hashes cover masks and sign disturbances relative to the ideal reading. A fork includes both possible continuations. Async service and the inverter choice are dynamic, so their final object is a placeholder in structural hashes. Identity inputs exclude split names and raw seeds. Exact repeated patterns can occur at this scale. In a development-only engineering diagnostic (8,192 consecutive seeds starting at 99,200,000,000, cycling families and blocks of four mixed/partial/clean/burst modes), 21 coarse templates repeated, with no repeated latent, schedule or oracle-frame traces. The roster builder therefore rejects repeated identities, seeds and canonical latch trajectories across panels. Repeated subgraphs, recurring motifs and some equal observations are intentional.

Run `python -m unittest discover -s tests -p test_envs.py -v` for fixed engineering checks separate from roster evaluation. These cover branch interventions, command legality, delayed feedback, identical history, oracle solvability, permutation, reward controls and reset behavior.
