# Kickoff packet — S79: RFC-0086（サーバーが受理した検証の答えを覚えて、再出題に使う）

あなたは task-triage loop の build 役。cwd は contemplative-agent の git worktree で、branch は origin/main の先頭から切られている。
最初に、この packet を `docs/plans/rfc-0086-s79-accepted-answer-memory.md` に置いて単独で commit する（`docs(plan): rfc-0086 S79 packet`）。
以後の commit はこのファイルを変えない。成果は branch 上の commit で返し、判断役が検収・review し、オーナーが差分を見てから main へ ff-only で取り込む。
境界は rule `boundary.md`、chain は skill `implementation-chain`（Review の行は判断役が回す）。調査は自分で行い、subagent は起動しない。

読むもの: `rfcs/0086-verify-accepted-answer-memory.md`、`src/contemplative_agent/adapters/moltbook/verification.py`、
`docs/decision-history/0062-create-time-verification-handshake.md` の第 8・9・12・14 追補（`.ja.md` も）、`tests/test_verification.py` の拒否済みの答えのテスト、`tests/test_verification_chaos.py`。

## Goal（決定可能な受入条件）

1. 監査ログで受理された答え（`verify_success` が true の行の `answer`）を、同じ `challenge_sha256` の再出題で parser と LLM より先に返す。LLM を呼ばないことをテストで固定する
2. その答えの行は、監査ログの `solver_path` が既存の値と別の値になる。`solver_path` を読む側（census の登録表、replay の script、テスト）が新しい値で壊れない
3. 覚えた答えが同じ問題で拒否された記録があれば、記憶を使わず今の経路（parser → LLM → abstain）に戻る
4. 受理された答えが 2 つ以上ある問題では記憶を使わない
5. 読みは拒否の記憶と同じ 1 回の増分読みに乗せ、ログの全読みを増やさない。ログが読めない・行が壊れているときは今の挙動のまま（fail-open）で、例外を投げない
6. ADR-0062 に第 15 追補を英日で書き、`verification.py` のコメントと docstring を実装に合わせる。`python3 scripts/adr_index.py` で索引を作り直す
7. `bash .claude/verify.sh` が rc=0

## Premise（実装の前に再照合）

- `verification.py:206` の `_collect_rejections` は `verify_success` が false の行だけを集める
- 拒否は「incorrect answer」を含む error だけを数える。通信の失敗は拒否ではない（同ファイルのコメント）。覚えた答えの取り消しにも同じ規則を使う
- 判断役の実測（2026-12-26）: 12-12 以降の 789 行のうち 682 行が受理済みの答えのある再出題で、失敗は 9 行。受理済みの答えのある 11,717 問で、答えが 2 つ以上の問題は 0、受理と拒否の両方がある答えは 0

崩れていたら、正しく直せる範囲なら直してその判断を Report の Premise に書く。直せなければ実装せず報告する。

## Must-not

- 本番の `~/.config/moltbook` への書き込み。本番ログを件数の再集計のために読むのは `logs/verification-audit.jsonl` だけで、問題文を復号しない。エピソードログと launchd の agent ログは開かない
- 問題の digest や答えを `src/` やテストに実データとして書き写すこと（テストは作った問題文を使う）
- Ollama の呼び出し（今日はこの機械で別の計測が走っている）
- parser の文法（`verification_parse.py`）の変更
- `.claude/`、`.github/`（検査の正本 — 触った diff は検収に入らない）
- 名指ししていないテストの assertion を弱める・消す・設定で黙らせる
- push・merge・他の branch への commit、台帳（`rfcs/`）の編集、この packet のファイルの編集
- commit message に attribution 行やモデル名の自己申告を書く
- 2 時間を超えたら打ち切り、そこまでの diff とテストの状況で報告する

## Report（最終 commit の message 本文）

feat(verification): <summary> (RFC-0086)

Packet: S79
Plan: docs/plans/rfc-0086-s79-accepted-answer-memory.md
続けて次の欄を埋める（無ければ none）: Needs from judge / Premise / Fix / Regression / Verify / Deviations / Approval ledger / Risk /
Proposed tasks（最大 2 件、再現手順 1 コマンドと producer file:line を付ける）/ Out-of-diff findings

最後のメッセージは「判断役に要るもの」から始め、branch 名・commit SHA・verify の結果・変えたファイルを書く。
