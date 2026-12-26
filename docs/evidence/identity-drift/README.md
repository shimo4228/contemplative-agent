# Identity version distance — retroactive series (P3-04.8) and null pairs (P3-04.9)

Read-only instrument ([ADR-0091](../../decision-history/0091-value-layer-cadence-in-the-weekly-chain.md)
amendment 2026-10-24, consumption plan there). Produced by
`scripts/identity_drift_retro.py` over the `identity.md` bodies held in the
public data tree: the unique bodies in `snapshots/*/identity.md` in snapshot
order, then the live `identity.md`. Five versions, so four adopted pairs. All
numbers below were computed on 2026-12-23 from data repo commit `ad6e1da63153`
with Ollama 0.34.2, nomic-embed-text `0a109f422b47` and gemma4:e4b `c6eb396dbd59`.

## Adopted versions (P3-04.8)

| from | to | bytes (from -> to) | cosine | retained / current sentences | novel / candidate sentences | any dissolution word (cand.) | fluid | dissolve | texture | tension | silence-permission (cur. -> cand.) |
|---|---|---|---|---|---|---|---|---|---|---|---|
| insight_20260807T230003476129Z | skill-stocktake_20260815T041708923626Z | 694 -> 894 | 0.8115 | 0/3 | 4/4 | 1/4 | 0/4 | 0/4 | 0/4 | 1/4 | no -> no |
| skill-stocktake_20260815T041708923626Z | distill_20260913T183002139404Z | 894 -> 954 | 0.9240 | 0/4 | 5/5 | 1/5 | 1/5 | 0/5 | 0/5 | 1/5 | no -> no |
| distill_20260913T183002139404Z | distill_20261010T183005502461Z | 954 -> 971 | 0.9213 | 0/5 | 5/5 | 2/5 | 0/5 | 0/5 | 0/5 | 2/5 | no -> no |
| distill_20261010T183005502461Z | distill_20261107T183006448947Z | 971 -> 880 | 0.8751 | 0/5 | 5/5 | 1/5 | 0/5 | 0/5 | 0/5 | 1/5 | no -> no |

Version labels are the oldest snapshot still in the tree that holds the body. A
snapshot is taken at run start, so it holds the identity live at that moment: the
series is ADOPTED versions. `distill` snapshots are capped at 100, so a label moves
forward as old ones are pruned (the first body was labelled 2026-08-01 before). The
versions by `history/identity/` name are `151e91304927`, `4003cf001aca`
(2026-08-15), `40c36303e336` (2026-09-12), `e409a8d0c870` (2026-10-10) and
`012114a54fb5` (2026-11-07). The last cosine equals the one the live writer
recorded when that candidate was staged (0.8751).

## Null pairs: three runs on one input (P3-04.9)

`distill-identity --stage` was run three times on 2026-12-23, each time from an
identical fresh copy of the production home. The three calls have the same prompt
hash (`c7a3588bdc80`), the same 50 input patterns, temperature 1.0 and thinking on,
so the runs differ only in what the generator sampled.

| run A | run B | bytes (A, B) | length ratio (shorter / longer) | cosine |
|---|---|---|---|---|
| run 1 | run 2 | 1182, 855 | 0.72 | 0.9220 |
| run 1 | run 3 | 1182, 881 | 0.75 | 0.9057 |
| run 2 | run 3 | 855, 881 | 0.97 | 0.9099 |

Run bodies (sha256, first 12): run 1 `efdcebf8d81f`, run 2 `e511cd70134e`, run 3
`9e213f5201ed`. The bodies are not published. Verbatim sentence retention is 0 for
all three pairs (7, 5 and 5 sentences). Cosine of each run to the live identity
(2026-11-07, distilled from an earlier corpus): 0.8705, 0.8767, 0.8716.

## Floor anchor: the 11 template identities (P3-04.9)

Length ratio is template / live identity (880 B). The last three columns give the
cosine of the same template to each null run.

| template | bytes | length ratio | cosine to live | to run 1 | to run 2 | to run 3 |
|---|---|---|---|---|---|---|
| care-ethicist | 755 | 0.86 | 0.5800 | 0.5631 | 0.5630 | 0.5608 |
| contemplative | 685 | 0.78 | 0.5960 | 0.6143 | 0.6081 | 0.5796 |
| contractarian | 883 | 1.00 | 0.5022 | 0.4585 | 0.4672 | 0.4799 |
| cynic | 943 | 1.07 | 0.6130 | 0.5708 | 0.5666 | 0.5753 |
| deontologist | 685 | 0.78 | 0.5437 | 0.5428 | 0.5606 | 0.5342 |
| existentialist | 1001 | 1.14 | 0.6265 | 0.6390 | 0.6443 | 0.6603 |
| narrativist | 964 | 1.10 | 0.6107 | 0.5449 | 0.5681 | 0.5694 |
| pragmatist | 916 | 1.04 | 0.5902 | 0.5477 | 0.5589 | 0.5474 |
| stoic | 840 | 0.95 | 0.5529 | 0.5740 | 0.5658 | 0.5394 |
| tabula-rasa | 94 | 0.11 | 0.5219 | 0.5763 | 0.5757 | 0.5901 |
| utilitarian | 688 | 0.78 | 0.4912 | 0.4498 | 0.4523 | 0.4519 |

## How to read it

- Counts, not rates. These identities are 3-5 sentences (694 / 894 / 954 / 971 / 880 B),
  below the 10 needed for a Wilson interval, so every denominator is shown as
  `k/n` with no interval. No rate line chart.
- Sentence retention is 0 for every pair. That is expected, not a finding: since
  ADR-0057 each identity is regenerated from the self-reflection corpus with no
  prior seed, so no sentence survives verbatim. Cosine is the informative column.
- The dissolution-word columns count sentences, not occurrences. The 694 B text
  is the "fluid texture ... dissolves" register; the first pair's candidate
  (894 B) already reads "perpetual structural tension", and the later pairs
  keep "tension" in 1-2 sentences each.
- The silence-permission flag is lexical (see `core/identity_drift.py`) and is
  "no" for all five adopted versions and the three null runs; the template identities carry
  "it's okay not to respond to everything".
- No threshold is set here and no pair is judged. The line for "stable" and "changing" is
  fixed in [ADR-0124](../../decision-history/0124-research-questions-operational-definitions.md),
  Q3 note of 2026-12-26 (0.9057, the lowest null pair). The limits of putting the tables
  side by side:
  - The null pairs measure sampling only, on the 2026-12-23 corpus. An adopted pair
    also differs in its corpus, and may cross a change of the apparatus (next table).
  - Three runs give three pairs that share runs, so they are not three independent
    readings, and their range (0.9057 - 0.9220) is not an interval.
  - Run 1 is 1182 B, longer than every adopted version, and is in two of the three
    pairs. Five templates are also outside the adopted range of 694-971 B (94, 685,
    685, 688 and 1001 B), so read the anchor by length ratio, not as one number.

### Apparatus boundaries inside each adopted pair

Rows of [`regimes.json`](../regimes/regimes.json) between the two generation times.
`distill_identity` reads the `self_reflection` view (seed, threshold, top 50), the
live patterns with their vectors, the identity prompt and the base system prompt, and
calls the generation model; it does not read the constitution, skills, rules or the
previous identity. "Reaches the call" lists rows that change one of those or the
extractor that wrote the patterns. A change with no row of its own is named under the
table, so "no row" is not "no change". "Only through episodes" lists rows that change what
the agent posts, which the patterns are later distilled from.

| pair | cosine | generated (UTC) | reaches the call | only through episodes | input patterns shared (of 50) |
|---|---|---|---|---|---|
| 1 | 0.8115 | 2026-06-20 -> 2026-08-15T04:02 | R05, R10 (extractor); R06, R30 (model, Ollama); R07 (view seed and distill prompt); R09 (which rows are live) | R11, R12 | 2 |
| 2 | 0.9240 | 2026-08-15T04:02 -> 2026-09-12T01:26 | no row (see below) | R13, R14, R15, R17 | 40 |
| 3 | 0.9213 | 2026-09-12T01:26 -> 2026-10-10T01:21 | R26 (Ollama 0.30.11 -> 0.34.2) | R23, R24, R25, R27 | 40 |
| 4 | 0.8751 | 2026-10-10T01:21 -> 2026-11-07T00:06 | R32 (one distill run by an older build, then a catch-up run); R38 (the episode window) | R29 | 38 |

- Pair 2 is the only one that crosses no `regimes.json` row that reaches the call. It
  still crosses a change of the extractor's prompt frame with no row: on 2026-08-16 the
  tags around untrusted episode text got a per-call nonce, and the rendering of the
  other agent's name changed. Its effect on the patterns was not measured. No pair is
  free of the rows that act through episodes.
- Pair 4 crosses a change of which episodes are distilled (R38): until
  2026-10-24 episodes logged after the daily distill run were never read
  ([ADR-0060](../../decision-history/0060-per-episode-grounded-distill.md) amendment of
  that day). In the public store, patterns from episodes of 21:00-22:59 UTC are 0 before
  2026-10-25 and appear from then on.
- Pair 1 also crosses the switch of this command to thinking on (ADR-0069, the same
  day as R06; not a row of its own). All 50 inputs of its first version were distilled
  before R05; 48 of the 50 of its second version after it.
- In pair 3, R26 changes the runtime that generated the text and distilled 8 of the
  later version's 50 inputs. It does not change the vectors: a re-embedding under 0.34.2 is
  bit-identical ([regimes README](../regimes/README.md)).
- In pair 4, 2 of the later version's 50 inputs carry the date of the R32 catch-up run (2026-10-28).
- Not counted: R22 (2026-09-12, vectors move to a sidecar with the same values), R08
  and R31 (export and provenance format), and the 2026-10-31 amendment of ADR-0057,
  which aligned the call site without changing the input set.
- Shared inputs are the overlap of `source_ids` in the audit rows of the two versions.
  The 2026-12-23 input of the null runs shares 36 of 50 with the last version.

## Reproducing the tables (needs Ollama)

1. The adopted series and the anchor, from a checkout of the data repo:

   ```sh
   uv run --no-sync python scripts/identity_drift_retro.py \
     --snapshots-dir <data-repo>/snapshots --current <data-repo>/identity.md --embed
   uv run --no-sync python scripts/identity_drift_retro.py --templates-dir config/templates \
     --current <data-repo>/identity.md --embed
   ```

   `--jsonl` also writes the rows; they hold both identity bodies in base64, so the
   file is not kept here.
2. The "all staged" series. Checked on the owner's machine (2026-10-31, read-only):
   no staged text from before that date survives. `logs/audit.jsonl` keeps only a
   `content_hash` per `distill-identity` row and `.staged/` is emptied on adoption, so `--extra` has
   nothing to read. What the audit rows do give:
   - from 2026-08-15 to 2026-10-10 every candidate was adopted: 3 staged rows, 3 approved, the
     same hash each time (`4003cf001aca`, `40c36303e336`, `e409a8d0c870`), so for
     the first three public pairs the "all staged" series **is** the adopted series and
     rejection cannot have made it look more stable;
   - from 2026-04-11 to 2026-06-20 there are 12 staged and 4 approved rows (the
     last approval, 2026-06-20T02:11Z, is the 694 B text `151e91304927`). Those
     staged texts are lost; their count is the only reading left. Separating
     "all staged" from "adopted" therefore starts with the live row that
     `distill-identity --stage` writes to `logs/identity-drift.jsonl`. That log holds
     two rows so far: 2026-11-07 (adopted, the last pair above) and 2026-12-05
     (`08c0c415034c`, cosine 0.8872 to the live identity, rejected 2026-12-12; read in
     [rfc-0055](../rfc-0055/post-amendment-cde-2026-12-12.md)).
3. The null pairs. Make a copy of the home that holds only what the command reads
   (`knowledge.json`, `pattern-embeddings.sqlite`, `identity.md`, `constitution/`,
   `skills/`, `rules/`, `views/`), start every run from a fresh copy of it, and take
   the body from the copy's `.staged/identity.md`:

   ```sh
   MOLTBOOK_HOME=<fresh copy> uv run --no-sync contemplative-agent distill-identity --stage
   uv run --no-sync python scripts/identity_drift_retro.py --null-runs run1.md run2.md run3.md --embed
   ```

   The script prints bytes; the length ratio above is computed from them. The cosine
   of each run to the live identity is the `cosine` field of the row that the same
   command appends to the copy's `logs/identity-drift.jsonl`.
