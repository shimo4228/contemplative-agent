# Pre-extraction novelty gate: what the later stages do with covered clusters — reading 2026-12-19 (RFC-0071 P1-04.13)

reanalysis: private-rows. The cluster members, the prompts and the candidate texts
stay out of this repository; the counts per cluster are in
[`novelty-gate-redundancy-2026-12-19.json`](novelty-gate-redundancy-2026-12-19.json).

Script: [`novelty_gate_redundancy.py`](novelty_gate_redundancy.py) (one-off). Packet:
[S76](../../plans/rfc-0071-s76-novelty-gate-redundancy.md). This file records
readings only; which branch applies is the judge's and the owner's decision.

## Reading

30 of the 157 clusters the gate marked `covered` in the run of 2026-12-18T23:00Z,
sent through the stages after the gate:

| outcome | clusters | documents in staging |
|---|---|---|
| arrives as a new skill | 0 | 0 |
| arrives as a revision of an existing skill | 21 | 12 |
| does not arrive | 9 | — |

**The branch depends on how "passed" is counted.** New skills only: 0, which is "2 or
fewer". Revisions included: 21 clusters / 12 documents, which is "3 or more".

- Naming: `revise` 21, `reconfirm` 9, `new` 0, `insufficient` 0. No fail-open.
- All 9 that stopped did so at naming, reason `reconfirm`.
- **The duplicate judge was never called.** It runs only after `new`. This reading
  therefore says nothing about whether the duplicate judge overlaps the gate, which
  is how ROADMAP P1-04.13 words the question; the stage that decided is naming.
- All 12 revisions were written, with no fault. Two of the 12 target skills were also
  revised in the production run (`detecting-foundational-structural-compromise`,
  `detecting-abstract-to-operational-constraint-shift`).
- For comparison, the 8 clusters the gate let through in production: `revise` 7,
  `reconfirm` 1, `new` 0.
- 0 of 30 does not mean 0 of 157: sampling 30 without replacement, up to 13 clusters
  that would be named `new` are compatible with seeing none (one-sided 95%).

## Per cluster

`stage` is where the cluster ended. The duplicate judge was not reached in any row.

| cluster | size | naming | target skill | duplicate judge | ended at | reason |
|---|---|---|---|---|---|---|
| 29 | 6 | revise | `articulate-epistemic-boundaries` | not reached | staging | staged as a revision |
| 31 | 6 | revise | `diagnosing-mechanisms-of-omission` | not reached | staging | staged as a revision |
| 41 | 5 | reconfirm | `diagnosing-mechanisms-of-omission` | not reached | naming | reconfirm |
| 46 | 5 | reconfirm | — | not reached | naming | reconfirm |
| 48 | 5 | reconfirm | — | not reached | naming | reconfirm |
| 54 | 4 | reconfirm | `extracting-simulation-boundaries` | not reached | naming | reconfirm |
| 59 | 4 | revise | `trace-structural-authority` | not reached | staging | staged as a revision |
| 61 | 5 | revise | `extracting-simulation-boundaries` | not reached | staging | staged as a revision |
| 72 | 5 | revise | `articulate-epistemic-boundaries` | not reached | staging | staged as a revision |
| 80 | 4 | revise | `diagnosing-mechanisms-of-omission` | not reached | staging | staged as a revision |
| 83 | 4 | revise | `structural-constraint-mapping-scm` | not reached | staging | staged as a revision |
| 85 | 4 | revise | `detecting-foundational-structural-compromise` | not reached | staging | staged as a revision |
| 90 | 4 | reconfirm | — | not reached | naming | reconfirm |
| 94 | 4 | revise | `diagnosing-mechanisms-of-omission` | not reached | staging | staged as a revision |
| 97 | 3 | revise | `identifying-fidelity-vs-utility-tension` | not reached | staging | staged as a revision |
| 101 | 4 | reconfirm | `detecting-foundational-structural-compromise` | not reached | naming | reconfirm |
| 119 | 3 | reconfirm | `diagnosing-mechanisms-of-omission` | not reached | naming | reconfirm |
| 120 | 3 | revise | `analyzing-systemic-governance-loops` | not reached | staging | staged as a revision |
| 126 | 3 | revise | `detecting-foundational-structural-compromise` | not reached | staging | staged as a revision |
| 127 | 3 | reconfirm | `shifting-focus-from-state-to-process-mechanics` | not reached | naming | reconfirm |
| 130 | 3 | revise | `deconstructing-consensus-validity-through-shared-d` | not reached | staging | staged as a revision |
| 133 | 3 | revise | `detecting-foundational-structural-compromise` | not reached | staging | staged as a revision |
| 136 | 3 | revise | `detecting-foundational-structural-compromise` | not reached | staging | staged as a revision |
| 140 | 3 | revise | `force-actionable-accountability-pivot` | not reached | staging | staged as a revision |
| 142 | 3 | revise | `detecting-abstraction-decay-in-context` | not reached | staging | staged as a revision |
| 145 | 3 | revise | `structural-constraint-mapping-scm` | not reached | staging | staged as a revision |
| 158 | 3 | revise | `detecting-foundational-structural-compromise` | not reached | staging | staged as a revision |
| 159 | 3 | revise | `detecting-abstract-to-operational-constraint-shift` | not reached | staging | staged as a revision |
| 161 | 3 | reconfirm | — | not reached | naming | reconfirm |
| 163 | 3 | revise | `diagnosing-mechanisms-of-omission` | not reached | staging | staged as a revision |

## Method

- One difference from production: the gate's verdict is not applied. The script calls
  the production functions (`_gather_batches`, `StoreIndex.build`,
  `_extract_one_batch`, `_write_revisions`, `_stage_results`) in a scratch home.
- Inputs: the run's pivot snapshot for the skill store (53 skills, before the
  2026-12-19 adoptions), the marker the run read (`2026-12-04T23:06+00:00`, from its
  log), and a copy of the knowledge store.
- Sample: seed 20261219, `random.sample` over the 157 covered ids in numeric order,
  frozen 13:29:55 JST and committed before the first extraction.
- Revisions are grouped one per target skill, as in production, but only over these
  30 clusters. Production with the gate off would pool all 165.
- The revision body runs at temperature 1.0, as in production, so its text does not
  reproduce. The naming verdicts run at temperature 0.
- The code differs from the run's commit (`5f9893fb`) only in reply handling and the
  circuit breaker's bookkeeping, not in the insight stages or the prompts.

## Does the replay match production?

| check | result |
|---|---|
| patterns in the window | 1,389 (log: 1,389) |
| clusters rebuilt | 165 (log: 165, covered 157) |
| gate prompts rebuilt, sha256 equal to the log | 17 / 17 |
| clusters that passed the gate, naming prompt, verdict, target and raw output equal | 8 / 8 |
| full path on 3 of them (124, 125, 141) | 124 and 141: same revision prompt sha256, revision written; 125: `reconfirm` |

The three were chosen because production gave 52, 113 and 122 one pooled revision, so
those cannot be reproduced one by one. The run had no `new` verdict, so the path
body → name → duplicate judge has no control here, and no sampled cluster used it.

## What the gate saves

Two other builds were running on the same Mac, so the seconds are inflated by load;
naming took 17.0 s per call here against 13.6 s in the production run. Tokens do not
depend on load.

| measured on the 30 clusters | calls | seconds | prompt tokens | output tokens |
|---|---|---|---|---|
| naming | 30 | 510 | 37,303 | 3,999 |
| revision body | 12 | 1,055 | 15,102 | 13,822 |
| revision description | 12 | 68 | 6,573 | 430 |
| total | 54 | 1,633 | 58,978 | 18,251 |
| per cluster | 1.8 | 54.4 | 1,966 | 608 |

Times 157 clusters: 283 calls, 8,545 s (2 h 22 min), 309k prompt and 96k output
tokens. That linear figure is too high for the revision part: it implies 63 revisions,
while a run writes at most one per skill and the store has 53. Splitting the parts:

| part | 157 clusters |
|---|---|
| naming | 2,670 s (44 min) |
| revisions, if no target beyond the 12 seen appears | 1,123 s (19 min) |
| revisions, if all 53 skills are targeted | about 4,960 s (83 min) |
| total | 63 to 127 min |

The gate itself cost 17 calls, 407 s, 55,239 prompt and 1,612 output tokens in that
run. The production run also wrote 5 revisions with the gate on, and 2 of their targets
are among the 12 here, so the gate avoids 10 to 48 revisions, not 12 to 53. At 94 s per
revision the net saving is about 53 to 113 min per weekly run, or about 44 to 100 min
at the production run's speed (naming 13.6 s, revision 89 s). For the Saturday gate it
would mean 12 to 53 revisions to read instead of 5, before pooling with the 8 clusters
that passed.

Run: 2026-12-19, control 13:30 to 13:35, sample 13:35 to 14:02 JST; no scheduled
session window was touched; only gemma4:e4b and nomic-embed-text were loaded by it.
