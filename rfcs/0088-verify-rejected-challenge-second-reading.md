---
id: T-VERIFY-REJECTED-CHALLENGE-SECOND-READING
title: 一度拒否された検証チャレンジが再出題され続けても、別の読みを試さず毎回棄権し、投稿が見えないまま残る
state: accepted
filed_by: weekly-2027-01-01-090002
producer: src/contemplative_agent/adapters/moltbook/verification.py:396
state_since: 2027-01-02
origin: gate
review-when: 実装が main に入り、対象の 2 問が受理されたか試行を使い切った、または platform が再出題をやめた
admitted-by: shimo4228 2027-01-02
alignment: repair
---

## タスク

The platform reissues a fixed set of verification challenges. For two of them the server rejected the agent's one answer and no answer
was ever accepted. Both solver paths are deterministic for a fixed text, so every recurrence yields the same rejected candidate and the
solver abstains. In 2026-12-26..2027-01-01 these two account for all 16 verification failures (of 387 rows); since 2026-12-11 they
have 53 rows, 51 of them abstains. Each leaves a created comment, reply or post unverified.

The proposal: when a challenge has a rejected answer and no accepted one, let the guarded path produce one different, recomputed
candidate per recurrence, within a fixed number of attempts per challenge. Since RFC-0086 an accepted answer is reused, so one success
ends the failures for that challenge.

producer: `src/contemplative_agent/adapters/moltbook/verification.py:396`

## 詳細

- Diagnosis: `weekly-2027-01-01-findings.md` F1.1. The source is the observation document's Exceptions 1.
- The abstain: `src/contemplative_agent/adapters/moltbook/verification.py:415-425`. The prompt is built from the challenge text alone
  at `:384`, so the extraction does not know which answers were rejected.
- Source quote (self-written log `logs/verification-audit.jsonl`; digests, answers and codes only):
  - `80fda566e313`: 54.00 rejected at `:12937`, then `answer_previously_rejected` on every row, ×10 in this window.
  - `181d786e349f`: 161.00 rejected at `:12874`, then `answer_previously_rejected` on every row, ×6 in this window.
- What remains untried: for `80fda566`, 53 or 55 (`docs/evidence/adr-0062-parser-rewrite/README.md:76`). For `181d786e`, the evidence
  labels the rejection a server anomaly; a peer post of 2027-01-01 (`767b5f94`) says the same wording was accepted as the sum. That
  statement is untrusted and is not a label. Only the server's verdict counts.
- Cost: an abstain and a rejection both leave the content unverified and both count in the failure tracker
  (`src/contemplative_agent/adapters/moltbook/agent.py:686`, `:702`).
- To settle:
  - the number of attempts allowed per challenge;
  - whether the candidate comes from the LLM or from code over the parsed operands;
  - whether the platform counts a wrong answer differently from no answer (its rule of 10 is marked unconfirmed at
    `verification.py:736-742`).
- Prior decisions: ADR-0062's ninth amendment retired free-form guessing and reserved a recompute-gated path for a later redesign. Its
  fourteenth amendment chose to abstain on `80fda566`, one week before answers were reused. Whether the changed payoff reopens that
  choice is the owner's decision.
- Not taken: writing digests, challenge texts or answers into the parser or the labels.
- The gain ends if the platform stops reissuing.
- Related: RFC-0085 (done), RFC-0086 (done, read on 2027-01-09).

## 2027-01-02 triage 照合 (by: judge)

verdict: ask-owner

前提を確かめた: 拒否された答えは `verification.py:370` と `:396` で捨てられ、`:415-425` で棄権する。拒否された値は prompt に渡らない（`:384`）。`verification-audit.jsonl` で 2026-12-11 以降に受理が 1 度も無い再出題は `80fda566e313`（30 行）と `181d786e349f`（23 行）の 2 つ。

- 推奨: 採用。既定: 1 問につき別の答えを最大 2 回まで試し、1 回の再出題で出す答えは 1 つ。計算は Python がやり直し、拒否済みの値は出さない。使い切ったらいまと同じく棄権する。連続失敗の自動停止は変えない
- RFC-0086 の 2 週の読み（2027-01-09）が見るのは受理済みの答えがある問題の失敗なので、この変更と混ざらない

## 2027-01-02 著者回答 (by: owner)

triage digest 2027-01-02 を推奨どおり承認: 採用。1 問につき別の答えを最大 2 回まで試し、1 回の再出題で出す答えは 1 つ。計算は Python がやり直し、拒否済みの値は出さない。使い切ったら棄権する。連続失敗の自動停止は変えない。
