# Insight / dedup threshold re-read — reading 2026-12-09 (RFC-0071 P1-04.15)

reanalysis: private-rows. The vectors live in `pattern-embeddings.sqlite`, which is
not synced to the public data repo (`config/sync-excludes.txt:16`), so the public
clone cannot recompute these numbers.

Script: [`threshold_reread.py`](threshold_reread.py) (read-only, one-off). It re-runs
the readings of [`../adr-0009/threshold-sweep.py`](../adr-0009/threshold-sweep.py),
whose output is in
[`../adr-0009/threshold-calibration-20260417.md`](../adr-0009/threshold-calibration-20260417.md),
on a copy of the current two-file store (ADR-0108). This file records readings
only. The decision to move or keep each constant belongs to the judge and the
owner.

## Run record

| item | value |
|---|---|
| store copy taken | 2026-12-09 17:09:52 JST; `pgrep -fl "contemplative-agent run"` empty (exit 1) just before |
| copy method | `knowledge.json` by `cp`; `pattern-embeddings.sqlite` by `sqlite3 <src> ".backup <dst>"` (both into a scratch directory, deleted after the run) |
| `knowledge.json` sha256 | `b8a2a59381d919542d9fbbeb0238d891fcd1cdbd4d39560c6636ecc2d8ed76d8` (source mtime 2026-12-09 13:00 JST) |
| `pattern-embeddings.sqlite` sha256 | `a6161a0d3fb8679e3f2f7ec9cef4b5169ff9f7623a315544de7eabcd40bf1bbc` |
| heavy run started | 2026-12-09 19:00:42 JST; `date` 19:00:39 and `pgrep -fl "contemplative-agent run"` empty (exit 1) just before |
| run time | 19.7 s wall (load + windows 2.1 s, pairs 3.1 s, full-pool sweep 14.2 s) |
| peak memory | 3.29 GB max RSS (`/usr/bin/time -l`; the script's own `ru_maxrss` reads the same 3,292,348,416 bytes) |
| Ollama | not used |
| `effective_importance` evaluated at | run time, 2026-12-09 ~19:00 JST (the function takes no `now`) |
| `.last_insight` marker (read only) | `2026-12-04T23:06+00:00` |

> Correction (judge, 2026-12-09): the `pgrep -fl "contemplative-agent run"` checks in this table could not detect a scheduled session — launchd starts `…/bin/contemplative-agent --auto --domain-config … run --session 60`, which never contains the literal string "contemplative-agent run" (`~/Library/LaunchAgents/com.moltbook.agent.plist`). They are not evidence. What supports no overlap is the time of day: the copy at 17:09 JST is between sessions; the 18:00 JST session last posted at 18:41 JST (comment report) and has a 60-minute cap, so the heavy run at 19:00:42 JST may have overlapped its last seconds. That run used CPU only (no Ollama, 19.7 s), and no number here depends on the session.

Commands (from the repository root):

```sh
uv run --no-sync python docs/evidence/rfc-0071/threshold_reread.py \
    --home <copy dir> --check 1500
/usr/bin/time -l uv run --no-sync python docs/evidence/rfc-0071/threshold_reread.py \
    --home <copy dir> --marker 2026-12-04T23:06+00:00 \
    --asof 2026-12-09T08:09:52+00:00 --json <out.json>
```

The `--check 1500` run (17:13 JST, before the heavy window) compared the
script's `merge_sweep` with production `clustering._merge_clusters` on 1,500
random candidates (seed 20261209). The partitions were identical at all five
thresholds (17 / 83 / 305 / 752 / 1,284 groups). On a separate 3,000-row
subset, the histogram percentiles, max, mean and pair counts of `pair_stats`
matched the exact `np.percentile` / `>=` values to 4 decimals.

## Corpus

| metric | 2026-04-17 | 2026-12-09 |
|---|---|---|
| rows in `knowledge.json` | 326 | 18,912 |
| gated | 220 | 209 |
| live (`is_live`) | — | 17,561 |
| live candidates (gated excluded, `is_live`, vector present) | 97 | 17,369 |
| live ungated rows without a vector | — | 0 |
| sidecar rows / widths / orphans | (vectors inline) | 18,912 / all 768 / 0 |
| embedding model | nomic-embed-text | not recorded in the sqlite file (only `dim`); code default `nomic-embed-text` (`core/embeddings.py:33,45`) |

## Differences from the 2026-04-17 script

- **Vectors.** They are read from the sidecar by `knowledge_store.pattern_id`
  and kept only at the dominant width, the same rule as
  `KnowledgeStore._hydrate_embeddings`. In 2026-04 they were read inline from
  `p["embedding"]`.
- **`is_live`.** Imported from `src/` as before, but the function is now the
  bitemporal gate only (`valid_until is None`, ADR-0051). In 2026-04 its
  docstring described a bitemporal + trust + strength filter.
- **`effective_importance`.** Imported from `src/` as before, but it is now pure
  time decay `0.95^days` (ADR-0056; strength retired by ADR-0028, trust by
  ADR-0051). The 2026-04-17 percentiles came from the function of that day.
  The two importance rows below therefore measure different functions under the
  same name.
- **Clustering.** It uses `merge_sweep`, the production Lance-Williams update
  with a cached row maximum and the same tie order, in one pass for all five
  thresholds. The 2026-04 script recomputed submatrix means, which the
  production module records as giving the same partitions. Equivalence with
  production is shown above.
- **Pairwise percentiles.** They are read from a 1e-5-wide histogram, using
  `np.percentile`'s linear-rank position and the bin midpoint. Max, mean and
  pair counts are exact.
- **Section 5 not reproduced.** The 2026-04 section 5 (sample cluster texts) is
  left out: no pattern text appears here.
- **Added readings, not in 2026-04:**
  - pairs whose both rows are at or above `DEDUP_IMPORTANCE_FLOOR` as of
    2026-12-09, gated excluded (called "both ≥ floor" below)
  - nearest-neighbour cosine per candidate
  - size buckets around `MIN_PATTERNS_REQUIRED`, batches, and the tail demoted
    past `MAX_BATCH`
  - the same sweep on two windows, run with production `_merge_clusters`
    directly: since the `.last_insight` marker, and the last 7 days up to the
    copy time
- **"both ≥ floor" is not the production dedup comparison set.**
  - Production (`core/distill.py:907-911`) filters only the existing side:
    the existing rows at or above the floor at the moment a new pattern
    arrives. The new pattern itself is fresh (importance ≈ 1).
  - The production pool is `is_live` only (`_live_embedded`, `core/pattern_dedup.py:118-125`), so
    it keeps the 192 live gated rows.
  - This reading takes both ends at or above the floor at today's time, with
    gated rows excluded. It is therefore a lower bound on production's
    comparison set. The production-scope value was not measured (the store
    copy is deleted).
- **Survivorship.** The pair counts are taken after dedup acted on arrival,
  and dedup acts only on each arriving row's best existing match
  (`_dedup_action`, `core/pattern_dedup.py:173-180`): a match at ≥ 0.90 is
  skipped, so ≥ 0.90 pairs compared on arrival are gone; in [0.80, 0.90) only
  that best match is soft-invalidated, so the ≥ 0.80 counts still include
  non-best neighbours and rows that were below the floor on arrival. The
  2026-04-17 reading has the same property.

## effective_importance (live candidates)

| percentile | 2026-04-17 (n=97) | 2026-12-09 (n=17,369) |
|---|---|---|
| P10 | 0.0483 | 0.0004 |
| P25 | 0.0940 | 0.0013 |
| P50 | 0.0966 | 0.0207 |
| P75 | 0.1966 | 0.1782 |
| P90 | 0.4162 | 0.4527 |
| min | 0.0179 | 0.0000 |
| max | 0.8825 | 0.9681 |

## Pairwise cosine (upper triangle)

| statistic | 2026-04-17 (4,656 pairs) | 2026-12-09 (150,832,396 pairs) |
|---|---|---|
| P50 | 0.6097 | 0.5940 |
| P75 | 0.6783 | 0.6288 |
| P90 | 0.7377 | 0.6588 |
| P95 | 0.7701 | 0.6765 |
| P99 | 0.8187 | 0.7089 |
| max | 0.8980 | 0.9262 |
| mean | 0.6093 | 0.5910 |

Nearest-neighbour cosine per candidate (2026-12-09 only):

| population | n | P10 | P50 | P90 | P99 | max | NN ≥ 0.80 | NN ≥ 0.90 |
|---|---|---|---|---|---|---|---|---|
| all live candidates | 17,369 | 0.7393 | 0.7719 | 0.7968 | 0.8211 | 0.9262 | 1,049 | 6 |
| both rows ≥ floor as of the run, gated excluded (≠ the production dedup comparison set) | 7,261 | 0.7351 | 0.7679 | 0.7924 | 0.8034 | 0.8381 | 129 | 0 |

## Constants

### `SIM_DUPLICATE` (code: 0.90)

| reading | 2026-04-17 | 2026-12-09 |
|---|---|---|
| pairs ≥ 0.90, all live candidates | 0 | 3 (0.000002% of pairs) |
| pairs ≥ 0.92, all live candidates | 0 | 1 |
| pairs ≥ 0.95, all live candidates | 0 | 0 |
| pairs ≥ 0.90, both ≥ floor, gated excluded (26,357,430 pairs; ≠ production set) | — | 0 |
| max pairwise cosine | 0.8980 | 0.9262 (all) / 0.8381 (NN max, both ≥ floor, gated excluded; ≠ production set) |

Values of this constant as recorded:

- The calibration memo `../adr-0009/threshold-calibration-20260417.md` gives
  `SIM_DUPLICATE` = 0.92 as the current value, with the recommendation "lower to
  0.88 in a later PR".
- Commit `57837de5` (2026-04-17) set 0.90, citing max cosine 0.8980.
- The docstring at `core/thresholds.py:30-34` gives 0.90, calibrated 2026-04-17,
  and links `docs/evidence/adr-0019/...`. That directory does not exist.
- `docs/CONFIGURATION.md` (Threshold Registry) gives 0.90, calibrated
  "2026-04-17 (97 patterns)".

### `SIM_UPDATE` (code: 0.80)

| reading | 2026-04-17 | 2026-12-09 |
|---|---|---|
| pairs ≥ 0.75, all live candidates | — (not in the memo) | 100,900 (0.067%) |
| pairs ≥ 0.80, all live candidates | 86 (1.85%) | 1,005 (0.00067%) |
| pairs ≥ 0.85, all live candidates | — | 35 |
| pairs ≥ 0.80, both ≥ floor, gated excluded (≠ production set) | — | 85 |
| pairs ≥ 0.75, both ≥ floor, gated excluded (≠ production set) | — | 25,368 |
| candidates whose NN ≥ 0.80 (all / both ≥ floor, gated excluded; ≠ production set) | — | 1,049 / 129 |

### `DEDUP_IMPORTANCE_FLOOR` (code: 0.05)

| reading | 2026-04-17 | 2026-12-09 |
|---|---|---|
| floor position in the importance distribution | between P10 (0.0483) and P25 (0.0940) | between P50 (0.0207) and P75 (0.1782) |
| candidates at or above the floor | — (between 75% and 90% by the memo's percentiles) | 7,261 of 17,369 (41.8%) |
| age at which the floor is reached | — (importance was not pure decay) | ~58.4 days (`0.95^days < 0.05`, per the docstring) |

### `CLUSTER_THRESHOLD_INSIGHT` (code: 0.70) — full live pool

The sizes are those of average-linkage groups. "members <3" is the 2026-04
"singletons (<3)" column: members of groups smaller than 3.

| threshold | 2026-04-17 total / ≥3 / ≥5 / max / members <3 | 2026-12-09 total / ≥3 / ≥5 / max / members <3 |
|---|---|---|
| 0.55 | 2 / 2 / 2 / 81 / 0 | 66 / 28 / 18 / 16,753 / 48 |
| 0.60 | 5 / 3 / 3 / 74 / 2 | 308 / 209 / 154 / 11,739 / 142 |
| 0.65 | 15 / 9 / 4 / 52 / 8 | 1,461 / 986 / 651 / 937 / 712 |
| 0.70 | 29 / 8 / 4 / 37 / 28 | 4,961 / 2,212 / 1,037 / 89 / 4,169 |
| 0.75 | 46 / 11 / 6 / 9 / 38 | 11,080 / 1,194 / 146 / 17 / 13,137 |

Full live pool, 2026-12-09. Members kept and demoted use
`MIN_PATTERNS_REQUIRED` = 3 and `MAX_BATCH` = 10.

| threshold | size 1 | size 2 | size 3 | size 4 | size 5–9 | size 10+ | batches | members kept | demoted past `MAX_BATCH` | top 3 sizes |
|---|---|---|---|---|---|---|---|---|---|---|
| 0.55 | 28 | 10 | 3 | 7 | 8 | 10 | 28 | 188 | 17,133 | 16,753 / 323 / 34 |
| 0.60 | 56 | 43 | 36 | 19 | 58 | 96 | 209 | 1,524 | 15,703 | 11,739 / 651 / 406 |
| 0.65 | 238 | 237 | 214 | 121 | 325 | 326 | 986 | 6,476 | 10,181 | 937 / 449 / 389 |
| 0.70 | 1,329 | 1,420 | 753 | 422 | 780 | 257 | 2,212 | 11,424 | 1,776 | 89 / 60 / 54 |
| 0.75 | 6,635 | 3,251 | 813 | 235 | 141 | 5 | 1,194 | 4,220 | 12 | 17 / 14 / 11 |

### Incremental windows (production `_merge_clusters`, 2026-12-09 only)

The scheduled insight run clusters the live patterns distilled since the
`.last_insight` marker (`insight._select_patterns`), not the full pool.

| window | n | threshold | total / ≥3 / ≥5 / max / members <3 | size 2 | size 3 | demoted past `MAX_BATCH` |
|---|---|---|---|---|---|---|
| since marker (2026-12-04T23:06Z .. copy) | 418 | 0.55 | 4 / 1 / 1 / 415 / 3 | 0 | 0 | 405 |
| | | 0.60 | 26 / 16 / 9 / 326 / 13 | 3 | 4 | 319 |
| | | 0.65 | 98 / 42 / 24 / 40 / 81 | 25 | 15 | 74 |
| | | 0.70 | 230 / 45 / 9 / 12 / 242 | 57 | 24 | 2 |
| | | 0.75 | 358 / 5 / 0 / 4 / 401 | 48 | 3 | 0 |
| last 7 days (2026-12-02T08:09Z .. copy) | 731 | 0.55 | 6 / 1 / 1 / 726 / 5 | 0 | 0 | 716 |
| | | 0.60 | 31 / 18 / 10 / 617 / 18 | 5 | 5 | 607 |
| | | 0.65 | 128 / 66 / 39 / 60 / 95 | 33 | 11 | 224 |
| | | 0.70 | 348 / 95 / 21 / 14 / 347 | 94 | 51 | 7 |
| | | 0.75 | 594 / 12 / 0 / 4 / 694 | 112 | 11 | 0 |

### `MIN_PATTERNS_REQUIRED` (code: 3, `core/insight.py:63`)

The readings on this floor are the size-2, size-3 and size-4 columns of the
tables above. These are the groups that change sides if the floor moves by
one.

| reading at 0.70 | 2026-04-17 | 2026-12-09 full pool | since marker | last 7 days |
|---|---|---|---|---|
| groups ≥ 3 (batches) | 8 | 2,212 | 45 | 95 |
| groups of size 2 | — | 1,420 | 57 | 94 |
| groups of size 3 | — | 753 | 24 | 51 |
| groups of size 4 | — | 422 | 12 | 23 |
