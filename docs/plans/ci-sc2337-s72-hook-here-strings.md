# Kickoff packet — S72: episode log ガード hook の `printf | grep -q` を here-string にする（shellcheck 0.12 の SC2337、main の CI が赤）

あなたは task-triage loop の build 役。cwd は `contemplative-agent` の git worktree で、branch は `origin/main` の先頭から切られている。
最初に、この packet を `docs/plans/ci-sc2337-s72-hook-here-strings.md` に置いて単独で commit する（`docs(plan): S72 packet — hook here-strings`）。
以後の commit はこのファイルを変えない。成果は branch 上の commit で返し、判断役が検収・review して main へ ff-only で取り込む。
境界は rule `boundary.md`、chain は skill `implementation-chain`（種別は fix。Review の行は判断役が回す。background の subagent は Agent tool を持たないので、調査は researcher を起動せず自分で検索する）。この hook の変更はオーナーが 2026-12-16 の triage digest（t-02、方針 (A)）で承認した。

背景: `uv.lock` は gitignore されている（`.gitignore:19`）ので、CI と新しい worktree は 2026-12-16 公開の shellcheck-py 0.12.0.1 を入れる。新しい規則 SC2337（pipefail の下で `grep -q` を pipe の右に置くと終了コードが競合する）が `integrations/claude-code/hooks/ca-block-episode-logs-bash.sh` の 7 行（21, 22, 30, 31, 39, 40, 41）を指し、main の CI の `[shell]` が 12-16 の push から赤い。指摘は実害につながりうる: `set -o pipefail` の下で、grep が先に一致して終わると printf が SIGPIPE で落ち、pipeline が失敗扱いになって `if` が「一致なし」と読む。pipe の容量（約 64 KB）を超える長いコマンドなら、ガードを素通りしうる。

読むもの: `integrations/claude-code/hooks/ca-block-episode-logs-bash.sh`、同じディレクトリの `_ca-episode-log-common.sh` と read / grep の兄弟 hook（同じ形の pipe があるか確かめる）、`tests/test_episode_log_hooks.py`、`integrations/claude-code/install-hooks.sh`（harness 側の写しとの関係）、`.claude/verify.sh` の `[shell]` 段、CLAUDE.md の「Claude Code エピソードログ直読み禁止」節

## Goal（決定可能な受入条件）
1. `ca-` hook 群の `printf '%s' "$X" | grep -q…` の形を、`grep -q… <<< "$X"`（または同等の pipe を使わない形）に置き換える。判定の正規表現と分岐（何を止めて何を通すか）は 1 文字も変えない
2. この worktree の shellcheck（`uv run shellcheck --version` が 0.12.x であることを Report に書く）で `integrations/claude-code/hooks/*.sh` が `-S style` で clean
3. `tests/test_episode_log_hooks.py` に回帰テストを 1 本足す: blocked set を名指す reader コマンドの後ろに 200 KB 以上の無害な詰め物（例: コメント `#xxxx…`）を付けたものが block される。修正前の hook で RED（または RED になりうることを、手で何回か回した結果とともに書く — 競合なので決定的に RED にならないなら、その旨と回数を Regression に書く）、修正後に GREEN。テストは文言でなく hook の終了コード / 出力の構造に assert
4. 既存の `tests/test_episode_log_hooks.py` が全部通る
5. `.claude/verify.sh` が exit 0（この worktree の shellcheck 0.12 で `[shell]` 段も含めて）

## Premise（実装の前に再照合）
- 上の 7 行に `printf … | grep -q` がある。read / grep の兄弟 hook と common にも同じ形があればそれも対象（Report に列挙）
- `set -euo pipefail` が hook の冒頭にある
崩れていたら、正しく直せる範囲なら直してその判断を Report の Premise に書く。直せなければ実装せず報告する。

## Must-not
- `integrations/claude-code/hooks/` の外の `src/`・`config/`・`rfcs/` の変更、`pyproject.toml`・`.gitignore` の変更（版の固定は採らないと決まった）
- `~/.claude/` の下（harness 側の写し）に触る、`install-hooks.sh` を実行する — harness への入れ直しはオーナーの操作
- テストで本物の episode log を読む・パスを実在のファイルに向ける（テストは hook に JSON を stdin で渡すだけ。ファイルは開かれない）
- `.claude/verify.sh`・`.claude/verify.md`・`.github/`・`.claude/settings.json`（検査の正本 — 触った diff は検収に入らない）
- 名指ししていないテストの assertion を弱める・消す・設定で黙らせる
- push・merge・他の branch への commit、この packet のファイルの編集
- 自分が書く commit message に attribution 行（`Co-Authored-By:`・`Generated with …` の類）を書く
- 45 分を超えたら打ち切り、そこまでの diff とテストの状況で報告する

## Report（最終 commit の message 本文 — session が閉じても残る証拠）
fix(hooks): episode-log guard reads the command through here-strings, not printf | grep -q under pipefail (SC2337)

Packet: S72
Plan: docs/plans/ci-sc2337-s72-hook-here-strings.md
Needs from judge: <判断役かオーナーの決定・承認が要るもの / none>
Premise: <file:line 再照合の結果、反証があればそれと判断>
Fix: <what and why>
Regression: <test names、RED→GREEN の確認方法と回数>
Verify: <command exit / test counts / shellcheck の版>
Deviations: <packet から外れた点の名指しと理由 / none>
Approval ledger: none
Risk: <とったリスク / 戻し方>
Proposed tasks (最大 2 件): <各件: 何が壊れているか / 再現手順 / 決定可能な受入条件 / producer file:line — 無ければ none>
Out-of-diff findings: <severity + 1 行ずつ、HIGH は producer 付き / none>

最後のメッセージは「判断役に要るもの」から始め、branch 名・commit SHA・verify の結果・所要時間を書く。前提が崩れて実装しなかったときも同じ形で報告する。
