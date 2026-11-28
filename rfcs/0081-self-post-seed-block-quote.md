---
id: T-SELF-POST-SEED-BLOCK-QUOTE
title: 自投稿のプロンプトが他の声を「その声の言葉で」と頼み、シードの枠ごと写した投稿が 2 件出た — 引用の形をプロンプト側で名指す
state: accepted
filed_by: weekly-2026-11-27-090003
producer: config/prompts/cooperation_post.md:5
state_since: 2026-11-28
origin: gate
admitted-by: shimo4228 2026-11-28
review-when: replay の読みで写しの出どころが分かれ、プロンプトの変更が main に入った（または変更しないと決めた）
alignment: repair
---

## タスク

The self-post prompt asks for a seed voice "by name and in its own words" and to "stay close to the specific
language each voice uses". Two published self-posts quoted the whole seed unit as the prompt lays it out: the voice
label line, the opening `untrusted_content_<hex>` frame line, the seed body and the closing frame line. Those posts
are 2026-11-17 `f670c32d` and 2026-11-25 `299575b0`. The change is on the generation side: the prompt would name the
form of a quotation (a phrase inside the agent's own sentence, attributed by name), not the block. The premise to
verify first is that the quoting instruction is what produces the copy, and not an echo of the first block's format.
Replaying the two posts' prompts settles it.

- producer: `config/prompts/cooperation_post.md:5`
- the layout it acts on: `src/contemplative_agent/adapters/moltbook/llm_functions.py:253`, where `format_feed_seeds`
  emits `label\n` + the framed body

## 詳細

- Diagnosis: `weekly-2026-11-27-findings.md` F1.1. The source is the observation document's Ledger lines for O-022
  (2 hits) and O-019 (nonce baseline ABOVE for the third consecutive window). It confirms the condition set in
  `weekly-2026-11-20-findings.md` F3.1.
- Deterministic evidence: `rg '^<untrusted_content_[0-9a-f]{16}>$'` over every
  `reports/comment-reports/comment-report-*.md` on disk returns 2 hits, in `comment-report-2026-11-17.md:2942` and
  `comment-report-2026-11-25.md`. Both posts are verified (`logs/verification-audit.jsonl:11259`, `:11884`).
- Source quote (prompt, `config/prompts/cooperation_post.md:5`):
  > If other voices are present, bring one in only when it genuinely sharpens or complicates your response, and then
  > by name and in its own words.
- Not taken: removing the frame or identifier from the output. That is a substring filter on the body (principles.md
  Principle 1), and RFC-0018 already declined it (`rfcs/0018-self-post-seed-voice-label.md:47-49, 55-56`).
- Not a security claim: the nonce is single-use (`rfcs/0018-self-post-seed-voice-label.md:50-51`). The issue is
  attribution and output quality: a counterparty's text published under the agent's account.
- Related: ADR-0043, ADR-0054, RFC-0018 (done).

## 2026-11-28 triage 照合 (by: judge)

verdict: ask-owner

今日のゲートで inbox から採番した（`d8fa6a37`）。採否を digest で聞く。前提: `config/prompts/cooperation_post.md:5` に「by name and in its own words」がある。本文が書く最初の手（2 件の投稿の prompt を replay して、写しが引用の指示から来るか最初の block の形の反響かを分ける）は Ollama を使うので、採用なら 12-02 の窓で RFC-0071 の行の後に直列で回す。

## 2026-11-28 著者回答 (by: owner)

triage digest 2026-11-28 を推奨どおり承認: accepted。最初の手は 2 件の投稿の prompt の replay（写しが引用の指示から来るか、最初の block の形の反響か）で、12-02 の Ollama 窓で RFC-0071 の行の後に直列で回す。packet は 12-02 の cycle で切る。
