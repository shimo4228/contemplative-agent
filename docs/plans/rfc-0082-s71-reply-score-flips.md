# Kickoff packet — S71: RFC-0082（測定: 返信候補の score4 の判定が session をまたいで反転した id の数と反転幅）

あなたは task-triage loop の build 役（measurement）。cwd は `contemplative-agent` の git worktree で、branch は `origin/main` の先頭から切られている。
最初に、この packet を `docs/plans/rfc-0082-s71-reply-score-flips.md` に置いて単独で commit する（`docs(plan): rfc-0082 S71 packet`）。
以後の commit はこのファイルを変えない。成果は branch 上の commit で返し、判断役が検収・review して main へ ff-only で取り込む。
境界は rule `boundary.md`、chain は skill `implementation-chain`（種別は measurement。Review の行は判断役が回す。background の subagent は Agent tool を持たないので、調査は researcher を起動せず自分で検索する）。
書いてよいのは読みメモ 1 ファイル `docs/evidence/rfc-0082/reply-score-flips-2026-12-16.md` と分析スクリプト 1 本 `scripts/rfc0082_reply_score_flips.py`（stdlib only、`python3 -I` で起動、read-only、冒頭コメントに入力・出力・数え方）だけ。判定はしない — 保存先の設計を決めるのは判断役とオーナー。

読むもの: `rfcs/0082-reply-score-reading-session-only.md`（とくに 2026-12-12 著者回答）、`src/contemplative_agent/adapters/moltbook/reply_handler.py:325-340`（session だけの memo）・`:485-500`（鍵の作り方）、`reply-order-*.jsonl` と `relevance-*.jsonl` の書き手（`reply_handler.py` と `relevance_gate.py` を読んで行の鍵を確かめる）、`rfcs/0046-relevance-gate-score4-logprobs-shadow.md`（feed 側で同じ問題を cache で直した経緯）

## Goal（決定可能な受入条件）
1. 窓は S60 の最初の定時 session（`2026-11-28T03:12:50Z`、`docs/evidence` の R36 確定）から、読む時点で最後に閉じた log の日まで。入力は `~/.config/moltbook/logs/reply-order-*.jsonl` と `~/.config/moltbook/logs/relevance-*.jsonl` の `source: reply` の行だけ（自己書き込みの計器ログ、id・digest・score だけを使う）
2. 返信候補を「返信キー（またはそれに相当する target id）× 読んだ本文の digest」で束ね、2 つ以上の session で読まれた束について数える: (a) 束の数（session をまたいで読まれた候補の数）(b) そのうち、閾値（本番の `relevance_threshold_score4` の値を設定から読み、メモに書く）の上下で判定が入れ替わった束の数と割合 (c) 反転幅（同じ束の P(top) の最大 − 最小）の分布（件数と四分位、5 帯の件数）(d) 判定の入れ替わりが返信の行き先を変えた件数（例: 一度通って `not_reached_*` → 後で `below_threshold`、またはその逆）。session の境は行の session id（無ければ定時の時刻）で決め、決め方をメモに書く
3. 数え方の前提のずれ（同じ本文で digest が違う、鍵が欠けた行、同じ session 内の再読）は件数として別に出し、どう扱ったかを書く。RFC の実例（`5f70fc0a`: `reply-order-2026-12-03.jsonl:1153` 0.385 → `:3977` 0.077）がスクリプトの出力に現れることを確かめてメモに書く
4. メモは数と引用だけ（判定の文なし）。表と、スクリプトの実行コマンド、入力ファイルの範囲と行数、実行日時を書く
5. `.claude/verify.sh` が exit 0（スクリプトが lint / type check を通る）

## Premise（実装の前に再照合）
- `reply_handler.py:334` の memo は session の間だけで、永続化されない
- `relevance-*.jsonl` に `source: reply` の行があり、P(top)（`decision_p_top` 相当）と鍵（target id、本文の digest）を持つ
- 窓には `not_reached_session_quota` / `not_reached_comment_limit` の行が多数ある（RFC は 21,370 / 7,141 と書く）
崩れていたら、正しく直せる範囲なら直してその判断を Report の Premise に書く。直せなければ実装せず報告する。

## Must-not
- `src/`・`config/`・`rfcs/` の変更（スクリプトのテストを `tests/` に足すのはよい）
- `content_b64` / `reply_body_b64` など本文の b64 を decode する。`~/.config/moltbook/logs/episodes/` の下と `agent-launchd.log` を読む
- 本番の `~/.config/moltbook` へ書く。Ollama を使う（再採点はしない — 記録された読みだけを使う）
- `.claude/verify.sh`・`.claude/verify.md`・`.github/`・`.claude/settings.json`（検査の正本 — 触った diff は検収に入らない）
- 名指ししていないテストの assertion を弱める・消す・設定で黙らせる
- push・merge・他の branch への commit、この packet のファイルの編集
- 自分が書く commit message に attribution 行（`Co-Authored-By:`・`Generated with …` の類）を書く
- 60 分を超えたら打ち切り、そこまでの読みで報告する

## Report（最終 commit の message 本文 — session が閉じても残る証拠）
docs(evidence): RFC-0082 S71 — cross-session score4 flips among reply candidates in the S60 window

Packet: S71
Plan: docs/plans/rfc-0082-s71-reply-score-flips.md
Needs from judge: <判断役かオーナーの決定・承認が要るもの / none>
Premise: <file:line 再照合の結果、反証があればそれと判断>
Fix: <読みの方法、束ね方、session の境の決め方>
Regression: <スクリプトのテストがあれば名前 / none>
Verify: <command exit / test counts>
Deviations: <packet から外れた点の名指しと理由 / none>
Approval ledger: none
Risk: <とったリスク / 戻し方>
Proposed tasks (最大 2 件): <各件: 何が壊れているか / 再現手順 / 決定可能な受入条件 / producer file:line — 無ければ none>
Out-of-diff findings: <severity + 1 行ずつ、HIGH は producer 付き / none>

最後のメッセージは「判断役に要るもの」から始め、branch 名・commit SHA・verify の結果・主要な数（(a)〜(d)）・所要時間を書く。前提が崩れて読めなかったときも同じ形で報告する。
