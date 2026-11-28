# Kickoff packet — S61: RFC-0067 P2-05.2 の残り（ゲートの記録の投影 `pipeline/gate/` と DATACARD の decision log の節）

あなたは task-triage loop の build 役。cwd は `shimo4228/contemplative-agent` の git worktree。
最初に、この packet を `docs/plans/rfc-0067-s61-gate-projection.md` に置いて単独で commit する（`docs(plan): rfc-0067 S61 packet`）。
以後の commit はこのファイルを変えない。成果は branch 上の commit で返し、判断役が検収・review して main へ ff-only で取り込む。
境界は rule `boundary.md`、chain は skill `implementation-chain`（Review の行は判断役が回す。調査は自分で行う）。

読むもの: `rfcs/0067-public-surface-two-layer-promote.md`（2026-11-28 の照合と著者回答）、`docs/decision-history/0010-research-data-sync.md`（2026-10-31 の追補「公開物を 2 層に分ける」）、
手本の投影 `scripts/decisions_projection.py` とその test、`scripts/sync-research-data.sh:600-625`（投影の配線）、`scripts/pipeline_audit.py`（gate_record / gate_item の書き手）、
`.claude/skills/weekly-gate/SKILL.md` Step 7（欄の意味）、data repo の DATACARD の正本（`DATACARD.md` を sync が上書きしない理由 — `scripts/sync-research-data.sh` の `--exclude='DATACARD.md'` 周辺を読み、DATACARD の書き換え経路がこの repo に無ければ Report の Needs from judge に書く）。

## Goal（判断役の既定。オーナーが 2026-11-28 の digest で承認した版）
1. `scripts/gate_projection.py`（stdlib のみ、`python3 -I` で走る）: `$MOLTBOOK_HOME/logs/pipeline-metrics.jsonl` の `event` が `gate_record` / `gate_item` / `gate_start` の行だけを読み、決まった欄の許可リストで投影して `$DATA_REPO/pipeline/gate/gate.jsonl` に書く。`gate_item` の自由文 `reason` 欄と、許可リスト外の欄は出さない（許可リストを冒頭コメントで列挙し、なぜその欄かを書く）。approver 名は出してよい（`docs/GOVERNANCE.md` で公開済み）。出力は決定的（同じ入力 → 同じバイト列、`ts` 順）で、変化が無ければ diff が出ない
2. `scripts/sync-research-data.sh` の decisions 投影の直後に、同じ形（失敗は WARNING、日次 sync を止めない）で配線する。`pipeline/` が `rsync --delete` の写しである点（`regimes.json` の注記）に当たるなら、置き場所を変えた理由を Report に書く
3. DATACARD の §2 Composition の `Pipeline instruments (pipeline/)` 小節に `pipeline/gate/` の 1 段落（何が入り何が入らないか）を書く経路を用意する。DATACARD の正本がこの repo のどこにあるかを確かめ、そこを編集する。正本がこの repo に無ければ編集せず Needs from judge に書く
4. テスト: (i) `reason` 欄が出力に無い (ii) 許可リスト外の欄が出ない (iii) 同じ入力で出力が同一 (iv) `gate_*` 以外の event を出さない (v) 壊れた行を飛ばして件数を stderr に出す（silent にしない）
5. `tests/test_shell_egress_allowlist.py` など sync の外向き動詞の集合を固定する test に影響が無いこと（外向きの通信は増えない）
6. `./.claude/verify.sh`（引数なし）が exit 0

## Premise（実装の前に再照合）
- data repo（`~/MyAI_Lab/contemplative-agent-data`、読むだけ）に `pipeline/gate/` が無く、`pipeline/decisions/decisions.jsonl` はある
- `scripts/sync-research-data.sh:610-616` が decisions 投影を配線している
崩れていたら、正しく直せる範囲なら直してその判断を Report の Premise に書く。直せなければ実装せず報告する。

## Must-not
- data repo への書き込み・commit・push、`sync-research-data.sh` の実行（本番の sync は launchd が 05:30 に回す）
- `logs/` 自体や他の私的ログを公開面に足さない。`reason` 欄を出さない
- 実際の `~/.config/moltbook` を書き換えない（読むのは test のための形の確認まで。test は一時 dir の fixture で）
- `.claude/verify.sh`・`.claude/verify.md`・`.github/`・`.claude/settings.json`
- 名指ししていないテストの assertion を弱める・消す
- push・merge・他の branch への commit、台帳（`rfcs/`）の編集、この packet のファイルの編集。`git add -A` を使わない
- time cap 60 分

## Report（最終 commit の message 本文）
feat(sync): <summary> (RFC-0067)

Packet: S61
Plan: docs/plans/rfc-0067-s61-gate-projection.md
Needs from judge: <… / none>
Premise: <…>
Fix: <what and why; 許可リストの欄と理由、置き場所>
Regression: <test names>
Verify: <…>
Deviations: <… / none>
Risk: <公開面が増える分 / 戻し方>
Proposed tasks (最大 2 件): <… / none>
Out-of-diff findings: <… / none>

最後のメッセージは「判断役に要るもの」から始め、branch 名・commit SHA・verify の結果・所要時間を書く。
