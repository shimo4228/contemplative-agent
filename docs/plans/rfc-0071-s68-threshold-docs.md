# Kickoff packet — S68: RFC-0071（較正定数 5 つの出典と較正日の記述を 2026-12-09 の読みに向け直す — 値は変えない）

あなたは task-triage loop の build 役。cwd は `contemplative-agent` の git worktree で、branch は `origin/main` の先頭から切られている。
最初に、この packet を `docs/plans/rfc-0071-s68-threshold-docs.md` に置いて単独で commit する（`docs(plan): rfc-0071 S68 packet`）。
以後の commit はこのファイルを変えない。成果は branch 上の commit で返し、判断役が検収・review して main へ ff-only で取り込む。
境界は rule `boundary.md`、chain は skill `implementation-chain`（種別は docs。Review の行は判断役が回す。background の subagent は Agent tool を持たないので、調査は researcher を起動せず自分で検索する）。

既知のこと: main のローカルには `origin/main` より先の commit がある（push していない）。そのため full verify は `rfcs/0081-*.md` の `.notes/` 参照 1 件で落ちることがある — main 側で直してある。その 1 件だけなら Report の Verify に名指して先へ進む。判断役が main へ rebase してから自分で verify を回す。

読むもの: `rfcs/0071-mac-lab-readings-calibration.md`（2026-12-09 検収節）、`docs/evidence/rfc-0071/threshold-reread-2026-12-09.md` の `## Constants` 節（全体）と `## Run record`、`src/contemplative_agent/core/thresholds.py`、`docs/CONFIGURATION.md` の Threshold Registry 表（`SIM_DUPLICATE` の行の前後）とその `.ja.md` の対応箇所、`scripts/docs_consistency_scan.py` の `threshold_table` 検査

2026-12-12 の triage でオーナーが決めたこと: 5 定数（`SIM_DUPLICATE` 0.90、`SIM_UPDATE` 0.80、`DEDUP_IMPORTANCE_FLOOR` 0.05、`CLUSTER_THRESHOLD_INSIGHT` 0.70、`MIN_PATTERNS_REQUIRED` 3）はすべて据え置く。この packet は記述だけを直す。

## Goal（決定可能な受入条件）
1. `src/contemplative_agent/core/thresholds.py` の `SIM_DUPLICATE` の docstring が、存在しない `docs/evidence/adr-0019/...` を引かない。出典は実在するパス（2026-04-17 の較正は `docs/evidence/adr-0009/threshold-calibration-20260417.md`、再読は `docs/evidence/rfc-0071/threshold-reread-2026-12-09.md`）に向ける。`git grep -n 'docs/evidence/adr-0019' -- src docs/CONFIGURATION*.md` が 0 件
2. 再読した 4 定数（`SIM_DUPLICATE` / `SIM_UPDATE` / `DEDUP_IMPORTANCE_FLOOR` / `CLUSTER_THRESHOLD_INSIGHT`）の docstring に、再読日 2026-12-09 と、再読で据え置いたことを 1 句で書く（数値の読みは memo が持つ。docstring に複製するのは 1 つの代表値まで）
3. `docs/CONFIGURATION.md` の Threshold Registry 表で、その 4 行の *Calibrated* 列を 2026-12-09 の再読（live 候補 17,369）で埋め、*Re-read* 列から `docs/evidence/rfc-0071/threshold-reread-2026-12-09.md` を引く。表の上の説明文（「*Calibrated* 列は P1-04.15 の再読が埋める」）が実物と合うように直す。`MIN_PATTERNS_REQUIRED`（`core/insight.py`）が表に無ければ 1 行足すかどうかを判断し、足すなら同じ書式で、足さないなら理由を Report に書く。`.ja.md` に同じ表があれば同じ変更を入れる
4. **値は 1 つも変えない**: `git diff origin/main -- src | grep -E '^[-+][A-Z_]+: (float|int) ='` が 0 行。`uv run --no-sync python scripts/docs_consistency_scan.py` の `threshold_table` に新しい finding が出ない
5. `.claude/verify.sh` が exit 0（上の既知の 1 件を除く）

## Premise（実装の前に再照合）
- `src/contemplative_agent/core/thresholds.py:33` が `docs/evidence/adr-0019/...` を引き、`docs/evidence/adr-0019/` は存在しない
- `docs/CONFIGURATION.md:567-570` の *Calibrated* 列は `2026-04-17 (97 patterns)` / `—` / `—` / `2026-04-17`
- 較正の経緯: 2026-04-17 の較正メモは当時 0.92・推奨 0.88、commit `57837de5` で 0.90（RFC-0071 12-09 検収節）
崩れていたら、正しく直せる範囲なら直してその判断を Report の Premise に書く。直せなければ実装せず報告する。

## Must-not
- 書いてよいのは `src/contemplative_agent/core/thresholds.py`（docstring とコメントだけ）、`src/contemplative_agent/core/insight.py`（`MIN_PATTERNS_REQUIRED` の docstring / コメントだけ、要るなら）、`docs/CONFIGURATION.md`、`docs/CONFIGURATION.ja.md`、この packet のファイル（最初の commit だけ）
- 定数の値・コードの挙動の変更。`tests/` の変更（新しいテストが要るとは考えていない）
- `rfcs/` の変更（台帳は判断役が書く）、`docs/decision-history/` の変更（ADR-0019 本文の 0.92 は当時の記録なのでそのまま）
- `.claude/verify.sh`・`.claude/verify.md`・`.github/`・`.claude/settings.json`（検査の正本 — 触った diff は検収に入らない）
- 名指ししていないテストの assertion を弱める・消す・設定で黙らせる
- push・merge・他の branch への commit、この packet のファイルの編集
- `~/.config/moltbook/logs/episodes/` の下と `agent-launchd.log` を読む。Ollama を使う
- 自分が書く commit message に attribution 行（`Co-Authored-By:`・`Generated with …` の類）を書く
- 45 分を超えたら打ち切り、そこまでの diff とテストの状況で報告する

## Report（最終 commit の message 本文 — session が閉じても残る証拠）
docs(thresholds): calibration sources and dates point at the 2026-12-09 re-read; values unchanged (RFC-0071)

Packet: S68
Plan: docs/plans/rfc-0071-s68-threshold-docs.md
Needs from judge: <判断役かオーナーの決定・承認が要るもの / none>
Premise: <file:line 再照合の結果、反証があればそれと判断>
Fix: <what and why; MIN_PATTERNS_REQUIRED の行を足したか、その理由>
Regression: <none（docs のみ）か、走らせた検査>
Verify: <command exit / test counts>
Deviations: <packet から外れた点の名指しと理由 / none>
Approval ledger: none
Risk: <とったリスク / 戻し方>
Proposed tasks (最大 2 件): <各件: 何が壊れているか / 再現手順 / 決定可能な受入条件 / producer file:line — 無ければ none>
Out-of-diff findings: <severity + 1 行ずつ、HIGH は producer 付き / none>

最後のメッセージは「判断役に要るもの」から始め、branch 名・commit SHA・verify の結果・所要時間を書く。前提が崩れて実装しなかったときも同じ形で報告する。
