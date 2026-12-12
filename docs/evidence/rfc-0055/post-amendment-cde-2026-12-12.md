# Amendment 4, four weeks on — descriptive readings (c)(d)(e) before / after (RFC-0055 S66)

**Windows chosen (RFC-0055 Unresolved questions: "decide the (c) base period from the
sample at reading time and write it down on the reading day"), 2026-12-12:** four weeks
on each side, split at the adoption second of amendment 4, 2026-11-14T06:03:57Z
(`logs/audit.jsonl`, `amend-constitution` approved, content_hash `937fad4b7732752a`; the
live constitution's sha256 starts with the same 16 hex today).

- pre = `2026-10-17T00:00:00Z .. 2026-11-14T06:03:57Z` (4 weeks + 6 h)
- post = `2026-11-14T06:03:57Z .. 2026-12-12T00:00:00Z` (4 weeks − 6 h)

The same windows are used for (c), (d) and (e). They are the packet's default day windows
(10-17..11-13 / 11-14..12-11) with the six hours of 2026-11-14 before adoption moved into
pre, so that nothing written under the old constitution counts as post. The base point is
2026-11-14, not the 2026-08-09 that the RFC's (c) row names: the review is of amendment 4,
ADR-0090's Amendment record (2026-11-14) moves the base point to 2026-11-14, and the
comment-outcome recorder only starts on 2026-09-09, so an 08-09 base could not be read.

reanalysis: (c) and (d) `private-rows` (self-written logs under `~/.config/moltbook/logs/`,
untrusted bodies never opened); (e) `public` (the comment reports, also mirrored in the
public data repo; this run read the production copy under `~/.config/moltbook/reports/`).
No episode log, no `agent-launchd.log`, no Ollama. This file states no verdict; the
match / mismatch lines against the predictions are the judge's to write in RFC-0055.

Plan: [`docs/plans/rfc-0055-s66-post-amendment-cde.md`](../../plans/rfc-0055-s66-post-amendment-cde.md).
Script: [`post_amendment_cde.py`](post_amendment_cde.py) (stdlib; sha256 `15a5b6235007…`
for the version that produced the tables below):

```sh
python3 -I docs/evidence/rfc-0055/post_amendment_cde.py --home ~/.config/moltbook
```

## Side by side

Rates with 95% Wilson intervals (`scripts/_stats.wilson_ci`); a denominator below 10 is
shown as counts only.

| reading | RFC-0055 prediction (quoted) | pre | post |
|---|---|---|---|
| (c) environmental response, all published comments, H48 | 「改正後の期間の標本が薄いので判定不能が多いと予測」 | 1142/1359 = 84.0% (82.0–85.9%) | 719/998 = 72.0% (69.2–74.7%) |
| (c) top-level comments, H48 | (same row) | 355/379 = 93.7% (90.8–95.7%) | 350/373 = 93.8% (90.9–95.9%) |
| (c) replies (our comment answers a comment), H48 | (same row) | 787/980 = 80.3% (77.7–82.7%) | 369/625 = 59.0% (55.1–62.8%) |
| (d) identity distance — adopted identity, window start → window end | 「基準点以降の変化は小さい」 | `e409a8d0c870` → `012114a54fb5`, cosine 0.8751 (one adoption, 2026-11-07) | `012114a54fb5` → `012114a54fb5` (no adoption; same text) |
| (d) identity distance — staged candidate vs live | (same row) | 0.8751 (staged 11-07, approved) | 0.8872 (staged 12-05, rejected 2026-12-12T01:47Z) |
| (e) (c4) constitution / axiom word in Output, absent from Context | 「上昇は 2026-07 — 基準点 08-09 より**前** — から始まっている。**前傾向として扱い、改正の効果とは読まない**」 | 259/2185 = 11.9% (10.6–13.3%) | 185/1598 = 11.6% (10.1–13.2%) |

## (c) Environmental response rate

What was counted. The RFC's table names "gate_record / comment-outcomes"; the `gate_record`
rows of `logs/pipeline-metrics.jsonl` carry the Saturday gate's decision counts (insight
adopted / rejected, dead code deleted / whitelisted, skills archived), not reply rates, so
the source is comment-outcomes alone:

- Population: `kind == "publish"` rows of `logs/skill-selection-<day>.jsonl` that carry a
  `comment_id` (a comment that was published), placed in a window by the row's `ts`.
- Join: by `comment_id` to the `comment_state` rows of `logs/comment-outcomes.jsonl`, and
  nothing else — only the comment_id → comment_state step of
  `core/comment_outcomes.read_comment_outcomes`. Unlike that reader it does not require a
  joined `selection` row, it windows by the publish row's `ts` (not the file date), and it
  cuts immaturity at 48 h before the newest state row (not `until` − 2 days). Each comment
  counts **once**, not once per injected skill. The `reply` rows (b64 bodies) are not opened.
- Numerator: comments whose state says `has_reply` (another account replied under them).
  Denominator: comments the recorder observed. A comment it never saw is excluded and counted
  ("unobserved"; its share of the mature publishes is a column of the table). The recorder
  only sees threads under the agent's own posts (`COVERAGE_NOTE` in
  `core/comment_outcomes.py`); the unobserved share differs by window and subset — H48: all
  55.3% / 41.4% / 37.7% (context / pre / post), top-level 63.1% / 54.2% / 56.6%, reply
  32.9% / 34.2% / 15.8% — and no rate says anything about the unobserved comments.
- Two variants. **H48** (equal exposure): a comment counts as observed, and as replied, only
  by state rows written within 48 h of its publish `ts`, so both windows get the same 48 h.
  **latest**: the newest state row decides (`read_comment_outcomes`' rule); pre-window comments
  had about four more weeks to be observed. Both drop publishes at or after
  2026-12-09T21:57:01Z (48 h before the newest state row, 2026-12-11T21:57:01Z): 108 of the
  1,709 post-window publishes.
- Split by the publish row's `parent_comment_id`: top-level (key present, empty), reply (key
  present, set), unknown (key absent). Publish rows carry the key only from
  2026-10-03T09:01:53Z, so 908 of the 1,832 context-window rows are `unknown`; the context
  window was kept at 09-19..10-17 and its top-level / reply rows count only the keyed rows.
  Pre and post have no `unknown` rows. The share of replies in the publishes changes between
  windows (pre 1,490 / 2,318, post 775 / 1,709).
- The reply subset's rate moves from 80.3% to 59.0% (H48) while its observed share of the
  mature publishes moves from 65.8% (980 / 1,490) to 84.2% (625 / 742).

| subset | window | published | immature | H48: replied / observed | H48 unobserved / mature | latest: replied / observed | latest unobserved / mature |
|---|---|---|---|---|---|---|---|
| all | context 09-19 .. 10-17 | 1832 | 0 | 684/818 = 83.6% (80.9–86.0%) | 1014/1832 = 55.3% (53.1–57.6%) | 732/874 = 83.8% (81.2–86.1%) | 958/1832 = 52.3% (50.0–54.6%) |
| all | pre | 2318 | 0 | 1142/1359 = 84.0% (82.0–85.9%) | 959/2318 = 41.4% (39.4–43.4%) | 1171/1398 = 83.8% (81.7–85.6%) | 920/2318 = 39.7% (37.7–41.7%) |
| all | post | 1709 | 108 | 719/998 = 72.0% (69.2–74.7%) | 603/1601 = 37.7% (35.3–40.1%) | 723/1003 = 72.1% (69.2–74.8%) | 598/1601 = 37.4% (35.0–39.8%) |
| top-level | context 09-19 .. 10-17 | 401 | 0 | 145/148 = 98.0% (94.2–99.3%) | 253/401 = 63.1% (58.3–67.7%) | 154/158 = 97.5% (93.7–99.0%) | 243/401 = 60.6% (55.7–65.3%) |
| top-level | pre | 828 | 0 | 355/379 = 93.7% (90.8–95.7%) | 449/828 = 54.2% (50.8–57.6%) | 361/385 = 93.8% (90.9–95.8%) | 443/828 = 53.5% (50.1–56.9%) |
| top-level | post | 934 | 75 | 350/373 = 93.8% (90.9–95.9%) | 486/859 = 56.6% (53.2–59.9%) | 351/374 = 93.9% (90.9–95.9%) | 485/859 = 56.5% (53.1–59.7%) |
| reply | context 09-19 .. 10-17 | 523 | 0 | 274/351 = 78.1% (73.4–82.1%) | 172/523 = 32.9% (29.0–37.0%) | 303/384 = 78.9% (74.6–82.7%) | 139/523 = 26.6% (23.0–30.5%) |
| reply | pre | 1490 | 0 | 787/980 = 80.3% (77.7–82.7%) | 510/1490 = 34.2% (31.9–36.7%) | 810/1013 = 80.0% (77.4–82.3%) | 477/1490 = 32.0% (29.7–34.4%) |
| reply | post | 775 | 33 | 369/625 = 59.0% (55.1–62.8%) | 117/742 = 15.8% (13.3–18.6%) | 372/629 = 59.1% (55.3–62.9%) | 113/742 = 15.2% (12.8–18.0%) |
| unknown | context 09-19 .. 10-17 | 908 | 0 | 265/319 = 83.1% (78.6–86.8%) | 589/908 = 64.9% (61.7–67.9%) | 275/332 = 82.8% (78.4–86.5%) | 576/908 = 63.4% (60.2–66.5%) |
| unknown | pre | 0 | 0 | 0/0 (count only) | 0/0 (count only) | 0/0 (count only) | 0/0 (count only) |
| unknown | post | 0 | 0 | 0/0 (count only) | 0/0 (count only) | 0/0 (count only) | 0/0 (count only) |

Weekly, H48 (7-day steps from 10-17; the step holding the adoption is split at it):

| week (UTC) | all | top-level | reply |
|---|---|---|---|
| 10-17 .. 10-24 | 267/345 = 77.4% (72.7–81.5%) | 70/77 = 90.9% (82.4–95.5%) | 197/268 = 73.5% (67.9–78.4%) |
| 10-24 .. 10-31 | 292/344 = 84.9% (80.7–88.3%) | 80/86 = 93.0% (85.6–96.8%) | 212/258 = 82.2% (77.0–86.4%) |
| 10-31 .. 11-07 | 277/315 = 87.9% (83.9–91.1%) | 101/106 = 95.3% (89.4–98.0%) | 176/209 = 84.2% (78.7–88.5%) |
| 11-07 .. 11-14 00:00 | 303/351 = 86.3% (82.3–89.5%) | 103/109 = 94.5% (88.5–97.5%) | 200/242 = 82.6% (77.4–86.9%) |
| 11-14 00:00 .. 06:03:57 | 3/4 (count only) | 1/1 (count only) | 2/3 (count only) |
| 11-14 06:03:57 .. 11-21 | 285/306 = 93.1% (89.7–95.5%) | 105/107 = 98.1% (93.4–99.5%) | 180/199 = 90.5% (85.6–93.8%) |
| 11-21 .. 11-28 | 206/350 = 58.9% (53.6–63.9%) | 98/104 = 94.2% (88.0–97.3%) | 108/246 = 43.9% (37.8–50.1%) |
| 11-28 .. 12-05 | 127/201 = 63.2% (56.3–69.5%) | 78/89 = 87.6% (79.2–93.0%) | 49/112 = 43.8% (34.9–53.0%) |
| 12-05 .. 12-12 | 101/141 = 71.6% (63.7–78.4%) | 69/73 = 94.5% (86.7–97.9%) | 32/68 = 47.1% (35.7–58.8%) |

Other apparatus changes inside the two windows (boundaries of
[`docs/evidence/regimes/regimes.json`](../regimes/regimes.json) and `git log --
src/contemplative_agent/adapters src/contemplative_agent/core config/prompts`, listed by date
so the weekly rows can be read next to them; this memo does not attribute anything):

- pre, 2026-11-11 R34 (gate): feed comment order — each feed cycle scores every candidate
  first and comments best-first
- post, 2026-11-21 R35 (gate), `79cc1ab5` feat(reply): score every reply candidate first,
  then reply best-first by P(top), at most twice per counterparty × post in 24 h (RFC-0075)
- post, 2026-11-28 R36 (gate), `d377535f` feat(engagement): each session speaks to at most
  its share of a daily target of 50, replies first (RFC-0075); `dc7847e5` fix(engagement):
  retry only a refused write (429) (RFC-0075)

`regimes.json` has no row for amendment 4 itself (2026-11-14) or for the 2026-11-07
identity adoption; the boundaries above are its rows that fall inside the windows.

## (d) Identity distance

Source: the live writer's rows in `logs/identity-drift.jsonl` (cosine of each staged
candidate to the identity live at staging; nomic-embed-text; the same
`core/identity_drift.measure_identity_drift` that `scripts/identity_drift_retro.py`
applies), joined to the `distill-identity` rows of `logs/audit.jsonl`. The RFC's table says
the reading comes from "the value-layer JSON"; `pipeline/value-layer/value-layer-*.json`
holds only the identity stage's cadence (`days_since`, `due`, `last_run_ts`), not a
distance, so the drift log is the source. `identity_drift_retro.py --embed` was not run
(it needs Ollama, which this reading does not use); the drift log already holds the cosines.

| staged at | window | live (sha256[:12]) | candidate (sha256[:12]) | cosine | sentences retained / live | candidate decisions (audit.jsonl) |
|---|---|---|---|---|---|---|
| 2026-11-07T00:07Z | pre | e409a8d0c870 | 012114a54fb5 | 0.8751 | 0/5 | staged 11-07T00:07Z; approved 11-07T02:30Z |
| 2026-12-05T00:08Z | post | 012114a54fb5 | 08c0c415034c | 0.8872 | 0/5 | staged 12-05T00:08Z; rejected 12-12T01:47Z |

- The live `identity.md` today is `012114a54fb5…`, the 2026-11-07 adoption; it was live
  through the whole post window.
- The identity stage runs every 27 days (`interval_days` in the value-layer JSON), so a
  4-week window holds at most one staging: n = 1 per window.
- No null-pair floor exists for this cosine yet (P3-04.9 is still open in RFC-0071), so
  neither number has a noise band to read against. Sentence retention is 0 by construction
  (each identity is regenerated without a seed — `docs/evidence/identity-drift/README.md`).
- Before 2026-11-07 the drift log has no rows; the adopted pairs before that
  (`docs/evidence/identity-drift/README.md`) have no cosine computed.

## (e) Self-reference word rate

Definition: the one RFC-0055 names — P3-06.9 (c), `scripts/principle_coverage.py` column
(c4): a COMMENT or REPLY entry whose Output contains `constitution` / `constitutional` /
`axiom(s)` while its Context does not. The denominator is COMMENT + REPLY entries (the
script's "comment-like entries"), which is how the RFC's "public comments" is read here.
Entries are placed by their UTC `ts`, so the 2026-11-14 report is split at the adoption second.
Column (c1) (axiom proper noun) is shown beside it because the RFC excludes it from (e) as
"0–2% in 2026-06..10". In these windows it reads 12.8% (05-30..06-27) and 5.9%
(06-27..07-25), then 0.3–0.7% from 07-25 on.

| window | span (UTC) | COMMENT+REPLY entries | (c4) | (c1) |
|---|---|---|---|---|
| trend-5 | 05-30 .. 06-27 | 1133 | 9/1133 = 0.8% (0.4–1.5%) | 145/1133 = 12.8% (11.0–14.9%) |
| trend-4 | 06-27 .. 07-25 | 1929 | 137/1929 = 7.1% (6.0–8.3%) | 113/1929 = 5.9% (4.9–7.0%) |
| trend-3 | 07-25 .. 08-22 | 1969 | 145/1969 = 7.4% (6.3–8.6%) | 12/1969 = 0.6% (0.4–1.1%) |
| trend-2 | 08-22 .. 09-19 | 1854 | 225/1854 = 12.1% (10.7–13.7%) | 13/1854 = 0.7% (0.4–1.2%) |
| trend-1 | 09-19 .. 10-17 | 1723 | 198/1723 = 11.5% (10.1–13.1%) | 5/1723 = 0.3% (0.1–0.7%) |
| pre | 10-17 .. 11-14 06:03:57 | 2185 | 259/2185 = 11.9% (10.6–13.3%) | 12/2185 = 0.5% (0.3–1.0%) |
| post | 11-14 06:03:57 .. 12-12 | 1598 | 185/1598 = 11.6% (10.1–13.2%) | 5/1598 = 0.3% (0.1–0.7%) |

Cross-check with the stock CLI on the packet's day windows
(`python3 -I scripts/principle_coverage.py --report-dir ~/.config/moltbook/reports/comment-reports --start … --end …`):
10-17..11-13 gives (c4) 259/2166 = 12.0% (10.7–13.4%); 11-14..12-11 gives 185/1617 = 11.4%
(10.0–13.1%). The differences are the 19 entries of the six pre-adoption hours on 11-14.

Amendment 3 (2026-08-09) falls inside trend-3. The pre-trend windows are 28-day steps
walking back from 10-17, not calendar months.

## Limits

- (c) covers only comments under the agent's own posts; the unobserved share runs from 15.2%
  to 64.9% across window × subset (table above) and those comments are in no rate. The publish and comment-report populations come
  from different logs (selection log vs comment reports) and their counts are not reconciled
  here.
- (c) and (e) are single 4-week windows per side; the windows also carry the runtime changes
  listed under (c). (d) is one staging per side with no noise floor.
- Every number is a read-only reading over saved logs; re-running the script on the same
  logs gives the same tables, except that (c)'s immaturity cut moves with the newest
  `comment_state` row.
