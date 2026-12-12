# Kickoff packet — S67: RFC-0067（P2-05.3 の残り relevance / comment-outcomes の週次件数投影と、P2-05.8 の selected_90d 列）

あなたは task-triage loop の build 役。cwd は `contemplative-agent` の git worktree で、branch は `origin/main` の先頭から切られている。
最初に、この packet を `docs/plans/rfc-0067-s67-relevance-outcomes-selected90d.md` に置いて単独で commit する（`docs(plan): rfc-0067 S67 packet`）。
以後の commit はこのファイルを変えない。成果は branch 上の commit で返し、判断役が検収・review して main へ ff-only で取り込む。
境界は rule `boundary.md`、chain は skill `implementation-chain`（種別は feat。Review の行は判断役が回す。background の subagent は Agent tool を持たないので、調査は researcher を起動せず自分で検索する）。

既知のこと: main のローカルには `origin/main` より先の commit がある（push していない）。そのため full verify は `rfcs/0081-*.md` の `.notes/` 参照 1 件で落ちることがある — main 側で直してある。その 1 件だけなら Report の Verify に名指して先へ進む。判断役が main へ rebase してから自分で verify を回す。

読むもの: `rfcs/0067-public-surface-two-layer-promote.md`（2026-12-09 検収節の「残り」）、前例の packet `docs/plans/rfc-0067-s64-instrument-log-projection.md` とその 2 本 `scripts/skill_selection_weekly_projection.py`・`scripts/constitution_shadow_projection.py` と各テスト、`scripts/sync-research-data.sh` の Instrument-log projections 段（`# Instrument-log projections (P2-05.3)` の節）、`scripts/skills_index.py` とそのテスト、`scripts/comment_outcome_separation.py`（comment-outcomes の outcome の数え方の正本）、書き手 `src/contemplative_agent/adapters/moltbook/relevance_gate.py`（relevance 行）、ADR-0010 の 2026-10-31 追補

2026-12-12 の triage でオーナーが承認した公開欄（既定のまま）: relevance は 1 週 1 行（week_end、行数、source 別件数、verdict 別件数、P(top) の 5 帯の件数。post id と本文は出さない）。comment-outcomes は 1 週 1 行（week_end、outcome 別件数）。selected_90d は直近 90 日の選択回数を skill 名ごとに数える。

## Goal（決定可能な受入条件）
1. `scripts/relevance_weekly_projection.py`（stdlib only、`python3 -I` で起動、S64 の 2 本と同じ形 — 週は log ファイル名の UTC 日付で土〜金、金曜で名付け、後の日付が出た週だけ書く、同じ入力で同じバイト、temp file 経由）が `logs/relevance-YYYY-MM-DD.jsonl` から `pipeline/instrument-logs/relevance-weekly.jsonl` を書く。1 行の鍵は `week_end`、`rows`、`by_source`（`source` の値ごとの件数）、`by_verdict`、`p_top_bands`（`decision_p_top` の 5 帯の件数。帯の境は `scripts/relevance_label_set.py` の `P_TOP_STRATA` と同じ — 0.05 / 0.2 / 0.3 / 0.7 — にして、境の値と欠損の扱いを冒頭コメントに書く）だけ
2. 「verdict」の中身は実物から決める: relevance 行には `verdict` という鍵が無い（2026-12-12 に判断役が鍵名を数えた: `decision_reason`（直近 7 日はすべて `answered`）、`enforce_gate`（true / false）、`enforce_reason`、`gate_source`）。`by_verdict` は「答えたか（`decision_reason`）× 通したか（`enforce_gate`）」の件数として組み、どの鍵の値をどう畳んだかを冒頭コメントと Report の Fix に書く。値は件数だけで、自由文の値（理由の文など）が来うる鍵なら、既知の列挙の外を `other` に畳む
3. `scripts/comment_outcomes_weekly_projection.py`（同じ形）が `logs/comment-outcomes.jsonl` から `pipeline/instrument-logs/comment-outcomes-weekly.jsonl` を書く。1 行の鍵は `week_end` と `by_outcome`（outcome 別件数）だけ。comment-outcomes にも `outcome` という鍵は無い（`kind` が `reply` / `comment_state`、`comment_state` 行に `has_reply` true / false）。outcome の分類は `scripts/comment_outcome_separation.py` の数え方に合わせ、合わせ方を冒頭コメントに書く。週は行の `ts`（UTC）で土〜金（ファイルが 1 本なので）— 他の 2 本と違う点を冒頭コメントに書く
4. `scripts/skills_index.py` が `skills/INDEX.md` と `pipeline/skills-index.json` に `selected_90d`（生成時点から遡る 90 日の skill selection の選択回数、skill 名ごと）を足す。数え方は `scripts/skill_selection_weekly_projection.py` と同じ（selection 行だけ、行の `catalog_names` にある名前だけ）。90 日の基準日は何か（生成日か、log の最新日か）を決めて冒頭コメントに書く — 同じ入力で同じバイトになるほうを選ぶ
5. 3 本とも `sync-research-data.sh` の export 段に S64 と同じ置き方で入り、失敗は WARNING 1 行で sync を止めない
6. テスト: 各投影に fixture のテスト（公開されない鍵 — `post_id`、`content_*`、`comment_id`、`reply_body_*`、`session_id`、`run_id` ほか — が出力に 1 つも現れないことを assert、週の境界、壊れた行の数え上げ、同じ入力で同じバイト）。`selected_90d` は 90 日の境界の内外と、カタログ外の名前が数えられないこと。新規テストは文言でなく構造に assert する
7. ADR-0010 の生成物の列挙か DATACARD のどちらか公開面の説明が S64 の 2 本を名指している所に、新しい 2 本と列を同じ書式で足す（どこが S64 で名指されたかは `git show 7d632c17..8d36d011 --stat` で引ける）
8. `.claude/verify.sh` が exit 0（上の既知の 1 件を除く）

## Premise（実装の前に再照合）
- `scripts/sync-research-data.sh` の Instrument-log projections 段には S64 の 2 本だけが居る（`constitution_shadow_projection.py`、`skill_selection_weekly_projection.py`）
- `scripts/skills_index.py` は `selected_90d` を出していない（STATUS.md P2-05.8「残: selected_90d（P2-05.3 の投影待ち）」）
- relevance 行の鍵に `verdict` は無く、comment-outcomes の行に `outcome` は無い（上の Goal 2 / 3）
崩れていたら、正しく直せる範囲なら直してその判断を Report の Premise に書く。直せなければ実装せず報告する。

## Must-not
- 投影に承認された欄の外の鍵を足す（`rejected_names` の件数など新しい公開欄は判断役経由でオーナーへ — Report の Needs from judge に書く）
- `src/`・`config/` の変更（書き手は変えない）、`rfcs/` の変更
- 本番の `~/.config/moltbook` へ書く、data repo（sibling）へ書く・commit する、sync を本番に向けて走らせる。手で試すなら出力先は scratchpad / tmp
- `~/.config/moltbook/logs/episodes/` の下と `agent-launchd.log` を読む。`content_b64` / `reply_body_b64` を decode する。Ollama を使う
- `.claude/verify.sh`・`.claude/verify.md`・`.github/`・`.claude/settings.json`（検査の正本 — 触った diff は検収に入らない）
- 名指ししていないテストの assertion を弱める・消す・設定で黙らせる
- push・merge・他の branch への commit、この packet のファイルの編集
- 自分が書く commit message に attribution 行（`Co-Authored-By:`・`Generated with …` の類）を書く
- 90 分を超えたら打ち切り、そこまでの diff とテストの状況で報告する

## Report（最終 commit の message 本文 — session が閉じても残る証拠）
feat(sync): relevance / comment-outcomes weekly count projections and skills INDEX selected_90d (RFC-0067)

Packet: S67
Plan: docs/plans/rfc-0067-s67-relevance-outcomes-selected90d.md
Needs from judge: <判断役かオーナーの決定・承認が要るもの / none>
Premise: <file:line 再照合の結果、反証があればそれと判断>
Fix: <what and why; verdict / outcome の畳み方、90 日の基準日、帯の境の選択とその理由>
Regression: <test names、RED→GREEN の確認方法>
Verify: <command exit / test counts>
Deviations: <packet から外れた点の名指しと理由 / none>
Approval ledger: none
Risk: <とったリスク / 戻し方>
Proposed tasks (最大 2 件): <各件: 何が壊れているか / 再現手順 / 決定可能な受入条件 / producer file:line — 無ければ none>
Out-of-diff findings: <severity + 1 行ずつ、HIGH は producer 付き / none>

最後のメッセージは「判断役に要るもの」から始め、branch 名・commit SHA・verify の結果・所要時間を書く。前提が崩れて実装しなかったときも同じ形で報告する。
