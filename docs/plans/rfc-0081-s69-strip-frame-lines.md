# Kickoff packet — S69: RFC-0081（自投稿の publish 前に、生成文から untrusted_content の枠の行を決定論で落とす）

あなたは task-triage loop の build 役。cwd は `contemplative-agent` の git worktree で、branch は `origin/main` の先頭から切られている。
最初に、この packet を `docs/plans/rfc-0081-s69-strip-frame-lines.md` に置いて単独で commit する（`docs(plan): rfc-0081 S69 packet`）。
以後の commit はこのファイルを変えない。成果は branch 上の commit で返し、判断役が検収・review して main へ ff-only で取り込む。
境界は rule `boundary.md`、chain は skill `implementation-chain`（種別は fix。Review の行は判断役が回す。background の subagent は Agent tool を持たないので、調査は researcher を起動せず自分で検索する）。

読むもの: `rfcs/0081-self-post-seed-block-quote.md`（とくに 2026-12-12 著者回答）、`docs/evidence/rfc-0081/seed-quote-replay-2026-12-09.md`、`src/contemplative_agent/adapters/moltbook/post_pipeline.py`（自投稿の生成 `:194` から `_publish_post` `:487` まで）、`src/contemplative_agent/core/llm/guard.py:190-200`（`_NONCE_TAG_RE`）と `:355-362`（枠の形）、`rfcs/0018-self-post-seed-voice-label.md:47-56`（以前に部分文字列フィルタを採らなかった理由 — 今回は「行全体が枠の行」に限るので別物、その区別を Fix に書く）、CLAUDE.md の開発原則（Observability by default、テストの規約）

オーナーが 2026-12-12 に決めた方針 (A): 原因（引用の頼み方か、最初のブロックの形のエコーか）は問わず、自投稿の publish の前に、生成文から行全体が `^<\/?untrusted_content_[0-9a-f]{16}>$` に一致する行を決定論で落とし、落とした件数を監査行に理由コードで残す。プロンプトは変えない。

## Goal（決定可能な受入条件）
1. 自投稿の経路（`create_cooperation_post` の返り値から `_publish_post` の POST まで）で、POST・dedup hash・novelty・episode に渡る本文から、行全体が上の正規表現に一致する行（前後の空白は許す）が消えている。行の途中に現れる同じ文字列、ラベル行、seed の本文は変えない
2. 落とした件数が 1 以上のとき、既存の自己書き込みの監査 JSONL（自投稿の経路がすでに書いているもの。無ければ最も近い既存のもの — 新しいログ面を作るなら Report の Fix に理由）に 1 行残る: 理由コード（例 `frame_lines_stripped`）と件数。本文は書かない。0 件のときは何も書かない（または既存の行に件数 0 を足す — どちらかを選んで Fix に書く）
3. 落とした結果、本文が空白だけになったら publish しない（理由コードを残して return — silent にしない）
4. 正規表現は `guard.py` の nonce の長さ（`_NONCE_BYTES`）から作るか同じ定数を使い、別の場所に 16 を手で書かない
5. テスト: (a) 開き・閉じの枠の行を含む生成文 → POST の本文に枠の行が無い、件数が監査行に出る (b) 行の途中の `untrusted_content_…` は残る (c) 枠の行だけの生成文 → POST されず理由コードが残る (d) 枠の行が無い生成文 → 本文がバイト単位で変わらない。LLM の差し替えは `ChaosBackend` か requests 層で（内部の `generate` を patch しない）。assert は文言でなく理由コード / 構造に
6. `.claude/verify.sh` が exit 0

## Premise（実装の前に再照合）
- `config/prompts/cooperation_post.md:5` に「by name and in its own words」があり、プロンプトは今回変えない
- 自投稿の本文は生成から POST まで枠の行を取り除く処理を通らない（`post_pipeline.py:194-215`、`:487-` を読んで確かめる。`sanitize_output()` が既に行単位で何かしているならその内容を Premise に書く）
- 枠の形は `guard.py:359` の `<untrusted_content_{nonce}>` / `</untrusted_content_{nonce}>`、nonce は 16 桁の hex
崩れていたら、正しく直せる範囲なら直してその判断を Report の Premise に書く。直せなければ実装せず報告する。

## Must-not
- `config/prompts/` の変更（方針 (B) は採らないと決まった）、返信・コメントの経路の変更（今回は自投稿だけ）
- 本番の `~/.config/moltbook` へ書く、Ollama を使う、`~/.config/moltbook/logs/episodes/` と `agent-launchd.log` を読む、`content_b64` を decode する
- `.claude/verify.sh`・`.claude/verify.md`・`.github/`・`.claude/settings.json`（検査の正本 — 触った diff は検収に入らない）
- 名指ししていないテストの assertion を弱める・消す・設定で黙らせる
- push・merge・他の branch への commit、台帳（`rfcs/`）の編集、この packet のファイルの編集
- 自分が書く commit message に attribution 行（`Co-Authored-By:`・`Generated with …` の類）を書く
- 60 分を超えたら打ち切り、そこまでの diff とテストの状況で報告する

## Report（最終 commit の message 本文 — session が閉じても残る証拠）
fix(post): strip untrusted_content frame lines from a self-post before publish, count them in the audit row (RFC-0081)

Packet: S69
Plan: docs/plans/rfc-0081-s69-strip-frame-lines.md
Needs from judge: <判断役かオーナーの決定・承認が要るもの / none>
Premise: <file:line 再照合の結果、反証があればそれと判断>
Fix: <what and why; どの監査ログに書いたか、0 件のときの扱い、RFC-0018 の部分文字列フィルタとの区別>
Regression: <test names、RED→GREEN の確認方法>
Verify: <command exit / test counts>
Deviations: <packet から外れた点の名指しと理由 / none>
Approval ledger: none
Risk: <とったリスク / 戻し方>
Proposed tasks (最大 2 件): <各件: 何が壊れているか / 再現手順 / 決定可能な受入条件 / producer file:line — 無ければ none>
Out-of-diff findings: <severity + 1 行ずつ、HIGH は producer 付き / none>

最後のメッセージは「判断役に要るもの」から始め、branch 名・commit SHA・verify の結果・所要時間を書く。前提が崩れて実装しなかったときも同じ形で報告する。
