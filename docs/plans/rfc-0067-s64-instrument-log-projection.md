# Kickoff packet — S64: RFC-0067（P2-05.3 のうち shadow 憲法と skill selection の 2 本の本文抜き投影）

あなたは task-triage loop の build 役。cwd は `contemplative-agent` の git worktree で、branch は main の先頭から切られている。
最初に、この packet を `docs/plans/rfc-0067-s64-instrument-log-projection.md` に置いて単独で commit する（`docs(plan): rfc-0067 S64 packet`）。
以後の commit はこのファイルを変えない。成果は branch 上の commit で返し、判断役が検収・review して main へ ff-only で取り込む。
境界は rule `boundary.md`、chain は skill `implementation-chain`（Review の行は判断役が回す。background の subagent は Agent tool を持たないので、調査は researcher を起動せず自分で検索する）。

この変更は、main に入った翌朝の無人 sync から公開データ repo（`contemplative-agent-data`）に新しいファイルを出す。公開は取り消せないので、下の許可列の外の欄を 1 つも出さないことが最優先。

読むもの: `rfcs/0067-public-surface-two-layer-promote.md`（特に 2026-12-09 の著者回答）、`docs/plans/roadmap-2026-10/ROADMAP.md` の `##### P2-05.3`（何を・完了条件・消費計画）、先例の `scripts/gate_projection.py` と `tests/test_gate_projection.py`、`scripts/decisions_projection.py`、`scripts/sync-research-data.sh` の 610〜630 行（投影段の置き方）、`docs/decision-history/0010-*.md`（公開の 2 層と除外表）、`docs/evidence/regimes/datacard-patch.md`（DATACARD に貼る文の生成元）、ログを書く側のコード（shadow 憲法: `constitution-shadow.jsonl` を書く `src/` の関数、skill selection: `skill-selection-*.jsonl` を書く `src/contemplative_agent/core/skill_selection.py` 周辺 — LSP の `workspaceSymbol` で探す）。

## Goal（決定可能な受入条件）

範囲は P2-05.3 のうち 2 本だけ。`relevance-*` と `comment-outcomes` の投影は入れない（別の packet）。形はロードマップの P2-05.3 に従う（2026-12-09 にオーナーが選んだ — 判断役の当初の既定の「skill selection を行ごとに出す」は採らない）。

1. **shadow 憲法の投影**: `logs/constitution-shadow.jsonl` の行ごとに、次の欄だけを出す — `ts`、`verdict`、`cosine_vs_current`、`overlap_vs_paper_view`、`current_sha256`（sha）、`constitution_files`（sections）。欄が無い行は null、JSON の scalar でない値は null（`constitution_files` だけは文字列の配列を許し、各要素がファイル名の形 — パス区切りを含まない — でなければその要素を落とす）。`prompt_*`・`output_*`・`thinking_*`（b64・sha256・bytes・truncated のすべて）、`pattern_ids`、`paper_view_pattern_ids`、`epistemic_counts` は出さない。
2. **skill selection の週次集計**: `logs/skill-selection-*.jsonl` の選択の行（`kind` が `selection` の行と、`kind` を持たない旧形式の行。`kind: publish` の行は数えない）を週ごとに集計し、1 週 1 行で出す — 週の識別（週の終わりの日付。週の切り方は週次チェーンと同じ金曜締めか ISO 週かを先例から選び、理由を Report に書く）、選択の行数、選ばれた回数の上位 10 件（skill 名と回数）、その週のカタログにあって 1 度も選ばれなかった skill の数、カタログの件数。skill 名は、その行の `catalog_names` に含まれる名前だけを数える（カタログに無い名前は数えず、件数だけを `unknown_selected` として出す）。`rejected_names`・`catalog_names` の一覧そのもの・`comment_id`・`session_id`・`prompt_*`・`output_*` は出さない。
3. 出力先は data repo の `pipeline/instrument-logs/` の下（ファイル名は先例に合わせて選ぶ。例: `constitution-shadow.jsonl`、`skill-selection-weekly.jsonl`）。`scripts/sync-research-data.sh` の gate projection の隣に、同じ置き方（rsync の後に再生成、同じ入力なら同じ bytes、失敗は WARNING で sync を止めない）で配線し、その段の冒頭コメントに許可列を書く（CLAUDE.md の鮮度規約）。
4. 投影 script は stdlib だけで `python3 -I` で動く（先例と同じ）。header に許可列と「出さないもの」を書く。
5. テスト（`tests/test_gate_projection.py` の形で）: (a) 許可列の外の欄が出力に 1 つも無い — 本番と同じ欄名をすべて持つ合成の行（b64 の欄に目印の文字列を入れる）を通し、出力の全文にその目印が 0 回 (b) skill selection の集計で、カタログに無い名前が上位 10 件に入らず `unknown_selected` に数えられる (c) 同じ入力で 2 回走らせた出力が同じ bytes (d) 入力ファイルが無いときの挙動（先例に合わせる）。
6. ADR-0010 の公開と除外の表（P2-04.1 の partial supersede の除外表）に、この 2 本を層 (A) の機械生成の投影として 1 行ずつ足す。表が見つからなければ足さず、Report の Premise に書く。`docs/evidence/regimes/datacard-patch.md` に、`pipeline/instrument-logs/` を説明する block を 1 つ足す（先例の block の形。オーナーが data repo の DATACARD に貼る）。
7. `.claude/verify.sh` が exit 0。

## Premise（実装の前に再照合）

- `scripts/sync-research-data.sh:620-630` に P2-05.2 の gate projection（`scripts/gate_projection.py`）があり、その上に decisions projection がある。
- `logs/` は公開されない（`sync-research-data.sh` の rsync 除外）。2 つのログは今の公開データに出ていない。
- `constitution-shadow.jsonl` の行の欄（2026-12-09 に判断役が欄名だけ確認）: `ts, event, run_id, verdict, pattern_count, pattern_ids, epistemic_counts, current_sha256, constitution_files, cosine_vs_current, cosine_reason, embedding_model, calibration_drift, shadow_chars, current_chars, overlap_vs_paper_view, paper_view_reason, paper_view_pattern_ids, prompt_*, output_*, thinking_*`。6 行。
- `skill-selection-*.jsonl` の行は 3 種（2026-12-09 の判断役の数え）: `kind` 無しの旧形式 12,024 行、`kind: selection` 7,511 行、`kind: publish` 6,599 行。選択の行は `selected`（名前の配列）、`selected_count`、`catalog_names`、`catalog_count`、`rejected_names` を持つ。
- 欄名と行数は書いたコードと実際のログで再照合する（ログは自己書き込みで、untrusted 由来の本文は b64 なので読んでよい — CLAUDE.md。エピソードログ `logs/episodes/` と `agent-launchd.log` は読まない）。
崩れていたら、正しく直せる範囲なら直してその判断を Report の Premise に書く。直せなければ実装せず報告する。

## Must-not

- 許可列の外の欄を出力に入れる（迷った欄は出さず、Needs from judge に書く）
- `src/` を変える（ログを書く側は変えない）、`config/`、値層のファイル
- data repo（`contemplative-agent-data`）に書く・commit する・push する。sync script を実際に走らせる（テストは一時ディレクトリで投影 script だけを走らせる）
- `.claude/verify.sh`・`.claude/verify.md`・`.github/`・`.claude/settings.json`（検査の正本 — 触った diff は検収に入らない）
- 名指ししていないテストの assertion を弱める・消す・設定で黙らせる
- push・merge・他の branch への commit、台帳（`rfcs/` の state）の編集、この packet のファイルの編集
- 依存を足す（`pyproject.toml` / `uv.lock` を変えない）
- 自分が書く commit message に attribution 行（`Co-Authored-By:`・`Generated with …` の類）を書く
- 2 時間を超えたら打ち切り、そこまでの diff とテストの状況で報告する

## Report（最終 commit の message 本文 — session が閉じても残る証拠）

feat(sync): <summary> (RFC-0067)

Packet: S64
Plan: docs/plans/rfc-0067-s64-instrument-log-projection.md
Needs from judge: <判断役かオーナーの決定が要るもの / none>
Premise: <file:line 再照合の結果、反証があればそれと判断>
Fix: <何を足したか、週の切り方など方針を選んだ箇所はその理由>
Regression: <test names、RED→GREEN の確認方法>
Verify: <command exit / test counts>
Deviations: <packet から外れた点の名指しと理由 / none>
Approval ledger: none
Risk: <公開面に出る欄の一覧（許可列そのもの）/ 戻し方>
Proposed tasks (最大 2 件): <各件: 何が壊れているか / 再現手順（branch の tip で走る 1 コマンド — repo のテスト実行器で名指ししたテスト、または読み取りのみ）/ 決定可能な受入条件 / producer file:line — 無ければ none>
Out-of-diff findings: <severity + 1 行ずつ、HIGH は producer 付き / none>

最後のメッセージは「判断役に要るもの」から始め、branch 名・commit SHA・verify の結果・所要時間を書く。前提が崩れて実装しなかったときも同じ形で報告する。
