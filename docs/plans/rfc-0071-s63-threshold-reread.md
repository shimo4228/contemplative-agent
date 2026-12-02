# Kickoff packet — S63: RFC-0071（P1-04.15 insight / dedup の較正定数を現 store で 1 回再読）

あなたは task-triage loop の build 役（measurement）。cwd は `contemplative-agent` の git worktree で、branch は main の先頭から切られている。
最初に、この packet を `docs/plans/rfc-0071-s63-threshold-reread.md` に置いて単独で commit する（`docs(plan): rfc-0071 S63 packet`）。
以後の commit はこのファイルを変えない。成果は branch 上の commit で返し、判断役が検収・review して main へ ff-only で取り込む。
境界は rule `boundary.md`、chain は skill `implementation-chain`（Review の行は判断役が回す。background の subagent は Agent tool を持たないので、調査は researcher を起動せず自分で検索する）。
書いてよいのは読みメモ 1 本 `docs/evidence/rfc-0071/threshold-reread-2026-12-02.md` と、その読みを出す一回限りの分析スクリプト 1 本 `docs/evidence/rfc-0071/threshold_reread.py`（`docs/evidence/adr-0009/threshold-sweep.py` と同じく evidence の横に置く）だけ。判定（定数を「動かす / 据え置き」）はしない — 判断役とオーナーがする。`core/thresholds.py` の docstring と `docs/CONFIGURATION.md` の Threshold Registry の Calibrated 列は、判定の後の別の packet で書く。

読むもの: `rfcs/0071-mac-lab-readings-calibration.md`（「詳細」の実行規則）、`docs/plans/roadmap-2026-10/ROADMAP.md` の `##### P1-04.15`（何を・根拠・完了条件）と `##### P1-04.8`、`docs/evidence/adr-0009/threshold-calibration-20260417.md` と `docs/evidence/adr-0009/threshold-sweep.py`（再実行する 3 点較正の元）、`src/contemplative_agent/core/thresholds.py:28-70`、`src/contemplative_agent/core/insight.py` の `MIN_PATTERNS_REQUIRED`、`docs/decision-history/0074-*.md`（2026-07-09: 32/32 cluster が centroid cosine 0.795–0.90）、`docs/CONFIGURATION.md` の `## Threshold Registry`、同じ RFC の前の読みメモ `docs/evidence/rfc-0071/source-pattern-age-2026-11-11.md`（メモの形）。

## 時刻と共有資源（最初に守る）

- 本番の store（`~/.config/moltbook/knowledge.json` と `~/.config/moltbook/pattern-embeddings.sqlite`）を **read-only で、scratch へのコピーから** 読む。コピーは定時セッション（JST 0 / 6 / 12 / 18 時）が走っていないときに取る: 取る前に `date` と `pgrep -fl "contemplative-agent run"`（空であること）を確かめてメモに書く。sqlite は Python の `sqlite3` の backup API（または `sqlite3 <src> ".backup <dst>"`）でコピーし、`cp` で WAL を取り落とさない。コピーの sha256 と行数をメモに書く。
- 重い計算（全ペアの cosine、average-linkage の掃引）は **19:00 JST 以降にだけ始め、22:45 JST までに終える**。19:00 より前に起動されたら、コードを読む・スクリプトを書く・小さい部分集合で動作確認する、だけを先にする。22:45 を過ぎたら止め、そこまでの読みで報告する。
- Ollama は使わない見込み（ベクトルは sqlite にある）。ベクトルの無い行は埋め込み直さず、件数だけ数えて書く。Ollama が要ると分かったら使わずに報告する。
- メモリは 16 GB で gemma（約 3.3 GB）が載っていることがある。距離行列は float32 で、全ペアを一度に持たず分割して作る。`scipy` は dev group に無い — 入れずに numpy で書けるならそうし、入れる必要があると判断したら入れずに理由を Report に書いて止まる。

## Goal（決定可能な受入条件）

1. `docs/evidence/adr-0009/threshold-sweep.py` が 2026-04-17 に出した読み（effective_importance の分布、全ペア cosine の P50/P75/P90/P95/P99、average-linkage の cluster 数とサイズ分布を閾値 {0.55, 0.60, 0.65, 0.70, 0.75} で、`SIM_DUPLICATE` 0.90 / `SIM_UPDATE` 0.80 の候補ペア数）と同じ項目を、現 store のコピーで出す。live の候補の絞り込み（`is_live`、gated、valid_until、importance の床）は元スクリプトと同じ定義を `src/` から import して使い、違えたところはメモに名指す。
2. dedup 側（`SIM_DUPLICATE` / `SIM_UPDATE` / `DEDUP_IMPORTANCE_FLOOR`）は必ず読む。insight 側（`CLUSTER_THRESHOLD_INSIGHT` / `MIN_PATTERNS_REQUIRED`）も読む（D-P0-01-1 = A、insight 継続 — `docs/plans/roadmap-2026-10/decisions.md:182`）。各定数について、2026-04-17 の値と今日の値を 1 表に並べる（判定の文は書かない）。
3. メモの冒頭に: 日時（JST）、コピーの sha256 と行数（全行 / live 候補 / ベクトル有り）、埋め込みモデル名（sqlite に記録があればそれ）、使ったコマンド、実行時間とピークのメモリ。pattern の本文はメモに写さない（数と id と sha256 だけ）。
4. `uv run ruff check docs/evidence/rfc-0071/threshold_reread.py` が通り、`.claude/verify.sh` が exit 0。

## Premise（実装の前に再照合）

- `grep -c '2026-1' src/contemplative_agent/core/thresholds.py` → 0（2026-06-23 以降の較正日も note も無い）。`docs/CONFIGURATION.md` の Threshold Registry で `SIM_UPDATE` / `DEDUP_IMPORTANCE_FLOOR` の Calibrated 列は `—`。
- `knowledge.json` は list で 18,175 行（2026-12-02 13:00 時点）、行の鍵は `distilled / pattern / provenance / source / valid_from / valid_until` で embedding を持たない。ベクトルは `pattern-embeddings.sqlite` にある（その表の形は読んで確かめる — どの鍵で行と結ぶかを含む）。
- 元スクリプトは `knowledge.json` の行に embedding がある前提で書かれている（2026-07-12 以降の embedding-free 化の前）。そのままでは走らないので、元スクリプトを直さず、新しいスクリプトで同じ読みを出す。
崩れていたら、正しく直せる範囲なら直してその判断を Report の Premise に書く。直せなければ計測せず報告する。

## Must-not

- `src/`・`tests/`・`config/`・`docs/evidence/adr-0009/` の既存ファイル、`docs/CONFIGURATION.md` を変えない
- 本番の `~/.config/moltbook/` の下に書かない（コピーは scratch に置き、終わったら消す）
- `.claude/verify.sh`・`.claude/verify.md`・`.github/`・`.claude/settings.json`（検査の正本 — 触った diff は検収に入らない）
- 名指ししていないテストの assertion を弱める・消す・設定で黙らせる
- push・merge・他の branch への commit、台帳（`rfcs/` の state）の編集、この packet のファイルの編集
- 依存を足さない（`pyproject.toml` / `uv.lock` を変えない）
- エピソードログ（`~/.config/moltbook/logs/episodes/`）と `agent-launchd.log` を読まない
- 自分が書く commit message に attribution 行（`Co-Authored-By:`・`Generated with …` の類）を書く
- 22:45 JST を過ぎたら打ち切り、そこまでの diff とテストの状況で報告する

## Report（最終 commit の message 本文 — session が閉じても残る証拠）

docs(evidence): <summary> (RFC-0071)

Packet: S63
Plan: docs/plans/rfc-0071-s63-threshold-reread.md
Needs from judge: <判断役かオーナーの決定が要るもの / none>
Premise: <file:line 再照合の結果、反証があればそれと判断>
Fix: <何を読んだか、元スクリプトとの違い>
Regression: none（計測）
Verify: <command exit / test counts>
Deviations: <packet から外れた点の名指しと理由 / none>
Approval ledger: none
Risk: <とったリスク / 戻し方>
Proposed tasks (最大 2 件): <各件: 何が壊れているか / 再現手順（branch の tip で走る 1 コマンド — repo のテスト実行器で名指ししたテスト、または読み取りのみ）/ 決定可能な受入条件 / producer file:line — 無ければ none>
Out-of-diff findings: <severity + 1 行ずつ、HIGH は producer 付き / none>

最後のメッセージは「判断役に要るもの」から始め、branch 名・commit SHA・verify の結果・所要時間・重い計算を回した時刻の範囲（JST）を書く。前提が崩れて計測しなかったときも同じ形で報告する。
