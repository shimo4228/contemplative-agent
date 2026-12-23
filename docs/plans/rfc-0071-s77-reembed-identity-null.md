# Kickoff packet — S77: RFC-0071 P3-02.3 / P3-04.9（記憶全件の再埋め込みと、identity の null pair）

あなたは task-triage loop の build 役。cwd は contemplative-agent の git worktree で、branch は main の先頭から切られている。
最初に、この packet を `docs/plans/rfc-0071-s77-reembed-identity-null.md` に置いて単独で commit する（`docs(plan): rfc-0071 S77 packet`）。
以後の commit はこのファイルを変えない。成果は branch 上の commit で返し、判断役が検収・review して main へ ff-only で取り込む。
境界は rule `boundary.md`、chain は skill `implementation-chain`（Review の行は判断役が回す）。調査は自分で行い、subagent は起動しない。
これは計測の packet。判定はしない。数字と、数字の読み方の限界だけを書く。閾値は 1 つも決めない。

読むもの: `rfcs/0071-mac-lab-readings-calibration.md`（末尾の 2 節）、`docs/evidence/regimes/README.md`、`docs/evidence/identity-drift/README.md`、
`scripts/knowledge_longitudinal_reading.py` と `scripts/identity_drift_retro.py` の冒頭コメント、公開 data repo の `DATACARD.md` の「Reconstructing embeddings」。

## Goal（決定可能な受入条件）

1. P3-02.3: 公開 data repo（`~/MyAI_Lab/contemplative-agent-data`、読むだけ）の `knowledge.json` を全件、今の Ollama と nomic-embed-text で埋め込み直し、
   `scripts/knowledge_longitudinal_reading.py --embeddings` を as-of 2026-07-02 / 2026-08-15 / 2026-10-23 で回す。`docs/evidence/regimes/t-p3-reading.{json,md}` と
   `t-p3-size.svg` を生成し直し、3 時点とも pairwise cosine が数値で埋まる。README の「Not reproduced here」の段落を、結果と、旧い記録 0.55 → 0.58 との差に書き換える。
   行数・入れ替わり率が前回の読みから動いたら、その差も書く。data repo の commit hash、Ollama の版、モデルの digest を記録する
2. P3-04.9: 本番 home のコピーの上で `distill-identity` を 3 回、毎回同じ初期状態から行い、`--null-runs` の対ごとの表と、`--templates-dir` の 11 テンプレートとの表を
   `docs/evidence/identity-drift/README.md` に足す。長さの比も載せる
3. 同じ README の採用済みの版の表の cosine 列を `--embed` で埋める（手順は README の「Left for the owner's machine」1）。null pair と並べて読むために要る
4. 済んだ手順を「残り」として書いたままにしない（README 2 本の該当箇所を結果に合わせる）
5. `bash .claude/verify.sh` が rc=0
6. 本番が変わっていない: 開始前と終了後に `~/.config/moltbook/identity.md` の sha256、`.staged/` の一覧、`logs/audit.jsonl` の行数を記録し、同じであることを Report に書く
   （定時 session が間に走って audit が増えた場合は、増えた行の command 名で `distill-identity` が無いことを示す）

## Premise（実装の前に再照合）

- `knowledge.json` は約 20,336 行。行の順に並べた float 配列を `.npy` で渡す（`docs/evidence/regimes/README.md` の手順 1）
- `distill-identity` は `MOLTBOOK_HOME` の指す home だけを読み書きする。non-TTY では `--stage` を使い、staged の本文はコピー側の `.staged/` に出る
  （`src/contemplative_agent/cli/memory_cmds.py:169`、保留があると断る `:176`）。コピーで回す前に、書き込み先がすべてコピー側になることを code で確かめる
- 旧い 0.55 → 0.58 の定義は残っていない（README）。値が違っても、定義の差と版の差を切り分けられないなら、そう書く

崩れていたら、正しく直せる範囲なら直してその判断を Report の Premise に書く。直せなければ計測せず報告する。

## 実行の制約（この機械は 16 GB 1 台で、本番と共有）

- Ollama を使ってよいのは今日 JST 22:45 まで。各段の前に `date`、`ollama ps`、`pgrep -f 'bin/contemplative-agent( [^ ]+)* run( |$)'` を見て、定時 session が動いていれば待つ
- モデルは 1 つずつ。先に nomic-embed-text の埋め込みを全部済ませ、降ろしてから（`ollama stop nomic-embed-text`）gemma の 3 回に進む。identity の表に要る少量の埋め込みはその後
- 22:45 に間に合わなければ、そこまでの結果を commit し、残りの手順と所要時間の見積もりを報告して終える
- 10 分を超えるコマンドは background で走らせる。Ollama の service 自体（起動・停止・設定・版）は変えない
- home のコピーは自分の一時ディレクトリに作り、`distill-identity` が読むものだけを名指しで写す（`knowledge.json`、`identity.md`、`constitution/`、`skills/`、`rules/`、`views/`、
  埋め込みの sqlite など、code で確かめた分）。`credentials.json` と `logs/` は写さない。終わったら自分が作ったコピーを消す
- 埋め込みの `.npy` と 3 回分の identity の本文は `~/MyAI_Lab/contemplative-agent/.notes/rfc-0071-s77/`（作成済み、git の外）に絶対パスで置く。worktree の中に置くと worktree と一緒に消える

## Must-not

- `~/.config/moltbook` への書き込み、本番 home での `distill-identity`、data repo への書き込み
- エピソードログと launchd の agent ログを開くこと（repo の CLAUDE.md「エピソードログ直読み禁止」）
- 閾値・合否・「固着している / いない」の判定を書くこと
- identity の本文を公開ファイルに貼ること（表の数字と sha256 の先頭 12 桁だけ）。公開ファイルに `.notes/` や機械固有の絶対パスを書くこと
- `src/`、`config/`、`scripts/weekly-*` の変更。計測の script に不具合があれば最小の修理をし、Deviations に書く
- `.claude/`、`.github/`（検査の正本 — 触った diff は検収に入らない）
- 名指ししていないテストの assertion を弱める・消す・設定で黙らせる
- push・merge・他の branch への commit、台帳（`rfcs/`）の編集、この packet のファイルの編集
- commit message に attribution 行やモデル名の自己申告を書く

## Report（最終 commit の message 本文）

docs(evidence): <summary> (RFC-0071 P3-02.3, P3-04.9)

Packet: S77
Plan: docs/plans/rfc-0071-s77-reembed-identity-null.md
続けて次の欄を埋める（無ければ none）: Needs from judge / Premise / Fix / Regression / Verify / Deviations / Approval ledger / Risk /
Proposed tasks（最大 2 件、再現手順 1 コマンドと producer file:line を付ける）/ Out-of-diff findings

最後のメッセージは「判断役に要るもの」から始め、branch 名・commit SHA・verify の結果・所要時間・主な数字を書く。前提が崩れて計測しなかったときも同じ形で報告する。
