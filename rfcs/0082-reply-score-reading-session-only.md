---
id: T-REPLY-SCORE-READING-SESSION-ONLY
state: done
filed_by: weekly-2026-12-04-090005
producer: reply_handler.py:334
state_since: 2026-12-19
origin: gate
title: 返信経路の score4 の読みが session の間だけ持たれ、次の session で判定が反転する — 先に反転の数を読む
review-when: read-only の読み（S60 窓の返信候補で session をまたいで判定が反転した id の数と反転幅）が docs/evidence/ に凍結された
alignment: repair
admitted-by: shimo4228 2026-12-12
---

## タスク

The reply path keeps a candidate's score4 reading only for the session (`reply_handler.py:334`, "Never persisted").
A comment that passes the gate but is not reached under the S60 quota is gathered and read again in the next session.
At temperature 0 the logprob answer is not reproducible, so the verdict can flip. Comment `5f70fc0a` passed at
P(top) 0.385 in the 2026-12-03 09:00Z session and was `below_threshold` at 0.077 in the 15:00Z session. This is the
re-scoring shape the owner named as the problem in RFC-0046, where the feed was repaired by keeping the reading
(30-day cache, S38). The change gives the reply reading a lifetime beyond the session. It goes either in the relevance
cache under a source-separated key, changing the single-writer convention on purpose, or in a store of its own. The
premise to verify first: other comment ids show the same cross-session flip, beyond the one text group read here.

- producer: `src/contemplative_agent/adapters/moltbook/reply_handler.py:334`
- where the key is formed: `src/contemplative_agent/adapters/moltbook/reply_handler.py:495`

## 詳細

- Diagnosis: `weekly-2026-12-04-findings.md` F1.1. Its source is Exceptions 3 of `weekly-2026-12-04.md`, together
  with the confirm condition set in `weekly-2026-11-27-findings.md` F3.1.
- Deterministic evidence (self-written logs; ids, digests and scores only):
  - `content_sha256 aba56850…`: 157 `relevance-*.jsonl` rows over 2026-11-28..12-04. Two are ≥ 0.3:
    `relevance-2026-12-03.jsonl:184` (0.385369, target `5f70fc0a`) and `relevance-2026-12-04.jsonl:254` (0.356752,
    target `183f59e6`).
  - `reply-order-2026-12-03.jsonl:1153, 1263, 1390`: `5f70fc0a` `not_reached_comment_limit` at 0.385369.
    `reply-order-2026-12-03.jsonl:3977`: the same id `below_threshold` at 0.076994.
  - The S60 window has `not_reached_session_quota` 21,370 and `not_reached_comment_limit` 7,141 reply-order rows,
    the candidates carried into later sessions (weekly-2026-12-04 materials:334).
- Source quote (`reply_handler.py:332-334`):
  > Never persisted: the cross-session relevance cache keeps one writer,
  > the feed (``feed_manager.read_relevance_gate``), and holds posts.
- Prior decisions: `docs/plans/rfc-0075-s57-reply-selection.md:19` left the cache open on condition of key
  separation. It chose the memo to keep the single writer, and it did not rule on cross-session re-reads.
  `rfcs/0046-relevance-gate-score4-logprobs-shadow.md:189` is the owner's statement on re-scoring.

## 2026-12-12 著者回答 (by: owner)

triage digest 2026-12-12 を推奨どおり承認: 採用。最初の build は read-only の読みに限る — S60 窓の返信候補で、session をまたいで
判定が反転した id の数と反転幅。保存先の設計（cache の鍵を分けるか、別の store か）はその読みの後に決める。
state: draft → accepted。読みの packet は次の cycle で書く。

## 2026-12-16 検収 (by: judge)

S71（read-only の読み）を main に取り込んだ（`e95377c4`..`fcef2075`、ff-only）。packet は [`docs/plans/rfc-0082-s71-reply-score-flips.md`](../docs/plans/rfc-0082-s71-reply-score-flips.md)、読みメモは [`docs/evidence/rfc-0082/reply-score-flips-2026-12-16.md`](../docs/evidence/rfc-0082/reply-score-flips-2026-12-16.md)、スクリプトは `scripts/rfc0082_reply_score_flips.py`。

- 結果（判定の文なし）: 窓は S60 の最初の定時 session（2026-11-28 03:00Z）から 12-15 まで。返信候補の読み 9,864、束（target × 本文の digest）3,802。2 つ以上の session で読まれた束 3,019 のうち、閾値 0.3 をまたいで判定が反転した束は 173（5.7%）。反転した束の P(top) の幅は中央値 0.12（四分位 0.09〜0.16、最大 0.44）。反転した 173 束のどれも、ゲートを通った session で `replied` に至っていない（通った 307 session の最後の理由は `not_reached_session_quota` 263、`not_reached_comment_limit` 41、`not_reached_end_time` 3）。RFC の窓（12-04 まで）に切ると 1,223 束中 66（5.4%）。前提（他の id でも同じ反転が出るか）は成り立った
- 検収: 判断役の full verify は exit 0。別 process の review は初回 correctness 1 件（(d) が反転の定義から自動的に従うのに独立の発見のように書かれていた）と LOG の日付順で差し戻し 1 回、再 review の 2 件（同じ秒の行の並べ方、gate-closed を `below_threshold` と言い切った文）は判断役が `fcef2075` で直した。採らない: 窓の端を既定から変えたときだけ効く指摘 6 件（既定の読みに影響しないことを確認）
- 残り: 保存先の設計（relevance cache の鍵を source で分けるか、別の store か、持たないか）を次の digest で聞く

## 2026-12-16 著者回答 (by: owner)

triage digest 2026-12-16 を推奨どおり承認: 保存先は (1) — feed と同じ relevance cache（30 日）に、source で分けた鍵で返信の読みを入れる。cache の書き手は 1 つ、という約束を意図して変える（S57 が鍵の分離を条件に開けておいた道）。(2) 別の store、(3) 持たない（withdrawn）は採らない。build packet は次の cycle で書く。

## 2026-12-19 検収 (by: judge)

S73（返信の score4 の読みを session をまたいで覚える）を main に取り込んだ（`22f0eaeb`..`5db30a58`、ff-only。packet は [`docs/plans/rfc-0082-s73-reply-reading-cache.md`](../docs/plans/rfc-0082-s73-reply-reading-cache.md)）。

- 形: `relevance_cache.json` に返信専用の区画 `reply_entries` を足した（feed の `entries` と分かれ、同じ id でも当たらない）。既にある feed の entry はそのまま有効。`logs/reply-order-*.jsonl` の行に `cached_judged_at`（前の session の読みを使ったときの採点時刻）
- 期限は 14 日（`TTL_DAYS`）。上の 12-16 の節と著者回答が「30 日」と書いたのは誤りで、feed と同じ期限にするという決定の中身は変わらない
- 検収: 判断役の full verify は先頭で exit 0（6674 passed）。別 process の review は初回 correctness 1 件（推論が止まっている session で cache に当たった候補が、返信されないまま既読になる）を採り、差し戻し 1 回。再 review は correctness 0 件。差し戻しで breaker に「最後の失敗が例外だったか」の印を足した（開閉の判定は不変）
- 採らない optional 2 件: note の失敗の直後に返信が context 予算超過になると持ち越しになる（次に note が通った cycle で落ち着く）/ 生成が毎回例外になる候補は上限なしで持ち越される（後ろの候補は止まらない。同じ `comment_id` の `not_reached_fail_closed` が何 cycle も続くのが見えたら上限を検討する）
- store は 14 日で約 2.3 MB になる見込みで、module の Review-when の「~1 MB」を超える。合成データの書き込みは中央値 13 ms。線を引き直すかは digest で聞く
- 境目 R37 は proposed。取り込み後の最初の定時 session で `cached_judged_at` の付いた行が出た時刻で確定する

## 2026-12-19 著者回答

保存ファイルの見直しラインを約 1 MB から約 3 MB に上げることを承認（triage digest 2026-12-19）。`relevance_cache.py` の Review-when を直した。
