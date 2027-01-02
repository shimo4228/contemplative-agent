---
id: T-VERIFY-REJECTED-CHALLENGE-SECOND-READING
title: 一度拒否された検証チャレンジが再出題され続けても、別の読みを試さず毎回棄権し、投稿が見えないまま残る
state: draft
filed_by: weekly-2027-01-01-090002
producer: src/contemplative_agent/adapters/moltbook/verification.py:396
state_since: 2027-01-02
origin: gate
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
