---
title: 挙動を変えた後の 11 月の読みと ADR-0080 追補（2026-11）
state: done
state_since: 2026-12-19
review-when: 次の identity 採用から 7 日と、2026-11-06 / 11-13 の本番週次 2 回が出た
admitted-by: shimo4228 2026-10-31
origin: roadmap
alignment: instrument
---

## タスク

挙動を変えた後の観察が要るロードマップの行をまとめる。待つ理由は観察（OBS）だけで、コードで先にできる部分は待たずに入れる。

## 詳細

持つ行: P2-06.1、P1-15.2、P1-07.10、P2-01.5、P2-01.3、P1-03.9、P1-03.8。

- P2-06.1: Exceptions の行数が本番週次 2 回で減ったか（構造の確認だけなら 10-30 の 1 回で足りる、という選択肢もある）。
- P1-15.2: enforce 後の母集団（post 単位）で t=0.3 を再読し、identity 採用の前後 ±7 日の gate 率を読む。
- P1-07.10: path ごとに llm-calls が 1,000 行たまったら token 推定器を再較正する（PR2）。
- P2-01.5: 自己調節の読み値のうち使わない列を落とす。
- P2-01.3 / P1-03.8: 追補（2026-11）に読み方の段落を書き、必要なら追補（2026-12）。
- P1-03.9: `scripts/self_regulation_reading.py` の候補行に基礎率を併記する — コードなので待たずに入れる。
- 済の行に残る WAIT（P1-15.3 の投票行、P2-04.9 の late_minutes、P1-01.1 の 4 週の転記）も同じ読みで拾う。

完了: 各読みが記録され、追補が採択されている。

## 2026-11-04 triage 照合 (by: judge)

verdict: dead-band

blocked のまま（照合先が未成立）。

照合先: 次の identity 採用は無い（`audit.jsonl` の `distill-identity` approved の最終は 2026-10-10）、本番週次 11-06 / 11-13 はまだ。本文の「コードで先にできる部分は待たずに入れる」に当たる P1-03.9 の残り（`scripts/self_regulation_reading.py` の候補行・下限行への基礎率の併記と test 1 本、`docs/plans/roadmap-2026-10/STATUS.md:230`）は build に出せる。今回は WIP 3 を RFC-0066 / 0067 / 0068 に使うので、次の cycle で開始の OK に出す。

## 2026-11-07 triage 照合 (by: judge)

verdict: ready

待ちの 1 つが成立した: identity を 2026-11-07 に採用（`audit.jsonl` stage-adopted-names、content_hash `012114a54fb5ac3d`）。P1-15.2 の ±7 日の gate 率は 11-14 以降の週次（weekly-2026-11-13 / 11-20 の relevance face reading）で読める。コードで先にできる P1-03.9（`scripts/self_regulation_reading.py` の候補行・下限行への基礎率の併記と test 1 本）は cloud build に出せる。公開 repo なので開始は digest の OK を待つ。

## 2026-11-11 検収と照合 (by: judge)

P1-03.9 を main に取り込んだ（S51、[packet](../docs/plans/rfc-0073-s51-selfreg-base-rates.md)、`25d69c00` と索引の再生成 `5f300448`、ff-only）。候補行に `base_rate_zero_load=k/n`、下限行に `base_rate_no_change=k/n` が付き、n ≥ 10 のときだけ Wilson 区間を添える。差し戻し 1 回: ADR-0080 に注記を足したのに索引を再生成しておらず、生成物の検査 4 件が落ちていた（build は sandbox の要因と報告していた）。判断役の verify exit 0、別プロセスの review で correctness の指摘 0 件。review の optional のうち読み方に関わるもの: 週次チェーンは `--weeks` を渡さないので窓は 8 週で、区間は週次では出ない。floor に達した週は no_change が構造上 8/8 になる。ADR-0080 の表の率（changes.json の 13 週の代理指標）とは測るものが違う。

verdict: dead-band
残りの行が対象。

照合先: identity 採用（2026-11-07）から 7 日 = 2026-11-14、本番週次 weekly-2026-11-13 はまだ出ていない。P1-15.2 の ±7 日の gate 率は weekly-2026-11-13 / 11-20 の relevance face reading で読む。

## 2026-11-14 triage 照合 (by: judge)

verdict: ask-owner

照合先が成立した（next_check 2026-11-14）: identity 採用（11-07）から 7 日と、本番週次 11-06 / 11-13 の 2 回。

- P1-15.2: adopt 窓の読みは `reopen`（post 単位の gate 率 前 204/389 = 0.524 → 後 229/713 = 0.321、差 −0.203、区間 [−0.263, −0.142]、帯 ±0.06 の外。weekly-2026-11-13 の materials）。findings F3.1 が挙げた R34（11-11T15:00Z）との重なりは、R34 より前だけの切り出しで読んだ: `relevance_shadow_reading.py --start 2026-11-07 --end 2026-11-10 --since 2026-11-07T02:30:22Z` が would 0.272（441 行）で、下がりは R34 の前に出ている。ADR-0113 Amendment 6 の Review-when は reopen で adopt 後の 150 post の再読（新しい label set）を開く。第 3 の読み（「次の identity 採用の前」）は採用までに取られていない（`docs/evidence/rfc-0046/` に 2026-09-28 の label set しか無い）。label の run はオーナーの操作（閉じた API）。1 つの label set で両方に答えるかを digest で聞く。
- P1-15.3 の WAIT: weekly の margin 読みは 5 週分ある（W42〜W46: 0.038 / 0.046 / 0.064 / 0.031 / 0.048）。Review-when の「4 週分」に届いたので、多数決・ヒステリシスの規則を足すか「足さない」かの 1 行を書く。既定の「足さない」を digest に出す。
- P2-06.1: Exceptions の行数は 99（10-30）→ 80（11-06）→ 114（11-13）で、2 回続けては減っていない（`self_regulation_reading.py --end 2026-11-14`）。carried の畳み込みは毎週 1 行に収まっている（carried 4/1、2/1、3/1）。読みの扱いを digest に出す。
- P1-07.10 PR2: P1-15.2 の第 3 の読みが条件の片方で、まだ揃っていない。
- P2-01.5 / P2-01.3 / P1-03.8: 追補（2026-11）の段落は上の 3 つの裁定の後。

## 2026-11-14 著者回答 (by: owner)

triage digest 2026-11-14 を推奨どおり承認。

- P1-15.2: 採用後の母集団から 150 post の label set を 1 本作り、第 3 の読みと reopen の再読を兼ねる。読むのは 2026-12-05 のゲート（Jev 1.13.0、label はオーナーの run）。
- P1-15.3: 多数決・ヒステリシスは足さない（ADR-0113 に注記）。`margin` 列の撤去は次の build 行。
- P2-06.1: 済（2026-11-14、構造の確認 — carried は毎週 1 行に畳まれている。行数 99→80→114 は読み値として残す）。
- next_check を 2026-11-21 に進めた。

## 2026-11-18 triage 照合 (by: judge)

verdict: dead-band

next_check 2026-11-21（11-14 の著者回答で進めた）。P1-15.2 の label set は 12-05 のゲート。`margin` 列の撤去（次の build 行）は RFC-0071 の計測と同じ窓に重ねず、次の cycle で packet に切る。

## 2026-11-21 triage 照合 (by: judge)

verdict: ready

next_check 2026-11-21 に達した。いま動かせる行は 11-14 の著者回答が「次の build 行」とした `margin` 列の撤去（P1-15.3）だけで、S56 として Agent build（worktree、opus）に出した（packet は branch の最初の commit で `docs/plans/rfc-0073-s56-retire-margin-column.md`）。P1-15.2 の label set は 12-05 のゲート、P1-07.10 PR2 は P1-15.2 の第 3 の読み待ち、P2-01.5 / P2-01.3 / P1-03.8 の追補（2026-11）は decide_by 11-28。next_check を 11-28 に進めることを digest に出す。

## 2026-11-21 著者回答 (by: owner)

triage digest 2026-11-21 を推奨どおり承認: next_check を 2026-11-28 に進めた。

## 2026-11-21 検収 (by: judge)

P1-15.3 の `margin` 列を撤去した（S56、[packet](../docs/plans/rfc-0073-s56-retire-margin-column.md)、`019ef9f8`、ff-only）。`scripts/relevance_shadow_reading.py` から `MARGIN_HALF_WIDTH` / `margin()` と JSON の `margin` を外し、週次の 8 行目は Ollama の版だけを出す `ollama_line` になった（schema 6 → 7）。`--t` は adopt window の判定に使うので残した。読む側（`scripts/weekly-analysis.sh`、`config/prompts/weekly-analysis.md`、`docs/CYCLES.md`、`docs/runbooks/model-swap.md`）と ADR-0113 の注記も同じ commit。判断役の verify は rebase 後の先頭で exit 0（6515 passed）。別プロセスの review は correctness の指摘 0 件（optional 6 件は文言・表示の提案で採らない）。build が残した判断: ADR-0113 追補 6 の Review-when の「`[ollama changed]` の週に margin の比率が区間を超えて動いた」は確かめようがなくなった — 言い換えるか外すかを次の digest で聞く。state は blocked のまま（残りの行）。

## 2026-11-25 triage 照合 (by: judge)

verdict: dead-band

next_check 2026-11-28。11-21 の検収が残した問い（ADR-0113 追補 6 の Review-when の「`[ollama changed]` の週に margin の比率が区間を超えて動いた」は、margin 列の撤去で読むものが無くなった）を今回の digest で聞く。既定は「外す」: 11-21 の注記（`docs/decision-history/0113-decision-faces-and-relevance-score4-shadow.md:598`）に、この項目は退役したと 1 文足す（.ja.md も）。

## 2026-11-25 著者回答 (by: owner)

triage digest 2026-11-25 を推奨どおり承認: ADR-0113 追補 6 の Review-when の「`[ollama changed]` の週に margin の比率が区間を超えて動いた」は外す。11-21 の注記（英語版と .ja.md）に退役の 1 文を足した。next_check は 11-28 のまま。

## 2026-11-28 triage 照合 (by: judge)

verdict: ask-owner

decide_by 2026-11-28 に達した。残りは P2-01.5（自己調節の読み値の使わない列を落とす）と P2-01.3 / P1-03.8（ADR-0080 追補（2026-11）の読み方の段落）。P2-01.5 の候補: `empty_sel` は P2-01.7 の撤去条件 (c) が P2-01.5 の PR で外すと書いている（`docs/plans/roadmap-2026-10/STATUS.md:374`）。`rm_dec` / `rm_agree` / `rm_min` / `rm_files` はロードマップが 10-31 に閉じた後の W46〜W48 で 0 か `-`（weekly-2026-11-27 の materials の Self-Regulation Reading）。落とす列と追補の草稿を 1 本の packet にするかを digest で聞く。追補は北極星の ADR なので merge はオーナーの OK。

## 2026-11-28 著者回答 (by: owner)

triage digest 2026-11-28 を推奨どおり承認: accepted に戻す。S62 で (1) `scripts/self_regulation_reading.py` から `empty_sel`・`rm_dec`・`rm_agree`・`rm_min`・`rm_files` の 5 列の表示を外す（`outside` は据え置き） (2) ADR-0080 追補（2026-11）の読み方の段落を草稿にする（en + ja、CLAUDE.md §北極星の同期）。追補の merge は次の digest でオーナーの OK。decide_by を 2026-12-05 に進めた。

## 2026-11-28 検収 (by: judge)

S62 を main に取り込んだ（`b86f1d71` packet + `a41a709e`、ff-only。packet は [`docs/plans/rfc-0073-s62-self-regulation-columns.md`](../docs/plans/rfc-0073-s62-self-regulation-columns.md)）。

- P2-01.5: `scripts/self_regulation_reading.py` の週次表から `empty_sel`・`rm_dec`・`rm_agree`・`rm_min`・`rm_files` の表示を外した（16 列 → 11 列）。`gate_min`・`outside`・`agree` の値は main と同じ（別プロセスの `/code-review` で確認）。列名を書いていた weekly-gate skill・`weekly-analysis.sh` のコメント・evidence README も同じ commit
- P2-01.3 / P1-03.8: ADR-0080 に追補 `(2026-11-28, instrument)` を足した（en + ja、CLAUDE.md §北極星に 1 行）。オーナーがこの日のセッションで追補そのもの（読み方の規則を含む）と層 `instrument` を承認した。decision-history-reviewer は 2 回差し戻し、3 回目で要修正なし
- build の 3 commit は判断役が 1 commit に squash した。`scripts/freeze_reading.py` は commit ごとの patch を読むので、途中の日付の無い見出しが unlayered（= 機構）の追補として数えられるのを避けるため。取り込み後の freeze reading の W48 は `adr_amend[2026-11]=instrument=1,unlayered=1`（unlayered の 1 件は S62 を取り込む前の main で既に数えられていた）
- 判断役の verify は exit 0（6581 passed）

据え置いた点: `outside` はオーナーの回答どおり据え置き（追補に理由の記載なしと書いた）。系列 (ii) の残すか外すかは回答が裁いておらず、表は残している。`llms.txt:138` の ADR-0080 の行は 2026-10-24 の追補しか名指していない（手書き、テストなし）。`scripts/freeze_reading.py:468-470` は "amendment" を含む下位見出しも追補として数える — ADR-0080 の既存の `### Consequences of this amendment` は層を持たず、ずっと機構の追補として数えられてきた（記録は当時のまま）。

残り: P2-01.7 ほかこの RFC の他の行。decide_by 2026-12-05 は据え置く。

## 2026-12-02 triage 照合 (by: judge)

verdict: dead-band

decide_by / next_check 2026-12-05（土曜ゲート、P1-15.2 の label set）。S62 は 11-28 に取り込み済み。それより前に動かせる行は無い。

## 2026-12-09 triage 照合 (by: judge)

verdict: ask-owner

decide_by / next_check 2026-12-05（土曜ゲート、P1-15.2 の label set）は過ぎた。12-05 の土曜ゲートは commit を残していない（weekly-2026-12-04-090005 の成果物はある）。decide_by / next_check を 2026-12-12 に進める記帳を digest に出す。

## 2026-12-09 著者回答 (by: owner)

triage digest 2026-12-09 を推奨どおり承認（記帳）: decide_by / next_check を 2026-12-12 の土曜ゲート（P1-15.2 の label set）に進めた。

## 2026-12-12 P1-15.2 第 3 の読み (by: judge)

triage digest 2026-12-12 の承認で、事前登録（[`docs/evidence/rfc-0046/preregistration-third-reading.md`](../docs/evidence/rfc-0046/preregistration-third-reading.md)）の 3 段をこの日に回した。
凍結は [`docs/evidence/rfc-0046/label-set-2026-12-12.json`](../docs/evidence/rfc-0046/label-set-2026-12-12.json)（本体は main tree の gitignored な label set の置き場に書き込み不可で置く — evidence の README が場所を持つ）。

- 標本: 2026-10-07 以降の feed 行 5,271 post（`post_id` で dedupe）から `decision_p_top` の 5 帯 × 30 = 150 post、seed 20261212。pin は identity `012114a5…`（11-07 採用版）、axioms `8c016f4f…`、`relevance_score4.md` `e5b00b15…`、gemma の digest `c6eb396dbd59`
- 真値: Jev `jev-1.13.0`（150 / 150、失敗 0）。on_topic 37 / 150
- 主要な読み（本番が記録した `decision_p_top`、母集団の帯の重みで戻した `recorded_cuts.cuts_weighted`）: t=0.3 precision 0.553 / recall 0.917、t=0.5 precision 0.634 / recall 0.812。非加重の件数は t=0.3 で precision 31/60 = 0.517（Wilson 95% [0.393, 0.638]）、recall 31/37 = 0.838 [0.689, 0.924]
- 事前登録の規則の適用: 下限 0.362（凍結した S35 の値）以上の t のうち recall 最大は t=0.3。**t=0.3 を維持する**（規則が決める。非加重の Wilson 下限 0.393 も下限を上回る）
- 併記（主要な読みではない）: gemma の再採点で AUC P(top) 0.891 / 期待段 0.883、再採点の t=0.3 加重 precision 0.528 / recall 0.972。記録値との |ΔP(top)| 平均 0.089 / p95 0.400、t=0.3 で gate が反転する行 21。較正は ECE 0.161（加重 0.137）で、0.8〜1.0 帯の観測 on-topic 率は 0.68（加重 0.74） — P(top) は順位の得点で確率ではない。p50 / p95 2.1 s / 3.0 s
- 11-14 の `reopen`（adopt 窓の gate 率 0.524 → 0.321）の再読を兼ねる集合（11-14 の著者回答）。採用後の母集団で t=0.3 の precision は下限の上にある
- P1-07.10 PR2 の条件の片方（P1-15.2 の第 3 の読み）はこれで揃った
- Jev の費用: 見積もり $0.010〜$0.019（150 行、閉じた API — ADR-0015 の研究用途扱い）

decide_by / next_check を 2026-12-19 に進めた。

## 2026-12-16 triage 照合 (by: judge)

verdict: dead-band

next_check は 2026-12-19 で先。

## 2026-12-19 triage 照合 (by: judge)

verdict: ask-owner

next_check 2026-12-19 に達した。残る行は 2 つ: P1-07.10 PR2（token 推定器の係数を実測比 × 1.2 に置く）と、P1-03.8 の後半 = ADR-0080 追補（2026-12）。

P1-07.10 PR2 の条件を読んだ: P1-15.2 の第 3 の読みは済み（12-12）、`logs/llm-calls-*.jsonl` の 2026-10-07 以降で 1,000 行を超えた経路は 7 つ。

- 推定 ÷ 実測の中央値: internal_note 1.69（n=6,116）、skill_selection 1.83（6,050）、distill.episode 1.57（4,718）、distill.postgate 1.59（4,715）、reply 1.77（2,965）、comment 1.75（2,312）、verify_solve 1.07（1,121、最小 0.97）
- 過大な推定の害は出ていない: `budget_exceeded` は 2026-08 以降で 1 行だけ（2026-10 の `insight.description`）
- 係数を一律に下げると、verify_solve では実測を下回る（今でも最小 0.97 で、上限の役目を果たしていない行がある。prompt が短いので窓には当たらない）

既定の案は「係数は変えない。`src/contemplative_agent/core/llm/prompting.py:346` と `adapters/moltbook/feed_seeder.py:59` の Qwen 期のコメントを上の実測に合わせる docs だけの変更で P1-07.10 を閉じる」。

追補（2026-12）は ADR-0080 の 2026-10-31 追補が予告した 2 点で、決定はどちらも 2026-10-24 に済み、本文に載せるだけが残っている: 研究問い Q4 の採用（D-P3-01-1 = B）と、判断役が取り込んでよい範囲（D-P1-13-1 = C、`docs/GOVERNANCE.md:19`）。草稿の開始を digest で聞く。両方が取り込まれたらこの RFC は done。

## 2026-12-19 著者回答

triage digest 2026-12-19 を推奨どおり承認。

- P1-07.10: 係数は変えない。`prompting.py` の `estimate_input_tokens` と `feed_seeder.py` のコメントを実測に合わせた。この行は閉じた
- P1-03.8 の後半: ADR-0080 追補（2026-12）の草稿を書く。取り込みには別に OK をもらう
- decide_by / next_check を 2026-12-26 に進めた

## 2026-12-19 検収 (by: judge)

ADR-0080 追補（2026-12-19, governance）を main に取り込んだ（`699cd716`、著者の OK は同日）。Q4 を研究層に加え、判断役が取り込みと push をしてよい範囲を定めた。予告では D-P1-13-1 = C を載せる予定だったが、harness の規則が C と食い違っていたので、著者が A を選び直した。残る行は無いので done。

- 取り込みの手違い: full verify が 1 件失敗（`tests/test_ai_disclosure.py`、README の開示文と `CITATION.cff`・`.zenodo.json` の不一致）していたのに、判断役が結果を読まずに push した。`d16cea34` で直し、CI は成功した
- この RFC の外に残るもの: AAP の ADR-0005 / 0008 の例外節、harness の規則（`boundary.md`、skill `task-triage` §5）への範囲の記載。どちらもオーナーの承認が要る
