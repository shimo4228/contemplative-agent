# Kickoff packet — S76: RFC-0071（P1-04.13 — 抽出前の novelty gate が後段と重なっているかを 1 回測る）

あなたは task-triage loop の build 役。cwd は contemplative-agent の git worktree で、branch は main の先頭から切られている。
最初に、この packet を `docs/plans/rfc-0071-s76-novelty-gate-redundancy.md` に置いて単独で commit する（`docs(plan): RFC-0071 S76 packet`）。
以後の commit はこのファイルを変えない。成果は branch 上の commit で返し、判断役が検収・review して main へ ff-only で取り込む。
境界は rule `boundary.md`、chain は skill `implementation-chain`（Review の行は判断役が回す。background の subagent は Agent tool を持たないので、調査は自分で検索する）。
これは measurement。書いてよいのは分析スクリプト 1 本、読みメモ 1 ファイル（と集計 JSON）、この packet だけ。判定はしない — 判断役がする。

読むもの: `rfcs/0071-mac-lab-readings-calibration.md`、`docs/plans/roadmap-2026-10/ROADMAP.md` の P1-04.13 の節、`docs/decision-history/0111*.md`、`src/contemplative_agent/core/insight.py`・`insight_novelty.py`・`insight_stages.py`、`scripts/novelty_replay_ab.py`（replay の流儀）、skill `measurement-discipline`・`read-only-instruments`・`apple-silicon-local-llm-serving`

## 問いと、オーナーが承認した測り方（2026-12-19）
抽出前の novelty gate は候補の 85〜99% を止めている。後段にも重複を見る段があるので、前段は余分なのか、新しいものまで落としているのか。
- 標本: 2026-12-18 の run で gate が covered とした 157 群から無作為に 30 群（seed 20261219、抽出の前に id の一覧を固定する）
- arm と本番の差は 1 つ: gate を飛ばす。それ以外（store、プロンプト、温度、num_predict、段の順序）は 12-18 の本番の run と同じにする
- 読み: 後段も通った候補が 2 件以下なら「重なっている」、3 件以上ならオーナーがその候補を読んで新しいかを判断する。**この分岐は判断役が当てる。あなたは数と候補を返す**

## Goal（決定可能な受入条件）
1. 30 群の 1 群ごとに、naming の判定（new / revise / reconfirm / abstain など）、duplicate judge の判定、最後に staging へ届くか、止まった段と理由コードがある
2. 集計は次の 3 つを別々に出す: 新しい skill として届く数 / 既存 skill の改訂として届く数 / 届かない数。「通った」をどちらで数えても分岐が変わらないかを 1 行で書く
3. 前段が節約している計算量の見積もり: 1 群あたりの後段の呼び出し数と秒、157 群に掛けた時間
4. 再現の正しさ: 12-18 の本番で gate を通った群から 3 群を同じ経路に流し、本番の記録（`logs/insight-stages.jsonl`）と判定が一致するかを先に確かめる。合わなければ原因を調べ、直せなければ 30 群に進まず報告する
5. memo は `docs/evidence/rfc-0071/novelty-gate-redundancy-2026-12-19.md`（数と判定だけ。pattern や候補の本文は載せない）。届いた候補の全文と 1 群ごとの行データは、main の checkout の `~/MyAI_Lab/contemplative-agent/.notes/rfc-0071-s76/` に絶対パスで書く（worktree の中に置くと消える）。evidence の索引を作り直す
6. `./.claude/verify.sh`（引数なし）が exit 0（測定が終わってから回す）

## Premise（測る前に再照合）
- `logs/insight-novelty.jsonl` の 12-18 の `novelty_judge` 行は群 165・covered 157
- 群の中身（pattern の全部）が記録から戻せるか、knowledge store から作り直す必要があるかは未確認。作り直すなら、その run の時点より後の pattern を除き、群の数と記録の一致を示す
- skill store は 12-19 の朝に 5 本の採用と 5 本の archive で変わった。12-18 の時点の store（snapshot か audit から復元した一時コピー）を使う
崩れていたら、正しく直せる範囲なら直してその判断を Report の Premise に書く。測定の意味が変わるなら測らず報告する。

## Must-not
- `src/`・`config/`・`tests/` の変更。staging・台帳・本番のログへの書き込み（`MOLTBOOK_HOME` は scratch の一時コピーに向ける。コピーに episode log は入れない）
- 定時 session と重ねる: JST 18:00 と 0:00 の session の前後（17:40〜19:15、23:40〜1:15）は Ollama を呼ばない。時間が来たら群の境目で止め、行データから再開する。始める前に `date` と `ollama ps` を見る。gemma 以外の生成モデルを載せない
- Ollama の再起動や設定の変更、自分が起こしていない process の停止
- `.claude/verify.sh`・`.claude/verify.md`・`.github/`・`.claude/settings.json`（検査の正本 — 触った diff は検収に入らない）
- 名指ししていないテストの assertion を弱める・消す・設定で黙らせる
- push・merge・他の branch への commit、台帳（`rfcs/`）の編集、この packet のファイルの編集。`git add -A` を使わない
- `~/.config/moltbook/logs/episodes/` の下と `agent-launchd.log` を読む。`~/.config/moltbook` の下に書く（読むのは可）
- 自分が書く commit message に attribution 行（`Co-Authored-By:`・`Generated with …` の類）やモデル名を書く
- 生成の合計が 3 時間を超えたら打ち切り、測れた群までで報告する

## Report（最終 commit の message 本文 — session が閉じても残る証拠）
docs(evidence): <summary> (RFC-0071)

Packet: S76
Plan: docs/plans/rfc-0071-s76-novelty-gate-redundancy.md
Needs from judge: <判断役かオーナーの決定・承認が要るもの / none>
Premise: <file:line 再照合の結果、反証があればそれと判断>
Reading: <3 つの数、一致の確認、節約の見積もり>
Fix: none（measurement）
Verify: <command exit / test counts>
Deviations: <packet から外れた点の名指しと理由 / none>
Risk: <とったリスク / 戻し方>
Proposed tasks (最大 2 件): <各件: 何が壊れているか / 再現手順（branch の tip で走る 1 コマンド）/ 決定可能な受入条件 / producer file:line — 無ければ none>
Out-of-diff findings: <severity + 1 行ずつ、HIGH は producer 付き / none>

最後のメッセージは「判断役に要るもの」から始め、branch 名・commit SHA・verify の結果・所要時間を書く。前提が崩れて実装しなかったときも同じ形で報告する。
