# Apparatus boundaries and the longitudinal record (P3-02)

The distilled corpus and every report series were produced under an apparatus that changed while it ran
(extractor, generation model, serving stack, report instrument, value layer). With one agent the only
inference that survives is a comparison **inside** a stretch between two boundaries that touch the same series.
This directory is the record of the boundaries and of the readings derived from them.

| File | What it is | Produced by |
|---|---|---|
| `regimes.json` | The boundary table. One row per change: `id`, `date` (+ optional `time`), `status`, `kind`, `change`, `affects` (names from the series vocabulary), `refs`, `evidence`. Plus `serving_history` (Ollama versions, `unknown` where nothing is recorded) and `model_digest_history` (weight digests per model). **Source of truth.** | by hand |
| `intervals.md` / `intervals.json` | Per series: the stretches between affecting boundaries, their length in days, observations and weekly points, and whether the stretch has at least 4 weekly points (`within_series_ok`). | `scripts/regime_intervals.py` |
| `manifest-key-generations.md` | The key sets of `snapshots/*/manifest.json` (15 / 19 / 32 keys and one 16-key manifest on the 2026-10-30 sync). | `scripts/manifest_key_generations.py` |
| `t-p3-reading.md` / `.json` / `t-p3-size.svg` | The 2026-08-16 "T-P3" reading, recomputed from the public store, with the boundary lines. | `scripts/knowledge_longitudinal_reading.py` |
| `datacard-patch.md` | The text to paste into the data repo's `DATACARD.md` (Mac side). | generators above |

`intervals.*` and `manifest-key-generations.md` are frozen against the public data repo as of its 2026-10-30
sync (103 snapshots, 13,509 patterns; its `pipeline/` files end at 2026-10-24). `intervals.*` was regenerated on 2026-12-26 over that same sync, with the
rows up to R38. The T-P3 reading was last
regenerated on 2026-12-23, with cosines, from data repo commit `ad6e1da63153` (20,336 patterns); its counts and
turnover shares equal those of the earlier runs. `pipeline/comment-outcomes` has ended (R33): its last file is
`comment-outcomes-2026-10-30.json`, so its stretch closes there and no row will open a new one.

## Ollama versions and weight digests, recovered (P3-02.7)

The public manifests carry the serving environment only from 2026-09-06 (R20). The earlier history was recovered
once on the operator's machine (read-only) and written into `regimes.json`:

- Ollama 0.17.7 -> 0.30.11 on 2026-06-28 (R30). Sources: the `ollama --version` output saved before the upgrade
  (0.17.7, written 2026-06-28T00:54Z) and the operator's note of that day, which also records the re-embedding of
  the 1,154 patterns that the new lowercasing made necessary. When 0.17.7 itself was installed is not recorded, so
  `serving_history` keeps 2026-03-07 .. 2026-06-27 as `unknown`, with 0.17.7 as the last observed value.
- 0.30.11 -> 0.34.2 on 2026-09-20 (R26): the application bundle on the operator's machine carries
  2026-09-20T06:43Z, inside the window the manifests give.
- Weight digests (`model_digest_history`): the manifest write times of the local model store. gemma4:e4b
  `c6eb396dbd59` since 2026-06-28T09:25Z, nomic-embed-text `0a109f422b47` since at least 2026-04-14T13:05Z,
  qwen3.5:9b `6488c96fa5fa` before. Both current digests equal every public manifest that carries one.
- Not recoverable: the Ollama server log rotates after seven days, `logs/llm-calls-*` (from 2026-06-09) record the
  model name but no version, and nothing records the embedding model before 2026-04-14. Those spans stay `unknown`.
- Seen while reading, not a regime row: on 2026-06-27 (00:49Z .. 15:08Z) the `llm-calls` log names the MLX backend
  (ADR-0064 / ADR-0065, retired to a sibling repository by ADR-0070) for about 21,000 calls beside the Ollama ones.
  Whether any public series was produced through it is not established here.

From 2026-09-20 on, a serving change is not written by hand first: `scripts/value_layer_change_series.py` proposes
it as a candidate row from the manifests (P2-05.7) and a human confirms it here.

## Where the table is published

`pipeline/` in the data repository is an `rsync --delete` mirror of `MOLTBOOK_HOME`, so a `regimes.json` placed
there by hand disappears on the next sync. `scripts/sync-research-data.sh` therefore **copies this file** to
`pipeline/regimes.json` after the rsync (a test pins that a stale copy in the store does not win and that a second
sync makes no commit). The human-readable table lives in the hand-kept `DATACARD.md` (see `datacard-patch.md`).

## Adding a row

In the same change that lands the ADR/RFC (or the config/model/serving change) that causes it:

1. Add the row to `regimes.json`. `affects` is required and must use names from `SERIES` in
   `scripts/regime_intervals.py`; an unknown name fails `tests/test_regime_intervals.py` and the script (exit 2).
2. Value-layer rows (`identity`, `skills`, `constitution`) are confirmed by a human from
   `scripts/value_layer_change_series.py` (P2-05.7) and carry its `sha_before`/`sha_after` in
   `value_layer_change`; `regime_intervals.py --check-changes changes.json` fails when the two disagree. The change
   series never writes this file, and `regime-candidates.json` (serving environment candidates) is likewise
   candidates only. Nothing reads a boundary automatically (RFC-0008 stays withdrawn).
3. Regenerate `intervals.*` and `datacard-patch.md` (commands in each file's header) and hand the new table block to
   the DATACARD.

## The 2026-08-16 T-P3 reading, recovered

RFC-0006 recorded three quantities (corpus 1,463 -> 5,832; pairwise cosine 0.55 -> 0.58; 75% turnover in six
weeks) from a note that is not in the repository. `knowledge_longitudinal_reading.py` fixes explicit definitions
instead. With "active at day d" = `valid_from` on or before d and `valid_until` empty or after d, the public store
gives **1,463 on 2026-07-02 and 5,832 on 2026-08-15**: the corpus numbers reproduce exactly, so that is the
definition the old note used. The turnover figure reproduces too once the window is the one between the note's two
dates: the share of the 2026-08-15 corpus distilled after 2026-07-02 (W = 44 days) is **75.2%** (the note's "75% in
six weeks"); with the script's default W = 42 it is 72.9%, and the share of the 2026-07-04 corpus no longer active
on 2026-08-15 is 1.5%. Both shares are printed because "turnover" is ambiguous; the 44-day reading is

```
uv run --no-sync python scripts/knowledge_longitudinal_reading.py <data-repo>/knowledge.json \
  --asof 2026-08-15 --window-days 44 --out-json /tmp/t-p3-44d.json --out-md /tmp/t-p3-44d.md
```

(`| 2026-08-15 | 5832 | 0.7515 | 0.0096 | ...`). Regenerated on 2026-12-23: the three as-of counts and all turnover
shares are unchanged; the figure now runs to the week of 2026-12-21 (18,764 active). The 4.0x growth spans R05 (per-episode distill, 2026-06-23) and R06 (model change,
2026-06-28), so it is a change of extractor and not a growth rate of one regime.

**The pairwise cosine (P3-02.3, 2026-12-23).** The public `knowledge.json` has no vectors, so all 20,336 rows were
re-embedded in one pass (DATACARD "Reconstructing embeddings", batches of 64, 330 s) under Ollama 0.34.2 with
nomic-embed-text `0a109f422b47`:

| as of | active | table value (sample of at most 2,000, seed 0) | all active rows | range over seeds 0-19 | 2026-08-16 note |
|---|---|---|---|---|---|
| 2026-07-02 | 1,463 | 0.5517 | 0.5517 | all rows used | 0.55 |
| 2026-08-15 | 5,832 | 0.5729 | 0.5749 | 0.5723 - 0.5770 | 0.58 |
| 2026-10-23 | 11,818 | 0.5842 | 0.5859 | 0.5842 - 0.5880 | not read |

Against the note's 0.55 -> 0.58:

- 2026-07-02 rounds to the same 0.55. 2026-08-15 rounds to 0.57, on the sample and on all active rows, not 0.58.
- The Ollama version contributes nothing to that difference. The new vectors are bit-identical (float32) to the ones
  the agent has stored for all 20,336 rows, and to all 3,250 rows of a private backup of the store taken on
  2026-07-18 under 0.30.11, which covers every row active on 2026-07-02. Both private sources were only read.
- Both note values come out with the sampling of the pattern-composition instrument
  ([ADR-0071](../../decision-history/0071-read-only-pattern-composition-instruments.md)), `compute_diversity` in
  `core/view_metrics.py`: all rows up to 3,000, above that every k-th row (`vectors[::stride]`). On the re-embedded
  vectors it gives 0.5517 on 2026-07-02 (all 1,463 rows) and 0.5758 on 2026-08-15 (stride 2, 2,916 rows), that is
  0.55 -> 0.58.
- The note does not state its formula, so this is a sampling that reproduces it, not a confirmed definition. The match
  depends on the sample: the other half of the same stride (`[1::2]`) gives 0.5739, which rounds to 0.57, and 10 of
  the 20 seeded samples of 2026-08-15 are 0.575 or more. The all-rows value, 0.5749, sits just under the rounding edge.
- The rise itself does not hinge on the sample: on all rows it is 0.5517 -> 0.5749, and every sample of 2026-08-15 read
  here (20 seeds, both halves of the stride) lies between 0.5723 and 0.5770, above the exact 0.5517 of 2026-07-02.

Limits: the seed-0 value is the low end of the 20 samples on 2026-10-23, so differences of a few thousandths between
table values are sampling; compare the all-rows column instead. The 1,463 rows of 2026-07-02 mix rows from before and
after R05 and R06, while the rows added later all come from after both, so the rise is not a trend within one regime.
The script prints the sampled value only; the all-rows and seed columns come from calling its `mean_pairwise_cosine`
with `sample` above the row count and with seeds 0-19.

To rerun, save the vectors as a float array in row order (`emb.npy`), then:

```
uv run --no-sync python scripts/knowledge_longitudinal_reading.py <data-repo>/knowledge.json \
  --embeddings emb.npy --asof 2026-07-02 --asof 2026-08-15 --asof 2026-10-23 \
  --regimes docs/evidence/regimes/regimes.json \
  --out-json docs/evidence/regimes/t-p3-reading.json --out-md docs/evidence/regimes/t-p3-reading.md \
  --out-svg docs/evidence/regimes/t-p3-size.svg
```

Whether this reproduction is acceptable for P3-05.10 (RF-37) is that item's call.

## Consumption plan (ADR-0101)

- (a) Who reads: the owner when writing the research-questions ADR (P3-01.1 (d), P3-01.4 (b)); P3-05.11's figure
  script (reads `regimes.json` for its boundary lines); P3-03.3's version table (amendment dates); the paper's figures.
- (b) What one reading decides: the stretch in which the loop was closed (Q2's period) is fixed from `intervals.md`;
  after that, a row is added when an ADR lands and nothing is decided automatically.
- (c) Retire: the table is permanent (a record of the data's boundaries); at the P4-02 final sync it is frozen and
  not appended to, and `intervals.*` and the T-P3 reading are regenerated once.
