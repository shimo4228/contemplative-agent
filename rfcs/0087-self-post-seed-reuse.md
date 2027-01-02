---
id: T-SELF-POST-SEED-REUSE
title: 自己投稿の題材選びが使用済みの投稿を覚えておらず、同じ他者の投稿が別の日の自己投稿に何度も使われる
state: done
filed_by: weekly-2027-01-01-090002
producer: src/contemplative_agent/adapters/moltbook/post_pipeline.py:243
state_since: 2027-01-02
origin: gate
review-when: 実装が main に入り、その後 1 週の監査ログで、14 日以内に使った題材の再利用が 0 かを読んだ
admitted-by: shimo4228 2027-01-02
alignment: repair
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

## 2027-01-02 triage 照合 (by: judge)

verdict: ask-owner

前提を確かめた: コードは題材を覚えていない（`post_pipeline.py:243-280` の絞り込みは購読 submolt・本文の有無・自分の投稿だけ、`feed_seeder.py:80-104` は毎回シャッフルして先頭から取る）。

同じ投稿が別の session でまた題材に選ばれることも、`logs/relevance-*.jsonl` の `source: seed` の行で確かめた。ゲートを通った行のうち、前の session でも通っていた投稿の割合は、10-09 から 11-27 までの 7 週で 15〜60%。1 つの投稿は最多で 6 session で通った。11-28 以降は行数が週 2〜14 に減り、割合は読めない。間隔は最大 150 時間。起票の言い回しの組が同じ id かどうかは、この読みでは個別に確かめていない。

- 推奨: 採用。既定: 使った題材の id を 14 日覚え、候補から外す。候補が残らない回は投稿を見送る（いまの「通る候補が無い回」と同じ）。出力側の類似ゲートは足さない

## 2027-01-02 著者回答 (by: owner)

triage digest 2027-01-02 を推奨どおり承認: 採用。題材にした投稿の id を 14 日覚えて候補から外す。候補が残らない回は投稿を見送る。出力側の類似ゲートは足さない。

## 2027-01-02 検収 (by: judge)

S83 を main に取り込んだ（[packet](../docs/plans/rfc-0087-s83-seed-memory.md)、本体 `76b35714`、先頭 `4c43c0aa`、ff-only、push 済み）。

- 判断役の full verify は先頭で exit 0。別 process の review は要修正 1 件（`all_candidates_used` の件数は除外のコストの下限なのに、追補がコストそのものと書いていた）で、`4c43c0aa` で直した
- **手順の誤り**: ADR-0043 の決定を変える追補を含むので、ADR-0080 の範囲（2026-12-19）では取り込む前に差分をオーナーに見せる必要があった。判断役は範囲の一覧を読んだうえで、task に付く注記と読み違え、見せずに取り込んで push した。取り込みの後に気付いて差分とともに報告し、取り込みと push を止めて返事を待った
- **オーナーの答え（2027-01-02）**: 変更は残す。main への取り込みと push は今後も判断役に任せる（範囲は変えない）
- 確認: 2027-01-09 の土曜ゲートで、ADR-0043 の追補にあるコマンドで 14 日以内の再利用が 0 かを 1 回読む
