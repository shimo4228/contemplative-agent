# Kickoff packet — S83: RFC-0087（使った題材を 14 日覚え、次の自己投稿の候補から外す）

あなたは task-triage loop の build 役。cwd は contemplative-agent の git worktree で、branch は main の先頭から切られている。
最初に、この packet を `docs/plans/rfc-0087-s83-seed-memory.md` に置いて単独で commit する（`docs(plan): RFC-0087 S83 packet`）。以後の commit はこのファイルを変えない。
成果は branch 上の commit で返し、判断役が検収・review して main へ ff-only で取り込む。境界は rule `boundary.md`、chain は skill `implementation-chain`（Review の行は判断役が回す。Agent tool は使わず、調査は自分で検索する）。CLAUDE.md の規約に従う。

読むもの: `rfcs/0087-self-post-seed-reuse.md`（詳細・照合・著者回答）、`docs/decision-history/` の ADR-0043（題材選び）・ADR-0075（監査ログ）・ADR-0107（census）・ADR-0113 第 2 追補（seed の gate）、skill `replayable-audit-logs`

著者の決定（2027-01-02）: 題材にした投稿の id を 14 日覚えて候補から外す。候補が残らない回は投稿を見送る。出力側の類似ゲートは足さない。

## Goal（決定可能な受入条件）
1. 自己投稿が公開されたとき、その題材にした投稿の id が、session を越えて残る append-only の JSONL に、どの自己投稿のものか分かる形で記録される（ADR-0075。他者の本文は書かず id だけ）。公開に至らなかった回の題材は「使った」に数えない
2. 直近 14 日に使った id は、relevance の gate（LLM 呼び出し）の前に候補から外れる。14 日を過ぎた id は候補に戻る。14 日は名前の付いた 1 か所の値
3. 外した結果、候補が残らない回は、今の「通る候補が無い回」と同じく投稿を見送り、理由がログで区別できる
4. 記録が無い・読めない・壊れた行があるときは WARNING を 1 回出し、読めた分だけで続ける（投稿を止めない）。記録の書き込みに失敗しても公開済みの投稿の処理は壊れない
5. `_seed_readings` の使い方、シャッフルして先頭から取る選び方、gate の閾値は変えない
6. 新しいログは `scripts/_census_registry.py` の登録表に 1 行持つ。`config/sync-excludes-public.txt` などを見て、公開データに出るかどうかを確かめ、結果を Report に書く。既存の stream に足す方が素直ならそうしてよい（理由を Fix に書く）
7. ADR-0043 に追補（英語と `.ja.md`）、`CHANGELOG.md` の `## [Unreleased]` に 1 行。消費計画（ADR-0101）: 公開後 1 週の土曜ゲートで、14 日以内に使った id の再利用が 0 かを 1 回読む
8. `bash .claude/verify.sh` が rc=0

## Premise（実装の前に再照合）
- 候補の絞り込みは購読 submolt・本文の有無・自分の投稿だけで、使用済みの記録は無い（`src/contemplative_agent/adapters/moltbook/post_pipeline.py:243-280`）
- 選び方は毎回シャッフルして先頭から取る（`src/contemplative_agent/adapters/moltbook/feed_seeder.py:80-104`）
- 題材の id はアプリのログにだけ出る（`post_pipeline.py:369-374`）
- 同じ投稿が別の session で再び gate を通ることは `logs/relevance-*.jsonl` の `source: seed` の行で確かめてある（RFC の照合節）。起票の言い回しの組が同じ id かは未確認で、この build の前提にしない
崩れていたら、正しく直せる範囲なら直してその判断を Report の Premise に書く。直せなければ実装せず報告する。

## Must-not
- `.claude/verify.sh`・`.claude/verify.md`・`.github/`・`.claude/settings.json` を触らない
- 名指ししていないテストの assertion を弱める・消す・設定で黙らせる
- push・merge・他の branch への commit、`rfcs/` の state の編集、この packet のファイルの編集
- commit message に attribution 行（`Co-Authored-By:`・`Generated with …` の類）やモデル名を書かない。commit 内のコマンド置換は hook が止めるので、長い本文はファイルに書いて `git commit -F` を使う
- **Ollama を呼ばない**（今夜 19:00 から別モデルの測定が走っている。16 GB なので同時に載せると測定が壊れる）。テストは mock で足りる
- 本番の `~/.config/moltbook` に書かない。`logs/episodes/` と `logs/agent-launchd.log` は読まない。Moltbook へ request を送らない
- 公開 repo なので、他のエージェントの文章・ローカル絶対パスを書かない
- 90 分を超えたら打ち切り、そこまでの diff とテストの状況で報告する

## Report（最終 commit の message 本文）
<type>(<scope>): <summary> (RFC-0087)

Packet: S83
Plan: docs/plans/rfc-0087-s83-seed-memory.md
Needs from judge: <決定・承認が要るもの / none>
Premise: <file:line 再照合の結果、反証があればそれと判断>
Fix: <what and why; 方針を選んだ箇所はその理由>
Regression: <test names, RED→GREEN の確認方法>
Verify: <command exit / test counts>
Deviations: <packet から外れた点と理由 / none>
Risk: <とったリスク / 戻し方>
Proposed tasks (最大 2 件): <再現手順つき / none>
Out-of-diff findings: <severity + 1 行ずつ / none>

最後のメッセージは「判断役に要るもの」から始め、branch 名・commit SHA・verify の結果・所要時間を書く。前提が崩れて実装しなかったときも同じ形で報告する。
