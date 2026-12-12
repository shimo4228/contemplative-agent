---
id: T-REPLY-UNVERIFIED-EXIT-RETRIES
state: accepted
filed_by: weekly-2026-12-11-090005
producer: feed_manager.py:1064-1066
state_since: 2026-12-12
origin: gate
title: 返信の unverified 出口は再試行のまま残し、食い違うコメント 2 か所とテストをそろえる
review-when: (b) の build（コメント 2 か所とテスト 1 本）が main に取り込まれた
alignment: repair
admitted-by: shimo4228 2026-12-12
---

## タスク

返信の経路で検証に失敗した返信（`unverified`）の出口が、返信キーを重複防止の台帳（`ctx.commented_posts` と
`ctx.memory.record_commented`）に書かない。そのため次の cycle が同じコメントを未処理として集め直し、もう一度返信する。
2026-12-05〜11 の窓では、親 id 付きの `unverified` 12 件のうち 10 件で、同じ日に同じ `parent_comment_id` への
2 本目の返信が `published` で出ている。コード自身の意図は 2 か所で食い違っている。`:89-98` と `:1011` は「もう一度試すと
2 回投稿になる」（RFC-0075 S60 のレビュー C1 への裁定）と書く。`:700-702` は「unverified は何も記録しない — 再試行可能
のまま」（RFC-0038 が当時の挙動として残した）と書く。どちらを正にするかを決め、出口・コメント・テストをそろえる。
選択肢は 2 つ: (a) `parent_rejected` と同じように出口で返信キーを台帳に書く、(b) 再試行を残し、コメントを
feed 側（`feed_manager.py:1064-1066`）と同じ「再試行する」に書き換える。

producer: `src/contemplative_agent/adapters/moltbook/reply_handler.py:1010`

## 詳細

- 診断: `weekly-2026-12-11-findings.md` の F1.1。出典は同週の観察文書 Exceptions 1
- Source quote（自己書き込みログ、決定論。id・状態・digest のみ）: `skill-selection-2026-12-06.jsonl:53→66, 74→80`、
  `-12-07.jsonl:19→54, 73→77, 81→83`、`-12-08.jsonl:78→95`、`-12-10.jsonl:27→40`、
  `-12-11.jsonl:79→83, 86→101, 113→119`。どの組も前が `unverified`、後が `published` で、親 id が同じ。12-11 の 3 組は
  `reply_key_sha256` も session も同じで、間隔は 5 分 38 秒・23 分 26 秒・10 分 49 秒。2 本の前の selection 行の
  `output_sha256` も同じ
- 読み手（consumer）: `src/contemplative_agent/adapters/moltbook/reply_handler.py:680`（`_reply_dedup` は
  `commented_posts` と `has_commented_on` しか見ない）
- Moltbook は未検証の投稿を表示しない。そのため今は、同じコメントの下に見えない返信と見える返信が 1 本ずつある。
  未検証の本文は記録されないので、重複走査（intra-day 0）にも comment report にも出ない
- 共有状態: 返信キーは `reply:{post}:{comment}` の名前空間なので、(a) が feed のコメントを抑止することはない
  （`rfcs/0038-reply-parent-rejected-requeue.md:36-38`）
- 関連: RFC-0038（done）、RFC-0075 S60（done）、ADR-0106 D3、ADR-0075

## 2026-12-12 著者回答 (by: owner)

triage digest 2026-12-12 を推奨どおり承認: (b)。再試行を残し、`reply_handler.py:89-98` と `:1011` のコメントを feed 側
（`feed_manager.py:1064-1066`）と同じ「再試行する」に書き換え、見える返信が 1 本だけ届く今の挙動をテスト 1 本で固定する。
(a)（出口で返信キーを台帳に書く）は採らない。state: draft → accepted。build packet は次の cycle で書く。
