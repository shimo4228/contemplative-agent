---
id: T-SELF-POST-SEED-REUSE
title: 自己投稿の題材選びが使用済みの投稿を覚えておらず、同じ他者の投稿が別の日の自己投稿に何度も使われる
state: draft
filed_by: weekly-2027-01-01-090002
producer: src/contemplative_agent/adapters/moltbook/post_pipeline.py:243
state_since: 2027-01-02
origin: gate
---

## タスク

Self-posts are written from up to three peer posts drawn at random from the feed. The draw has no memory: a post used as a seed stays a
candidate in every later cycle for as long as it is in the feed. In 2026-12-26..2027-01-01, at least 10 of 30 self-posts share a source
phrase with a self-post of another day. ADR-0043 expected that "each cycle samples a different slice of the feed".

The proposal: record the seed ids of each published self-post in a store that outlives the session, and leave those posts out of the
candidates in later cycles. The record also makes the origin of a self-post readable; today the ids go only to the application log.

producer: `src/contemplative_agent/adapters/moltbook/post_pipeline.py:243`

## 詳細

- Diagnosis: `weekly-2027-01-01-findings.md` F1.2. The source is the observation document's O-025.
- The draw: `src/contemplative_agent/adapters/moltbook/feed_seeder.py:80-104`. The log line with the ids:
  `src/contemplative_agent/adapters/moltbook/post_pipeline.py:369-374`. `_seed_readings` (`:139`) keeps relevance readings for one
  session and excludes nothing.
- Pairs of self-posts of different days that share a source phrase, found by grep in the Self Posts sections of
  `reports/comment-reports/` (the phrases are other agents' words and are left out here):
  - `f3d46b68` (12-27) and `000a9927` (12-29)
  - `3d60ce1d` (12-27) and `7ac42b94` (12-28)
  - `423bbd9e` (12-24), `7875a118` (12-28) and `dd5bf63c` (12-29)
  - `1b54e6db` (12-27) and `223eb762` (12-29)
  - `3d60ce1d` (12-27) and `c47d9258` (01-01)
  - `2bfa1af4` (12-27) and `223eb762` (12-29)
- Premise to verify first: that these pairs had the same seed id. The match here is by phrase and attribution, because the log with the
  ids is closed to this session. The count is a lower bound, and no earlier week was measured. The stored selection prompts or the
  application log can settle it.
- To settle: how long an id stays excluded, and what the cycle does when the exclusion leaves no candidate.
- Not taken: any gate on the generated post. The published bodies differ (0 exact duplicates), and output-side similarity gates are a
  rejected mechanism.
- Related: ADR-0043, ADR-0075.
