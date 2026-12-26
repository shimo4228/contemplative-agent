---
id: T-VERIFY-ACCEPTED-ANSWER-MEMORY
title: 使い回される検証チャレンジで、サーバーが受理済みの答えを覚えておらず、同じ問題に後から失敗する
state: draft
filed_by: weekly-2026-12-25-090004
producer: src/contemplative_agent/adapters/moltbook/verification.py:206
state_since: 2026-12-26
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
