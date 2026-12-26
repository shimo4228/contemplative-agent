---
title: Mac での 1 回ずつの計測（較正定数・eval baseline・novelty replay・ECE・null pair・全件再埋め込み）
state: done
state_since: 2026-12-26
review-when: 各行の 1 回の読みが evidence に凍結され、行ごとに「動かす / 据え置き」が書かれた
admitted-by: shimo4228 2026-10-31
origin: roadmap
alignment: instrument
---

## タスク

Ollama を使う重い計測のうち、IPD 系列（RFC-0072）以外をまとめる。どれも 1 回の読みで決めることがはっきりしていて、観察期間を待たない。

## 詳細

実行の規則: Ollama のモデルは 1 つずつ直列に載せ、JST 0 / 6 / 12 / 18 時とスケジュールセッションを避ける。目安は 2026-11-09〜13（日付は空き窓の都合で、待つ理由ではない）。

持つ行と読み:

- P1-06.1: 契約キットを runtime で 1 回流す。
- P1-04.11: eval baseline を取り直す（smoke 1 行から）。
- P1-04.15 → P1-04.8: insight / dedup の較正定数を現 register で再読し、CONFIGURATION の閾値表の較正列を埋める。
- P1-04.13: 抽出前 novelty gate の冗長性を gemma の replay 1 回で読む。
- P3-03.9: RFC-0041 形 A の lab 4 段。RFC-0041 は withdrawn なので、測る意味があるかを最初に 1 行で確かめる。
- P1-15.4: score の再採点での ECE と、4 段ラベルの位置バイアス（2 順 × 2 run）。
- P3-02.3: pairwise cosine のための全件再埋め込み。
- P3-04.9: identity 再導出の null pair（3 run 以上、home の copy で）。
- P3-04.8: cosine 列（`--embed`）。live の 1 行目は次の identity staging で書かれる（この部分だけ観察待ち）。
- P3-01.3: source-pattern-age 軸（私的ログから。Ollama 不要）。

完了: 各行の読みが `docs/evidence/` にあり、行ごとに判断が書かれている。

## 2026-11-04 triage 照合 (by: judge)

verdict: hold

目安は 11-09〜13（本文のとおり、日付は空き窓の都合）。行が 10 あり、1 session に収まらない。次の cycle で、Ollama を使わない行（P3-01.3）と、決めることが 1 行で書ける行から packet に切る。

## 2026-11-07 triage 照合 (by: judge)

verdict: hold

目安 11-09〜13。Ollama を使うローカル計測なので、水曜（11-11）の cycle が空き窓に合わせて packet に切り、Agent（worktree）で直列に回す。最初は Ollama 不要の P3-01.3。

## 2026-11-11 triage 照合 (by: judge)

verdict: ready
対象は P3-01.3 だけ。

P3-01.3 の元パターン年齢の軸は Ollama 不要で、入力が揃っていることを確かめた: `audit.jsonl` の insight 行 1,183 件が `source_ids` を持つ、`skill-selection-*.jsonl` は 125 本。live の skill の frontmatter には `source_ids` が無い（P3-05.8 の backfill は RFC-0067 側）ので、採用行から辿る。Agent build（S53、packet `docs/plans/rfc-0071-s53-source-pattern-age.md`）に出す。残りの Ollama 行は 1 本ずつ後の cycle で。

## 2026-11-11 検収 (by: judge)

P3-01.3 の元パターン年齢の軸を、残す script（`scripts/source_pattern_age.py`、手動実行のみ）で読んだ（S53、[packet](../docs/plans/rfc-0071-s53-source-pattern-age.md)、`7303c7b0` + 差し戻し `b6124ea8`、ff-only）。読みは [docs/evidence/rfc-0071/source-pattern-age-2026-11-11.md](../docs/evidence/rfc-0071/source-pattern-age-2026-11-11.md)（`reanalysis: private-rows`、判定文なし）。辿れた選択は全期間 61,725 / 64,623、直近 4 週 18,038 / 18,166。差し戻し 1 回（別プロセスの review の指摘 2 件を採用: 退役した skill と同じ名前の再採用で選択が `name_ambiguous` に落ちる潜在の誤り、3 本目の窓の件数差の記載漏れ）。判断役の verify exit 0。同じ軸の一回限りの読みが 2026-10-31 に既にあった（`docs/evidence/adr-0124/source-pattern-age-20261031.md`、方法が 5 点違う）ので、今回を 1 回目と 2 回目のどちらに数えるかを digest で聞く。残りの行（Ollama を使う計測）は accepted のまま、1 本ずつ後の cycle で。

## 2026-11-11 著者回答 (by: owner)

triage digest 2026-11-11 を推奨どおり承認。P3-01.3 の元パターン年齢の軸は、2026-11-11 の読み（S53、`scripts/source_pattern_age.py`）をこの script での 1 回目と数える。2 回目は 2027-02 の四半期の読みで同じ script を使い、その後に判定文を書く。2026-10-31 の一回限りの読み（`docs/evidence/adr-0124/source-pattern-age-20261031.md`）は方法が 5 点違う参考の読みとして残る。

## 2026-11-14 triage 照合 (by: judge)

verdict: ask-owner

P3-04.8 の観察待ちの部分は成立した: identity staging（2026-11-07）で `logs/identity-drift.jsonl` に live の 1 行目が書かれた（verdict ok、cosine 0.8751）。今日のゲートでこのログを census に登録した（`bdd91baa`）。残りの Ollama 計測（P1-06.1、P1-04.11、P1-04.15→.8、P1-04.13、P3-03.9、P1-15.4、P3-02.3、P3-04.9）は目安 11-09〜13 を過ぎて未着手。本番機で Ollama を使うので、いつ回すかを今回の digest で聞く（既定: 次の guard 窓で P1-06.1 と P1-04.11 から Agent build に出す）。

## 2026-11-14 著者回答 (by: owner)

triage digest 2026-11-14 を推奨どおり承認: P3-04.8 は済（2026-11-07 の live 1 行目、cosine 0.8751）。残りの計測は今夜の guard 窓（19:00 JST 以降）から P1-06.1 + P1-04.11 を S55 として出す。

## 2026-11-18 triage 照合 (by: judge)

verdict: ready
承認済みの dispatch（11-14 の著者回答）。

11-14 の著者回答（S55 = P1-06.1 + P1-04.11 を 19:00 JST 以降の guard 窓で）は、11-14 の窓では改正セッションと重なって出せなかった。今日（11-18）の 19:00 JST 以降に S55 を Agent build（worktree、opus）で出す。packet は `docs/plans/rfc-0071-s55-contract-kit-eval-smoke.md`（build の最初の commit）。Ollama を叩くのは 19:00〜22:45 JST に限る。

## 2026-11-18 検収 (by: judge)

P1-06.1 と P1-04.11 を読んだ（S55、[packet](../docs/plans/rfc-0071-s55-contract-kit-eval-smoke.md)、`bd7b19d1` + 差し戻し `7ca56a57`、ff-only）。Ollama を使ったのは 19:07〜19:17 JST の eval run だけ。判断役の verify は exit 0（6502 passed）。別 process の review は 4 件で 3 件を採用（読みメモの絶対パス、probe のコードがメモに無く再現できない、行範囲の 1 行ずれ）し、差し戻し 1 回で解消。採らなかった 1 件は commit 本文の書き方（この run を baseline 承認に回せると書いた点。メモ本文は中立で、回すかは判断役が決める）。

- P1-06.1: [contract-kit-runtime-2026-11-18.md](../docs/evidence/rfc-0071/contract-kit-runtime-2026-11-18.md)。`OllamaBackend`（`src/contemplative_agent/core/llm/ollama.py:166`）は static 段で 7 PASSED / 1 SKIPPED。STATUS の `--require runtime` は exit 1 だが、原因は backend でなくキット v2 が static 段の検査しか持たないこと（`src/contemplative_agent/testing/backend_contract.py:470-486`）で、どの backend でも同じになる。判断役が同じコマンドで再現した。受入コマンドを `--require static` に言い直すか、キットに runtime 段を足すかを次の digest で聞く。
- P1-04.11: [eval-smoke-2026-11-18.md](../docs/evidence/rfc-0071/eval-smoke-2026-11-18.md)。12 ケース × 1 サンプル、run `20261118T100717Z`。11 DRIFTING / 1 DEVIANT、`register_natural` は 0/12（09-12 の baseline も 0/36）。fixture は 2026-08-08 の snapshot（skill 45 本、本番は 53 本）。この run は baseline 承認に回さない: サンプル数 1 が比較の欄（`evals/compare.py:39-50`）に入り、以後の既定の 3 サンプルの run と比べられなくなるのと、古い fixture を測っているため。`check_staleness.py` は STALE でなく acknowledged の枝 + re-baseline の勧告で exit 1。ROADMAP が書く `--json` は無い。

state は accepted のまま。残りの Ollama 計測（P1-04.15→.8、P1-04.13、P3-03.9、P1-15.4、P3-02.3、P3-04.9）と、RFC-0012 の採択後の shadow 読みは、1 本ずつ後の cycle で直列に出す。

## 2026-11-21 triage 照合 (by: judge)

verdict: ask-owner

11-18 の検収が残した問い（P1-06.1 の受入コマンドを `--require static` に言い直すか、キットに runtime 段を足すか）を digest で聞く。キット v2 は static 段の検査しか持たない（`src/contemplative_agent/testing/backend_contract.py:470-486`）。残りの Ollama 行（P1-04.15→.8 から）は、今日は RFC-0070 の運用作業が Ollama を触るので出さず、11-25 の guard 窓の cycle で 1 本ずつ。

## 2026-11-21 著者回答 (by: owner)

triage digest 2026-11-21 を推奨どおり承認: P1-06.1 の受入を `--require static` に言い直し、S55 の読み（[contract-kit-runtime-2026-11-18.md](../docs/evidence/rfc-0071/contract-kit-runtime-2026-11-18.md)、static 7 PASSED / 1 SKIPPED）で済とする。キットに runtime 段は足さない（sibling の 2 本は凍結中で、流す相手がいない）。state は accepted のまま（残りの Ollama 行がある）。

## 2026-11-25 triage 照合 (by: judge)

verdict: hold

今夜（11-25）の guard 窓は RFC-0012 の採択後 shadow 読み（S59）に充てる。12-12 のゲートが読む期限のある方を先にした。残りの Ollama 行（P1-04.15 → P1-04.8 から）は次の空き窓で 1 本ずつ。窓は 11-28 の土曜 cycle（weekly-gate Step 8）で決める。

## 2026-11-28 triage 照合 (by: judge)

verdict: hold

今日の guard 窓（13:00〜16:45 JST）は RFC-0070 の Ollama 行に充てる（オーナー同席の作業を先にする）。残りの Ollama 行（P1-04.15 → P1-04.8 から）は 12-02（水）の cycle の後、19:00〜22:45 JST の窓で 1 本。

## 2026-12-02 triage 照合 (by: judge)

verdict: ready

対象は P1-04.15 だけ（11-28 の照合が 12-02 の窓に置いた行）。前提を確かめた: `grep -c '2026-1' src/contemplative_agent/core/thresholds.py` → 0、`docs/CONFIGURATION.md` の Threshold Registry で `SIM_UPDATE` / `DEDUP_IMPORTANCE_FLOOR` の Calibrated は `—`、本番の `knowledge.json` は 18,175 行で embedding を持たず、ベクトルは `pattern-embeddings.sqlite`（Ollama を使わない CPU 計算の見込み）。D-P0-01-1 = A（`docs/plans/roadmap-2026-10/decisions.md:182`）なので insight 側も読む。S63 として Agent build（worktree、opus）に出した。重い計算は 19:00〜22:45 JST。読みメモまでで、動かすか据え置きかの判定は次の digest。

## 2026-12-09 triage 照合 (by: judge)

verdict: ready

12-02 に出した S63 の build は packet の commit（`f58f364b`）だけを残して止まっていた（判断役 session の終了で Agent build も止まる）。同じ packet で Agent build（worktree、opus）を再開した: 新しい worktree を `f58f364b` に合わせ、読みメモの名前を `threshold-reread-2026-12-09.md` に、store のコピーは 18:00 JST の定時セッションの前に、重い計算は 19:00〜22:45 JST。古い worktree と branch は消した（commit は新しい branch に残る）。判定（動かす / 据え置き）は読みの検収の後の digest。

## 2026-12-09 検収 (by: judge)

S63（P1-04.15: insight / dedup の較正定数を今の store で 1 回読み直す）を main に取り込んだ（`e0c117ad`..`1c15cc93`、ff-only）。packet は [`docs/plans/rfc-0071-s63-threshold-reread.md`](../docs/plans/rfc-0071-s63-threshold-reread.md)、読みメモは [`docs/evidence/rfc-0071/threshold-reread-2026-12-09.md`](../docs/evidence/rfc-0071/threshold-reread-2026-12-09.md)、スクリプトは `docs/evidence/rfc-0071/threshold_reread.py`。store のコピーは 2026-12-09 17:09:52 JST（定時セッションなし）に取り、重い計算は 19:00:42〜19:01:02 JST（19.7 s、最大 RSS 3.29 GB、Ollama なし）、コピーは読み終えて消した。

主な読み（2026-04-17 → 2026-12-09、判定の文なし）: live 候補 97 → 17,369。`SIM_DUPLICATE` 0.90 — 全ペアの最大 cosine 0.8980 → 0.9262、≥0.90 のペア 0 → 3（1.5 億ペア中）。`SIM_UPDATE` 0.80 — ≥0.80 のペア 86 → 1,005。`DEDUP_IMPORTANCE_FLOOR` 0.05 — 床を通る候補 7,261 / 17,369（41.8%）、床の位置は P10〜P25 → P50〜P75（effective_importance は ADR-0056 で純粋な時間減衰に変わっている）。`CLUSTER_THRESHOLD_INSIGHT` 0.70 — 全 live 集合で 29 → 4,961 群、本番が実際に clustering する `.last_insight` 以降の窓（n=418）では 230 群 / ≥3 が 45 / 最大 12。`MIN_PATTERNS_REQUIRED` 3 — 0.70 でのサイズ 2 / 3 / 4 の群は窓で 57 / 24 / 12。

検収: 判断役の verify は先頭で exit 0（6595 passed）。別 process の review は初回 correctness 1 件（「dedup scope」と名付けた読みが本番の dedup の比較集合でない — 採用、差し戻し 1 回で改名と下限の注記）、再 review 3 件（列挙の入れ子の崩れ、`is_live` の pool の引用行、生き残りの注記が ≥0.80 で言い過ぎ — 判断役の差し戻し文に由来するので判断役が `1c15cc93` で直した）。optional（`--asof` を importance の計算に通す、`--check` の行列の作り方、3,000 行の照合の再実行手段、JSON の鍵の改名の記録）は採らない。`merge_sweep` と本番 `_merge_clusters` の等価は 1,500 行の照合と review の読みで確認。

残り: 5 定数の「動かす / 据え置き」の判定は次の digest で聞く。そのとき一緒に、`SIM_DUPLICATE` の記録の食い違い（較正メモは当時 0.92・推奨 0.88、commit `57837de5` で 0.90、docstring と `docs/CONFIGURATION.md` の行は「2026-04-17 (97 patterns)」）と、`src/contemplative_agent/core/thresholds.py:34` が存在しない `docs/evidence/adr-0019/` を引いている点を、docstring と Calibrated 列を書く後続 packet で直すかを聞く。この RFC の他の行（eval baseline・novelty replay・ECE・null pair・全件再埋め込み）は残る。

## 2026-12-12 著者回答 (by: owner)

triage digest 2026-12-12 を推奨どおり承認: 5 定数（`SIM_DUPLICATE` 0.90、`SIM_UPDATE` 0.80、`DEDUP_IMPORTANCE_FLOOR` 0.05、
`CLUSTER_THRESHOLD_INSIGHT` 0.70、`MIN_PATTERNS_REQUIRED` 3）はすべて据え置く。12-09 の読みはどの定数にも固着の兆候を
示していない。記録の食い違い（`src/contemplative_agent/core/thresholds.py:30-34` が存在しない `docs/evidence/adr-0019/` を
引く、`docs/CONFIGURATION.md` の較正日が 2026-04-17 のまま）は、値を変えない docs だけの packet S68 で直す。
この RFC の他の行（eval baseline・novelty replay・ECE・null pair・全件再埋め込み）は残る。

## 2026-12-12 検収 (by: judge)

S68（較正定数の出典と較正日の記述を 12-09 の再読に向け直す。値は変えない）を main に取り込んだ（`fd4032e8`..`0122fa53`、ff-only。packet は [`docs/plans/rfc-0071-s68-threshold-docs.md`](../docs/plans/rfc-0071-s68-threshold-docs.md)）。`core/thresholds.py` の docstring は存在しない `docs/evidence/adr-0019/` を引かなくなり、4 定数に再読日と代表値を持つ。`docs/CONFIGURATION.md` の Threshold Registry は 4 行の Calibrated 列が `2026-12-09 (17,369 live candidates), kept`、`MIN_PATTERNS_REQUIRED` の行を足した。

- 検収: build の branch は `origin/main` から切られていたので判断役が main へ rebase した。判断役の verify は rebase 後の先頭で 1 failed（`notes_ref`: 判断役が今日書いた `rfcs/0055:185` と `rfcs/0073:147` の、gitignore された作業メモへの参照 — build の diff ではない）。判断役が `af973d00` で直し、同じテスト 61 件が通った。full verify は S67 の検収の verify が main の先頭を含めて回す
- 別 process の review（`/code-review` medium）: correctness 0 件。optional 6 件のうち 4 件を判断役が `c1a45a32` で採った（`MIN_PATTERNS_REQUIRED` を `scripts/docs_consistency_scan.py` の `THRESHOLD_SOURCES` に足して表の値を機械で照合 / 行を insight に限ると明記（`core/constitution.py:24` にも同名の 3 がある、再読の外）/ 初回較正の出典 `docs/evidence/adr-0009/threshold-calibration-20260417.md` を表に戻す / docstring のペア数に「dedup が到着時に落とした後」を添える）。採らない: `MAX_BATCH` の Calibrated 列（再読は定数として読んでいない）、「production store」の語（コピーで読んだ）
- build の判断役への問い 2 件: (1) 新しい行を機械照合するか → 上のとおり照合する（代理決定）。(2) Re-read 列の「at an embedding-model change」→ そのまま受け入れた（代理決定。`MAX_BATCH` の「at a model change」と同じ形）
- 残り: この RFC の他の行（eval baseline・novelty replay・ECE・null pair・全件再埋め込み）

## 2026-12-16 triage 照合 (by: judge)

verdict: dead-band

S68 で 5 定数の記録を直した。残る行（eval baseline・novelty replay・ECE・null pair・全件再埋め込み）は未着手。

## 2026-12-19 triage 照合 (by: judge)

verdict: ask-owner

次の行は P1-04.13（抽出前の novelty gate が後段の duplicate judge と重なるかを 1 回読む）。`logs/insight-novelty.jsonl` では 2026-12-18 の run で 165 群中 157 群（95%）を前段が止めており、直近 12 回も 85〜99%。前段を外した arm と本番を比べる計測なので、正解の定義と標本の既定を digest で聞く。

## 2026-12-19 著者回答

P1-04.13 の測り方を既定どおり承認（triage digest 2026-12-19）: 12-18 に前段が止めた 157 群から無作為に 30 群を、前段を飛ばして後段まで流す。後段も通った候補が 2 件以下なら前段は重なっていると読み、計算の節約のためと明記して残す。3 件以上なら通った候補をオーナーが読む。S76 として出した。

## 2026-12-19 検収 (by: judge)

S76 を main に取り込んだ（[packet](../docs/plans/rfc-0071-s76-novelty-gate-redundancy.md)、`cd94e370`、ff-only）。30 群のうち、新しい skill は 0、既存 skill の改訂は 21 群（12 本）、naming で止まったものは 9（[読み](../docs/evidence/rfc-0071/novelty-gate-redundancy-2026-12-19.md)）。

- 「通った」に改訂を数えるかで分岐が変わったので著者に聞き、新しい skill だけを数えると決まった（2026-12-19、A）。gate は据え置き。理由は計算の節約で、ADR-0111 に注記した
- 別 process の review は要修正 2 件（節約の見積もりの範囲、戻し方の commit 名）。どちらも採り、判断役が直した。full verify は先頭で exit 0（6712 passed）
- P1-04.13 は閉じた。残る行は P1-04.15→.8、P3-03.9、P1-15.4、P3-02.3、P3-04.9 のうち未着手のもの

## 2026-12-23 triage 照合 (by: judge)

verdict: ask-owner

残りの行を実物と照合した。12-19 の検収が「残る行」に入れた P1-04.15→.8 は 2026-12-12 に済んでいる（5 定数は据え置き、記録は S68）。

- P3-02.3（全件再埋め込み）と P3-04.9（identity の null pair）: 未着手。手順は `docs/evidence/regimes/README.md` と `docs/evidence/identity-drift/README.md` にあり、どちらも読むだけの計測。1 本の packet（S77）で出す案を digest で聞く
- P1-15.4: 再採点での ECE は 2026-12-12 の 3 回目の読みで出た（0.161、加重 0.137、`docs/evidence/rfc-0046/README.md`）。残りは 4 段ラベルの位置バイアスだけ。t = 0.3 は今のラベルの順で選び、同じ順で 2 回目も維持を確かめたので、偏りがあっても閾値に織り込まれていて、読みで変わる決定が無い。閉じる案を聞く
- P3-03.9（RFC-0041 形 A の lab）: RFC-0041 は withdrawn。形 A の enum（same / revises / none）と同じ答えは、命名段の `reconfirm` / `revise` / `new` が本番で出していて、改訂の経路（RFC-0084）が 12-19 に 5 件を通した。測らずに閉じ、lab script を消す案を聞く
- P1-04.11（eval baseline）: S55 の smoke は baseline に回さないと決めた。最後の baseline は 2026-09-12（102 日前）、fixture は skill 45 本の頃のもの。使うのはモデルを替えるときだけ（`docs/runbooks/model-swap.md:12` に取り直しの行がある）。この RFC では閉じ、そのときに取り直す案を聞く

## 2026-12-23 digest 承認（オーナー）

3 行を閉じ、残る 2 行を S77 で始める。

- P3-03.9: 測らずに閉じた。理由は RFC-0041 の同日の節。lab script とテストは消した
- P1-15.4: 測らずに閉じた。残っていたのは 4 段ラベルの位置バイアスだけで、t = 0.3 は今のラベルの順で選び、同じ順で維持を確かめたので、偏りは閾値に織り込まれていて、読みで変わる決定が無い。**ラベルの順か採点の問いを変えるときに測る**
- P1-04.11: 今は baseline を取り直さずに閉じた。使うのは生成モデルを替えるときだけで、`docs/runbooks/model-swap.md` の手順に取り直しの行がある
- P3-02.3 と P3-04.9: S77（読むだけの計測、閾値は決めない）で始める。2 行が済めばこの RFC は done にでき、次は RFC-0072 の P3-03.2

## 2026-12-23 検収: S77（P3-02.3、P3-04.9）(by: judge)

2 行とも計測が済み、main に入った（`26b887cc`..`d245bb30`、packet は [S77](../docs/plans/rfc-0071-s77-reembed-identity-null.md)）。レビューは 2 回、指摘 3 件をすべて採った。

- P3-02.3: 全 20,336 行を埋め込み直した。平均 cosine は全行で 0.5517（07-02）→ 0.5749（08-15）→ 0.5859（10-23）。旧い記録の 0.55 → 0.58 は ADR-0071 の計器と同じ間引き方で再現した（0.5517 → 0.5758）。Ollama の版の差は 0（保存済みのベクトルと bit 単位で一致）。数字と限界は [regimes README](../docs/evidence/regimes/README.md)
- P3-04.9: null pair は 0.9057〜0.9220（3 回の生成）。採用済みの 4 対は 0.8115 / 0.9240 / 0.9213 / 0.8751、テンプレート 11 本と現行は 0.4912〜0.6265。対ごとに跨ぐ装置の変更は [identity-drift README](../docs/evidence/identity-drift/README.md)

計測の行はこれで全部終わった。state は accepted のまま置く。review-when の「行ごとに動かす / 据え置き」のうち、次の 2 つがオーナーの決定を待つので、次の digest で聞く。

- ADR-0124 の Q3 (b)(c): 「null pair ができたら固定する」が成立した。identity の「変わった / 変わっていない」の線をどう引くか
- `docs/evidence/regimes/regimes.json` に、2026-10-24 の蒸留の窓の変更（`86a88981`、`knowledge.patterns` に効く）の行が無い。足すか

## 2026-12-26 triage 照合 (by: judge)

verdict: ask-owner

計測の行は 12-23 の S77 で全部終わっている。残りはオーナーの決定 2 つで、digest で聞く。2 つが決まって書き込みが済めば done。

- ADR-0124 の Q3 (b)(c): 線を同一入力の反復 3 組の最小値 0.9057 に置く案。採用済みの 4 対は 0.8115 / 0.9240 / 0.9213 / 0.8751 で、2 番目と 3 番目が線の内側、1 番目と 4 番目が外側。外側が 2 対続いた所は無いので、「変化」の条件はまだ成立しない。限界: 3 組は 3 回の生成を分け合っていて独立ではなく、反復は 2026-12-23 の corpus と今のモデルだけのもの
- `docs/evidence/regimes/regimes.json` に、2026-10-24 の蒸留の窓の変更（`86a88981`）の行を足す案。merge は 11:34Z、その後の最初の蒸留は 18:30Z（`snapshots/distill_20261024T183005030424Z`）

## 2026-12-26 digest 承認（オーナー）

残っていた 2 つの決定が出て、書き込みも済んだ。この RFC は done。

- ADR-0124 の Q3: 線を同一入力の反復 3 組の最小値 0.9057 に固定した（ADR の 2026-12-26 の注記）
- `docs/evidence/regimes/regimes.json` に R38（2026-10-24 18:30Z、蒸留の窓）を足し、`intervals.*` を同じ公開データ（2026-10-30 の sync）で作り直した
