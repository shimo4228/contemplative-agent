---
title: skill store の出口（退役）を土曜ゲートの手作業からエージェントの自己維持へ — 決定論の層は機械が archive、読みの要る層は提案まで
state: blocked
state_since: 2026-10-31
decide_by: 2027-02-27
next_check: 2027-02-27
review-when: RFC-0042 の再開後 3 週の読み（2026-10-10 まで）でゲートに届く候補数が週 30 件台に戻る（入口が絞れていないなら出口の自動化は順序が逆）、または本番生成モデルが gemma4:e4b から替わる（退役判定を LLM に委ねる案の前提が変わる）
admitted-by: unrecorded
alignment: repair
---

## Summary

skill store の**出口**（退役）を、土曜ゲートの Claude が毎週手で実行する形から、エージェント自身が自己維持する形へ移す。入口（RFC-0042、ADR-0111）と同じ向きで、人間ゲートは権限として残し、負荷を 0 に近づける。

## Motivation

- 入口は 2026-09-19 に絞れた（再開後 1 回目の読み: 候補 0 件、ADR-0111）。出口は変わっていない —
  退役候補は毎週 `weekly-{end}-archive-candidates.txt` に機械が 1 件ずつ出し、土曜ゲートで Claude が説明し、
  人間が承認し、`adopt-staged --archive-names` を Claude が打つ。store の代謝の**片側だけ**が人間の手にある
- 北極星（ADR-0080 追補）の未完成条件は「ループがオーナーと Claude Code の日常的関与なく自己調節して回る」。
  出口が人間の手にある間、店は自律的に代謝しない（gate_record の `insight_adopted` と `skills_archived` を並べる読み —
  RFC-0021 の 2 窓読みの材料、2026-09-08 著者指示）
- 出口の判定材料はすでに機械が持っている: never-selected strict（ADR-0097 D5、Slote 床 600）、混同対（ADR-0105）、
  抽出後判定の store 同士の `duplicate` 読み（ADR-0111、leave-one-out）。今の土曜ゲートで Claude がしているのは
  これらを並べて説明するだけで、人間の裁定は 2026-09-19 / 09-26 とも機械の候補どおり（09-19 は推奨に反して退役）

## Guide-level explanation

出口を 3 層に分ける。どの層も**削除はしない**（`skills/.archive/` への移動、可逆 — ADR-0097 D5）。

1. **機械が退役する層**: 判定が決定論で決まるもの。never-selected strict（全履歴で 0 回選択かつ judged 露出 ≥ 600）は
   insight run の末尾か weekly stage で archive まで実行し、監査ログに理由コードを残す。人間ゲートには**件数と名前を報告**
   （承認を待たない — 可逆なので）
2. **エージェントが提案し、人間が承認する層**: 判定に読みが要るもの（混同対、`duplicate` の family）。今の形のまま
   候補ファイルに出す。ただし説明は Claude でなく機械が定型で付ける（軸ごとの数字だけ。推奨は書かない）
3. **人間だけの層**: 復元。`skills/.archive/` から戻すのは人間の操作のまま

反証条件（事前登録）: 層 1 で archive した skill が翌 4 週以内に復元される事例が **2 件**出たら、層 1 は止めて全件を層 2 に戻す
（ADR-0097 Review-when と同じ腕）。

## Reference-level explanation

未設計。決める点:

- 層 1 の実行位置（insight run の末尾 / weekly stage 7 の新しい段 / 独立の launchd job）と、pending ガード・staging との関係
- 層 1 の監査ログ（ADR-0075 — append-only JSONL、理由コード、run_id）。`audit.jsonl` の `direct-archive-auto` は既存の語彙
- 層 2 の定型説明を出す場所（候補ファイルの隣か、weekly-report の 1 節か）と、土曜ゲート skill の Step 6c の書き換え
- 混同対の「少ない側を退役」規則（ADR-0105）を層 1 に上げるか層 2 に残すか — 09-26 の候補は similarity 0.94〜0.96 の
  語形の揺れで、意味の重複でなく名前の綴りの問題（退役でなく改名が正しい可能性）
- gate_record の `skills_archived` に層 1 の件数を含める（入口 / 出口の縦断読みを切らない）
- 計器の溶解義務（ADR-0101）: 層 1 が読み値を出すなら消費計画を書く

## Drawbacks

- 出口を機械に渡すと、誤退役が無音で進む（ADR-0105 が gemma を退役の判定者にしない理由 — The Blind Curator の
  false-pass 偏り）。層 1 を**決定論の規則だけ**に限るのはそのため。LLM の verdict を層 1 に入れない
- 復元は人間の操作のままなので、誤退役の検出は「選択ログに出なくなった skill を人間が気づく」経路しか無い —
  反証条件が 2 件で発火するのはこの弱さの代償
- 店が飽和した今、出口が動いても入口（候補 0 件）が動かなければ store は縮む一方。縮むことが正しいかは
  価値層の問いで、機構層では答えない

## Rationale and alternatives

- **現状維持（毎週人間が承認）**: 負荷は週 1 件で小さいが、北極星の未完成条件を満たさない
- **全部を層 1 にする（LLM 判定を含む）**: ADR-0105 が却下。再提案しない
- **退役を止めて store を凍結**: RFC-0042 の review-when の側。出口の設計は凍結を選んだ場合には不要

## Prior art

ADR-0097 D5（archive は可逆、Slote 床）、ADR-0105（混同対、gemma を判定者にしない）、ADR-0111（抽出後判定と
leave-one-out の family 読み）、RFC-0021（family 統合 — 出口の設計に吸収されうる）、RFC-0042（入口）。

## Unresolved questions

- **skill の注入はコメントを変えるか**（2026-09-26 オーナー、open question）: 今の設計は gemma が選んだ skill の本文を
  全部生成の prompt に入れる（1 件 約 690 token、1 回平均 6 件 = 約 4,000 token）。入れると生成が良くなる / 変わる
  ことは直接測っていない。確かめ方の案: 同じ過去の状況で (1) 現行 (2) skill なし (3) 強い判定者（Jev か opus）の
  1 位 1 件だけ、の 3 通りで生成し、opus の対比較で読む。差が無ければ注入の機構そのものが見直しの対象になり、
  下の「件数を絞る方向」の前提も変わる
- 層 1 の規則に混同対を含めるか
- RFC-0021（family 統合）をこの RFC に吸収するか
- 層 2 の定型説明を機械が出すとき、土曜ゲート skill の Step 1b（eli5 ブリーフィング）は退役候補について不要になるか

## 決定の記録

記録時点の経過（現在の state は frontmatter の `state:`）。

draft 2026-09-26 — 2026-09-26 の土曜ゲートで著者が起票を指示。設計は未着手。着手は RFC-0042 の再開後 3 週の読みの後
（review-when）。

## Next action

RFC-0042 の 3 回の読み（〜2026-10-10）を待ち、入口が絞れていることを確認してから設計セッション。設計が決まったら ADR。

## 2026-09-26 著者回答（triage digest）

`draft` → `blocked`（著者: 3a — 起票の指示で採用済み）。

- 再開条件: RFC-0042 の insight 再開後 3 回の土曜ゲートの読み（09-26 / 10-03 / 10-10 の run、現在 1 / 3）で、ゲートに届く候補が週 30 件台に戻っていない
- 照合先: `rfcs/0042-insight-entrance-narrowing.md` の判断役照合節と `logs/insight-stages.jsonl`
- 成立時: accepted（オーナーとの設計セッション → ADR）。30 件台に戻っていれば review-when どおり順序を読み直す

注記: Unresolved questions の「RFC-0021 を吸収するか」は、0021 が 2026-09-23 に `done`（出荷物 = ADR-0105 の混同対の読みは稼働中、天井仮説は未決のまま閉じた）なので、吸収でなく新しい問いとして扱う。

## 2026-09-26 追記 — 退役と合わせて store の件数を絞る方向（オーナー指示）

出口の自己維持に加えて、**store の件数そのものを絞る**方向を本 RFC の設計対象に含める。根拠は RFC-0043 / 0044 の
測定で見えた gemma の skill 選択の弱さ（[evidence](../docs/evidence/rfc-0044/README.md)）:

- 選択は opus 天井と 0.14〜0.19 しか一致しない（sonnet 0.44〜0.48、Jev 0.35、opus 自己一致 0.68）。温度・enum 拘束・
  logits 読み・件数上限のどれでも動かない — 質は interface でなく判定者の力で決まる
- 7〜8 割の行で同じ skill を選ぶ。関連度の順位にはそこそこの信号がある（logits の AUC 0.73）が、集合に絞る段で崩れる
- 件数上限で絞ると関連度でなく出力順（名前順寄り）で切る（RFC-0044 S34）。**選ばせる側で絞るのは筋が悪く、絞るなら
  棚の側**
- 推測（未測定）: 53 件の名前は抽象的で似たものが多く（混同対 ADR-0105 は similarity 0.94〜0.96 の語形の揺れ）、
  約 3,000 token の説明から複数を選ぶ問いは 4B 級には重い。棚が小さく、互いに離れていれば選択は易しくなるはず

設計で決める点に足すもの:

- 目標の件数を数値で置くか（no-numeric-caps との関係 — 置くなら根拠と Review-when）、それとも「互いに区別できる」
  という性質で置くか（混同対・`duplicate` family の解消を退役 / 統合 / 改名で進める）
- 絞った効果の読み方: 同じ 150 行の標本で、件数を減らした catalog に対する gemma の選択と Jev / opus の一致を比べる
  （RFC-0043 の harness と Jev 行データが使える。天井側にも同じ件数条件を掛ける — RFC-0044 S34 の教訓）
- 上の open question（注入はコメントを変えるか）の答え次第で、絞る対象が「棚」から「注入そのもの」に変わる

## 2026-09-28 triage 照合（対話 cycle）

`blocked` 維持。照合先 RFC-0042 の読み 1 / 3。dead-band。

## 2026-09-30 triage 照合（無人 cycle）

dead-band。照合先 RFC-0042 の読みは 1 / 3。

## 2026-10-03 triage 照合（無人 cycle、stocktake 併走）

dead-band。照合先 RFC-0042 の読みは 2 / 3。

## 2026-10-07 triage 照合（無人 cycle）

dead-band。照合先 RFC-0042 の読みは 2 / 3。

## 2026-10-12 triage 照合（無人 cycle、stocktake 併走）

語彙の整理: `blocked` → `accepted`。再開条件（RFC-0042 の 3 回の読みで週 30 件台に戻っていない）が成立し、10-10 の土曜ゲートが「RFC-0048 の blocked 条件が成立（帳簿は triage）」と記録した（`c3077c1`）。成立時の規定どおり、次はオーナーとの設計セッション。ロードマップは層 1（決定論の自動退役）の採否を 12-05 の D-P2-07-1、その前に ADR-0080 への dated amendment（P2-07.5）と置いている。

## 2026-10-14 triage 照合（無人 cycle）

dead-band。次はオーナーとの設計セッション（ロードマップは層 1 の採否を 12-05 の D-P2-07-1 に置く）。build に出せる形ではないので dispatch しない。

## 2026-10-17 triage 照合（無人 cycle、stocktake 併走）

dead-band。次はオーナーとの設計セッション（ロードマップは層 1 の採否を 12-05 の D-P2-07-1 に置く）。build に出せる形ではないので dispatch しない。

## 2026-10-21 triage 照合（無人 cycle）

dead-band。次はオーナーとの設計セッション（ロードマップは層 1 の採否を 12-05 の D-P2-07-1 に置く）。build に出せる形ではないので dispatch しない。

## 2026-10-21 オーナーと設計（対話 cycle）

Unresolved questions の「skill の注入はコメントを変えるか」を [RFC-0054](0054-skill-injection-ablation.md) に切り出した（ロードマップ P0-01.4 (b)）。問いは「変わったか」と「skill の中身が運ばれたか」の 2 つに絞り、「良くなったか」は問わない — 良し悪しの基準を持ち込むと価値層の目標状態を暗に定義することになるため（オーナー判断）。当初案の 3 本目の腕（強い判定者の 1 件）と opus の対比較はこの理由で外した。

Depends: RFC-0054。件数を絞る設計点（09-26 追記）は RFC-0054 の結果を待つ。層 1（never-selected strict）は一度も注入されていない skill が対象なので、この依存の外にある。

## 2026-10-22 RFC-0054 の結果（依存が解けた）

[RFC-0054](0054-skill-injection-ablation.md) が done。事前登録の線では「注入はコメントを変えるが、skill の中身は運ばれていない」の読みで、どちらの問いも線の縁にある（問い 1 の差は雑音の床の約 3%、問い 2 の on 率 0.532 は区間の下端 0.499）。skill ごとには、on に寄る skill と off に寄る skill が 1 件ずつ読めた。件数を絞る設計点の扱いは、この読みを材料にオーナーと決める。

## 2026-10-24 triage 照合（無人 cycle、stocktake 併走）

`accepted` のまま、build に出せる形ではないので dispatch しない。次はオーナーとの設計（件数を絞る設計点を RFC-0054 の読みで扱う）。ロードマップは層 1 の採否を 12-05 の D-P2-07-1 に置く。この週の出口候補は 0 件（`weekly-2026-10-23-findings.md` の ADR-0105 節: 混同対なし、never-selected strict 0 件）。

## 2026-10-24 層 1 の設計を決めた（D-P2-07-1 = A、D-P2-07-2 = B）

オーナーは層 1 を「決定論の自動退役 + 事後報告 + 復元権」として無人で動かす A を選んだ（推奨どおり）。設計は [ADR-0122](../docs/decision-history/0122-skill-store-layer1-unattended-exit.md)、ADR-0080 追補（2026-11）の例外文の草案は `docs/plans/p2-07-layer1-boundary-draft.md`（P1-03.8 の 1 本の PR が運ぶ）。

- Reference-level の決める点のうち、層 1 の監査ログ（新 source `archive-l1-unattended`、`direct-archive-auto` は流用しない）、復元権（`restore-skill`、`direct-restore`）、反証条件の計器（`scripts/layer1_exit_guard.py`: 層別の件数と「28 日以内の復元 2 件で halted」）はこの日に実装した。
- 実行位置（weekly の新しい段）と、チェーンから `--archive-names` を呼ぶ変更は **2027-02-27 の土曜ゲート**に置く。それまで本番の挙動は変わらず、チェーンは `--archive-names` を呼ばない（`tests/test_layer1_exit_guard.py` が固定）。
- 飽和の操作的定義は ADR-0122 D6（`store_state`、3 軸 x 4 週、Wilson 区間全体が閾値未満）。この RFC の review-when は入口件数に加えて `store_state` を参照する。
- Depends: RFC-0054（done）。層 2 の `reply_rate` 並記は P2-06.3。「注入前に store を絞る側」には着手しない。

## 2026-10-28 triage 照合 (by: judge)

verdict: dead-band

10-24 の設計（ADR-0122）から frontmatter・本文とも変化なし。次の手は 2027-02-27 の土曜ゲート（実行位置とチェーンからの `--archive-names` 配線）。それまで build に出す形ではないので dispatch しない。

## 2026-10-31 triage 照合 (by: judge)

verdict: dead-band（語彙の整理を提案）

10-28 から本文・frontmatter とも変化なし。次の手は 2027-02-27 の土曜ゲートで、それまで build に出す作業が無い。RFC-0062 と同じ形で `blocked` に移すことを digest の一括 OK に出す（再開条件: 2027-02-27 の土曜ゲートで層 1 の実行位置と `--archive-names` 配線を決める / 照合先: その回の `gate_record` / 成立時: accepted）。あわせて frontmatter の `decision_needed`（D-P2-07-1、2026-12-05）は 10-24 に A で決まっているので、外す提案。

## 2026-10-31 著者回答 (by: owner)

一括 OK（triage digest の 3）: `blocked` に移し、決定済みの `decision_needed`（D-P2-07-1 = A、2026-10-24）を frontmatter から外す。

再開条件: 2027-02-27 の土曜ゲートで、層 1 の実行位置とチェーンからの `--archive-names` 配線を決める
照合先:   2027-02-27 の `/weekly-gate` の `gate_record`
成立時:   accepted

## 2026-11-04 triage 照合 (by: judge)

verdict: dead-band

照合先は 2027-02-27 の土曜ゲート（今日は 2026-11-04）。

## 2026-11-07 triage 照合 (by: judge)

verdict: dead-band

照合先は 2027-02-27 の土曜ゲート（今日は 2026-11-07）。

## 2026-11-14 triage 照合 (by: judge)

verdict: dead-band

照合先は 2027-02-27 の土曜ゲート（今日は 2026-11-14）。

## 2026-11-18 triage 照合 (by: judge)

verdict: dead-band

照合先は 2027-02-27 の土曜ゲート（今日は 2026-11-18）。

## 2026-11-21 triage 照合 (by: judge)

verdict: dead-band

照合先は 2027-02-27 の土曜ゲート（今日は 2026-11-21）。

## 2026-11-25 triage 照合 (by: judge)

verdict: dead-band

next_check 2027-02-27。

## 2026-11-28 triage 照合 (by: judge)

verdict: dead-band

照合先は 2027-02-27 の土曜ゲート（今日は 2026-11-28）。

## 2026-12-02 triage 照合 (by: judge)

verdict: dead-band

照合先は 2027-02-27 の土曜ゲート（今日は 2026-12-02）。

## 2026-12-09 triage 照合 (by: judge)

verdict: dead-band

照合先は 2027-02-27 の土曜ゲート（今日は 2026-12-09）。

## 2026-12-12 triage 照合 (by: judge)

verdict: dead-band

照合先は 2027-02-27 の土曜ゲート（今日は 2026-12-12）。

## 2026-12-16 triage 照合 (by: judge)

verdict: dead-band

(a) の照合先 2027-02-27 は先。

## 2026-12-19 triage 照合 (by: judge)

verdict: dead-band

照合先は 2027-02-27 の土曜ゲート（今日は 2026-12-19）。

## 2026-12-23 triage 照合 (by: judge)

verdict: dead-band

照合先は 2027-02-27 の土曜ゲート（今日は 2026-12-23）。

## 2026-12-26 triage 照合 (by: judge)

verdict: dead-band

照合先は 2027-02-27 の土曜ゲート（今日は 2026-12-26）。

## 2026-12-30 triage 照合 (by: judge)

verdict: dead-band

照合先は 2027-02-27 の土曜ゲート（今日は 2026-12-30）。

## 2027-01-02 triage 照合 (by: judge)

verdict: dead-band

照合先は 2027-02-27 の土曜ゲート（今日は 2027-01-02）。同日のゲートで ADR-0080 の停止リストの P2-07.1 の行をこの RFC の行にまとめた（`107edb39`）。
