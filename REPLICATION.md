# Request for an independent evaluator

The current evidence comes from one device. No evaluator was contacted. After a separately authorized release, please run the following on an independently controlled host and record the archive hash, REVISION, compiler flags, CPU, operating system and commands. Share results only through an authorized channel.

## Exact rerun

1. From a fresh extraction compare the ZIP digest against the sidecar and run `python reproduce.py hashes` from the LANTERN directory. Use Python 3.12, the versions in requirements.txt, Node and GCC with binutils. No third-party policy files or network are needed at inference.
2. Run `python reproduce.py full --workers 3` and `python -m pytest -q`. The former validates the original artifact inventory, reconstructs every latent split and accepted/rejected case, retrains all 90 models, compares raw blobs and float priority/readout files, regenerates every frozen mission and verifies statistics. Exact floating fitting is a strict same-environment check. Record any platform differences rather than silently increasing tolerances. The seed-level checkpoints and shard receipts support resume in the same extraction. Use another fresh extraction to repeat from zero.
3. If fitting differs, first isolate runtime conformance using the supplied frozen blobs with `python reproduce.py smoke`, `python -m lantern.eval --replay --workers 3` and `python reproduce.py stats`. Retain the first mismatching fit or score and both hashes. Never change the supplied receipts to make them agree. The table intentionally reuses the primary machine's measured latency columns. Measure and label new local timing separately via Native.timing on the validation panel in lantern/development.py, in a disposable copy.
4. For each task, the receipt contains a SHA-256 of all public frames and interleaved action/state records in fixed fit and arm order. Each gzip line is [panel/family/mode/seed tuple, scores, trace digest]. Scores are [success, total reward, steps, failure]. See lantern/eval.py for exact byte ordering. A shard digest also covers the initial model dictionary. Timing, interpreter paths and compressed byte differences do not form part of the behavioral replay comparison.

## New behavioral replication

A replay checks a known roster. To test transfer independently, please design an additional private mechanism and generate two disjoint panels of at least 1,024 new layout clusters per mechanism before seeing scores. Preserve the signed vote and legal-command meanings in RUNTIME.md while changing temporal and causal structure. Keep a clean control. Validate oracle solvability, lawful observation histories and balanced ambiguity. Freeze mechanism code, public frame schema, power analysis, all hashes, noise schedules, exclusion rules, comparator B5 and five paired fits ahead of scoring. Reject cross-panel template, latent, schedule and trajectory collisions. Include all 18 arms, never adjust C1, never show the policies privileged labels, and return all failures.

The caller can import `bindings` and `run_one` from lantern.eval. For each fresh episode with the documented frame, step, clone, success, total_reward and failure properties, use the loop below. Keep the independent generator and receipts outside this project.

```python
from lantern.eval import bindings, run_one
from lantern.model import Policy
from lantern.runtime import Native
from hashlib import sha256

def evaluate_new_task(initial):
    for fit, arm, blob in bindings():
        outcome, transcript = run_one(Policy(blob), Native(blob), initial.clone())
        yield fit, arm, outcome, sha256(transcript).hexdigest()
```

Report paired differences with fits and missions crossed, include cluster counts and family-level results, and adjust the number of gates explicitly for a new design. A new family alone cannot retroactively promote the failed original round. Independent evaluation must address both the original negative result and the scope of any new evidence.

## Release boundary

This project is local. To prepare a package from a clean checkout run `python tools/package.py`. Verify the digest, test a clean extraction, and review the scope in LICENSE. The package excludes the supplied brief, git metadata, temporary traces and external dependencies. The checkout history includes the supplied brief, so a future public source release should use reviewed export files and retain the pinned revision record. Publish the reviewed archive, checksum, sources, all fits and both outcomes only to destinations explicitly authorized by their owner. Verify publicly downloadable bytes against the release manifest after any such publication.
