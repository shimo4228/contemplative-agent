---
title: 公開面を 2 層に分け、LLM が書いた文書は人間が promote する — sync と weekly-gate の実装と公開面の仕上げ
state: done
state_since: 2026-12-23
review-when: 無人の sync commit に `reports/analysis/` の差分が出なくなり、下の投影がすべて公開面に出た
admitted-by: shimo4228 2026-10-31
origin: roadmap
alignment: repair
---

## タスク

ADR-0010 の追補「公開物を 2 層に分ける」（D-P2-05-1 = C、D-P2-05-4 = A、2026-10-31）はまだコードになっていない（追補の "Not in code yet" 行）。ロードマップの P2-05 束のコード部分と、data repo 側の仕上げをここにまとめる。

## 詳細

持つ行: P2-05.1、P2-05.2（残り）、P2-05.3、P2-05.8、P2-05.9、P3-05.8、P3-05.1、P0-03.6、P3-02.2。

- P2-05.1: `scripts/sync-research-data.sh` は `reports/analysis/` を出さない。weekly-gate の Step 6d に、人間が週次文書を読んで公開面へ promote する段を置く（protected class、オーナーが merge）。
- P2-05.2 の残り: `pipeline/gate/` と archived 一覧、DATACARD の decision log 節。
- P2-05.3: 計器ログ（shadow 憲法・skill selection・relevance・comment-outcomes）の本文抜き投影。続けて P2-05.8 の `selected_90d` 列、P2-05.9 の comment-report への注入 skill 名と私的ログからの backfill。
- P3-05.8: `MOLTBOOK_HOME` の skill frontmatter の `source_ids` backfill（オーナー）。
- P3-05.1: `docs_consistency_scan.py --data-repo` を週次に配線する。
- P0-03.6: data repo の gitleaks workflow は main にある。残りはメール形の allowlist。
- P3-02.2: `MOLTBOOK_HOME` 側の「Diachronic Analysis」の改題。

完了: 無人実行のあとの data repo の commit に `reports/analysis/` の差分が無く、上の投影が公開面に出て、テストが固定している。

## 2026-11-04 triage 照合 (by: judge)

verdict: ready

開始の OK を digest で聞く（S47、P2-05.1 だけを切り出す）。

前提を確かめた: `scripts/sync-research-data.sh:107` の `PUBLIC_TOP_LEVEL` が `reports` を含み、除外は `reports/.private/` と `/reports/comment-reports/` だけ（`:220-221`）。`docs/decision-history/0010-research-data-sync.md:129` の "Not in code yet" 行も残っている。公開 repo の cloud build なので開始の OK を待つ。diff は project skill（weekly-gate）に触れるので、merge も改めて OK を聞く。

## 2026-11-04 検収 (by: judge)

S47（[packet](../docs/plans/rfc-0067-s47-sync-leaves-analysis-to-gate.md)）の build は branch `claude/task-jeyn3u` に届いたが、取り込んでいない。別プロセスのセキュリティレビューで HIGH が 1 件出た: `--promote` の実行がコピーの後の検査（home パス・secret scan・divergence など）で止まると、コピーがデータ repo の作業ツリーに残り、次の無人 sync がそれを commit して公開する（除外が `--delete` からも守るため）。ほかに MEDIUM 2 件（Context 行の検査が書き換えと同じ正規化で発火しえず、変形した見出しが通る / takedown の `name:` `post:` が promote する文書に効かない）と LOW 3 件。公開 repo なので差し戻しは次の digest の開始の OK で聞く。この diff は weekly-gate skill も書き換えるので、取り込みには別に merge の OK が要る。

## 2026-11-06 検収 (by: judge)

P2-05.1 を取り込んだ（`e2ba431d`、ff-only、オーナーが weekly-gate skill の差分を見て merge を OK）。差し戻し 1 回の 4 件（promote の写しを data repo の外で作って全検査の後に置く・Sample 節を丸ごと外す・takedown を promote の写しに効かせる・`--sha256` と 1 回読み）は、別プロセスのレビューでコードに入っていることを確かめた。CI 成功。レビューの LOW のうち、毎日の sync が引用符つきのパスで止まり続ける穴と、FIFO で promote が待ち続ける穴は `ba52de1f` で直した。設計図 05 は `39bdfcb6` で再生成した。残りの LOW 3 件（地の文の Context ラベル変形・takedown の id 変形・launchd の sync との排他）は `ba52de1f` の本文に記録した。

この RFC の残り: P2-05.2 の残り、P2-05.3 / .8 / .9、P3-05.8、P3-05.1、P0-03.6、P3-02.2。state は accepted のまま。

## Next action

data repo の仕上げ（オーナーの決定 2026-11-05）: 公開済みの週次文書 11 本（2026-08-28〜10-30）から Sample 節を外し、`reports/analysis/README.md` に「promote でだけ公開、写しに Sample は無い」と書く。手で編集すると次の無人 sync が止まるので、同じ日のうちに commit する。push の前にオーナーが diff を読む。

2026-11-07: Sample 節を外した commit を data repo に入れた（`c1833a9`、12 ファイル、Sample 見出しの残り 0 件）。残りは data repo の push だけで、オーナーが diff を読んでから行う。

2026-11-07: data repo を push した（`c1833a9`、オーナーの指示「data repo の仕上げもやっといて」による）。push の前に、12 本すべてに省略の 1 行があり、`reports/analysis/` に相手側の Context ラベルが 1 件も無いことを確かめた。data repo の仕上げは済み。

## 2026-11-07 triage 照合 (by: judge)

verdict: ask-owner

P2-05.1 は main にあり、今日のゲートで週次文書 2 本を promote で公開できた（data `74110820` / `e1d30ca4`）。Next action の data repo の仕上げ（公開済み 11 本から Sample 節を外す）はオーナーが diff を読んでから push する作業なので、このセッションで diff を作るかを digest で聞く。

## 2026-11-14 triage 照合 (by: judge)

verdict: hold

data repo の仕上げ（Sample 節の削除）は 2026-11-07 に push 済み（data `c1833a9`、origin/main に含まれる）。今日のゲートで週次文書 2 本を promote した（data `40b38e3` / `3eb3d25`）。残りは P2-05.2 の残り・P2-05.3 / .8 / .9・P3-05.8・P3-05.1・P0-03.6・P3-02.2。P3-05.1（`--data-repo` を週次に配線）は ADR-0093 の追補が「段の順序（P2-04.13）と chain が読める data repo のパス」を待つと書いており（`docs/decision-history/0093-repo-plane-deterministic-intakes.md:285`）、今回は build に出さない。

## 2026-11-18 triage 照合 (by: judge)

verdict: hold

11-14 以降、この RFC の行に触れた commit は無い（`git log --since=2026-11-14T01:00 -- rfcs/0067* docs/decision-history/0093*` は 11-14 の照合 commit だけ）。P3-05.1 は ADR-0093 の追補が待つもの（段の順序 P2-04.13、data repo のパス）が未成立のまま。

## 2026-11-21 triage 照合 (by: judge)

verdict: hold

11-18 以降、この RFC と ADR-0093 に触れた commit は 11-18 の照合 commit だけ。P3-05.1 は ADR-0093 の追補が待つもの（段の順序 P2-04.13、data repo のパス）が未成立のまま。

## 2026-11-25 triage 照合 (by: judge)

verdict: hold

11-21 以降、この RFC と ADR-0093 に触れた commit なし。P3-05.1 は ADR-0093 の追補が待つもの（段の順序 P2-04.13、data repo のパス）が未成立のまま。hold が 3 回続き、理由が P3-05.1 にしか当たっていないので、11-28 の cycle で残りの行（P2-05.2 の残り、P2-05.3 / .8 / .9、P0-03.6、P3-02.2）の前提を照合し、出せる行を packet に切る。

## 2026-11-28 triage 照合 (by: judge)

verdict: ask-owner

11-25 の予告どおり、P3-05.1 以外の行の前提を照合した。P2-05.2: 決定の投影 `pipeline/decisions/decisions.jsonl` と退役 skill の一覧（`pipeline/skills-index.json` の `retired`）は data repo にあり、`pipeline/gate/`（ゲートの記録の投影）は無い。DATACARD に decision log の節は無い（見出しは §1〜§7 と下位節だけ）。P2-05.3: 計器ログの投影は `comment-outcomes`（最新 2026-10-30）と `relevance-reading` があり、shadow 憲法と skill selection の投影は無い。P0-03.6: data repo の `.github/workflows/secret-scan.yml` は gitleaks の既定 rule だけで、メール形の allowlist は無い。次の packet に P2-05.2 の残り（`pipeline/gate/` と DATACARD の節）を切るかを digest で聞く。公開データの面が変わるので開始の OK が要る。

## 2026-11-28 著者回答 (by: owner)

triage digest 2026-11-28 を推奨どおり承認: S61 を判断役の既定で開始する（P2-05.2 の残り: ゲートの記録 gate_record / gate_item の投影 `pipeline/gate/` を自由文の `reason` 欄を除いて出し、DATACARD に decision log の節を足す）。

## 2026-11-28 検収 (by: judge)

S61（P2-05.2 の残り）を main に取り込んだ（`5b92701d`..`82e31442`、ff-only。packet は [`docs/plans/rfc-0067-s61-gate-projection.md`](../docs/plans/rfc-0067-s61-gate-projection.md)）。`scripts/gate_projection.py` がゲートの記録（`gate_start` / `gate_record` / `gate_record_amend` / `gate_item`）を欄の許可リストで `pipeline/gate/gate.jsonl` に投影し、`sync-research-data.sh` が decisions の投影の後に呼ぶ。自由文（`reason`・`note`・`*_verdict`・`rec_revised` の散文ほか）は出さない。別プロセスのレビューで 3 件を差し戻して直した（訂正行 `gate_record_amend` を独立の行で出す、`rec_revised` の `<from>->` 接頭辞だけを `rec_original` に出す、`item` は短いラベルだと冒頭と DATACARD 文面に書く）。判断役の verify は exit 0（6555 passed）。本番ログに当てた投影は 451 行で、自由文の鍵は 0。

残り:

- DATACARD の decision log 節: data repo の `DATACARD.md` は手で保守していて（sync は `--exclude='DATACARD.md'`）、この repo から書かない。文面は `docs/evidence/regimes/datacard-patch.md` の block 5。次の sync で `pipeline/gate/` が出た後に、オーナーが §2 "Pipeline instruments (pipeline/)" に貼る。同じ貼り付けで data repo の `DATACARD.md:57`（"four files the sync writes"。実際は 7）も直せる
- archived 一覧は `pipeline/skills-index.json` の `retired` で既に公開面にある
- diff 外: `docs/decision-history/0010-research-data-sync.md:107`（2026-10-31 の追補）の rsync 後に生成するファイルの列挙に `pipeline/gate/` が無い。記録は当時の事実として据え置く。takedown（`retract_takedowns`、`sync-research-data.sh:519/560`）が生成物の書き出しより前に走るので、生成物への takedown は次の sync で戻る — `decisions/`・`value-layer/`・`skills-index` も同じで、S61 より前からある

この RFC の残り: P2-05.3 / .8 / .9、P3-05.8、P3-05.1、P0-03.6、P3-02.2、上の DATACARD の貼り付け。state は accepted のまま。

## 2026-12-02 triage 照合 (by: judge)

verdict: ask-owner

S61 の投影は公開面に出た: data repo の `pipeline/gate/` がある（data `9c6b234`、2026-12-02 の sync）。DATACARD の decision log 節の貼り付け（`docs/evidence/regimes/datacard-patch.md` の block 5、オーナーの手）はまだ（data repo の `DATACARD.md` に `pipeline/gate` の行が無い）。次の packet の候補は P2-05.3 の残り — shadow 憲法（`logs/constitution-shadow.jsonl`）と skill selection（`logs/skill-selection-*.jsonl`）の本文抜き投影。公開データの面が変わるので開始の OK を digest で聞く。

## 2026-12-09 triage 照合 (by: judge)

verdict: ask-owner

12-02 の照合が digest に出すとした P2-05.3 の次の packet（shadow 憲法 `logs/constitution-shadow.jsonl` と skill selection `logs/skill-selection-*.jsonl` の本文抜き投影）は、12-02 の digest が公開されなかったので今回の digest の開始の OK に出す。前提: gate の投影は `scripts/sync-research-data.sh:620`（P2-05.2）にあり、同じ置き方を足す形。2 種のログは 154 ファイルある。DATACARD の decision log 節の貼り付け（オーナーの手）は data repo でまだ。

## 2026-12-09 著者回答 (by: owner)

triage digest 2026-12-09 を推奨どおり承認: P2-05.3 の残り（shadow 憲法 `logs/constitution-shadow.jsonl` と skill selection `logs/skill-selection-*.jsonl` の本文抜き投影）を S64 として Agent build に出す。形は、承認の後に判断役がロードマップ P2-05.3 との食い違い（判断役の既定は skill selection を行ごとに出す形、ロードマップは週次集計）を聞き、オーナーがロードマップの形を選んだ（同じ日の session で）: shadow 憲法 = ts / cosine（`cosine_vs_current`・`overlap_vs_paper_view`）/ sha（`current_sha256`）/ sections（`constitution_files`）/ verdict、skill selection = 週次集計（選択の行数、選ばれた回数の上位 10 件、選ばれなかった skill の数）。出力先は `pipeline/instrument-logs/`。`relevance-*` と `comment-outcomes` は別の packet。packet は [`docs/plans/rfc-0067-s64-instrument-log-projection.md`](../docs/plans/rfc-0067-s64-instrument-log-projection.md)（build の最初の commit で入る）。

## 2026-12-09 検収 (by: judge)

S64（P2-05.3 のうち shadow 憲法と skill selection の 2 本）を main に取り込んだ（`7d632c17`..`8d36d011`、ff-only。packet は [`docs/plans/rfc-0067-s64-instrument-log-projection.md`](../docs/plans/rfc-0067-s64-instrument-log-projection.md)）。翌朝の無人 sync から data repo の `pipeline/instrument-logs/` に 2 本が出る。

- `constitution-shadow.jsonl`（`scripts/constitution_shadow_projection.py`）: `ts`、`verdict`、`cosine_vs_current`、`overlap_vs_paper_view`、`current_sha256`、`constitution_files`（ファイル名の形の文字列だけ）。prompt / output / thinking と pattern id は出さない
- `skill-selection-weekly.jsonl`（`scripts/skill_selection_weekly_projection.py`）: 1 週 1 行で `week_end`、`selection_rows`、`top_selected`（上位 10 件の名前と回数）、`catalog_count`、`never_selected_count`。週は log ファイル名の UTC 日付で土〜金（週次チェーンの JST 日付と 9 時間ずれる）、後の日付が出た週だけを書く
- packet の `unknown_selected` は落とした（packet との違い）。別プロセスの review が、書き手（`src/contemplative_agent/core/skill_selection.py:263-276`）が外れた名前を `rejected_names` に分けるので `selected` は常にカタログの部分集合、この欄は構造的に常に 0 で、公開の読み手に「選択器は名前を作らない」と誤読させる、と指摘した。ロードマップの集計にもこの欄は無い。`rejected_names` の件数を出すかは新しい公開欄なのでオーナーの判断（今回は出さない）
- `rfcs/README.md` の索引の再生成（`4560b51a`）は build が名指した逸脱として受け入れた — 判断役の `600c2119` が索引を古いままにし、main で `tests/test_rfc_frontmatter.py::test_index_is_generated` を落としていた
- 判断役の verify は差し戻し後の先頭で exit 0（6595 passed）。別プロセスの review: 初回 correctness 1 件（上の `unknown_selected`、採用 → 差し戻し 1 回）、再 review 1 件（DATACARD block 6 の表の行が「closed」のまま — 判断役が main で 1 語を直した、`5e0d1ae2`）。optional（`COLUMNS` の二重定義、「JST」より「ローカル時刻」、`.tmp` の残り）は採らない
- 残り: ADR-0010 に P2-04.1 の除外表は無い（P2-04.1 の partial supersede は ADR-0114 で、ファイルごとの表は sync script に返した）。`docs/decision-history/0010-research-data-sync.md:107` の生成物の列挙は `pipeline/gate/` も `instrument-logs/` も名指していない。DATACARD block 6 の貼り付けと data repo README の選択分布の併記はオーナーの手。P2-05.3 の `relevance-*` と `comment-outcomes`、P2-05.8 / .9 はこの RFC に残る

## 2026-12-12 著者回答 (by: owner)

triage digest 2026-12-12 を既定のとおり承認（note なし）。公開する欄: relevance は 1 週 1 行（week_end、行数、source 別件数、
verdict 別件数、P(top) の 5 帯の件数。post id と本文は出さない）。comment-outcomes は 1 週 1 行（week_end、outcome 別件数）。
skills/INDEX.md の selected_90d は直近 90 日の選択回数を skill 名ごとに数える。packet S67 を Agent build に出す。

## 2026-12-12 DATACARD と README の反映（オーナーの指示でプロジェクトの session が実施）

data repo `f737006`: DATACARD に block 5 / 6 と境界 R30〜R36 を入れ、README（日英）にスキル選択の分布を書いた。「オーナーの手」としていた貼り付けはこれで済み。
同じ commit で、README・llms.txt の「判断ログは公開しない」「強制 push」を現行に直した。data repo の手書きファイルは、オーナーが差分を承認すれば session が書いて push できる。
残り: `docs/evidence/regimes/datacard-patch.md` の block 5 / 6 の "(from the next sync)" は公開済みなので外す（RFC-0067 は S67 が claim 中なので、ここでは触らない）。

## 2026-12-12 検収 (by: judge)

S67（P2-05.3 の残り relevance / comment-outcomes と P2-05.8 の `selected_90d`）を main に取り込んだ（`1b5f586e`..`e14d09de`、ff-only。packet は [`docs/plans/rfc-0067-s67-relevance-outcomes-selected90d.md`](../docs/plans/rfc-0067-s67-relevance-outcomes-selected90d.md)）。翌朝の無人 sync から data repo に出る。

- `pipeline/instrument-logs/relevance-weekly.jsonl`（`scripts/relevance_weekly_projection.py`）: 1 週 1 行で `week_end`、`rows`、`by_source`（feed / seed / reply / other）、`by_verdict`（`{answered,not_answered}_{pass,block,no_verdict}` — `decision_reason` が `answered` か × `enforce_gate`）、`p_top_bands`（`P_TOP_STRATA` と同じ 5 帯）。relevance 行に `verdict` の鍵は無いので、承認した「verdict 別件数」をこの 2 鍵の畳み込みで組んだ
- `pipeline/instrument-logs/comment-outcomes-weekly.jsonl`（`scripts/comment_outcomes_weekly_projection.py`）: 1 週 1 行で `week_end`、`by_outcome`（`no_reply` / `replied`）。comment-outcomes にも `outcome` の鍵は無く、`comment_state` 行の `has_reply` で数える。`read_comment_outcomes` の読み（publish 行と選択に結べるものだけ、公開週、2 日未満を除く）とは数え方が違い、そのことを冒頭コメントと DATACARD 案に書いた
- `skills/INDEX.md` と `pipeline/skills-index.json` に `selected_90d`（log の最新日から遡る 90 日、選択器と同じ名前の作り方で数える）。`selected_90d_window`（窓の 2 つの日付）は承認した欄の外だが日付だけで、判断役が受け入れた（代理決定）
- 検収: branch は `origin/main` から切られていたので判断役が rebase した（3 回 — main が動いたため）。差し戻し前の先頭で full verify exit 0（6615 passed）。別 process の review は初回 correctness 1 件（`selected_90d` の引き鍵が選択ログの名前と違う — 引用符・非 ASCII・80 字超で 0 になる。今の 53 名はどれも該当しない）と nit 4 件、optional 4 件のうち読めない log で index 全体が止まる 1 件を採り、差し戻し 1 回。security review は 0 件。再 review は correctness 0 件。差し戻し後の full verify は 6618 passed / 1 failed で、失敗は main の `rfcs/0071` の文字列（`3bcf876e` で main が直した、build の diff ではない）。その後の rebase は rfcs の 1 行だけで、関係するテスト 189 件が通った。DATACARD 案の 1 語（publish 行が選択に結べること）は判断役が直した。採らない optional: `ts` の壊れた最新行の扱い（前からある）、同名 skill の二重計上（選択器も区別できない）、`by_verdict` / `by_source` が出た組み合わせだけを書くこと（冒頭コメントどおり）
- 残り: DATACARD block 6（`docs/evidence/regimes/datacard-patch.md`）の data repo への貼り付けはオーナーの手（S64 と同じ）。`docs/plans/roadmap-2026-10/STATUS.md:421` の P2-05.8「残: selected_90d」は閉じたロードマップの凍結記録なので直さない。P2-05.9 はこの RFC に残る

## 2026-12-16 triage 照合 (by: judge)

verdict: dead-band

残りは P2-05.1、P2-05.2（残り）、P2-05.9、P3-05.8、P3-05.1、P0-03.6、P3-02.2。着手できる行（P2-05.9 ほか）はあるが、この cycle の WIP 3 は RFC-0081 / 0082 / 0083 に使った。

## 2026-12-19 triage 照合 (by: judge)

verdict: ask-owner

次の packet の候補は P2-05.9（公開 comment-report の各行に、その発話へ注入した skill の名前を出す）。止めていた理由の P1-06 凍結窓と、依存の P2-05.3 / .4 は片付いている。公開面に新しい欄が増えるので、開始の OK を digest で聞く。

## 2026-12-19 著者回答

P2-05.9 の開始を承認（triage digest 2026-12-19、推奨どおり。公開面に skill 名の欄を足し、過去分は手元の記録から補う）。S75 として Agent build に出した。

## 2026-12-19 検収 (by: judge)

S75 を main に取り込んだ（[packet](../docs/plans/rfc-0067-s75-comment-report-skills.md)、本体 `c2290368`、先頭 `e58a9ce6`、ff-only、差し戻しなし）。

- コメント・返信・自己投稿の記録に、その発話へ渡した skill の名前が `**Skills:**` の 1 行で出る。0 件、選択の失敗、記録が無い古い行の 3 つは区別できる。公開済みのレポートは書き換わらない
- 過去分は `pipeline/instrument-logs/comment-skills.jsonl` で引く。2026-09-09 以降に公開したコメントと返信 6,470 件がすべて選択と結び付いた。それより前と自己投稿は、結ぶ記録が無いので引けない
- 判断役の full verify は先頭で exit 0（6712 passed）。別 process の review は要修正 0 件。optional 1 件（skill が 1 本も無いときの文言）を採った
- 残り: DATACARD block 7（`docs/evidence/regimes/datacard-patch.md`）の data repo への貼り付けはオーナーの手
- P2-05.9 は閉じた。この RFC の残りは P2-05.1、P2-05.2（残り）、P3-05.8、P3-05.1、P0-03.6、P3-02.2

## 2026-12-23 triage 照合 (by: judge)

verdict: ask-owner

12-19 の検収が書いた「残り 6 行」を実物と照合した。2 行は済んでいて、2 行は要らなくなり、着手できるのは 2 行。

- P2-05.1: 済（2026-11-06 に取り込み、`e2ba431d`）。残りの一覧に入れていたのは誤り
- P2-05.2: 済。`pipeline/gate/` と `pipeline/decisions/` は data repo にあり、退役 skill の一覧は `pipeline/skills-index.json` の `retired`、DATACARD §2 に decisions / gate の 2 行がある
- P3-05.8（`source_ids` の backfill）: 本番の skill 53 本のうち 48 本の frontmatter に `source_ids` が無いが、うち 44 本は公開済みの `pipeline/decisions/decisions.jsonl` の行（`source_ids` を持つ 1,229 行）からファイル名で引ける。引けない 4 本は記録そのものが無い。値層のファイルを 48 本書き換える理由が無いので、閉じる案を digest で聞く
- P0-03.6（メール形の allowlist）: data repo 全体でメール形は 3 件、すべて `example.com`。閉じる案を digest で聞く
- P3-05.1（data repo の点検を週次に配線）: 待っていた 2 つが揃った。段の順序 P2-04.13 は済（STATUS）、data repo のパスは `scripts/weekly-analysis.sh:42` にある。`--data-repo` を今の data repo に当てると findings 0 / errors 0。開始の OK を digest で聞く。`scripts/weekly-*` なので取り込みは diff を見せて別に OK をもらう
- P3-02.2（初期 14 日分析の改題）: data repo の README・llms.txt・DATACARD は直っていて、本文 2 本（英・日）の 1 行目だけが旧題のまま。digest で聞く

4 行が決まれば、この RFC は done にできる。

## 2026-12-23 digest 承認（オーナー）

- P3-05.8: 作業なしで閉じた。`source_ids` の無い skill 48 本のうち 44 本は公開済みの `pipeline/decisions/decisions.jsonl` からファイル名で引け、引けない 4 本は記録が無い。値層のファイルを書き換える理由が無い
- P0-03.6: 作業なしで閉じた。data repo のメール形は 3 件で、すべて `example.com`
- P3-02.2: 本文 2 本（英・日）の 1 行目を「最初の 14 日間の分析（旧題つき）」に直した。ファイル名は変えていない
- P3-05.1: S78 で始める。`scripts/weekly-*` に触るので、取り込みは diff を見せて別に OK をもらう。済めばこの RFC は done にできる

## 2026-12-23 検収: S78（P3-05.1）と完了 (by: judge)

オーナーが差分を見て取り込みを承認し、main に入れた（`a7ae32dc`..`f28fd3f3`、packet は [S78](../docs/plans/rfc-0067-s78-weekly-data-repo-scan.md)）。

- 週次の stage 6b は、data repo の checkout があるときに `--data-repo` を渡す。audit の行の `data_repo=checked|absent` で読んだかどうかが分かる。最初に読むのは 2026-12-26 の週次
- レビュー: 指摘 1 件を採った（形の違う `graph.jsonld` で本体側の findings まで失われる。判断役が packet の例外を認め、`scripts/docs_consistency_scan.py` を直した）。修正版の再レビューは指摘 0 件
- 判断役の full verify は取り込んだ先頭で exit 0（6862 passed）
- 決めていないこと: `--data-repo` の撤去条件「8 回連続の土曜で 0 件」は、4 回空振りで月次に落ちる規則と噛み合わない（事実は ADR-0093 の 2026-12-23 追補）。次の digest で聞く
- diff 外: `.claude/skills/weekly-gate/SKILL.md:479` は docs の findings を「自己文書のみ、同じ commit で直す」と書いているが、`data_*` の findings は data repo 側で直す。`.claude/` の変更なのでオーナーの一言を待つ

残る行は無い。state を done にした。
