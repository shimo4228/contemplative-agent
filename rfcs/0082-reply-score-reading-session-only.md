---
id: T-REPLY-SCORE-READING-SESSION-ONLY
state: accepted
filed_by: weekly-2026-12-04-090005
producer: reply_handler.py:334
state_since: 2026-12-12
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
