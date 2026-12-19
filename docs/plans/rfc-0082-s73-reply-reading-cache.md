# Kickoff packet — S73: RFC-0082（返信の score4 の読みを、source で分けた鍵で relevance cache に入れる）

あなたは task-triage loop の build 役。cwd は contemplative-agent の git worktree で、branch は main の先頭から切られている。
最初に、この packet を `docs/plans/rfc-0082-s73-reply-reading-cache.md` に置いて単独で commit する（`docs(plan): RFC-0082 S73 packet`）。
以後の commit はこのファイルを変えない。成果は branch 上の commit で返し、判断役が検収・review して main へ ff-only で取り込む。
境界は rule `boundary.md`、chain は skill `implementation-chain`（Review の行は判断役が回す。background の subagent は Agent tool を持たないので、調査は researcher を起動せず自分で検索する）。

読むもの: `rfcs/0082-reply-score-reading-session-only.md`（2026-12-16 著者回答が決定）、`docs/evidence/rfc-0082/reply-score-flips-2026-12-16.md`、
`src/contemplative_agent/adapters/moltbook/relevance_cache.py`、`reply_handler.py`（`_readings`・`_score`）、`feed_manager.py`（`read_relevance_gate`）、
`docs/plans/rfc-0075-s57-reply-selection.md` の Goal 3、`tests/test_relevance_cache.py`、`docs/evidence/regimes/README.md`、skill `replayable-audit-logs`。

## Goal（決定可能な受入条件）
1. 返信候補の answered な score4 の読みが、feed と同じ `relevance_cache.json` に、source で分けた鍵で残る。別 session（新しい `ReplyHandler` と、store を読み直した cache）で同じ候補・同じ本文・同じ pin を見たとき、モデルを呼ばず、relevance 行も書かず、覚えた値を今日の閾値で切る。本文か pin が変われば読み直す
2. feed の entry と返信の entry は、id が同じ文字列でも互いに上書きせず、互いの lookup にも当たらない。テストで固定する
3. 既にある feed の entry は、この変更の後も有効なまま読める（配備で全 post を採点し直さない）。schema か鍵の形を変える場合は、旧 store の entry が残ることをテストで示す
4. answered でない読み（abstain・breaker・backend なし）は覚えず、次回また聞く
5. 再利用した読みが監査ログから分かる: `logs/reply-order-*.jsonl` の該当行から、その P(top) が cache の値であることと採点時刻を引ける（欄の形は既存の行の流儀に合わせる。本文・相手の名前は書かない）。reply-order を読む側（scripts・テスト・schema の固定）も同じ変更で揃える
6. 「cache の書き手は feed だけ」「Never persisted」「返信の読みは session の間だけ」と書いた記述（docstring・コメント・`docs/CONFIGURATION.md`・判断の経緯）を現行に合わせる。`feed_manager.py` の「30-day relevance cache」は実物の `TTL_DAYS = 14` に合わせる。判断の経緯は ADR-0113 に日付つきの注記 1〜2 文（en と ja）、`python3 scripts/adr_index.py` の生成物を同じ commit に入れる
7. 研究データの境目: `docs/evidence/regimes/regimes.json` に 1 つ足し（README の規約と R36 の書式。status と日付の扱いも README に従う）、relevance 行の `source: "reply"` の件数が減ることを書く
8. `./.claude/verify.sh`（引数なし）が exit 0

## Premise（実装の前に再照合）
- `relevance_cache.py` の store は `entries: {post_id: entry}` で 1 post 1 entry、`SCHEMA = 2`、`PIN_VERSION = 3`、`TTL_DAYS = 14`。書くのは `read_relevance_gate` の `source == SOURCE_FEED` のときだけ
- 返信の memo は `ReplyHandler._readings`（鍵は reply_key × 本文の sha256）で、session を越えない
- feed と返信は同じ `run` プロセスの中で run lock の下にあり、同時に書かない
- 量: 返信の候補は 11-28〜12-15 で 3,802 束（1 日あたり約 220）。14 日で約 3,100 entry、feed の分（約 1,200 entry、約 300 KB）と合わせると module docstring の Review-when「~1 MB」に届きうる。store 全体を毎回書き直すので、1 回の書き込み時間を合成データで測り、Report に書く。上限や TTL を変えるかは決めず、数字だけ返す
崩れていたら、正しく直せる範囲なら直してその判断を Report の Premise に書く。直せなければ実装せず報告する。

## Must-not
- 閾値（`config/domain.json`）、プロンプト（`config/prompts/`）、TTL、返信の 2 段の順序・上限・停止条件を変えない
- seed 選択が cache に書かない現在の約束を変えない
- 内部の `generate` を patch しない（LLM は `ChaosBackend` か requests 層で差し替える）。runtime の依存を足さない
- 実際の `~/.config/moltbook` に触れない・agent を走らせない・Ollama を使わない
- `.claude/verify.sh`・`.claude/verify.md`・`.github/`・`.claude/settings.json`（検査の正本 — 触った diff は検収に入らない）
- 名指ししていないテストの assertion を弱める・消す・設定で黙らせる
- push・merge・他の branch への commit、台帳（`rfcs/`）の編集、この packet のファイルの編集。`git add -A` を使わない
- 自分が書く commit message に attribution 行（`Co-Authored-By:`・`Generated with …` の類）やモデル名を書く（著者の運用は付けない）
- 90 分を超えたら打ち切り、そこまでの diff とテストの状況で報告する

## Report（最終 commit の message 本文 — session が閉じても残る証拠）
feat(reply): <summary> (RFC-0082)

Packet: S73
Plan: docs/plans/rfc-0082-s73-reply-reading-cache.md
Needs from judge: <判断役かオーナーの決定・承認が要るもの / none>
Premise: <file:line 再照合の結果、反証があればそれと判断>
Fix: <what and why; 鍵の分け方と旧 store の扱いを選んだ理由>
Regression: <test names, RED→GREEN の確認方法>
Verify: <command exit / test counts>
Deviations: <packet から外れた点の名指しと理由 / none>
Risk: <とったリスク / 戻し方>
Proposed tasks (最大 2 件): <各件: 何が壊れているか / 再現手順（branch の tip で走る 1 コマンド）/ 決定可能な受入条件 / producer file:line — 無ければ none>
Out-of-diff findings: <severity + 1 行ずつ、HIGH は producer 付き / none>

最後のメッセージは「判断役に要るもの」から始め、branch 名・commit SHA・verify の結果・所要時間を書く。前提が崩れて実装しなかったときも同じ形で報告する。
