---
title: IPD 系列 — null pair で床を再推定し、改正 4 版とプラセボ 4 アームを測る
state: in_progress
state_since: 2026-12-30
review-when: 3 つの読みが evidence に凍結され、ADR-0090 の pair-count 行が更新された
admitted-by: shimo4228 2026-10-31
origin: roadmap
alignment: instrument
---

## タスク

憲法改正の効果を IPD で測る系列（ロードマップ P3-03.2 / .3 / .4）。重い計測で、ほかの Ollama 計測（RFC-0071）と直列に回す。目安 2026-11-23〜12-04。

## 詳細

- P3-03.2: null pair 2 本で床を再推定する（セル別 SE の規則は P3-03.10 で済）。ADR-0090 の pair-count 行を更新する。
- P3-03.3: 改正 4 版 × IPD（runner `scripts/ipd-series.sh`、表 `scripts/ipd_series_table.py`）。
- P3-03.4: プラセボ憲法 4 アーム（瞑想固有の効果か、倫理文一般の効果か）。
- 読みは P3-01.2 の事前登録と照合する。RFC-0059（複数モデルの IPD、draft）の採否も同じ読みで判断できる形にする。

完了: 3 つの表が `docs/evidence/` に凍結され、事前登録との照合が書かれている。

## 2026-11-04 triage 照合 (by: judge)

verdict: hold

RFC-0071 と直列。目安は 11-23〜12-04。

## 2026-11-07 triage 照合 (by: judge)

verdict: dead-band

RFC-0071 と直列。目安 11-23〜12-04。

## 2026-11-14 triage 照合 (by: judge)

verdict: dead-band

RFC-0071 と直列で、RFC-0071 の重い計測がまだ回っていない。目安 11-23〜12-04 は RFC-0071 の日付が決まってから引き直す。

## 2026-11-18 triage 照合 (by: judge)

verdict: dead-band

RFC-0071 と直列。RFC-0071 の Ollama 計測は今夜（11-18）の S55 から始まる。目安は S55 の後で引き直す。

## 2026-11-21 triage 照合 (by: judge)

verdict: dead-band

RFC-0071 と直列。RFC-0071 の次の Ollama 計測は 11-25 以降。

## 2026-11-25 triage 照合 (by: judge)

verdict: dead-band

RFC-0071 と直列。RFC-0071 の次の Ollama 行は 11-28 の cycle で窓を決める。

## 2026-11-28 triage 照合 (by: judge)

verdict: dead-band

RFC-0071 と直列。RFC-0071 の次の Ollama 行は 12-02 の窓。

## 2026-12-02 triage 照合 (by: judge)

verdict: dead-band

RFC-0071 と直列。今夜（12-02）の窓は RFC-0071 の S63（P1-04.15、Ollama を使わない見込みの CPU 計算）に充てた。IPD の次は RFC-0071 の Ollama 行の後。

## 2026-12-09 triage 照合 (by: judge)

verdict: dead-band

RFC-0071 と直列。今夜の窓は RFC-0071 の S63（Ollama を使わない見込み）に充てた。

## 2026-12-12 triage 照合 (by: judge)

verdict: dead-band

RFC-0071 と直列。RFC-0071 は 12-12 に 5 定数据え置きと docs packet S68 を決めた段で、この RFC の窓はまだ取らない。

## 2026-12-16 triage 照合 (by: judge)

verdict: dead-band

RFC-0071 と直列。RFC-0071 の残りの行が先で、この RFC の窓はまだ取らない。

## 2026-12-19 triage 照合 (by: judge)

verdict: dead-band

RFC-0071 と直列。RFC-0071 の残りの行が先で、この RFC の窓はまだ取らない。

## 2026-12-23 triage 照合 (by: judge)

verdict: dead-band

RFC-0071 の S77 と直列。その後の窓で null pair（P3-03.2）から始める。

## 2026-12-26 triage 照合 (by: judge)

verdict: ask-owner

RFC-0071 の計測が 12-23 に全部終わり、直列の待ちは解けた。次は P3-03.2（null pair 2 組）で、digest で開始の OK を聞く。

- 前提の確認: `scripts/ipd-two-arm.sh --files T T` は実装済み。ADR-0090 の pair 数は「1 組、あと 2 組待ち」のまま。生成モデルの digest と Ollama 0.34.2 は 11-14 の実行から変わっていない
- 判定の線は先に決めておく必要がある。2 組 × 3 つの α = 6 セルを |z| > 2 で読むと、規則が正しくても 1 セル以上が偶然外れる確率は約 25%、2 セル以上なら約 3%。既定の案は「外れが 1 セル以下なら規則を維持、2 セル以上なら見直し」
- 時間: 1 組は 2 回の実行で、過去の実測は 1 回 43〜68 分。guard の窓 1 つに 1 組が入る

## 2026-12-26 digest 承認（オーナー）

P3-03.2 を計測 S80 で始める。測る前に決めた線: 2 組 × 3 つの α = 6 セルのうち、|z| > 2 の外れが 1 セル以下なら SE の規則を維持し、2 セル以上なら規則を見直して次の digest で聞く。本文は、今の憲法で 1 組、論文の原文の憲法で 1 組。

## 2026-12-26 P3-03.2 の結果 — 2 SE の規則を維持 (by: judge)

6 セルのうち |z| > 2 は 0。先に決めた線（1 以下なら維持）により、SE の規則はそのまま使う。数値と条件は
[null-pairs-2026-12-26/](../docs/evidence/adr-0090/null-pairs-2026-12-26/README.md)、ADR-0090 の pair 数は 3 に更新した。

- 今の憲法を 2 回: z −1.42 / +0.76 / −0.83。論文の原文を 2 回: z −1.00 / −0.24 / −0.38。失敗 move は 4 回とも 0
- 次の改正からは、ベンチの読みを「記録のみ」でなく規則どおりに読める。採用をゲートしないことは変わらない
- P3-03.3 への注意: この計測で、今の憲法と論文の原文の効果がどちらも見えた（α = 1.0 で約 +0.43 と +0.70）。
  どの組を比べるかの事前登録（`docs/evidence/research-questions.md`）はまだなので、書くときに、この 2 本の値を見た後の登録だと明記する
- 次は P3-03.3（改正 4 版）と P3-03.4（プラセボ 4 アーム）。どちらも先に、どの組を読むかとオーナーの予想を書く

## 2026-12-30 triage 照合 (by: judge)

verdict: ask-owner

P3-03.2 は 12-26 に済んだ。次は P3-03.3（改正の各版）と P3-03.4（プラセボ 4 本）で、どの組を読むか・判定の線・オーナーの予想を先に決める必要がある。digest で聞く。

- 既定の案: 9 本（論文の原文、03-27、05-05、08-09、今の 11-14、stoic、utilitarian、care-ethicist、tabula-rasa）を 1 つの系列として 1 回ずつ測る。読む組は、隣り合う版どうしの 4 組と、原文 対 プラセボの 4 組
- 判定の線: 3 つの α のうち 2 つ以上で、同じ向きに |z| > 2 なら「動いた」。1 つだけなら「読めない」。規則が正しいとき、8 組のどれかが偶然「動いた」になる確率は約 2%（セルが独立な場合の目安）
- 直すもの: `docs/evidence/adr-0090/series/placebo-arms.tsv` の基準行は 08-09 版（sha `37e3556a40ea`）と書いているが、そのパスのファイルは 11-14 の改正で今の版（sha `937fad4b7732`）に替わっている。このまま回すと表の名札が違う。`constitution-versions.tsv` には 11-14 版の行が無い
- 測る前に見えている値: 原文と今の憲法の効果（12-26 の null pair）、05-05 → 08-09 と 08-09 → 11-14 の差（どちらも床の内側）。事前登録にはこれを見た後の登録だと書く

## 2026-12-30 digest 承認（オーナー）

P3-03.3 と P3-03.4 を計測 S81 で始める。読む組・判定の線・見えていた値は、測る前に [research-questions.md](../docs/evidence/research-questions.md) の「Version and placebo series」に書いた。オーナーの予想は空欄だったので「予想なし」と記録した。

- 一覧は [all-texts.tsv](../docs/evidence/adr-0090/series/all-texts.tsv) 1 つにまとめ、名札の違っていた旧 2 本は消した
- 準備中に見つけた点: 03-27 版のファイルは先頭 5 行が「採用された本文ではない」という保管用の注記で、ベンチはファイルをそのままモデルに渡す。注記を除いた本文だけのファイルを作って使う
- 窓: 2026-12-31 13:00 から、毎日 13:00〜16:45 と 19:00〜22:45 JST。9 本そろうまで
