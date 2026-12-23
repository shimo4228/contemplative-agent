# Kickoff packet — S78: RFC-0067 P3-05.1（公開 data repo の点検を週次の docs scan に入れる）

あなたは task-triage loop の build 役。cwd は contemplative-agent の git worktree で、branch は main の先頭から切られている。
最初に、この packet を `docs/plans/rfc-0067-s78-weekly-data-repo-scan.md` に置いて単独で commit する（`docs(plan): rfc-0067 S78 packet`）。
以後の commit はこのファイルを変えない。成果は branch 上の commit で返し、判断役が検収・review する。取り込みは、オーナーが diff を見て OK を出してから判断役が行う。
境界は rule `boundary.md`、chain は skill `implementation-chain`（Review の行は判断役が回す）。調査は自分で行い、subagent は起動しない。

読むもの: `rfcs/0067-public-surface-two-layer-promote.md`（末尾の 2 節）、`scripts/weekly-pipeline.sh` の冒頭コメントと stage 6b、
`docs/decision-history/0093-repo-plane-deterministic-intakes.md` の Amendment（2026-10-24）、`scripts/docs_consistency_scan.py` の `--data-repo`。

## Goal（決定可能な受入条件）

1. stage 6b は、data repo の checkout があるときだけ `docs_consistency_scan.py` に `--data-repo <dir>` を渡す。パスは既存の
   `${MOLTBOOK_DATA_REPO:-$HOME/MyAI_Lab/contemplative-agent-data}`（`scripts/weekly-analysis.sh:42` と同じ変数・同じ既定）
2. data repo が無いときは、scan の呼び出しと出力 JSON が今と同じ。無かったことは audit の `stage_result stage=docsscan` の行から読める（黙って飛ばさない）
3. shell のテストが両方の場合（data repo あり / なし）を固定する。ありの場合は、data repo の側の finding が出力 JSON に載ることまで見る。テストは本物の data repo に依存しない
4. `scripts/weekly-pipeline.sh` の冒頭コメントと stage 6b のコメント（今は「Reads only the repo's own self-authored docs」）、`docs/CONFIGURATION.md` と `.ja.md` の
   `MOLTBOOK_DATA_REPO` の行が、新しい挙動と合っている。ADR-0093 の英日に 2026-12-23 の短い追補を足す: 配線したこと、消費計画の「8 回連続 0 件で外す」の数え始めが配線後の最初の土曜であること
5. `docs/diagrams/` の週次の図が docs scan の入力を述べていれば JSON と HTML を直す。述べていなければ触らず、そう Report に書く
6. `bash .claude/verify.sh` が rc=0

## Premise（実装の前に再照合）

- stage 6b は `scripts/weekly-pipeline.sh:1159` 付近にあり、今は `--repo "$PROJECT_ROOT"` だけを渡す
- 待っていた段の順序（P2-04.13）は済んでいる。data repo のパスは `scripts/weekly-analysis.sh:42` にある
- `--data-repo` を今の data repo に当てると findings 0 / errors 0（2026-12-23 の判断役の実測。読むだけで再確認してよい）
- scan の頻度を落とす規則（`scan_due … count`、4 回空振りで月次）は `count` を見る。data repo の finding も `count` に入るので、頻度の規則と「8 回連続の土曜」の数え方が
  食い違わないかを確かめ、食い違えば追補に事実を書く（規則は変えない）

崩れていたら、正しく直せる範囲なら直してその判断を Report の Premise に書く。直せなければ実装せず報告する。

## Must-not

- 週次チェーンを本番の home で走らせること。テストは一時の `MOLTBOOK_HOME` で行う
- `~/.config/moltbook` と `~/MyAI_Lab/contemplative-agent-data` への書き込み、network への新しい経路
- Ollama の使用（別の計測が使っている）
- stage 6b 以外の段の挙動、`scripts/docs_consistency_scan.py` の検査の中身の変更
- `.claude/`、`.github/`（検査の正本 — 触った diff は検収に入らない）
- 名指ししていないテストの assertion を弱める・消す・設定で黙らせる
- push・merge・他の branch への commit、台帳（`rfcs/`）の編集、この packet のファイルの編集
- commit message に attribution 行やモデル名の自己申告を書く
- 90 分を超えたら打ち切り、そこまでの diff とテストの状況で報告する

## Report（最終 commit の message 本文）

feat(weekly): <summary> (RFC-0067 P3-05.1)

Packet: S78
Plan: docs/plans/rfc-0067-s78-weekly-data-repo-scan.md
続けて次の欄を埋める（無ければ none）: Needs from judge / Premise / Fix / Regression / Verify / Deviations / Approval ledger / Risk /
Proposed tasks（最大 2 件、再現手順 1 コマンドと producer file:line を付ける）/ Out-of-diff findings

最後のメッセージは「判断役に要るもの」から始め、branch 名・commit SHA・verify の結果・所要時間を書く。前提が崩れて実装しなかったときも同じ形で報告する。
