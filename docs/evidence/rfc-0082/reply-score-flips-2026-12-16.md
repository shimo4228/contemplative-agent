# RFC-0082 S71 — cross-session score4 flips among reply candidates (S60 window)

Read on 2026-12-16 (runs at 2026-12-16T08:11Z–08:13Z). Packet: `docs/plans/rfc-0082-s71-reply-score-flips.md`.
Numbers and quotes only; this file makes no ruling.

## Command

```bash
python3 -I scripts/rfc0082_reply_score_flips.py --end-date 2026-12-15 --trace 5f70fc0a
python3 -I scripts/rfc0082_reply_score_flips.py --end-date 2026-12-04   # the RFC's own window, premise check
```

Read-only over self-written instrument logs. No body field (`content_b64`) is decoded and no model is called; only
the readings already recorded are used.

## Inputs

| Item | Value |
|---|---|
| Logs | `~/.config/moltbook/logs/relevance-2026-11-28.jsonl` .. `relevance-2026-12-15.jsonl` (18 files, 11,172 lines, all sources) |
| | `~/.config/moltbook/logs/reply-order-2026-11-28.jsonl` .. `reply-order-2026-12-15.jsonl` (18 files, 130,338 lines) |
| Rows used | relevance `source: "reply"`: 9,864 (all `decision_reason: answered`); reply-order: 130,338 |
| Window | every row of a session that has a row at or after `2026-11-28T03:12:50Z`, through 2026-12-15T23:59:59Z. The last closed UTC day at run time was 2026-12-15 |
| Window opening | the 2026-11-28 03:00Z session has 100 relevance and 119 reply-order rows before 03:12:50Z. They are kept because that session's memo reuses them: when they were cut, 2,790 reply-order rows had no relevance reading in their own session. No row of an earlier session was in the files read (`*_pre_start_dropped: 0`) |
| Threshold | `config/domain.json` `thresholds.relevance_score4` = 0.3. Every row read records 0.3 (`enforce_threshold` / `threshold`); no row read fell outside the window |

## How the rows are grouped

- Bundle = (`target_id`, `content_sha256`). The session memo's key is (`reply_key`, digest of the text read)
  (`reply_handler.py:495`). Neither log carries `reply_key`, so `target_id` stands in for it: the relevance row's
  `post_id` holds `target_id` (`reply_handler.py:490`), and the reply-order row's `comment_id` is the same id
  (`reply_order.py` `ReplyRow`).
- Session = the row's `session_id`. Every row in the window has one, so the fallback to the scheduled slot
  (UTC 03 / 09 / 15 / 21) was used 0 times.
- A bundle flips when one session has a reading ≥ 0.3 and a different session has a reading < 0.3.
- Range = max P(top) − min P(top) over all of the bundle's readings.
- (d) joins reply-order rows on (`comment_id`, `session_id`). A session is "gate-open" when its reading is ≥ 0.3,
  meaning the gate did not close it, and "gate-closed" when the reading is < 0.3. Reply-order `p_top` equals the
  session's relevance reading on every row (see the checks below). So every flipped bundle has a gate-open and a
  gate-closed session by the definition of (b). The gate closed the gate-closed sessions (reading < 0.3); most of them
  end `below_threshold` in reply-order, but 2 of 275 end `thread_cap` (counts below). (d) adds where each session ended, read from the reason on the session's last reply-order row for the
  target.

## Counts

| | Value |
|---|---|
| Readings / bundles / targets | 9,864 / 3,802 / 3,800 |
| Sessions per bundle | 1: 783, 2: 1,509, 3: 745, 4: 402, 5: 178, 6: 72, 7: 48, 8: 37, 9: 14, 10: 14 |
| (a) bundles read in ≥ 2 sessions | 3,019 |
| (b) of (a), verdict flipped across sessions | 173 (5.7%) |
| (d) of (b), first session gate-open | 86 |
| (d) of (b), first session gate-closed | 87 |
| (d) of (b), every gate-open session ended on a `not_reached_*` reason | 173 |
| (d) of (b), some gate-open session ended `replied` | 0 |
| (d) last reason of the 307 gate-open sessions | `not_reached_session_quota` 263, `not_reached_comment_limit` 41, `not_reached_end_time` 3 |
| (d) last reason of the 275 gate-closed sessions | `below_threshold` 273, `thread_cap` 2 |

### (c) range of P(top) within a bundle

| Set | n | min | q1 | median | q3 | max |
|---|---|---|---|---|---|---|
| (a) all bundles read in ≥ 2 sessions | 3,019 | 0.0000 | 0.0111 | 0.0328 | 0.0785 | 0.4392 |
| (b) flipped bundles | 173 | 0.0049 | 0.0896 | 0.1223 | 0.1592 | 0.4392 |

Quartiles: `statistics.quantiles(n=4, method="inclusive")`.

| Band | (a) | (b) |
|---|---|---|
| [0.00, 0.05) | 1,868 | 12 |
| [0.05, 0.10) | 642 | 45 |
| [0.10, 0.20) | 446 | 93 |
| [0.20, 0.30) | 56 | 18 |
| [0.30, 1.00] | 7 | 5 |

## Assumptions behind the count

| Check | Count | How it was handled |
|---|---|---|
| Relevance reply rows without `post_id` / `content_sha256` / numeric `decision_p_top` | 0 | would be excluded |
| Reply-order rows without `comment_id` | 0 | would be excluded |
| Rows without `session_id` | 0 | would fall back to the scheduled slot |
| Same-session re-reads of a bundle | 0 extra readings | all readings are kept for the range. A flip needs two different sessions |
| Targets with > 1 digest (the text read changed under one id) | 2 | kept as separate bundles. With target-only keys: 3,019 cross-session targets, 174 flipped |
| Flipped bundles whose target has > 1 digest (the (d) join is by target + session) | 0 | — |
| Digests under > 1 target (the same text under different ids) | 7 digests, 502 readings | kept per target (one bundle each) |
| Reply-order rows with `p_top` and no relevance reading in the same session | 0 | — |
| Reply-order `p_top` differing from that session's relevance reading | 0 | — |

## RFC example `5f70fc0a`

The script's `--trace 5f70fc0a` output includes the rows the RFC cites:

```text
relevance relevance-2026-12-03.jsonl:184 2026-12-03T09:02:05+00:00 session=22c62081 sha=aba56850 p_top=0.385369
reply-order reply-order-2026-12-03.jsonl:1153 2026-12-03T09:05:01+00:00 session=22c62081 p_top=0.385369 reason=not_reached_comment_limit
reply-order reply-order-2026-12-03.jsonl:1263 2026-12-03T09:18:36+00:00 session=22c62081 p_top=0.385369 reason=not_reached_comment_limit
reply-order reply-order-2026-12-03.jsonl:1390 2026-12-03T09:33:04+00:00 session=22c62081 p_top=0.385369 reason=not_reached_comment_limit
relevance relevance-2026-12-03.jsonl:392 2026-12-03T15:04:32+00:00 session=41cad14c sha=aba56850 p_top=0.076994
reply-order reply-order-2026-12-03.jsonl:3977 2026-12-03T15:06:01+00:00 session=41cad14c p_top=0.076994 reason=below_threshold
```

The bundle (`5f70fc0a…`, `aba56850…`) was read in 8 sessions over 2026-12-02..12-08, with P(top) 0.074397, 0.189837,
0.07911, 0.131817, 0.385369, 0.076994, 0.173263, 0.12493. The 09:00Z session on 2026-12-03 has 4
`not_reached_comment_limit` rows, then 18 `not_reached_session_quota` rows. Its range is 0.3110, and it is counted
in (b). In (d), the 5th of its 8 sessions is gate-open and ends `not_reached_session_quota`. The other 7 are
gate-closed.

## Premise check against the RFC

| RFC statement | Reading |
|---|---|
| `not_reached_session_quota` 21,370 and `not_reached_comment_limit` 7,141 in the S60 window (to 2026-12-04) | `--end-date 2026-12-04` gives exactly 21,370 and 7,141. Over the window used here, to 2026-12-15: 57,475 and 17,940 |
| Same window to 2026-12-04 | (a) 1,223, (b) 66 (5.4%), range of (b) median 0.1304 |
| `relevance-*.jsonl` reply rows carry P(top) and the key | `decision_p_top`, `post_id` (= `target_id`), `content_sha256`, `session_id` on all 9,864 rows |
