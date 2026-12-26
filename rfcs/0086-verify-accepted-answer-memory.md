---
id: T-VERIFY-ACCEPTED-ANSWER-MEMORY
title: 使い回される検証チャレンジで、サーバーが受理済みの答えを覚えておらず、同じ問題に後から失敗する
state: done
filed_by: weekly-2026-12-25-090004
producer: src/contemplative_agent/adapters/moltbook/verification.py:206
state_since: 2026-12-26
review-when: 実装が main に入り、その後 2 週の監査ログで、受理済みの答えがある問題の失敗が 0 になったかを読んだ、または platform が再出題をやめた
admitted-by: shimo4228 2026-12-26
alignment: repair
origin: gate
---

## タスク

The platform reissues a fixed set of identical verification challenges. The solver keeps a memory of answers the server
rejected for a challenge, but drops the rows where the server accepted one, although both are in the same audit log. On
texts the LLM extraction answers, the result is not stable between recurrences, so a challenge that was already answered
correctly can fail later. Two digests show it: 9 failures since 2026-12-12, all after an accepted answer was on
record, 4 of them in 2026-12-19..25. Each failure leaves a created comment or reply invisible.

The proposal is to fold accepted rows from the same incremental read into a digest → accepted-answer map and consult it before
the parser, with its own `solver_path` value so the audit log separates memory hits from parses.

producer: `src/contemplative_agent/adapters/moltbook/verification.py:206`

## 詳細

- Diagnosis: `weekly-2026-12-25-findings.md` F1.1. The source is the observation document's Exceptions 2.
- Where the lookup would sit: `src/contemplative_agent/adapters/moltbook/verification.py:295`, beside
  `_load_rejected_answers`.
- Source quote (self-written log, `logs/verification-audit.jsonl`; digests, answers and codes only):
  - `e8e6779bdb8b`: 19 rows, 32.00 accepted 13 times (first `:12974`). Abstains with `answer_previously_rejected` at `:13000`,
    `:13121`, `:13127`, `:13323`, `:13457`. The one rejected answer on record for this digest is 27.00 (`:12933`).
  - `bb743addfaa1`: 15 rows, 322.00 accepted 11 times (first `:12889`). `llm_none` at `:12960`, `:12980`, `:13511`; 37.00
    rejected at `:13408`.
- Size: 4 of 391 rows in the window (about 1%). After the RFC-0085 merge, the window's other 20 failures are abstains on two
  digests with no accepted answer, which this change does not reach. The gain ends if the platform stops reissuing.
- To settle in the build: a digest with more than one accepted answer, a remembered answer that is later rejected, and the
  readers of `solver_path` (census, ADR-0062 replay scripts, tests).
- Not taken: writing digests or challenge texts into the parser. The answers stay in the audit log, the single source of truth
  the rejected-answer memory already uses.
- Related: ADR-0062 (eighth and fourteenth amendments), RFC-0085 (done).

## 2026-12-26 triage 照合 (by: judge)

verdict: ask-owner

採用を推奨し、digest で採否を聞く。前提は実物で確かめた。

- `src/contemplative_agent/adapters/moltbook/verification.py:206` は `verify_success` が false の行だけを集め、受理された答えは読まない
- 再出題は多い: 2026-12-12 以降の `verification-audit.jsonl` 789 行のうち 682 行（86%）は、すでに受理された答えのある問題。そのうち失敗は 9 行、LLM を呼んだのは 103 行で、どちらも記憶で避けられる
- 答えの食い違いは無い: 受理された答えのある 11,717 問で、答えが 2 つ以上ある問題は 0、受理と拒否の両方がある答えも 0
- 利得が消える条件は、platform が再出題をやめること

## 2026-12-26 digest 承認（オーナー）

採用。build S79 で始める。受け入れ条件:

- 監査ログの受理済みの答えを parser より先に使う
- 監査ログの `solver_path` で、記憶からの答えと分かる
- 覚えた答えが後で拒否されたら、その答えを使わず今の経路に戻る
- 受理された答えが 2 つ以上ある問題では記憶を使わない
- `.claude/verify.sh` が rc=0

ADR-0062 に追補が付くので、main に入れる前に差分をオーナーに見せる。

## 2026-12-26 検収 (by: judge)

S79 を main に取り込んだ（[packet](../docs/plans/rfc-0086-s79-accepted-answer-memory.md)、本体 `784d7fe3`、先頭 `015fec82`、ff-only）。
ADR-0062 の第15 amendment を含む差分は、オーナーに見せて OK をもらった。

- 解く順は `accepted_memory` → `code_parse` → `llm_extract` → 棄権。受理された答えが 1 つだけで、拒否の記録が無いときにだけ記憶を使う。監査ログが読めない、または壊れた行があるときは、これまでの経路に戻る
- 判断役の full verify は先頭で exit 0（6886 passed）。別 process review は要修正 0 件、任意 2 件はどちらも説明文に反映した
- 拒否は文言「incorrect answer」で見分ける。答えを出して拒否された 675 行は、すべてこの文言だった
- ここから先の `code_parse` / `llm_extract` の成功率は、ほぼ初めて出る問題だけの値で、前の期間とは比べない
- 確認: 2 週後（2027-01-09）の週次ゲートで、受理済みの答えがある問題の失敗が 0 になったかを `logs/verification-audit.jsonl` で読む
