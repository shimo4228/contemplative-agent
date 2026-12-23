---
id: T-VERIFY-RECURRING-CHALLENGE-ROUND
state: done
title: 同じ文面で繰り返し出る検証チャレンジ 7 種に答えられず、投稿が見えないまま残る — ADR-0062 の修正ラウンドを回す
filed_by: weekly-2026-12-18-090005
producer: src/contemplative_agent/adapters/moltbook/verification.py:295
state_since: 2026-12-19
origin: gate
alignment: repair
admitted-by: shimo4228 2026-12-19
---

## タスク

Since 2026-12-11T21:06Z the platform has reissued a small set of identical verification challenges. The agent's
answers to them were server-rejected once, so the solver now abstains on every recurrence
(`answer_previously_rejected`): 46 abstains in 2026-12-12..18 against 2 the week before, all on 7 `challenge_sha256`
values. Each abstain leaves created content invisible (`unverified` publish rows 27 → 56). Both solver paths are
deterministic: the code parser, and `llm_extract` at temperature 0. So the same candidates come back each time and the
rejected-answer memory turns them into a permanent abstain. Only a change to the grammar or extraction prompt changes
the outcome.

The proposal is an ADR-0062 amendment round on the post-2026-12-11 failure corpus, with the same procedure as the
eleventh amendment:

- Run `replay_parser.py`. It is expected to report WRONG ≥ 1, because `code_parse` produced a server-rejected 161.00.
- Run `differential_replay.py` before each grammar step.
- Classify each recurring text as a grammar misread (fix or abstain) or a server-inconsistent rejection (label
  `answer: null`).

producer: `src/contemplative_agent/adapters/moltbook/verification.py:295`

## 詳細

- Diagnosis: `weekly-2026-12-18-findings.md` F1.1. The source is the observation document's Exceptions 1 (and
  Exceptions 2 for the retry consequence, F3.1).
- Source quote (self-written log, deterministic; digests, answers, paths and codes only):
  - The 46 abstains in the window by digest prefix: `138f6ebeb3d3` ×14, `cd67b7c18182` ×12, `80fda566e313` ×8,
    `181d786e349f` ×7, `e8e6779bdb8b` ×3, `9d798b136dbf` ×1, `95c35ed597ff` ×1 (`logs/verification-audit.jsonl:12909-13282`).
  - First rejections: `138f…` 72.00 `llm_extract` (`:12868`), `181d…` 161.00 `code_parse` (`:12874`) and `cd67…`
    34.00 `llm_extract` (`:12879`). The first abstain on a recurrence is `:12877`.
- The grammar and its rule tables: `src/contemplative_agent/adapters/moltbook/verification_parse.py:507`, `:1417`,
  `:1621`. The gates are `docs/evidence/adr-0062-parser-rewrite/replay_parser.py` and `differential_replay.py`.
- Prior round: the eleventh ADR-0062 amendment recorded four "X and Y, total force" additive rejections as a
  suspected server-side pattern. One of the recurring texts reads as that shape, so some of the 7 may be server-side
  and label-only.
- Coupling: RFC-0083 kept uncapped retry for unverified replies. One parent received 3 unverified replies on the same
  recurring challenge before a visible one (`logs/skill-selection-2026-12-13.jsonl:38, 42, 44, 46`).
- Related: ADR-0062 (eighth and eleventh amendments), RFC-0083 (done).

## 2026-12-19 triage 照合 (by: judge)

verdict: ask-owner

採否を digest で聞く。前提を `logs/verification-audit.jsonl` で確かめた（本文は読まず、digest・答え・成否だけ）。

- 2026-12-11T21:06Z から platform は 45 種の固定の問題を使い回している（417 行で異なる digest は 45。前の 2 週は 381 行で 377 種、396 行で 384 種）
- 45 種のうち 6 種は一度も通っていない。57 行（14%）がこの 6 種に当たり、そのたびに投稿かコメントが見えないまま残る。起票時の「7 種」のうち `e8e6779bdb8b` は、記録に答え 32.00 の行が 7 行あり、一度も通っていない側には入らない
- `replay_parser.py` は今の corpus で HARD GATE: FAIL（読み違えかサーバー側の不整合かの仕分けはこのラウンドの仕事）

使い回しが続く限り、6 種を直せば 14% がそのまま戻る。

## 2026-12-19 著者回答

着手を承認（triage digest 2026-12-19、推奨どおり）。S74 として Agent build に出した。

## 2026-12-19 検収 (by: judge)

S74 を main に取り込んだ（[packet](../docs/plans/rfc-0085-s74-verify-recurring-round.md)、本体 `552b26bb`、先頭 `7276a660`、ff-only）。
ADR-0062 の第14 amendment は、オーナーが日本語版を読んで承認した。

- 記録済みの 12,490 種で、正解 9,979 → 10,564、誤答 137 → 0、棄権 2,366 → 1,859、coverage 81.1% → 85.1%。`replay_parser.py` は HARD GATE: PASS。受理済みの正答は 1 件も変わっていない
- 一度も通っていなかった 6 種のうち 4 種は新しい答えを返し、1 種は棄権、1 種はサーバー側の不整合として null ラベルにした。4 種の答えが通るかは、まだ確かめていない
- 差し戻しは 3 回。1 cycle 1 回の上限を超えた 2 回目と 3 回目は、そのつどオーナーが承認した。指摘のほとんどは corpus に無い作文での誤答で、`replay_parser.py` では見つからない
- 判断役の full verify は先頭で exit 0（6861 passed）。最後の別 process review は要修正 0 件
- 残る既知の誤答: 「force * time」を問う文で、"for two" の語の境目が 1 字ずれた "fort wo seconds" を 40 と読む（以前は棄権）。この綴りは記録に無い
- 確認: 2026-12-26 の週次ゲートで、4 種の答えが受理されたかを `logs/verification-audit.jsonl` で読む。拒否されていれば新しく起票する

## 2026-12-23 追記 — 4 種の答えは通った (by: judge)

`logs/verification-audit.jsonl` の 2026-12-19T07:22Z 以降 223 行で、一度も通っていなかった 6 種のうち新しい答えを返す 4 種は
30 回中 30 回受理された（`138f6ebeb3d3` 28.00 が 12、`cd67b7c18182` 64.00 が 11、`95c35ed597ff` 462.00 が 4、`9d798b136dbf` 24.00 が 3）。
残る 2 種（`181d786e349f`、`80fda566e313`）は 14 回とも棄権。全体の受理は 205 / 223（91.9%）。12-26 のゲートでの確認はこの読みで足りる。
