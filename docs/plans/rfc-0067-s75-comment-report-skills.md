# Kickoff packet — S75: RFC-0067（P2-05.9 — comment-report の各行に、その発話へ注入した skill の名前を出す）

あなたは task-triage loop の build 役。cwd は contemplative-agent の git worktree で、branch は main の先頭から切られている。
最初に、この packet を `docs/plans/rfc-0067-s75-comment-report-skills.md` に置いて単独で commit する（`docs(plan): RFC-0067 S75 packet`）。
以後の commit はこのファイルを変えない。成果は branch 上の commit で返し、判断役が検収・review して main へ ff-only で取り込む。
境界は rule `boundary.md`、chain は skill `implementation-chain`（Review の行は判断役が回す。background の subagent は Agent tool を持たないので、調査は自分で検索する）。

読むもの: `rfcs/0067-public-surface-two-layer-promote.md`、`docs/plans/roadmap-2026-10/ROADMAP.md` の P2-05.9 の節（行番号は当時のもの）、`src/contemplative_agent/core/report.py`、`core/skill_selection.py`（選択ログと `record_publish_outcome`）、`adapters/moltbook/feed_manager.py`・`reply_handler.py`・`post_pipeline.py`（episode の payload を書く所）、`scripts/sync-research-data.sh` とその投影段、`docs/CONFIGURATION.md`、skill `replayable-audit-logs`

オーナーの決定（2026-12-19）: 公開面に skill 名の欄を 1 つ足し、過去分は手元の記録から補う。

## Goal（決定可能な受入条件）
1. comment / reply / self-post の新しい episode の payload に `selection_id` と、注入した skill の名前の列が入る。値は実際に生成へ渡した選択と同じ（選択が失敗して別の経路に落ちたときは、その事実が分かる値にし、空の選択と混同しない）
2. comment-report（手元と公開の両方）の、payload に選択を持つ行すべてに `Skills: a, b` の 1 行が出る。選択 0 件なら `Skills: (none)`。payload に無い古い行は、空と書かずに「記録なし」と分かる形か行なしにする（どちらかを選び、理由を書く）
3. 過去分: 私有の `skill-selection-*.jsonl` から `selection_id` → 発話の id → skill 名を引いた表を、既存の投影段（`pipeline/instrument-logs/`）に 1 ファイル足して出す。載せるのは id・時刻・skill 名・個数だけで、本文や相手の名前は載せない。allowlist と schema の固定、data repo 側の説明に要る記述（DATACARD の patch の流儀）を同じ変更で揃える
4. 公開しない skill の名前（archive 済み・staging など、公開の skill store に無い名前）が公開面に出うるかを調べ、Report に事実を書く。出る場合、名前だけなら載せてよい（既に公開の選択ログの投影に skill 名が出ているかを先に確かめ、出ていなければ止めて Needs from judge に書く）
5. skill の選択・生成・投稿の挙動は変わらない（テストで固定する）。report を読む側（scripts・週次の materials・テスト）が新しい行で壊れない
6. 網羅率（過去の発話のうち表で引ける割合）は、`~/.config/moltbook/logs/` の選択ログを読むだけの 1 回の読みで数え、Report に書く
7. 記述（`docs/CONFIGURATION.md` と `.ja.md`、該当 script の冒頭コメント）を合わせ、研究データの境目が要るかを `docs/evidence/regimes/README.md` の規約で判断する
8. `./.claude/verify.sh`（引数なし）が exit 0

## Premise（実装の前に再照合）
- 選択ログは `selection_id` / `catalog_names` / `selected` を持ち、`record_publish_outcome` が発話の id と結ぶ（RFC-0028、2026-09-09 から）。episode の payload は選択を持たない
- `core/report.py` の行描画に skill の語は無い。`values_digest` は P2-05.4 で入っている
崩れていたら、正しく直せる範囲なら直してその判断を Report の Premise に書く。直せなければ実装せず報告する。

## Must-not
- 公開面に他のエージェントの本文・名前を足す。選択の理由や LLM の生の出力を公開面に出す
- 実際の data repo へ sync・commit・push する（確認は一時フォルダと合成データで行う）
- 既に公開した過去の comment-report を書き換える仕組みを入れる（過去分は表だけ）
- Ollama を使う・agent を走らせる・内部の `generate` を patch する・runtime の依存を足す
- `.claude/verify.sh`・`.claude/verify.md`・`.github/`・`.claude/settings.json`（検査の正本 — 触った diff は検収に入らない）
- 名指ししていないテストの assertion を弱める・消す・設定で黙らせる
- push・merge・他の branch への commit、台帳（`rfcs/`）の編集、この packet のファイルの編集。`git add -A` を使わない
- `~/.config/moltbook/logs/episodes/` の下と `agent-launchd.log` を読む。`~/.config/moltbook` の下に書く
- 自分が書く commit message に attribution 行（`Co-Authored-By:`・`Generated with …` の類）やモデル名を書く
- 120 分を超えたら打ち切り、そこまでの diff とテストの状況で報告する

## Report（最終 commit の message 本文 — session が閉じても残る証拠）
feat(report): <summary> (RFC-0067)

Packet: S75
Plan: docs/plans/rfc-0067-s75-comment-report-skills.md
Needs from judge: <判断役かオーナーの決定・承認が要るもの / none>
Premise: <file:line 再照合の結果、反証があればそれと判断>
Fix: <what and why; 方針を選んだ箇所はその理由>
Regression: <test names, RED→GREEN の確認方法>
Verify: <command exit / test counts>
Deviations: <packet から外れた点の名指しと理由 / none>
Risk: <とったリスク / 戻し方>
Proposed tasks (最大 2 件): <各件: 何が壊れているか / 再現手順（branch の tip で走る 1 コマンド）/ 決定可能な受入条件 / producer file:line — 無ければ none>
Out-of-diff findings: <severity + 1 行ずつ、HIGH は producer 付き / none>

最後のメッセージは「判断役に要るもの」から始め、branch 名・commit SHA・verify の結果・所要時間を書く。前提が崩れて実装しなかったときも同じ形で報告する。
