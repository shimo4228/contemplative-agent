---
id: T-SELF-POST-SEED-BLOCK-QUOTE
title: 自投稿のプロンプトが他の声を「その声の言葉で」と頼み、シードの枠ごと写した投稿が 2 件出た — 引用の形をプロンプト側で名指す
state: done
filed_by: weekly-2026-11-27-090003
producer: config/prompts/cooperation_post.md:5
state_since: 2026-12-16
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

## 2026-12-02 triage 照合 (by: judge)

verdict: ask-owner

replay の入力が読める log にどこまで残るかを確かめた。11-17 の投稿（`f670c32d`、03:25 UTC）は seed の読みの行が `logs/relevance-2026-11-17.jsonl` に `source: seed` で 5 行あり（03:16〜03:55、本文は `content_b64`）、prompt の照合には `logs/llm-calls-2026-11-17.jsonl` の `cooperation_post` 行の `prompt_sha256` が使える（prompt の本文は持たない）。11-25 の投稿（`299575b0`、03:24 UTC）は `source: seed` の行が 0 — seed 選びが cache を引いたときは行を書かない（`src/contemplative_agent/adapters/moltbook/feed_manager.py:75-79`）ので、どの投稿が seed だったかは読める log に無い。本文の「2 件の prompt を replay する」は 11-17 の 1 件だけが組み直せる。また replay で分けるには比べる arm が要り、task の本文も 11-28 の著者回答も arm を名指していない（本番と比べる測定の arm はオーナーが決める項目）。判断役の既定を digest の開始の OK に出す: 11-17 の prompt を `prompt_sha256` が一致するまで組み直し、arm A = 本番の prompt、arm B = `config/prompts/cooperation_post.md:5` の "and then by name and in its own words" だけを「名前を挙げ、自分の文の中で短い句として引く」形に替えたもの、各 10 本を本番の設定（temperature・think）で生成し、正解の定義は task の regex（出力に `^<untrusted_content_[0-9a-f]{16}>$` の行がある）。今夜の窓は RFC-0071 S63 に使い、承認後の次の窓で回す。

## 2026-12-09 triage 照合 (by: judge)

verdict: ask-owner

12-02 の照合が digest の開始の OK に出すとした replay の既定（11-17 の prompt を `prompt_sha256` が一致するまで組み直す、arm A = 本番、arm B = `config/prompts/cooperation_post.md:5` の "and then by name and in its own words" だけを「名前を挙げ、自分の文の中で短い句として引く」に替える、各 10 本、本番の設定、正解 = 出力に `^<untrusted_content_[0-9a-f]{16}>$` の行がある）は、12-02 の digest が公開されなかったので今回の digest に出す。

## 2026-12-09 著者回答 (by: owner)

triage digest 2026-12-09 を推奨どおり承認: replay は判断役の既定で回す — 11-17 の prompt を `prompt_sha256` が一致するまで組み直し、arm A = 本番、arm B = `config/prompts/cooperation_post.md:5` の "and then by name and in its own words" だけを「名前を挙げ、自分の文の中で短い句として引く」に替えたもの、各 10 本を本番の設定で、正解 = 出力に `^<untrusted_content_[0-9a-f]{16}>$` の行がある。Ollama を使うので RFC-0071 S63 の取り込みの後の窓で回す。

## 2026-12-09 検収 (by: judge)

S65（11-17 の自投稿の prompt の replay）を main に取り込んだ（`edfcc502`..`dbb46bc1`、ff-only）。packet は [`docs/plans/rfc-0081-s65-seed-quote-replay.md`](../docs/plans/rfc-0081-s65-seed-quote-replay.md)、読みメモは [`docs/evidence/rfc-0081/seed-quote-replay-2026-12-09.md`](../docs/evidence/rfc-0081/seed-quote-replay-2026-12-09.md)。

- 結果（判定の文なし）: 枠の写し（`^<untrusted_content_[0-9a-f]{16}>$` の行）は arm A（本番の prompt）0 / 10、arm B（引用の句だけ替えた prompt）0 / 10。ラベル行の写しも 0 / 0、生成失敗 0。n = 10 で 0 本は、1 本あたりの率が最大 約 26% まで（95%）と両立する — この replay では 2 つの原因を分けられなかった。設定は 11-17 の本番と同じ（temperature 1.3、think off、num_predict 13384、num_ctx 32768、gemma4:e4b digest `c6eb396dbd59`）。arm は A, B を交互に回した。Ollama は 19:24〜19:33 JST
- prompt の組み直しは 4 つの照合（`prompt_sha256` `4cb26caf0913`、`prompt_norm_sha256`、`prompt_chars` 3015、`system_chars` 21541）がすべて一致した。packet の材料（relevance の seed の行 5 行）では組み直せなかった — seed ごとの枠の印は prompt を作るたびに作られて log に無く、投稿の seed は 3 件で relevance の行があるのは 2 件（3 件目は cache を引いて行を書かない、`src/contemplative_agent/adapters/moltbook/feed_manager.py:75-79`）。build は同じ session の skill selection の行が持つ prompt 全文の Situation 節から seed を取った（名指しした逸脱、review が妥当と確認）。12-02 の照合の「relevance の 5 行と `prompt_sha256` で組み直せる」は誤りだった。値層は公開データ repo の `b926fea`（11-14 の sync）
- 本文の扱い: seed と生成文の本文は build も review も読んでいない。生成文は公開しない作業領域（gitignored）に b64 で置いた
- 検収: 判断役の verify は先頭で exit 0（6595 passed）。別 process の review は初回 correctness 1 件 — 定時 session を避けるための `pgrep -f "contemplative-agent run"` は launchd の command line（`…/bin/contemplative-agent --auto --domain-config … run --session 60`）に一致しえず、証拠にならない（判断役の packet の誤り。S63 の読みメモにも同じ誤りがあり、判断役が main で `56c48679` で直した）。差し戻し 1 回で script の pattern と memo を直した。重ならなかった根拠は時刻（18:00 の 60 分の上限の後）と `/api/ps` と production の llm-calls の最後の行。再 review 1 件（memo の commit hash が判断役の rebase で古くなった — 判断役が `dbb46bc1` で直した）。optional（締切の後に起動すると 0 本で exit 0、同じ `--out` への再実行の追記、設定値を log と照合しない、`selected: null` の扱い）は採らない
- 残り: 次の一手（同じ prompt でもっと回す / 別の測り方 / replay なしでプロンプトを決める）は次の digest で聞く

## 2026-12-12 著者回答 (by: owner)

triage digest 2026-12-12 を推奨どおり承認: 方針 (A)。原因（引用の頼み方か、最初のブロックの形のエコーか）は問わず、自投稿の
publish の前に生成文から枠の行（`^<\/?untrusted_content_[0-9a-f]{16}>$`）を決定論で落とし、落とした件数を監査行に
理由コードで残す（テスト付き。「生成時でなく保存時に検証する」の設計則）。(B) プロンプトの句の変更、(C) replay の n の追加、
(D) withdrawn は採らない。題（プロンプト側で名指す）から方針が変わる。packet S69 は次の cycle で書く。

## 2026-12-16 検収 (by: judge)

S69（方針 (A): 自投稿の生成文から枠の行を決定論で落とす）を main に取り込んだ（`5b3fd7c1`..`33a8361c`、ff-only）。packet は [`docs/plans/rfc-0081-s69-strip-frame-lines.md`](../docs/plans/rfc-0081-s69-strip-frame-lines.md)。

- 中身: `core/llm/guard.py` に `strip_frame_lines`（行全体が `</?untrusted_content_<16 hex>>` の行だけを落とす。正規表現は `_NONCE_BYTES` から作る）と `record_frame_lines_stripped`（既存の `logs/injection-detect-*.jsonl` に `event: frame_lines_stripped`、surface、件数、`outcome` = `body_kept` / `empty_after_frame_strip` を 1 行。本文は書かない、0 件は書かない）。適用は `ContentManager.create_cooperation_post` の中で、in-session の重複判定と投稿数の加算より前。POST・novelty・episode・dedup はすべて落とした後の本文を見る。空になったら投稿しない。プロンプトと返信・コメントの経路は変えていない
- 検収: 判断役が main へ 2 回 rebase し、最終の先頭で full verify exit 0（6651 passed）。別 process の review は初回 correctness 1 件（in-session の重複判定が落とす前の本文を見ていた、枠だけの生成文で投稿数が上がる）で差し戻し 1 回、再 review は correctness 0 件
- 受け入れた残り: 落とす処理は `sanitize_output` の長さの切り詰め（`MAX_POST_LENGTH`）の後に走る。切り詰めが閉じ枠の行の途中に当たると切れ端が残る。切り詰めは共有の生成経路にあり、前に移すとコメント経路に及ぶので今回は入れない（生成文が上限を超えたときだけ起きる）
- 本 RFC の review-when（変更が main に入った）が成立したので done
