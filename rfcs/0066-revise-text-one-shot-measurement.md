---
title: insight の revise 提案に改訂本文を一度だけ数件作らせ、使えるかを測る
state: done
state_since: 2026-12-12
review-when: 測定が evidence に凍結され、結論（案 B を起票する / ADR-0111 に「入れない」を残す）が記録された
admitted-by: shimo4228 2026-10-31
origin: roadmap
alignment: instrument
---

## タスク

ロードマップ P0-01.6。insight の revise 提案（2026-10 時点で消費者がいない）は、改訂本文まで作らせれば出口につなげられるかもしれない。これを一回限りの測定で確かめる。

## 詳細

- 凍結済みの revise 表（`docs/evidence/adr-0111/revise-table-2026-10-24.md`）から数件を選び、本番モデル（gemma4:e4b）に改訂本文を作らせる。Ollama を使うので JST 0 / 6 / 12 / 18 時とスケジュールセッションを避け、ほかのモデルと同居させない。
- 「使える / 使えない」の基準は、出力を読む前にこの RFC に追記して固定する。
- n は問いに要る最小にする（skill `measurement-discipline`）。

完了: 出力と判定が `docs/evidence/` に凍結され、案 B（revise を出口につなぐ）を起票するか、ADR-0111 に「入れない」を日付つきで残すかが決まっている。

## 2026-11-04 triage 照合 (by: judge)

verdict: ready

開始の OK を digest で聞く（S49、ローカルの計測）。

Ollama を使うのでローカル（Agent worktree）。「使える」の基準は著者が決める項目なので、既定案（異なる target skill から 5 件、審判はオーナー、5 件中 3 件以上で案 B を起票する提案）を置き、承認の後に基準をこの RFC に追記してから生成する。

## 判定基準（2026-11-04、読みの前）

オーナーが 2026-11-04 の triage digest で承認した既定。生成の前にここへ固定し、出力を読んだ後に変えない。

- 標本: 凍結済みの revise 表（`docs/evidence/adr-0111/revise-table-2026-10-24.md`、21 行）から、**異なる target skill の 5 件**。同じ target が複数行あるときは最新の行を使う。選び方は生成 script（`scripts/rfc0066_revise_text_once.py`）に固定する
- 1 件の「使える」: オーナーが既存 skill 本文と改訂本文を並べて読み、次の 3 つをすべて満たすと判断したもの — (1) 既存の trigger（いつ使うか）を壊さない (2) change reason が本文に反映されている (3) そのまま採用してよい。審判はオーナーで、LLM judge は使わない
- 決め方: 5 件中 3 件以上が「使える」→ 案 B（revise を出口につなぐ）を起票する提案。1 件以下 → ADR-0111 に「入れない」を日付つきで残す提案。2 件 → 「入れない」側（決め手不足）
- 判定はオーナーが土曜ゲートで行う。evidence の判定欄は空欄で凍結する

## 2026-11-04 検収 (by: judge)

S49（[packet](../docs/plans/rfc-0066-s49-revise-text-measurement.md)）を main に取り込んだ（判定基準 `6518ecd7`、出力 `b8e4c3f9`）。判定基準の commit は出力より前にある。[docs/evidence/rfc-0066/](../docs/evidence/rfc-0066/README.md) に 5 件の既存 skill 全文と gemma4:e4b の改訂本文が並び、判定欄は空。標本は凍結表 21 行から異なる target を新しい順に 5 件で、5 件とも revised（辞退 0、失敗 0）。生成は 19:06〜19:15 JST、ほかのモデルは載っていなかった。オーナーが土曜ゲートで判定欄を埋めると、判定基準節の決め方で結論が出る。

## 2026-11-07 triage 照合 (by: judge)

verdict: ask-owner

判定欄（`docs/evidence/rfc-0066/README.md` の 5 件）はまだ空。オーナーが判定を埋めると、判定基準節の決め方で結論が出る。digest で埋めてもらう。

## 2026-11-11 triage 照合 (by: judge)

verdict: ask-owner

判定欄（`docs/evidence/rfc-0066/README.md:17` と各件の判定行 5 つ）はまだ空。11-07 の digest から持ち越し。今回の digest で再び聞く。

## 2026-11-11 digest (by: judge)

判定欄の問いは答えが無く、据え置いた。次の digest に持ち越す。

## 2026-11-14 triage 照合 (by: judge)

verdict: ask-owner

判定欄（`docs/evidence/rfc-0066/README.md:17` と各件の判定行）は空のまま。11-07 と 11-11 の digest で聞いて答えが無かった。同じ問いを毎回出すのをやめ、判定欄が埋まったら triage が拾う形にするかを今回の digest で聞く。今朝の insight も revise 3 件を出していて（消費者なし）、問いの前提は生きている。

## 2026-11-14 著者回答 (by: owner)

triage digest 2026-11-14 を推奨どおり承認: 照合先は「`docs/evidence/rfc-0066/README.md` の判定行が埋まった」。それまでの cycle は dead-band として問わない。

## 2026-11-18 triage 照合 (by: judge)

verdict: dead-band

照合先（`docs/evidence/rfc-0066/README.md` の判定行「5 件中 ___ 件」）は空のまま（著者回答 11-14 のとおり、埋まるまで問わない）。

## 2026-11-21 triage 照合 (by: judge)

verdict: dead-band

照合先（`docs/evidence/rfc-0066/README.md:17` の判定行「5 件中 ___ 件」）は空のまま。

## 2026-11-25 triage 照合 (by: judge)

verdict: dead-band

照合先（`docs/evidence/rfc-0066/README.md` の判定行「5 件中 ___ 件」）は空のまま。

## 2026-11-28 triage 照合 (by: judge)

verdict: dead-band

照合先（`docs/evidence/rfc-0066/README.md` の判定行「5 件中 ___ 件」）は空のまま（11-14 の著者回答のとおり、埋まるまで問わない）。

## 2026-12-02 triage 照合 (by: judge)

verdict: dead-band

照合先（`docs/evidence/rfc-0066/README.md:17` の判定行「5 件中 ___ 件」）は空のまま（11-14 の著者回答のとおり、埋まるまで問わない）。

## 2026-12-09 triage 照合 (by: judge)

verdict: dead-band

`docs/evidence/rfc-0066/README.md:17` の判定行「5 件中 ___ 件」は空のまま（埋まるまで問わない — 11-14 の著者回答）。

## 2026-12-12 triage 照合 (by: judge)

verdict: dead-band

`docs/evidence/rfc-0066/README.md:17` の判定行「5 件中 ___ 件」は空のまま（埋まるまで問わない — 11-14 の著者回答）。

## 2026-12-12 著者回答 (by: owner)

5 件すべて「使える」（○）。判定基準節の決め方（3 件以上）により、案 B（revise を出口につなぐ）の起票を提案する。

- 読み方の違い: 基準は「既存 skill 本文と改訂本文を並べて読む」だったが、オーナーは Claude が書いた短い要約（元 / 改訂 / 失われる点）を 1 件ずつ見て答えた。全文はリンクで示した。5/5 は要約に対する答えとして読む。
- 要約に書いた損失: 1 件目は元の 2 つの問い、2 件目は専門性の誇示の見分け、3 件目は「実践」の軸と「記憶の保持」の場面が改訂で消えている。3 件目の根拠の観察は 1 件。
- 別の根拠: ADR-0111 の命名段の反証条件（4 回連続の週次 run で `new` = 0、`revise` 合計 10 件以上）も、2026-10-30 / 11-06 / 11-13 / 11-20 の 4 回で成立している（`new` 0、`revise` 2 + 6 + 3 + 3 = 14。`insight-stages.jsonl` の集計、2026-12-12）。

結論: 案 B を [RFC-0084](0084-insight-revise-to-gate.md) として起票した。本 RFC は done。
