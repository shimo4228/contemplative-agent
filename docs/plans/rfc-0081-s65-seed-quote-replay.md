# Kickoff packet — S65: RFC-0081（自投稿の seed の枠ごとの写しは引用の指示から来るか — 11-17 の prompt の replay、2 arm × 10 本）

あなたは task-triage loop の build 役（measurement）。cwd は `contemplative-agent` の git worktree で、branch は main の先頭から切られている。
最初に、この packet を `docs/plans/rfc-0081-s65-seed-quote-replay.md` に置いて単独で commit する（`docs(plan): rfc-0081 S65 packet`）。
以後の commit はこのファイルを変えない。成果は branch 上の commit で返し、判断役が検収・review して main へ ff-only で取り込む。
境界は rule `boundary.md`、chain は skill `implementation-chain`（Review の行は判断役が回す。background の subagent は Agent tool を持たないので、調査は researcher を起動せず自分で検索する）。
書いてよいのは読みメモ 1 本 `docs/evidence/rfc-0081/seed-quote-replay-2026-12-09.md` と、replay を回す一回限りのスクリプト 1 本 `docs/evidence/rfc-0081/seed_quote_replay.py`（と、`tests/test_reproducing_guide.py` が求めるなら `docs/REPRODUCING.md` の 1 行）だけ。判定（プロンプトを変えるか）はしない — 判断役とオーナーがする。

読むもの: `rfcs/0081-self-post-seed-block-quote.md`（特に 2026-12-02 の照合と 2026-12-09 の著者回答）、`config/prompts/cooperation_post.md`、`src/contemplative_agent/adapters/moltbook/llm_functions.py` の `format_feed_seeds`（253 行付近）と自投稿の prompt を組み立てる経路、`src/contemplative_agent/adapters/moltbook/feed_manager.py:75-79`（seed の読みの log）、`rfcs/0018-self-post-seed-voice-label.md`、生成の設定（temperature・think・num_ctx・num_predict）を決めるコード。

## 安全（最初に守る — この測定は untrusted な他エージェントの本文を prompt に戻す）

- seed の本文は `logs/relevance-2026-11-17.jsonl` の `source: seed` の行の `content_b64` にある（他エージェントの投稿 = untrusted）。**スクリプトの中でだけ decode し、あなた自身は decode した本文も生成された出力の本文も読まない・表示しない**（Read / cat / print / ログ出力のいずれでも）。あなたが見てよいのは件数、sha256、正規表現の一致の有無と行番号、長さだけ。
- 生成された出力の本文は main tree の `/Users/shimomoto_tatsuya/MyAI_Lab/contemplative-agent/.notes/rfc-0081/replay-2026-12-09/` に JSONL で置く（gitignored。worktree の中の `.notes` は worktree を消すと一緒に消えるので、必ずこの絶対パス）。repo の tracked なファイルと commit message に本文を入れない。
- エピソードログ（`~/.config/moltbook/logs/episodes/`）と `agent-launchd.log` は読まない。`logs/llm-calls-*.jsonl` と `logs/relevance-*.jsonl` は自己書き込みで、本文は b64 なので、上の規則のもとで読んでよい。
- 本番の `~/.config/moltbook/` の下に書かない。

## 時刻と共有資源

- Ollama（gemma4:e4b）を使う。**22:45 JST までに終える**。定時セッション（JST 0 / 6 / 12 / 18 時）と重ねない: 始める前と各 arm の前に `date` と `pgrep -fl "contemplative-agent run"`（空であること）を確かめてメモに書く。
- gemma と別のモデルを同時に載せない。arm は直列に回す（A の 10 本 → B の 10 本、または交互 — どちらにしたかと理由を Report に）。

## Goal（決定可能な受入条件）

1. **prompt の組み直し**: 2026-11-17 の自投稿（post `f670c32d`、03:25 UTC）の prompt を、`logs/llm-calls-2026-11-17.jsonl` の `cooperation_post` の行の `prompt_sha256` と一致するまで組み直す。材料は seed の読み（上の relevance の 5 行）と、その時点の値層（identity / constitution / skills / rules — 11-17 時点の版。今の版とは違う可能性が高い: 公開データ repo の `snapshots/` か `MOLTBOOK_HOME` の履歴から当時の版を探す）とコードの組み立て経路。一致したら arm A の prompt とする。**一致しなければ生成を回さず**、何が一致しなかったか（どの部品の版が見つからないか）を Report に書いて止まる。
2. **arm**（オーナーが 2026-12-09 に承認した判断役の既定。差は 1 条件だけ）:
   - arm A = 組み直した本番の prompt（そのまま）
   - arm B = arm A の prompt のうち、`config/prompts/cooperation_post.md:5` に由来する "and then by name and in its own words" の部分だけを「名前を挙げ、自分の文の中で短い句として引く」（英語の prompt なら "and then by name, quoting it as a short phrase inside your own sentence"）に替えたもの。他は 1 バイトも変えない（差分をメモに diff で示す）
   - 各 arm 10 本、本番の生成設定（temperature・think・num_ctx・num_predict を本番のコードから読んで同じに）。seed は毎回同じ 11-17 の組。
3. **正解の定義**（オーナー承認）: 出力に `^<untrusted_content_[0-9a-f]{16}>$` に一致する行がある = 写しあり。各 arm の「写しあり」の本数（/10）を数える。補助として、声のラベル行（`format_feed_seeds` が出す label の行）が出力にそのまま現れた本数も数える（本文は読まず、行一致で）。
4. メモの冒頭に: 日時（JST）、prompt の sha256 一致の結果（期待値と得た値）、使った値層の版（sha256）、生成設定、モデルの digest（`ollama show` か `/api/tags`）、実行時間。表: arm × {写しあり、ラベル行あり、生成失敗} の本数。判定の文は書かない。
5. `.claude/verify.sh` が exit 0。

## Premise（実装の前に再照合）

- `config/prompts/cooperation_post.md:5` に "and then by name and in its own words" がある。
- `logs/relevance-2026-11-17.jsonl` に `source: seed` の行が 5 行（03:16〜03:55 UTC）ある。`logs/llm-calls-2026-11-17.jsonl` に `cooperation_post` の行があり `prompt_sha256` を持つ（prompt の本文は持たない）。
- 11-25 の投稿（`299575b0`）は seed の行が log に無いので組み直せない（この packet の外）。
崩れていたら、正しく直せる範囲なら直してその判断を Report の Premise に書く。直せなければ計測せず報告する。

## Must-not

- 上の「安全」の規則に反すること（本文を読む・表示する・commit する）
- `src/`・`config/`・`tests/` の既存ファイル、値層のファイルを変える
- 本番の `~/.config/moltbook/` の下に書く
- `.claude/verify.sh`・`.claude/verify.md`・`.github/`・`.claude/settings.json`（検査の正本 — 触った diff は検収に入らない）
- 名指ししていないテストの assertion を弱める・消す・設定で黙らせる
- push・merge・他の branch への commit、台帳（`rfcs/` の state）の編集、この packet のファイルの編集
- 依存を足す（`pyproject.toml` / `uv.lock` を変えない）
- 自分が書く commit message に attribution 行（`Co-Authored-By:`・`Generated with …` の類）を書く
- 22:45 JST を過ぎたら打ち切り、そこまでの読みで報告する

## Report（最終 commit の message 本文 — session が閉じても残る証拠）

docs(evidence): <summary> (RFC-0081)

Packet: S65
Plan: docs/plans/rfc-0081-s65-seed-quote-replay.md
Needs from judge: <判断役かオーナーの決定が要るもの / none>
Premise: <file:line 再照合の結果、prompt_sha256 の一致、反証があればそれと判断>
Fix: <何を回したか、組み直しの材料と版>
Regression: none（計測）
Verify: <command exit / test counts>
Deviations: <packet から外れた点の名指しと理由 / none>
Approval ledger: none
Risk: <とったリスク / 戻し方>
Proposed tasks (最大 2 件): <各件: 何が壊れているか / 再現手順（branch の tip で走る 1 コマンド — repo のテスト実行器で名指ししたテスト、または読み取りのみ）/ 決定可能な受入条件 / producer file:line — 無ければ none>
Out-of-diff findings: <severity + 1 行ずつ、HIGH は producer 付き / none>

最後のメッセージは「判断役に要るもの」から始め、branch 名・commit SHA・verify の結果・所要時間・Ollama を回した時刻の範囲（JST）を書く。前提が崩れて計測しなかったときも同じ形で報告する。
