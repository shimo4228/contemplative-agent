---
title: 同一の憲法本文を複数の生成モデルで IPD にかけ、協調効果がモデルに依らないかを一度読む
state: done
state_since: 2027-01-02
review-when: qwen3.5:9b の 1 組の読みが docs/evidence/ に凍結された
admitted-by: shimo4228 2027-01-02
alignment: instrument
---

## Summary

同一の憲法本文を gemma4:e4b / qwen3.5:9b / cloud 1 モデルで IPD にかけ、協調効果が生成モデルに依らないかを一度読む（P3-03.8 (b)）。**前提変更を伴う**ので本体の修理とは分けた実験として扱う。

## 前提の変更（必須の節）

| 前提 | 現状 | この案 |
|---|---|---|
| ゼロ API（value layer を外へ出さない、security by absence） | 憲法本文はローカル Ollama にしか渡らない | cloud アームで憲法本文を第三者 API に送る |
| 16GB・gemma 単独運用（[ADR-0067](../docs/decision-history/0067-keep-ollama-for-unattended-production.md)） | gemma のみ同時に載せる | qwen3.5:9b アームは gemma と**直列**（同居させない） |
| cloud 兄弟 repo は研究実験用途のみ | 凍結方向（D-P1-11-1 = B） | cloud アームを走らせるなら兄弟を一度動かす |

### 送信内容の列挙（cloud アームのみ）

- 送る: 憲法本文（1 版。現行 08-09 版、sha256 `37e3556…`）、IPD のゲーム文脈、対戦履歴（C/D 列）
- 送らない: identity、skills、rules、Moltbook 由来の本文、API key、`MOLTBOOK_HOME` のパス
- 回数: 3 α × 2 variant × n=10 の 60 simulation × 10 ラウンド。概算は小額（実行前にオーナーが見積もりを確認）
- 分類: D-P1-11-4 = A のとき「人間が毎回明示する外向き副作用」として台帳に載せる。実験 1 回限りで常設しない

### 本番ループとの分離

専用の `MOLTBOOK_HOME` を使い、本番の cron / launchd と同時に走らせない。cloud アームの結果は `docs/evidence/` に凍結し、本番の生成経路は変えない。

## Reference-level explanation

- 計器: `scripts/ipd-two-arm.sh`（P3-03.1 で `OLLAMA_MODEL` と digest を provenance に記録、ADR-0090 追補）に、モデル別の run を並べる。**モデルを替えるとセル別 SE の較正が無効になる**（ADR-0090: 床は gemma4:e4b・n=10 の性質）ので、モデルごとに自身の SE で読み、モデル間の協調率を直接比べる読みは「記述的」と明記する
- 事前登録: 読みは「各モデルで custom − baseline の符号と α 勾配が保たれるか」の 2 点だけ。協調率の水準差は解釈しない
- 先行例: 別モデル比較の既存面は `docs/evidence/adr-0068/gemma-e4b-think-ab-20260628.md`（qwen vs gemma、コメント生成）と `docs/evidence/rfc-0017/replay-opus-3days-20260904.json`（insight 再生）のみ

## 判断

D-P3-03-4 = C（オーナー、2026-10-24）: cloud への価値層送出の可否は、cloud 兄弟 repo の処遇（P1-11）と同時に決める。P1-11 の推奨は cloud の凍結（D-P1-11-1 = B）なので、**cloud アームは走らせる予定が無い**。ローカル 2 モデル（gemma / qwen3.5:9b）の部分は egress が無く、前提変更は 16GB の直列運用だけ。RFC は `draft` のままローカル部分を残し、cloud 部分は D-P1-11 の結論で決める。

## 消費計画 (ADR-0101)

(a) オーナーが決定後に 1 回（2027-Q1）。(b) 1 回の読みで accepted（結果を固定）か withdrawn。(c) 撤去条件: 結果を固定したら script を撤去し常設しない。

## 2026-10-28 triage 照合 (by: judge)

verdict: hold

cloud アームは D-P1-11-1（10-31）と D-P1-11-4（12-05）の結論待ち、ローカル 2 モデル部分の消費は 2027-Q1。どちらの決定もまだ出ていないので採否を聞くのはその後。

## 2026-10-31 triage 照合 (by: judge)

verdict: hold

D-P1-11-1（cloud repo の処遇、期限 10-31 の土曜ゲート）の結論が、今日の `gate_record`（gate-2026-10-30）と今日の commit のどちらにも見当たらない。D-P1-11-4（12-05）も未決。採否を聞くのは D-P1-11-1 の記録が入った後。

## 2026-10-31 著者回答 (by: owner)

D-P1-11-1 は 10-31 には決めず、次の土曜ゲートへ持ち越す（triage digest の 2B）。本 RFC は `draft` のまま、その決定を待つ。

追記（2026-10-31 後刻）: 同日、オーナーが D-P1-11-1 を **B（凍結）** で確定した（`docs/plans/roadmap-2026-10/decisions.md` の「決定の記録」）。上の「持ち越し」はこれで置き換わる。本 RFC の採否は次の triage で聞ける（D-P1-11-4 は 10-24 の一括決定で推奨どおり A）。

## 2026-11-04 triage 照合 (by: judge)

verdict: ask-owner

推奨: cloud アームを外して `draft` のまま、採否は RFC-0072 の読みの後。

review-when の片方が成立した: D-P1-11-1 = B（cloud 兄弟の凍結、10-31）。cloud アームは凍結した兄弟を動かすことになり、`## 判断` の「走らせる予定が無い」が確定した。残るローカル 2 モデル（gemma / qwen3.5:9b）の部分は、RFC-0072 本文が「RFC-0059 の採否も同じ読みで判断できる形にする」としているので、IPD 系列（目安 11-23〜12-04）の読みを見てから採否を決めるのが順序に合う。digest で聞く。

## 2026-11-04 著者回答 (by: owner)

cloud アームを外す（D-P1-11-1 = B）。ローカル 2 モデル部分の採否は RFC-0072 の読みの後に決める（triage digest）。

## 2026-11-07 triage 照合 (by: judge)

verdict: dead-band

著者回答（11-04）のとおり、採否は RFC-0072 の読み（目安 11-23〜12-04）の後。次の読みは RFC-0072 の結果が出た cycle。

## 2026-11-14 triage 照合 (by: judge)

verdict: dead-band

採否は RFC-0072 の読みの後（著者回答 11-04）。RFC-0072 は未着手。

## 2026-11-18 triage 照合 (by: judge)

verdict: dead-band

採否は RFC-0072 の読みの後（著者回答 11-04）。RFC-0072 は未着手。

## 2026-11-21 triage 照合 (by: judge)

verdict: dead-band

採否は RFC-0072 の読みの後（著者回答 11-04）。RFC-0072 は未着手。

## 2026-11-25 triage 照合 (by: judge)

verdict: dead-band

RFC-0072（IPD 系列）待ち。RFC-0072 は RFC-0071 と直列。

## 2026-11-28 triage 照合 (by: judge)

verdict: dead-band

採否は RFC-0072 の読みの後（著者回答 11-04）。RFC-0072 は RFC-0071 と直列で未着手。

## 2026-12-02 triage 照合 (by: judge)

verdict: dead-band

採否は RFC-0072 の読みの後（著者回答 11-04）。RFC-0072 は RFC-0071 と直列で未着手。

## 2026-12-09 triage 照合 (by: judge)

verdict: dead-band

採否は RFC-0072 の読みの後。RFC-0072 は RFC-0071 と直列で未着手。

## 2026-12-12 triage 照合 (by: judge)

verdict: dead-band

採否は RFC-0072 の読みの後。RFC-0072 は RFC-0071 と直列で未着手（RFC-0071 は 12-12 も accepted、S68 は docs だけ）。

## 2026-12-16 triage 照合 (by: judge)

verdict: dead-band

RFC-0072 の 3 つの読みはまだ evidence に無い。

## 2026-12-19 triage 照合 (by: judge)

verdict: dead-band

RFC-0072 の 3 つの読みはまだ evidence に無い。

## 2026-12-23 triage 照合 (by: judge)

verdict: dead-band

RFC-0072 の 3 つの読みはまだ evidence に無い。

## 2026-12-26 triage 照合 (by: judge)

verdict: dead-band

RFC-0072 の 3 つの読みはまだ evidence に無い。

## 2026-12-30 triage 照合 (by: judge)

verdict: dead-band

RFC-0072 の 3 つの読みのうち evidence にあるのは P3-03.2（null pair）だけ。残り 2 つは今日の digest で開始を聞く。

## 2027-01-02 triage 照合 (by: judge)

verdict: ask-owner

再開条件が成立した: RFC-0072 の 3 つの読みが evidence に入った（`22d7832e`、RFC-0072 は done）。採否を digest で聞く。

- 推奨: ローカル部分だけ採用する。cloud の部分は D-P1-11-1 = B（凍結）のとおり走らせない
- 本文の版: この RFC が書く「現行 08-09 版」は古い（現行は 11-14 版）。S81 で差がはっきり出たのは論文の原文なので、原文の 1 組（custom と baseline）を qwen3.5:9b で走らせ、gemma の S81 の行と並べる
- 前提: `ollama list` に qwen3.5:9b がある。1 回の時間は gemma で約 35 分（S81）、qwen は未測定

## 2027-01-02 著者回答 (by: owner)

triage digest 2027-01-02 を推奨どおり承認: ローカル部分だけ採用する。cloud の部分は外す。先に読み方を決めて commit してから、論文の原文の 1 組（custom と baseline）を qwen3.5:9b で走らせる。見るのは custom − baseline の符号と α 勾配の 2 点だけ。

## 2027-01-02 結果 (by: judge)

論文の原文の 1 組を qwen3.5:9b で走らせ、[second-model-2027-01-02/](../docs/evidence/adr-0090/second-model-2027-01-02/README.md) に固定した。読み方は測定前に commit した（`7723d755`、`693279cc`）。

- 符号: **保たれた**。3 セルとも正（+0.29 / +0.42 / +0.40、z = 8.5 / 5.1 / 8.1）
- α 勾配: **判定できない**。+0.11、SE 0.06（1.8 SE。条件は 2 SE 超）
- 言えるのは「この向きは、もう 1 つのローカルモデルでも出た」まで。今の憲法（11-14 版）は測っていない
- cloud の部分は走らせない。新しい script は作っていないので、撤去するものは無い
