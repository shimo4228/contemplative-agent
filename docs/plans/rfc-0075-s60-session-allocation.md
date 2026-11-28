# Kickoff packet — S60: RFC-0075 部品 3（セッションへの配分）+ 11-21 の検収が残した設計の選択 3 つ

あなたは task-triage loop の build 役。cwd は `shimo4228/contemplative-agent` の git worktree。
最初に、この packet を `docs/plans/rfc-0075-s60-session-allocation.md` に置いて単独で commit する（`docs(plan): rfc-0075 S60 packet`）。
以後の commit はこのファイルを変えない。成果は branch 上の commit で返し、判断役が検収・review して main へ ff-only で取り込む。
境界は rule `boundary.md`、chain は skill `implementation-chain`（Review の行は判断役が回す。background の subagent は Agent tool を持たないので、調査は自分で行う）。

読むもの: `rfcs/0075-comment-quality-under-fifty.md`（2026-11-25 と 2026-11-28 の著者回答が範囲を決めている: 部品 3 と設計の選択 3 つだけ。部品 4（間隔）・部品 5（返信と新規の配分）は入れない）、
S54 / S57 の形（`docs/plans/rfc-0075-s54-feed-best-first.md`、`docs/plans/rfc-0075-s57-reply-selection.md`、`src/contemplative_agent/adapters/moltbook/feed_order.py`、`reply_order.py`、`reply_handler.py`、`feed_manager.py`）、
`src/contemplative_agent/core/scheduler.py`（`comments_per_day`、`_comments_today`、`:167` の残り件数）、`src/contemplative_agent/adapters/moltbook/agent.py:900-925`（session 内の順: replies → feed → post_pipeline）、
`src/contemplative_agent/core/report.py:150`、CLAUDE.md の開発原則（Observability by default / テストの規約）、skill `replayable-audit-logs`（repo の `.claude/skills/`）、
関連度の判定を持つ判断の経緯（`grep -ln "relevance_score4" docs/decision-history/*.md`）、`docs/research/LOG.md`（2026-11-21 の行が書式の手本）、`docs/evidence/regimes/regimes.json` と README。

Effort: high — 本番の発話経路で、1 回の session が何件話すかを変える

## Goal（決定可能な受入条件 — 判断役の既定。オーナーが 2026-11-28 の digest で承認した版）
1. 部品 3: 1 日の目安を定数 1 つ（`DAILY_ENGAGEMENT_TARGET = 50`、名前と理由 — Moltbook が文面で示す 1 日 50 件 — をコメントで書く）に置く。数えるのは新規コメントと返信の合計で、その日（scheduler が `_comments_today` を数えるのと同じ日の境目）に既に出した件数を引く。1 回の目安 = ceil((目安 − 既発) ÷ その日の残りの定時回数)。定時回数は JST 0 / 6 / 12 / 18 の 4 回（定数か既存の schedule 設定から引く。引いた場所を Report に書く）で、今の session を含めて数える。目安が 0 以下なら 0
2. session の中で、返信 → フィードの今の順のまま 1 回の目安を消費する（部品 5 の配分は決めない）。目安に当たった後の候補は話さず、既存の監査ログ（`reply-order-*.jsonl` / `feed-order-*.jsonl`）に新しい理由コード `not_reached_session_quota` で書く（両方の閉じた集合に足し、`scripts/_census_registry.py` / census テストに影響があれば直す）。scheduler の 1 日の上限（本番 300）と閾値はそのまま
3. 設計の選択 (1): 公開が一時的に失敗した `declined_downstream` の返信候補を既読（`commented_posts` / `record_commented`）にせず、次の cycle の候補に残す。恒久的な失敗（`parent_rejected`）は今どおり退役する
4. 設計の選択 (2): 通知の経路と自分の投稿のコメントを見る経路で reply key を 1 つにそろえ（どちらもコメント id で `reply:{post_id}:{comment_id}`）、同じコメントに 2 回返せない。既存の記録（通知 id で書かれた key）を読むときの互換は、既読の判定で両方を引けば足りる（移行 script は作らない）
5. 設計の選択 (3): `src/contemplative_agent/core/report.py:150` の注記を事実に合わせ、返信の episode にも P(top) を載せる（comment report の出力が変わる。変わった行を test で固定する）
6. テスト（`ChaosBackend` か requests 層の差し替え）: (i) 既発 40・残り 2 回なら 1 回の目安が 5 で、6 件目以降が `not_reached_session_quota` (ii) 既発 ≥ 50 なら 0 件 (iii) 返信で目安を使い切るとフィードは話さない (iv) `declined_downstream` の候補が次の cycle に残る (v) 通知の経路と直接の経路で同じコメントが来ても 1 回しか返さない (vi) 返信の episode に P(top) が入る
7. 関連度の判定を持つ判断の経緯に日付つきの注記 1〜2 文、session の段構成を書いている冒頭コメントがあれば同じ変更で更新。`python3 scripts/adr_index.py` の生成物を同じ commit に
8. 研究データの境目: `docs/research/LOG.md` に 1 行と `docs/evidence/regimes/regimes.json` に境目 1 つ（S57 と同じく日付は placeholder、placeholder にしたことを Report に書く）
9. `./.claude/verify.sh`（引数なし）が exit 0

## Premise（実装の前に再照合）
- `scheduler.py:167` が `comments_per_day - _comments_today` を返し、本番の上限が 300
- `reply_handler.py:614` の reply key が `reply:{post_id}:{comment_id}` で、通知の経路が通知の id を `comment_id` に渡しうる（11-21 の検収の所見）
- `report.py:150` に "replies are notification-driven, not scored" がある
崩れていたら、正しく直せる範囲なら直してその判断を Report の Premise に書く。直せなければ実装せず報告する。

## Must-not
- 閾値の値（`config/domain.json`）、scheduler の 1 日の上限、プロンプト（`config/prompts/`）、部品 4・5 を変えない・入れない
- 内部の `generate` を patch しない。runtime の依存を足さない
- 実際の `~/.config/moltbook` に触れない・agent を走らせない・Ollama を使わない
- `.claude/verify.sh`・`.claude/verify.md`・`.github/`・`.claude/settings.json`（検査の正本 — 触った diff は検収に入らない）
- 名指ししていないテストの assertion を弱める・消す・設定で黙らせる
- push・merge・他の branch への commit、台帳（`rfcs/`）の編集、この packet のファイルの編集。`git add -A` を使わない
- time cap 90 分。超えたら打ち切り、そこまでの diff とテストの状況で報告する

## Report（最終 commit の message 本文）
feat(engagement): <summary> (RFC-0075)

Packet: S60
Plan: docs/plans/rfc-0075-s60-session-allocation.md
Needs from judge: <… / none>
Premise: <file:line 再照合の結果>
Fix: <what and why; 定時回数をどこから引いたか、日の境目、key の互換の取り方>
Regression: <test names>
Verify: <command exit / test counts>
Deviations: <… / none>
Risk: <とったリスク / 戻し方>
Proposed tasks (最大 2 件): <… / none>
Out-of-diff findings: <… / none>

最後のメッセージは「判断役に要るもの」から始め、branch 名・commit SHA・verify の結果・所要時間を書く。
