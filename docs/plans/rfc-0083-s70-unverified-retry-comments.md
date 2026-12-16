# Kickoff packet — S70: RFC-0083（返信の unverified 出口は再試行のまま、食い違うコメント 2 か所をそろえてテストで固定する）

あなたは task-triage loop の build 役。cwd は `contemplative-agent` の git worktree で、branch は `origin/main` の先頭から切られている。
最初に、この packet を `docs/plans/rfc-0083-s70-unverified-retry-comments.md` に置いて単独で commit する（`docs(plan): rfc-0083 S70 packet`）。
以後の commit はこのファイルを変えない。成果は branch 上の commit で返し、判断役が検収・review して main へ ff-only で取り込む。
境界は rule `boundary.md`、chain は skill `implementation-chain`（種別は fix — 挙動は変えず、コメントとテスト。Review の行は判断役が回す。background の subagent は Agent tool を持たないので、調査は researcher を起動せず自分で検索する）。

読むもの: `rfcs/0083-reply-unverified-exit-retries.md`（とくに 2026-12-12 著者回答）、`src/contemplative_agent/adapters/moltbook/reply_handler.py:85-100`・`:675-705`・`:1000-1015`、`src/contemplative_agent/adapters/moltbook/feed_manager.py:1060-1068`（feed 側の言い方の前例）、`rfcs/0038-reply-parent-rejected-requeue.md`、`docs/plans/rfc-0075-s60-session-allocation.md`（S60 のレビュー C1 の裁定）、CLAUDE.md の開発原則（テストの規約）

オーナーが 2026-12-12 に決めた方針 (b): 再試行を残す。`unverified` の出口は返信キーを重複防止の台帳に書かないまま。コメントを feed 側（`feed_manager.py:1064-1066`「same-session retry を妨げない」）と同じ「再試行する（未検証の返信は見えないので、見える返信を 1 本届けるために次の cycle がもう一度返信する）」に書き換え、その挙動をテスト 1 本で固定する。(a)（出口で台帳に書く）は採らない。

## Goal（決定可能な受入条件）
1. `reply_handler.py` の `:89-98`（`_REPLY_DECLINED` / `_REPLY_RETRYABLE` の説明）と `:1011`（「another try would post it twice」）のコメントが、`unverified` について `:700-702` と同じ向き（再試行可能、見えない 1 本目と見える 2 本目が残ることは知った上で）を言う。3 か所が互いに矛盾しない。どの理由で再試行を残すか（未検証の投稿は Moltbook で表示されない、RFC-0083 の方針 (b)）を 1 句で書く
2. 実行コードの挙動は変えない（`git diff` の `src/` 部分はコメント行だけ。もし `_REPLY_DECLINED` という戻り値の名前・分類が (b) と矛盾して直さないとテストが書けないと判断したら、実装せず Needs from judge に書く）
3. テスト 1 本（既存のテストファイルに足すのがよい — `tests/test_session_quota.py` か返信経路のテスト）: 返信が `unverified` に落ちた後、同じ返信キーが `ctx.commented_posts` にも `memory.has_commented_on` にも記録されず、次の cycle の `_reply_dedup` を通る（= 再試行の候補に残る）ことを assert する。あわせて `published` の後は記録されることを同じテストか隣で assert し、対比で意味を固定する。assert は文言でなく構造（集合の中身・返り値の分類・outcome 行）に。LLM の差し替えは `ChaosBackend` か requests 層で
4. `.claude/verify.sh` が exit 0

## Premise（実装の前に再照合）
- `reply_handler.py:1010-1012` の `unverified` 出口は `_REPLY_DECLINED` を返し、台帳に書かない
- `:89-98` と `:1011` は「再試行すると 2 回投稿になる」、`:700-702` は「unverified は何も記録しない — 再試行可能のまま」と言っている
- `_reply_dedup`（`:680` 付近）は `commented_posts` と `has_commented_on` だけを見る
崩れていたら、正しく直せる範囲なら直してその判断を Report の Premise に書く。直せなければ実装せず報告する。

## Must-not
- `src/` の実行コードの変更（コメント行だけ）、`config/` の変更
- 本番の `~/.config/moltbook` へ書く、Ollama を使う、`~/.config/moltbook/logs/episodes/` と `agent-launchd.log` を読む
- `.claude/verify.sh`・`.claude/verify.md`・`.github/`・`.claude/settings.json`（検査の正本 — 触った diff は検収に入らない）
- 名指ししていないテストの assertion を弱める・消す・設定で黙らせる
- push・merge・他の branch への commit、台帳（`rfcs/`）の編集、この packet のファイルの編集
- 自分が書く commit message に attribution 行（`Co-Authored-By:`・`Generated with …` の類）を書く
- 45 分を超えたら打ち切り、そこまでの diff とテストの状況で報告する

## Report（最終 commit の message 本文 — session が閉じても残る証拠）
fix(engagement): unverified reply stays retryable — comments agree with the exit, a test pins it (RFC-0083)

Packet: S70
Plan: docs/plans/rfc-0083-s70-unverified-retry-comments.md
Needs from judge: <判断役かオーナーの決定・承認が要るもの / none>
Premise: <file:line 再照合の結果、反証があればそれと判断>
Fix: <what and why>
Regression: <test names、RED→GREEN の確認方法（挙動を変えないので、テストが今の挙動で GREEN になることと、(a) を仮に入れると RED になることを手で確かめて書く）>
Verify: <command exit / test counts>
Deviations: <packet から外れた点の名指しと理由 / none>
Approval ledger: none
Risk: <とったリスク / 戻し方>
Proposed tasks (最大 2 件): <各件: 何が壊れているか / 再現手順 / 決定可能な受入条件 / producer file:line — 無ければ none>
Out-of-diff findings: <severity + 1 行ずつ、HIGH は producer 付き / none>

最後のメッセージは「判断役に要るもの」から始め、branch 名・commit SHA・verify の結果・所要時間を書く。前提が崩れて実装しなかったときも同じ形で報告する。
