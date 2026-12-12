---
state: accepted
state_since: 2026-12-12
origin: roadmap
title: insight の revise 提案に改訂本文を書かせ、土曜ゲートで元の skill と置き換えられるようにする
review-when: 改訂経路が main に入って 4 回の土曜ゲートが過ぎた、本番生成モデルが gemma4:e4b から替わる、または insight を止める
alignment: repair
admitted-by: shimo4228 2026-12-12
---

## Summary

週次の insight が `revise`（既存 skill の手直し）と判定したとき、理由をログに残して終わる代わりに改訂本文を書き、土曜ゲートに元の skill との差分で出す。承認されたものだけが元の skill と入れ替わり、元は `skills/.archive/` に残る。ADR-0111 が保留した案 B にあたる。

## Motivation

- skill store は 53 件のまま動いていない。命名段の答えは 2026-09-25〜12-04 の 11 回で `revise` 66 件（対象 20 skill）、`reconfirm` 9 件、`new` 1 件で、経験から出てくる変化はほぼ全部 `revise` だが、消費者がいない。
- ADR-0111 の命名段の反証条件（4 回連続で `new` = 0、`revise` 合計 10 件以上）は成立済み。案 B か命名段の撤去かを決める番になっている。
- [RFC-0066](0066-revise-text-one-shot-measurement.md) の標本 5 件を、オーナーは 5 件とも「使える」とした（2026-12-12、要約を読んだ答え）。
- ADR-0080 では、機構層を変えてよいのは修理と、固着が認められたとき。本件は後者で、変えるのは届いた変化の通り道だけで、skill の中身の向きは決めない。

## Guide-level explanation

土曜ゲートの insight 区分に「改訂」の項目が出る。1 項目に、変更理由、元と改訂の差分、**消えた点**、根拠の観察の件数を並べる。選択肢は承認か却下。承認すると改訂版が入り、元は archive に移る。却下すると元のまま何も変わらない。無人で書き換わる経路は作らない。

## Reference-level explanation

1. `insight --stage` のとき、命名段が対象つきで `revise` と答えたクラスタを対象 skill ごとに束ね、`insight.py::_write_one_revision` が改訂を 1 本書く。プロンプトは RFC-0066 で測ったもの（`config/prompts/insight_revision.md`）。束ねた理由は箇条書き、観察は id で重複を除いて渡す。対話の `insight`（`--stage` なし）は元を archive する手段が無いので改訂を書かない。
2. name と見出しは元のまま。description は改訂本文から書き直す（選択が読むのは description）。RFC-0066 は本文しか測っていないので、ここは未測定。
3. 抽出後の重複判定は通さない（最も近いのは必ず改訂元）。本文・description・禁止語の検査は新規と同じ。
4. 同名の skill が 2 本ある、またはその日に採用した skill が対象なら書かない（`path_unresolved`）。
5. staging の sidecar は `revises`（元のファイル名・sha256・変更理由・観察の件数）を持つ。`adopt-staged` は、元を `--archive-names` で組にしていない改訂と、元が変わった改訂を exit 2 で拒む。archive を決めるのはその FILE だけで、sidecar からは導かない（ADR-0097 D5）。
6. 監査は `insight-stages.jsonl` の `kind=insight_revision`（1 対象 1 行、書けなければ理由コード）。
7. 改訂は採用前の主題の台帳（`insight-staged.jsonl`）に書かない。却下した改訂が、同じ skill への次の改訂を novelty gate で止めないようにするため。
8. 月 1 回の identity は、staging に insight の候補だけがあるときはその横に並べて置く（`cli/staging.py::_JOINS`）。改訂がほぼ毎週 staged になるので、空を待つと回らなくなる。
9. 書けなかった改訂のうち、次週に同じ窓を読み直すのは LLM が答えなかったときだけ。
10. 土曜ゲートは `revision` 群（weekly-gate Step 4）。

### 消費計画と撤去条件

読むのは土曜ゲートで、改訂の提示数・承認数・却下数を 4 回ぶん見る。4 回で提示が 8 件以上あり、承認が 0 件なら経路を撤去して「記録のみ」に戻す。全部承認なら、差分を読めているかを確かめるために、承認済みから 3 件の全文をオーナーが読み直す。

## Drawbacks

- 土曜ゲートの読み量が増える（直近 4 回の run は 3 / 3 / 1 / 10 件。まとめると、これより減る）。
- **改訂を重ねると元の役目が薄れる。** 標本 5 件のうち 3 件で、元の問いや使う場面が消えた。根拠が 1 件だけの改訂もあった。差分に「消えた点」を必ず出すのはこのため。
- 改訂で skill 同士が似ていく可能性がある（最多の対象は 66 件中 10 件）。既存の混同対の読みで見る。

## Rationale and alternatives

- **何もしない（記録のみ）**: 66 件が使われないまま増える。
- **命名段を外す**: `revise` が新規候補としてゲートに届き、停止前の量（週 35 件前後）に戻りうる。
- **標本 5 件だけ手で入れ替える**: 一回きりで、次の週からまた溜まる。
- **無人で置き換える**: LLM の判定だけで値層が書き換わる。ADR-0080 の人間の接点に反する。

## Unresolved questions

- 書き直した description で選択の的中が変わるか。最初の数件をゲートで読んで判断する。

決めたこと: 元の本文の書き換えを許し、消えた点をゲートに出す（標本 5 件がこの形だった）。過去の 66 件は遡らず、導入後の run から始める。

## Status

accepted（2026-12-12）。オーナーが「Weekly-gate の項目にスキル改訂を入れといて」と指示した。実装は同じ変更に入る。

## Next action

導入後 4 回の土曜ゲートで「消費計画と撤去条件」を読む。
