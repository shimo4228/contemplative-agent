---
name: weekly-gate
description: 土曜の単一承認セッション（ADR-0085 / ADR-0098）。無人 weekly チェーンの成果物（weekly-{end-date}-findings.md と各計器の per-week JSON）を直接読み、値層の承認（insight staging の adopt-staged / identity / never-selected の退役）、dead code の削除判断、rfcs/ の無人起票の機微点検と commit、週次文書を読んで公開面へ promote（公開に出すのはこのゲート）、gate メトリクスの記録、続けて土曜の task-triage cycle（Step 8）までを 1 セッションで行う。Use when the user says 「週次の承認をする」「週次のゲートをやる」/weekly-gate, or on Saturday after the unattended chain has run. NOT for — code 修理の適用（ADR-0098 で廃止。修理は task-triage loop の担当）、診断起票 draft の採否をゲートの区分で裁くこと（→ Step 8 の triage digest）。
origin: shimo4228
user-invocable: true
---

# Weekly Gate — 土曜の単一承認セッション

無人チェーン（`scripts/weekly-pipeline.sh`、ADR-0085 / ADR-0098）は **commit も adopt も
しない**。このセッションが週 1 回の人間ゲート。ADR-0098 以降、チェーンは patch を作らず
（修理は診断が台帳へ起票 → task-triage loop が担当）、decision packet も無い —
このセッションが findings と計器 JSON を**直接読む**。

## 手順

### Step 0. Pipeline status と欠報チェック（必須・最初）

**最初の 1 行 — 開始の記録**（P2-01.2。所要分の数え方は Step 7）:

```bash
python3 scripts/pipeline_audit.py \
  --log "$MOLTBOOK_HOME/logs/pipeline-metrics.jsonl" \
  --run-id "gate-{end-date}" --event gate_start \
  $(python3 scripts/input_provenance.py gate --as-fields)
```

`$(…)` は `--field git_head=<sha> --field gate_sha12=<この SKILL.md の sha12>` に展開される
（P2-02.7。無人チェーン側の `chain_start` の来歴 5 欄と対 — 週の途中で指示書が変わった週を
後から分割点にできる）。

**土曜の時刻表**（JST。P2-01.11）:

- 無人チェーン（土 09:00 起動）の期待終了 ≤ 12:00。遅れても `CHAIN_DEADLINE_SECONDS`（既定 10800 = 09:00 → 12:00、`scripts/weekly-pipeline.sh`）で打ち切られる
- watchdog: 12:30 / 13:30（`com.moltbook.watchdog.plist`）
- task-triage の土曜 cycle: このセッションが Step 7 の後に Step 8 として回す（triage は Step 6d の commit と
  当日の決定を読むので、ゲートの後に置く）。水 17:07 の cycle は別スレッド
- このゲートの起動: 土 10:00、オーナーの Claude プロジェクトの定期実行が Mac のスレッドを立てる
  （launchd の `weekly-gate-ca` は停止済み、plist は戻すために残す）
- ゲートの時間予算: 127 分（決定 ≤ 5 件の代理。`docs/plans/roadmap-2026-10/decisions.md` の配分規約）
- Ollama の guard 窓: 13:00–16:45 / 19:00–22:45（JST 0/6/12/18 時のセッションと重ねない、`scripts/ipd-two-arm.sh`）
- Ollama を使う読み（shadow 憲法 / IPD / null pair）はこのゲートでは回さない — 平日の guard 窓で前日までに取る

3 点セット（+ 四半期の (d)）。それぞれ別の問いに答える — 片方をもう片方の代わりにしない。

#### (a) 欠報チェック と (b) 承認対象 run の完走確認（同じ 1 コマンド・決定論・最初）

```bash
python3 scripts/pipeline_run_status.py {end-date}
```

`{end-date}` の期待成果物（chain が書く 8 本。表はこの script が持ち、`tests/test_pipeline_run_status.py` が
`weekly-pipeline.sh` との食い違いを落とす）の present / MISSING と、`logs/weekly-pipeline-audit.jsonl` から
当該 run の全 `stage_result`・`chain_end`・`chain reasons: …` を 1 回で出す（run_id は `weekly-{end-date}-HHMMSS`。
同一週の再実行がありうるので最新を採り、以前の試行も併記する）。終了コード 0 = 完走・欠報なし、1 = 承認より
先に提示するものがある、2 = chain が起動していない。

**無いものは欠報として最初に報告する。** 欠報は「候補なし」ではない — 計器が沈黙した週は、その節を「対象なし」と
読んではならない（packet builder が持っていた fail-forward の欠報明記は、この 1 手順に縮退した。ADR-0098）。
`chain_end` が無い（途中死）、または `result != ok` の stage がある場合は、**承認より先に**該当行をユーザーに
提示する。`skipped` は fail-forward の正常系でもある — reason code とともに提示し、MISSING の成果物と照合して
「対象なし」なのか「生成失敗」なのかを切り分ける。identity 段の延期理由は value-layer JSON の
`identity.deferred_reason` にも書かれる（`due: true` なのに staged が無い週の理由）。

**例外（月次減速、P1-04.6）**: `dead-code-{end-date}.json` / `docs-consistency-{end-date}.json` は、
監査ログ（`logs/weekly-pipeline-audit.jsonl`）の当該 run に `stage=deadcode` / `stage=docsscan`
`result=skipped reason=CADENCE_MONTHLY` があれば設計上存在しない — 欠報ではない（Step 5 と同じ）。
`reason=CADENCE_ERROR` が出ていれば cadence 判定側の異常として報告する。

**凍結の読み（毎週 1 行）**: その週の `materials.md`（`~/.config/moltbook/logs/weekly-pipeline/weekly-*/materials.md`）の `## Freeze Reading` の 1 行を
直接読んで briefing に出す（レポートには転記されない — 数値経路に LLM を通さない）（`scripts/freeze_reading.py`、ADR-0080 追補 2026-10-24「凍結」）。`candidate=freeze candidate`
が出た週だけ verdict（`gate_record` の `freeze_verdict=`）を人間が書く — report の `verdict` 群の項目の note に書き、セッションが Step 7 で写す。**停止リスト**（同追補）の行を
1 つ閉じるか期日を更新し、表が空になった週を記録する。

**自己調節の読み（毎週 8 週表）**: 同じ `materials.md` の `## Self-Regulation Reading`（`scripts/self_regulation_reading.py`、
P2-01.5）を直接読む。列は並べて読み、足し合わせない。読み方（何が見えたら何を問うか）は ADR-0080 追補（2026-11）。ロードマップ執行分は
裁定数・所要分・ゲート外作業・一致率の外に置いてある（P2-01.13）。`self-regulating candidate` / `metabolism floor reached` の行は材料で、十分性の verdict は
人間が report の `verdict` 群の項目の note に書き、セッションが Step 7 の `gate_record` の `--field self_regulation_verdict=<text>` に写す（読み値がまだ無い回は「材料なし」）。

#### (c) 周辺ジョブ（distill / insight / backup）

`$MOLTBOOK_HOME/reports/PIPELINE-STATUS.md` を読む。❌ があれば**承認より先に**提示する。

**鮮度**: `Last check:` が 36 時間より古い、または `Next check by:` を過ぎている場合は、watchdog 自体が止まっている（watchdog silent）。❌ と同じ扱いで**承認より先に**提示する（✅ ばかりの古い status は健全の証拠にならない）。`Notified:` の `rc=` が 0 以外なら通知が届いていない。chain 側の `WATCHDOG_STALE`（`chain_start` の `watchdog_age_h`、72 時間超）は (b) の reason として同じ件を指す。

**誤読注意**: weekly 系 2 行（weekly-report / weekly-findings）は、**土曜午前
（締切 Sat 12:00 / 13:00 より前）は前週の成果物を映すのが正常**（watchdog の
`anchor_sat()` は締切前は前週を anchor する設計）。「✅ ばかりだから当日 run も健全」と
読まない — 当日 run の完走は (b) のみが正。

#### (d) 四半期の T4 棚卸し（四半期境界後の最初に開催した土曜ゲートだけ）

ADR-0101 D4。判定は決定論の 1 行 — 今四半期（1/1・4/1・7/1・10/1 起点）の `gate_record` に
`t4_run` が無ければ、このゲートが「四半期境界後の最初に開催した土曜ゲート」（休みの土曜は
数えない — 開かれなかったゲートは記録を残さないので、この判定が自然に飛ばす）:

```bash
python3 - "${MOLTBOOK_HOME:-$HOME/.config/moltbook}/logs/pipeline-metrics.jsonl" {end-date} <<'EOF'
import datetime as dt, json, sys
path, end = sys.argv[1], dt.date.fromisoformat(sys.argv[2])
gate = end + dt.timedelta(days=1)
q_start = dt.date(gate.year, 3 * ((gate.month - 1) // 3) + 1, 1)
done = [r for r in map(json.loads, filter(str.strip, open(path)))
        if r.get("event") == "gate_record" and r.get("t4_run")
        and dt.date.fromisoformat(r["ts"][:10]) >= q_start]
print("T4: done this quarter" if done else f"T4: DUE at this gate (quarter from {q_start})")
EOF
```

DUE なら T4 を行う（ADR-0101 の Review-when の手順）。対象集合は census の登録表
（`scripts/_census_registry.py`）から、削除が決まって branch に乗っている分を差し引いて決める
（削除 PR の merge を待たない）。各計器の行に**読み手の種別**の列を足す — 人間（briefing の
1 行）/ Claude Code 対話 / Claude Code headless（`claude -p` の weekly-report）/ code（決定論）
の 4 値（P1-04.16。人間の 1 行が無い計器の振り分けはこの回では決めない）。同じ回で
`docs/plans/roadmap-2026-10/ROADMAP.md` の §2（完成の判定表）を通読し、層別の verdict を
Step 7 の `gate_record` に書く（`freeze_verdict=` / `self_regulation_verdict=` と同形。読み値が
まだ無い行は「材料なし」）。T4 を行ったら Step 7 の `gate_record` に `--field t4_run=<回数>` を足し、
所有 ADR（ADR-0101）に `T4 run N (YYYY-MM-DD)` の注記を書く。

### Step 1. Decision inventory の提示

(a) で読めた成果物から、今週の判断対象を件数とスコープで明示列挙する
（docs/GOVERNANCE.md の規則 1: 1 作業 1 ゲート）:

- insight staging: `ls "$MOLTBOOK_HOME/.staged/"*.md` の件数（identity.md が居るか含む）。うち
  `.meta.json` に `revises` があるものは**スキルの改訂**として別に数える
- value layer cadence: value-layer JSON の identity / constitution due と rules 読み値
- dead code: JSON の candidates 件数
- docs consistency: JSON の findings 件数
- never-selected: JSON の strict / dormant / below_floor 件数
- 混同対（ADR-0105）: confusion-pairs JSON の pairs 件数と、候補ファイルの行数
- **診断起票の draft**: 今週 `rfcs/`（台帳の正本。pipeline の起票先でもある）に増えた
  `state: draft` の件数 — **本セッションでは採否しない**（task-triage digest の担当。
  ここでは存在の報告のみ）。ただし**公開へ出す commit はここの仕事**（Step 6d）
- **週次文書の公開**: `reports/analysis/weekly-{end-date}.md` と `-findings.md` の有無。毎日の sync は
  これを出さないので、公開するかはここで 1 本ずつ決める（Step 6d の promote）

findings.md（F1/F2/F3）は判断材料として読む — F2 の問いはユーザーに提示してよいが、
F1 の実装はここでやらない（起票済み。修理は triage 経由）。

### Step 1b. 提示の規律 — eli5 ブリーフィング（以降の全区分に適用）

**オーナーは週次文書・findings を直接読まない**（RFC-0010 の読み口転回、2026-08-26）。
このセッションが唯一の読み口: 裁定 1 件ごとに、平易な日本語で「これは何で、証拠は
こう」を説明する。判断は**項目単位**で、1 項目 = ゲート report（Step 1d）の 1 枚。区分を
1 項目にまとめない（唯一の例外は Step 4 の reject 群）。各項目にこの順で書く（括弧は
report の項目の欄）:

1. **何の問題か / 何の候補か**（`reason`）— 前提知識ゼロで分かる 1〜3 文。専門語・repo 内部語は
   その場で 1 語ずつ普通の日本語に開く。同じ概念は同じ語で呼び、途中で言い換えない
2. **証拠 — 軸ごとに分けて**（`evidence`、1 軸 1 行）— 候補に付いた証拠（新規性・環境の反応・頻度など）を
   **軸ごとに別々の行**で見せる。合成した単一スコア・総合評価は作らない（ADR-0080 追補の
   単一スカラー還元禁止をゲート面でも守る）
3. **推奨 + 理由**（`recommendation` = 選択肢の値、`rec_reason` = 理由 1〜2 文）— テンプレートが
   証拠と別の枠に描く。原文にない判断を証拠として語らない
4. **承認すると何が変わるか**（`effect`）— 1 文
5. **取り消せるか**（`reversibility`）— 下の可逆性表の該当行
6. **残る懸念**（`concerns`）— 成果物に所見があればそれ。無ければ「なし」

**縛り（レンズの可視化 — 実効フィルタ化の防止）**:

- **キュー全件を report に載せる。** 「明らかに却下だから見せない」をしない — 間引きは
  それ自体が承認判断の代行になる（ADR-0097 の headless reviewer が実効フィルタ化した形の
  再建を防ぐ）。group reject（Step 4）でも構成要素を `target` と `evidence` に列挙する
- **選択欄は推奨を選んだ状態で始める**（オーナー指示 2026-12-12、全区分）。オーナーは違うと思う項目だけ
  変えて承認する。ページは触った項目を `source: "chosen"`、触らなかった項目を `source: "preset"` で
  保存する。推奨が却下の項目は `rec_reason_code` も埋める（空だとその項目だけ未完了で残る）。推奨を
  書けない項目は `recommendation` を空にする — 選択欄も空で始まり、人間が選ぶまで承認できない
- **説明・推奨・裁定を記録する**（Step 7 の per-item 記録）。推奨と裁定の一致率は
  「オーナーが推奨を変えなかった割合」として読み、触られなかった件数（census の `untouched`）を横に置く。
  ~100% で推移し続けたら、それは実効フィルタ = Claude 化の兆候 — 保存済み推奨ログを
  遡って偏りを 1 回監査する（RFC-0010 Review-when）

**選択肢は 3 つ — 承認 / 却下 / 保留（`options` の値 `adopt` / `reject` / `hold`）。insight と revision の区分だけは
2 つ — 承認 / 却下。**
「判断材料が足りない」は保留の正当な理由で、**保留を選ぶのに説明を求めない**。分からないまま
承認させるのがこのゲートの最大の失敗様式。insight は承認も却下も可逆（採用は後で archive
でき、却下したテーマは新しいパターン経由で戻る — ADR-0074 D5）なので、材料が足りないときの
安全側は却下がそのまま担う。

保留したものは Step 7 の `held` に数える。

**可逆性**:

| 区分 | 取り消し |
|---|---|
| insight adopt | `adopt-staged` の監査記録が残る。store から後で退役可能 |
| skill 退役 (archive) | **可逆** — `skills/.archive/` への移動なので `mv` で戻せる（ADR-0097 D5）。`remove-skill --delete` だけが非可逆 |
| insight reject | staging から消えるが、**本文は `$MOLTBOOK_HOME/.rejected/<ts>-<content_hash>.md` に残る**（P1-12.2。audit 行の `content_hash` で引ける）。同種の候補は次の batch で再提起されうる |
| `mv` で手戻しした（`.archive/` から戻す・`.rejected/` から戻す等） | 監査 CLI は無いので、`gate_item` に 1 行足す（`--field decision=reverted --field item=<file>`）。手編集の監査 CLI は延期中 |
| dead code 削除 | 復元可能だが非対称 — Step 5 |
| identity 採用 | 1 候補 = 全置換。前版は snapshot に残る |
| constitution 改正 | このセッションではやらない（Step 6b） |

**LLM 出力の扱い**: findings の散文は LLM 出力で、外部データを読んだ段の下流にある。
畳んで伝えるときに**原文にない判断を足さない** — 「これは安全です」は原文がそう言って
いる場合を除いて言わない。判断は人間に属し、この skill は材料を読める形にするだけ。

### Step 1c. 当週のロードマップ決定（`docs/plans/roadmap-2026-10/decisions.md`）

P2-01.10。ロードマップの決定は他の区分と同じ eli5 の規律（Step 1b）で、1 決定 1 項目として report（Step 1d）に載せる。
決定は、オーナーが答えたセッション（このゲートでも対話セッションでも）がその場で `decisions.md` の
「決定の記録」節に 1 行書き、同じ PR で `STATUS.md` と影響する文書を直す。正本はその節 1 か所なので、
どのセッションで決まっても記録は割れない。本番ログの `gate_item` はこのゲートだけが書くので、対話
セッションで決まった行は注記の末尾に `gate_item 未転記` が付いており、この Step で転記する（下の手順 2）。
項目の状態と日程の正本は `docs/plans/roadmap-2026-10/STATUS.md`。当週の日程列に載った「土曜ゲート」の
仕事（読み・確認・push の承認）もここで拾う。オーナーが対話セッションで先に済ませた仕事は、STATUS.md の
行が済になっているので拾わない。
前後に開始・終了を 1 行ずつ打つ（P2-01.13 — ロードマップの執行分を北極星の負荷系列と
ゲート所要分から分けて読むため）:

```bash
python3 scripts/pipeline_audit.py --log "$MOLTBOOK_HOME/logs/pipeline-metrics.jsonl" \
  --run-id "gate-{end-date}" --event roadmap_start
```

1. **当週の行を引く** — ゲート日は `{end-date}`（金曜）+ 1 日。`decisions.md` の表は
   2026 年の行を `MM-DD の土曜ゲート`、2027 年以降を `YYYY-MM-DD の土曜ゲート` と書く。
   同じファイルの「決定の記録」節に載った ID は決定済みとして分け、**再提示しない・`gate_item` を
   打ち直さない**（2026-10-24 の一括決定は 2026-10-31 に転記済み）。提示するのは `open` の行だけ:

   ```bash
   python3 - docs/plans/roadmap-2026-10/decisions.md {end-date} <<'EOF'
   import datetime as dt, sys
   path, end = sys.argv[1], dt.date.fromisoformat(sys.argv[2])
   gate = end + dt.timedelta(days=1)
   label = f"{gate:%m-%d}" if gate.year == 2026 else f"{gate:%Y-%m-%d}"
   lines = open(path, encoding="utf-8").read().splitlines(keepends=True)
   decided, pending, in_record = {}, [], False
   for line in lines:
       if line.startswith("## "):
           in_record = line.startswith("## 決定の記録")
       cells = [c.strip() for c in line.split("|")]
       if in_record and len(cells) > 4 and cells[1].startswith(("D-", "ROADMAP-")) \
               and cells[2] != "未決":
           decided[cells[1]] = f"{cells[2]} ({cells[3]})"
           if "gate_item 未転記" in cells[4]:
               pending.append(f"{cells[1]} = {cells[2]} (decided_at={cells[3]})")
   rows, done = [], []
   for line in lines:
       cells = [c.strip() for c in line.split("|")]
       # Decision rows only: the per-gate count table shares the date cell.
       if len(cells) > 2 and cells[1] == f"{label} の土曜ゲート" \
               and cells[2].startswith(("D-", "ROADMAP-")):
           if cells[2] in decided:
               done.append(cells[2])
           else:
               rows.append(line)
   print(f"gate {gate}: {len(rows)} open roadmap decision(s), {len(done)} already decided")
   print("".join(rows), end="")
   for i in done:
       print(f"decided (do not re-ask): {i} = {decided[i]}")
   for p in pending:
       print(f"to transcribe: {p}")
   EOF
   ```

2. **対話セッションで決まった行を転記する** — 上の出力の `to transcribe:` 行を、report の承認の後に
   Step 7 と並べて 1 件ずつ、手順 5 のコマンドで打つ。仰ぎ直さない（report には載せない）。`decision` と `decided_at` は記録の値、`recommendation` と
   `recommender` は手順 5 と同じく本文の推奨から、`reason` には注記の経路（例:
   `attended session 2026-10-31: …`）を書く。その ID に前の `gate_item` が既にあるとき（決定の変更）は、`reason` の先頭に `supersedes <前の run_id>` を書く — 読み手は ID ごとに最後の行を取る。打った行の注記の `gate_item 未転記` は
   `gate_item は gate-{end-date} に転記` に書き換え、Step 6d の commit に含める。束の閉じも同じで、
   `grep -n 'gate_item 未転記' docs/plans/roadmap-2026-10/closures.md` の行を手順 6 の形で打ち、
   状態を `closed` に直す
3. **繰り越しを先に言う** — 「前週から繰り越した行: N（ID）」を 1 行（2026-10-17 の回は
   10-10 の 3 件 D-P0-01-1 / D-P0-01-3 / D-P0-03-2 を `decided_at=2026-10-10` で、
   `ROADMAP-2026-10` を `decided_at=2026-10-11` で打つ遡及分。上限 5 には数えない）。欠席・hold の扱いと
   縮退順は `decisions.md` の「遅れたとき」節（遅れが 2 ゲートを超えたら、後ろから延期候補を
   提示する。決めるのは人間）
4. **1 件ずつ項目にする**（Step 1d の `roadmap` 群）— 問い・選択肢の全文・推奨は `decisions.md` の
   「4.1 束ごとの決定事項」から、材料は表の「材料」列から引き、材料のコマンドは report を作る前に回して
   結果を `evidence` に書く。熟慮（種別列）は `note_required_for` に全選択肢を入れ、note を `reason` にする
5. **承認の後に 1 件ずつ記録** — `recommender` は推奨を書いたモデル名（ロードマップ本文の推奨なら
   それを書いたモデル）。遡及分と転記分は `decided_at`。このゲートで決めた行は「決定の記録」節にも
   同じ PR で 1 行書く（注記は `<MM-DD> ゲート`）:

   ```bash
   python3 scripts/pipeline_audit.py --log "$MOLTBOOK_HOME/logs/pipeline-metrics.jsonl" \
     --run-id "gate-{end-date}" --event gate_item \
     --field category=roadmap --field item=D-… \
     --field recommendation=<A|B|C> --field decision=<A|B|C> \
     --field recommender=<model-id> [--field reason=…] [--field decided_at=YYYY-MM-DD]
   ```

6. **束の閉じ** — 束を閉じるのは、その束の「束の完了条件」のコマンドを回して満たしたとき
   （このゲートでも、オーナーがいる対話セッションでも）。このゲートで閉じたら
   `--field item=<束ID> --field decision=closed` を 1 行打ち、
   `docs/plans/roadmap-2026-10/closures.md` の行（状態・日付・証跡 sha・未達の移し先）を
   Step 6d の commit に含める（P2-01.12）。対話セッションで閉じた行は手順 2 で転記する

`approver` は D-P1-12-2（2027-01-09）までは無い — それまでの roadmap 行は Claude Code の転記で、
裁定は人間の言葉。ゲートは code を適用しない（下の Out of scope）— 決まった削除 PR の merge は
ゲートの後の別セッション。

```bash
python3 scripts/pipeline_audit.py --log "$MOLTBOOK_HOME/logs/pipeline-metrics.jsonl" \
  --run-id "gate-{end-date}" --event roadmap_end
```

### Step 1d. ゲート report — 1 枚に載せ、1 回の承認で受ける

Step 1c〜6g の裁定はすべて、1 週 1 枚の Artifact report（`${CLAUDE_SKILL_DIR}/templates/gate.html`）に
項目として載せる。人間は report を 1 回読み、推奨と違う項目を変え、「この裁定で承認」を押す。report の db は
owner だけが書ける（公開の `capabilities` の `write: "owner"`）ので、`meta/approval` の行は owner が
押した記録そのもの。セッションは承認の後に、各 Step の手順どおりに実行する。Step 0 で承認より先に出すもの（欠報、
途中死、❌、watchdog silent）は `alert` 群として report の先頭に置く。

**項目**（`items/<id>`、`id` は `g-<nn>`）:

| 欄 | 中身 |
|---|---|
| `order` | 整数。下の群の順、群の中は Step の順 |
| `group` | `alert` / `roadmap` / `insight` / `revision` / `identity` / `deadcode` / `docs` / `retire` / `census` / `baseline` / `rfc` / `report` / `verdict` |
| `target` | staged のファイル名・candidate id・`P-NNN`・`D-…`・inbox の slug |
| `reason` / `evidence` / `recommendation` / `rec_reason` / `effect` / `reversibility` / `concerns` | Step 1b の 6 点 |
| `question` | 自由記述でしか答えられないとき（`freeze_verdict=` などの verdict、熟慮の決定の理由） |
| `options` | `[{value, label}]`。`alert` 以外の全項目が持つ（無い項目はページが裁定済みとして数えてしまう）。値は群ごとに決まっている — 下の表 |
| `reason_codes` | `true` なら却下に理由コード（ADR-0116 D2 の enum）を選ばせる。insight / revision / identity 群 |
| `rec_reason_code` | 推奨が `reject` の項目の理由コード。初期選択に入る |
| `note_required_for` | note を取る選択の値（熟慮の roadmap 決定、baseline の却下・保留、`verdict` 群の `record`、Step 6d の `edit`）。ページが note を必須にするのは、推奨と違う選択のときだけ。推奨どおりで note が空なら、実行では `rec_reason` を理由に写す |
| `change` | 承認されたら回すコマンドや書く行（任意）。`revision` 群では元と改訂の差分で、実行しない |

**群ごとの選択肢と、裁定から実行への写し**:

| 群 | `options` の値 | 実行 |
|---|---|---|
| `roadmap` | `decisions.md` の記号（`A` / `B` / `C` …、束の閉じは `closed`） | Step 1c 手順 5 |
| `insight` | `adopt` / `reject` | Step 4 の FILE に 1 行（`名前<TAB>reason_code<TAB>note`）。group reject の項目は構成要素 1 つにつき 1 行、全行に同じ理由コード |
| `revision` | `adopt` / `reject` | Step 4「スキルの改訂」。`adopt` は `--adopt-names` の FILE に 1 行と、`--archive-names` の FILE に 1 行 |
| `identity` | `adopt` / `reject` | `insight` と同じ |
| `deadcode` | `adopt`（削除）/ `reject`（偽陽性）/ `hold` | Step 5。`hold` は `outcome: pending` |
| `docs` | `adopt` / `reject` / `hold` | Step 5b。`adopt` は項目の `change` を実行 |
| `retire` | `adopt` / `reject` / `hold` | Step 6c。`adopt` は `--archive-names` の FILE に 1 行、`reject` と `hold` は行を足さない |
| `census` | `adopt` / `reject` / `hold` | Step 6f。`adopt` は項目の `change`（`REGISTRY` の行の変更）を実行 |
| `baseline` | `adopt` / `reject` / `hold` | Step 6g |
| `rfc` | `publish` / `edit` / `withdraw` | Step 6d |
| `report` | `publish` / `withhold` | Step 6d の promote。`publish` は文書 1 本につき `--promote <name> --sha256 <項目に記録した hash>` 1 回、`withhold` は何もしない |
| `verdict` | `record` / `none` | `record` の note を Step 7 の `--field freeze_verdict=` / `self_regulation_verdict=` に写す |

**書き手の分担**: セッションが書くのは `items/*` と `meta/run` だけ。`decisions/*` と `meta/approval` は
人間がページで書く（ADR-0116 D1 — Claude は説明係・転記者で、承認者ではない）。

**公開**: report の契約は harness の skill `harness-stocktake`（`~/.claude/skills/harness-stocktake/SKILL.md`
の Phase 3 手順 1〜3）に従い、テンプレートはこの skill の `gate.html`、`meta/run` は `{title: "weekly gate
{end-date}", created_at, run_id, phase: "proposed", approver}`。`approver` は `docs/GOVERNANCE.md` の
`Accountable operator:` 行の名前（コロンの後から ` (` の前まで）で、ページが承認者として表示し、承認の行に写す。URL は `~/.claude/.notes/weekly-gate/contemplative-agent.json`
に `{url, end_date}` で残す。Artifact の無い環境では同じ項目を `~/.claude/.notes/weekly-gate/{end-date}.md` の
表にし、裁定はこのセッションで 1 回にまとめて受ける。

読み戻し（harness 手順 3）では、`alert` 以外の全項目に `options` があることも確かめる。

**実行**: `meta/approval`（`at` が `meta/run.created_at` より後）があれば、人間がこのセッションで次に
話したときに実行する。ボタンだけではセッションは起きない。承認はページの `meta/approval` だけで受ける
（チャットでの承認は Artifact の無い環境の表のときだけ）。各項目は `decisions/<id>` の `decision`・
`reason_code`・`note` を、上の表の形に写す。`decisions/<id>` が無い項目、`decision` がその項目の
`options` に無い項目、要る理由コードや note が欠けた項目は `outcome: pending` にして実行しない —
推奨の初期選択を裁定として保存するのはページの承認ボタンで、セッションは埋めない:

- 承認者は `meta/approval.approver`。owner がボタンを押したときにページが `meta/run.approver` を写した
  文字列で、Step 4 の FILE の先頭行 `# approver: <名前>` と Step 7 の `approver` にそのまま写す（`roadmap`
  群の行は Step 1c の規則のとおり `approver` を持たない）。実行の前に `docs/GOVERNANCE.md` の
  `Accountable operator:` 行と `Registered approver:` 行の名前に照らし、空か登録名でなければ何も実行せず、
  その旨を応答に書く
- 却下の理由コードは FILE の 2 列目、note は 3 列目（Step 4）。保留は Step 7 の `*_held` に数える
- 推奨は項目の `recommendation`、裁定は `decision` で、Step 7 の `gate_item` の 2 欄になる

結果は `items/<id>` の `outcome`（`applied` / `pending` / `skipped`）・`outcome_note`・`commit` に書き戻し
（承認の後に本文を直した項目 — Step 6d の `edit` — は、直した diff を `outcome_note` と応答に載せる）、
`meta/run.phase` を `"applied"` にする。承認の後に増えた項目（実行中に見つかったもの）は次の週の
report に回す。

### Step 4. Insight staging（adopt-staged は人間の承認で実行）

staging を直接読む（`ls "$MOLTBOOK_HOME/.staged/"*.md` + 各 `.meta.json`）。
旧 insight-recommendation 段は ADR-0098 で退役したので、機械推奨は無い —
**adopt 候補は 1 件 1 項目**（Step 1d の `insight` 群、`reason_codes: true`）。明らかに同種の group
（meta の sibling / cluster 記述があるもの）に限り reject を group 単位で 1 項目に
まとめてよい。自分で新しい分類を作らない。

**軸の表（ADR-0111 追補 2026-10-24）**: 各 item を読む前に
`python3 scripts/staged_item_axes.py --home "$MOLTBOOK_HOME"` を 1 回走らせる。item ごとに
surprise / 段の判定（名乗り・重複判定・fail-open 理由）/ novelty gate の verdict / 近傍 5 本の名前が
**別の列**で出る。足し合わせない・順位を付けない（08-26 追補 §B）。`-` は「読めなかった」。同じ内容は
`adopt-staged` が各 item の上に `stages:` 1 行で出す。

**この区分の選択肢は承認 / 却下の 2 つ。** staging に item を残すと ADR-0074 の pending
ガードが次の insight run を丸ごと止め、その次の run が 2 週分の窓になる（候補数が倍になり、
窓 ≥ 1,000 行で surprise 読み値が消える）。ゲートを閉じるとき staging は空にする。

判断が固まったら、合意の形に対応する経路を選ぶ。どれも ADR-0012 の per-item 監査要件を
満たす:

| 合意の形 | コマンド | audit source |
|---|---|---|
| 全件 adopt | `contemplative-agent adopt-staged --yes --reason TEXT` | `stage-adopted-auto` |
| 部分採用（非対話、既定） | `contemplative-agent adopt-staged --adopt-names FILE --reject-rest --reason-code CODE` | `stage-adopted-names` |
| 全件却下 / 名指しの却下 | `contemplative-agent adopt-staged --reject-names FILE`（`--adopt-names FILE` と併用可） | `stage-rejected-names` |
| 採用と同時に store の skill を退役 | `contemplative-agent adopt-staged --adopt-names FILE --archive-names FILE` | `stage-archived-names` |
| 単体の退役 | `contemplative-agent remove-skill <name> --reason TEXT` | `direct-archive` / `direct-archive-auto` |
| 部分採用（ユーザーがターミナルで対話実行） | `contemplative-agent adopt-staged` | `stage-adopted` |

各 FILE は staged item の**ファイル名を 1 行 1 件**（名前の正本は
`ls "$MOLTBOOK_HOME/.staged/"*.md`）。

**承認の記録（P1-12.1 / ADR-0012 2026-10-24 追補）**: audit 行には誰が・なぜ・どの経路で、が入る。

- **署名**: FILE の先頭行は `# approver: <名前>`（D-P1-12-2 = B）。名前は `meta/approval.approver` を
  そのまま写す。この行は owner しか書けない db に、owner が承認ボタンを押したときだけ入る — Claude は
  転記者で、`meta/approval` が無いのに名前を補ったりしない。`--approver NAME` でも同じ（FILE と食い違えば exit 2）。固定値の環境変数や Claude の
  自己申告で埋めない。
- **理由**: `--adopt-names` / `--reject-names` の行は `名前<TAB>理由コード<TAB>自由文`（2・3 列目は省略可、
  `-` で空）。理由コードは `duplicate | off-constitution | low-quality | stale | other`。
  **却下には理由コードが要る**（行の 2 列目か `--reason-code`。無ければ exit 2 で何も動かない）。
  `--reject-rest` は `--reason-code` 必須、`--reason TEXT` を足すと全行の自由文になる。
- **`--yes` は `--reason` 必須**。人間が全文を読んだ後の TTY 代替で、打つのは人間が立ち会う
  セッションだけ。Claude Code は説明係・転記者であり承認者ではない。
- **却下した本文**は `$MOLTBOOK_HOME/.rejected/<ts>-<content_hash>.md` に残る。
- audit 行の書き込みに失敗したら**採用は行われず**（exit 1）、item は staged のまま残る。`--archive-names` だけは **store の skill** を指す
（`old.md` か `old.md superseded-by new-staged-name.md`。退役は削除ではなく
`skills/.archive/` への移動）。`--adopt-names` / `--reject-names` / `--archive-names` の 2 つ以上に同じ名前が
現れたら **exit 2 で何も動かない**。

**部分採用では `--reject-rest` を既定で付ける。** 省略すると残りは監査記録なしで staged に残り、次の
insight run を止める。`--reject-names` とは排他（exit 2）— `--reject-names` は列挙であって「残り全部」ではなく、
挙げなかった item は staged のまま残る。ゲートを閉じるときは `ls "$MOLTBOOK_HOME/.staged/"*.md` の全件を
どちらかの FILE に挙げる。

**安全側に倒れる性質**: 未知の名前 1 つで**何も触らず abort** / FILE が空・読めない場合も
abort（`--reject-rest` との組合せで staging 全体を消し去るのを防ぐ、2026-08-01 security
review C2）/ `--reject-rest` 単独指定は拒否。`--reject-names` も同じ契約。
staging ファイルの直接削除は ADR-0012 の auditable-CLI 原則に反するので行わない。

**スキルの改訂（`revision` 群、RFC-0084）**: `.meta.json` に `revises` がある item は、既存 skill の
書き直し。1 skill 1 件で必ず届くので、1 件 1 項目にする（group reject にまとめない）。元は
`$MOLTBOOK_HOME/skills/<revises.file>`。元と改訂の全文を読んでから、Step 1b の 6 点をこう埋める:

- `reason` — 元の skill が何をするもので、`revises.change_reason` が何を変えたいのか
- `evidence` — 別々の行で: **元** / **改訂** / **消えた点**（元にあって改訂に無い問い・手順・使う場面。
  無ければ「なし」）/ 使う場面と description の変化 / 根拠の観察の件数（`revises.evidence_count`）
- `recommendation` — 消えた点が変更理由で説明でき、使う場面が残っていれば `adopt`。説明のつかない
  消失、または根拠が変更理由を支えていなければ `reject`（`rec_reason_code` は `low-quality`）
- `effect` — 元が `skills/.archive/` へ移り、改訂が同じ name で入る
- `reversibility` — 戻すときは改訂を archive してから、元を `restore-skill` で戻す（同じ name を 2 本残さない）
- `change` — 元と改訂の本文の `diff -u`

採用は `--adopt-names` の FILE に改訂のファイル名、`--archive-names` の FILE に
`<revises.file> superseded-by <改訂のファイル名>` を書き、**新規の採用と同じ 1 回の実行**に含める。組が欠ける、または
元が改訂の後に変わっていれば、`adopt-staged` は exit 2 で何も動かさない（フラグなしの対話の `adopt-staged` も、
改訂が staged にある週は exit 2）。`--archive-names` に渡せる FILE は 1 つなので、Step 6c の退役候補と同じ週は
1 つの FILE にまとめ、改訂を採用する元の skill は退役の行を消して組の行だけを残す。却下は `--reject-names`（または
`--reject-rest`）で、元はそのまま残る。

**identity.md が staged にある場合**（ADR-0091 の月次 staging）: 同じ adopt-staged 経路で
承認/棄却する。identity は「1 候補 = 全置換」なので、本文と reasoning を読んでから判断する。

### Step 5. Dead code candidates（JSON があれば）

`$MOLTBOOK_HOME/pipeline/dead-code/dead-code-{end-date}.json` の `candidates` を直接読む
（code-owned の正本。旧 packet §5 との照合ガードは、LLM 描画層の消滅とともに不要になった —
ADR-0098）。候補ゼロの週は無音が正常。
空振りが 4 回続くと dead-code / docs-consistency は月次に減速する（`scripts/scan_cadence.py`、P1-04.6）— JSON が無い週は
監査ログに `stage=deadcode result=skipped reason=CADENCE_MONTHLY` があれば欠報ではない。直近 4 回に陽性が出れば週次に戻る。

candidate ごとに 1 項目、3 択（Step 1d の `deadcode` 群。「削除」が承認、「偽陽性」が却下に当たる）:

1. **削除** — 機械的な削除（定義の除去）に限りこのセッションで実施。code-reviewer agent で
   確認 → Verify（`uv run ruff check src/ tests/ scripts/` → `uv run lint-imports` →
   `uv run pytest tests/ -q`）→ 単一 commit。参照の解きほぐしが要る削除（間接参照の疑い、
   公開 API、sibling 消費の `testing/` 系）は **defer** — 理由を記録し通常セッションで
2. **偽陽性** — `.vulture_whitelist.py` に 1 行 + 理由コメント（同 commit）
3. **保留** — 記録だけ残す（来週も再報告される — nag ではなく未決の可視化）

偽陽性の典型: CLI entry point・`config/prompts/*.md` 動的ロード・Protocol 間接参照・
sibling 消費の出荷 kit（ADR-0088）。迷ったら削除より whitelist / 保留に倒す。

### Step 5b. Docs consistency（JSON があれば）

`docs-consistency-{end-date}.json` の findings を提示し、直せるものを直す。`check` が `data_` で始まる
findings は公開データ repo のファイルなので、その repo で直して別に commit する。それ以外はこの repo の
同 commit で直す（検出と修理の分離は ADR-0093 のまま。修理はこのセッションの人間同席
commit で、無人には流れない）。

**`errors` が非空なら findings 0 でも「検査 X abstain（reason）」を 1 行提示する**（P1-05.5。緑に隠さない）。
2 週続いたら draft 起票。件数（`readings_count` / `abstain_count`）は `reports/PIPELINE-STATUS.md` の
`docs-consistency` 行にも出る — JSON の転記であって判断ではない。

`readings.freshness` は docs/CYCLES.md の FRESHNESS header の齢（読み値のみ、閾値なし）。機構層の変更が
script header に未反映かは、当週の src/ + scripts/ commit を gate が目で確認する（codemap と
その鮮度計器は ADR-0102 で退役 — 段構成の正本は script 冒頭コメント）。

### Step 6b. Value layer cadence（value-layer JSON があれば）

`value-layer-{end-date}.json` を直接読む。静かな週は無音が正常。出るのは 4 パターン:

1. **identity staged** — Step 4 で扱い済みのはず。未処理なら戻る
2. **identity deferred（IDENTITY_STAGING_BUSY / IDENTITY_INSIGHT_PENDING /
   IDENTITY_STAGING_RACE）** — 既定は翌週の自動再試行に任せる（due は持続する）。無人の起動ではこの既定だけを取る。承認の後に
   `distill-identity --stage` を回すと、staged の identity は今週の report に載らず次の週の report を待ち、
   その間 ADR-0074 のガードが次の insight run を止める。人間がいる対話のゲートで今週拾うなら、staging が空か insight の候補だけの週に限り report を
   作る前に `distill-identity --stage` を回し、`identity` 群の項目にする
   identity の候補を却下するときも Step 4 と同じ経路（却下した本文は
   `$MOLTBOOK_HOME/.rejected/` に自動で残る — P1-12.2）
3. **constitution due** — 情報表示のみ。改正はこのセッションでは**やらない** —
   `docs/runbooks/constitution-amendment.md` を別途スケジュール。ADR-0056: 同じ週に
   identity と constitution を両方採用しない
   **`constitution.due` が true の週は、改正ゲートを次の土曜に予定し、`gate_record` に 1 行残す**
   （RFC の自動起票はしない。due は 83 日ごと）
4. **rules layer（maintenance reading）** — 件数・最新 mtime・構造 issue を出すだけで
   due 判定はしない。`state:` が `RULES_UNREADABLE` / `RULES_DIR_MISSING` のときは
   「構造 issue 0 件」を読まない — 読めたファイルについての 0 件

### Step 6c. Never-selected skills（JSON があれば）

`never-selected-{end-date}.json` を直接読む（ADR-0097 D5）。**列挙するだけで、archive は
このセッションの人間が行う。** 読む順序を守る:

1. **保留の表示が先** — `NEVER_SELECTED_LOG_UNREADABLE` / `NEVER_SELECTED_NO_CATALOG` /
   `NEVER_SELECTED_SCHEMA` や withheld populations があれば、**その週は archive しない**
   （読み値が degraded なだけで「候補なし」ではない）
2. **中立性の但し書き** — strict の隣の「全履歴の full-corpus 注入: N / M records」が
   ゼロでなければその分は注入されている。strict の主張は **judged な action に限った**
   中立性
3. **Strict だけが archive 候補** — 全履歴 0 回選択かつ judged exposure ≥ 600（Slote 床）。
   `contemplative-agent remove-skill <name> --reason TEXT`（`--reason` は必須で機能 —
   書面の理由を義務づけるまで図書館の除籍は 98% が「念のため」保持された）
4. **Dormant は読み値。archive しない**
5. **below_floor も archive しない**

**候補ファイル（ADR-0105）**: pipeline は `weekly-{end-date}-archive-candidates.txt` に
never-selected strict ∪ 混同対の少ない側を **store のファイル名で 1 行 1 件**書く
（`confusion-pairs-{end-date}.json` の `pairs` / `reasons` が根拠。読むのは JSON の方）。
退役するときはそのファイルをそのまま渡す — `contemplative-agent adopt-staged
--adopt-names FILE --archive-names weekly-{end-date}-archive-candidates.txt`（採用が無い週は
`--archive-names` 単独で完結する）。**空のファイルは渡さない**（`--archive-names` は空の選択を
writer bug と見て exit 2 する）。行を削ってから渡してよい — このファイルは提案であって決定ではない。
JSON の `reasons` に `CONFUSION_*` の withheld コードがあればその週は archive しない。

**天井の問いは 2026-10-24 に閉じた**（ADR-0105 注記、D-P1-04-4 = A）: archive の後に幻覚率を取る手順は無い。
代わりに 7c の撤去条件を見る — `confusion-pairs-{end-date}.json` の混同対が 7b の strict の外の
entry を 4 週連続で名指ししなければ、stage 7c の削除 PR を起こす（直近 4 週の JSON を読めば足りる）。

### Step 6f. Instrument census — 登録表の手入れ（materials にあれば）

`$MOLTBOOK_HOME/logs/weekly-pipeline/weekly-{end-date}-HHMMSS/materials.md`（run_id は Step 0(b) のもの）の
`## Instrument Census` 冒頭の太字行だけ読む
（ADR-0107 の消費計画。分布・redundancy・ledger・trace・帯・id 反復・週内外れ値・
hunting windows の 8 節は weekly-report の Phase 0 が読み済みで、ここでは読み直さない）。status が OK / KEPT / QUIET 以外の行を 1 読みで片付ける（KEPT はゲートが残すと決めた退役 writer のファイル、QUIET は宣言した周期の内側にある slow writer の空窓 — どちらも問いではない）:

- `UNKNOWN` — 誰かが登録なしに書き始めたログ。`scripts/_census_registry.py` の `REGISTRY`
  に行を足す（glob / owner ADR / 毎週答えさせる enum 欄）か、書く側を止める
- `NO_ROWS` — 登録は live なのに窓内 0 行。writer が退役したなら `status=WRITER_RETIRED` に
  反転、季節性（月次 shadow 等）なら `cadence_days=N` を行に書く — 最新行が N 日以内なら空窓は QUIET（OK 扱い）で
  問われず、N 日を超えて沈黙したら NO_ROWS に戻る（止まった writer を黙らせない）。
  単発の空窓（候補 0 件の週の `insight-staged` 等）は放置してよい — 判断を commit message に 1 行
- `MISSING_EVENT` — heartbeat 不在（injection guard の `guard_alive`）。修理は task-triage へ
- `ORPHAN` — writer 退役後のファイル残存。削除するか研究データとして残すかを決める
  （削除は人間だけ。エピソードログは対象外 — 別フォルダで census は触らない）。残すと決めたら
  `REGISTRY` の行を `status=KEPT` に反転する — 以後は OK 扱いで太字行に出ない（削除したら行を消す）

OK だけの週は何もしない。表を直したら `uv run pytest tests/test_instrument_census.py`。

### Step 6g. Baseline proposals の採否（materials の Ledger 節に `Proposed baselines` があれば）

`materials.md` の `## Observation Ledger (current view)` の `### Proposed baselines` だけ読む
（P1-05.1。無人セッションは baseline を**宣言できない** — 帯の再較正は人間ゲートの権限）。
proposal は `P-NNN` の id で列挙される（**未裁定は全件**列挙する。件数をここに固定しない）。
`⚑ STALE` は 2 週を超えて滞留している印。1 件 1 項目、3 択（Step 1d の `baseline` 群。却下と保留は note 必須）:

1. **採用** — `declared_by: gate` の `baseline` 行を足す。`--from-proposal` は metric / expected を
   proposal から取る。帯を構造化するなら `--band-*` を全部付ける（一部だけは拒否される）:

   ```bash
   LEDGER="$MOLTBOOK_HOME/reports/analysis/observation-ledger.jsonl"
   python3 scripts/observation_ledger.py declare-baseline --ledger "$LEDGER" \
     --from-proposal P-NNN --source "gate {gate-date} / {根拠の報告}" \
     --band-low 0 --band-high 10 --unit '%' --estimator quantile --windows 1 \
     --regime "{境界表の行 id}" [--weekly-sd N]
   ```

   同じ metric の旧 `baseline` は後勝ちで置き換わる（再宣言 = 再較正）。**この metric に open の
   observation があり expiry が「帯を再較正したら」型なら、同じ gate で `archive` 行も要る**
   （archive 行 1 本を書いた delta ファイルを `observation_ledger.py append --ledger "$LEDGER" --delta FILE`
   に渡す。`archive` は append の検証を通る型 — 理由に発火した expiry の引用を書く）。
2. **却下** — `python3 scripts/observation_ledger.py reject --ledger "$LEDGER" --id P-NNN --reason "…"`
   （却下も行として残る。render から消える）
3. **保留** — `python3 scripts/observation_ledger.py hold --ledger "$LEDGER" --id P-NNN --reason "…"`
   （pending のまま残り、STALE の印だけ外れる。保留の理由に「何の読みを待つか」を書く）

`ledger` は本番 Mac 上の正本に追記する（`reports/analysis/` は毎朝の sync では公開されない — P2-05.1。data repo にある台帳は 2026-11-04 より前の写しのまま）。
追記したら `python3 scripts/observation_ledger.py render --ledger "$LEDGER"` で 1 回確かめる。

### Step 6d. rfcs/ の無人起票を公開に出す（機微点検 → commit）

無人セッションは **`rfcs/.inbox/`（gitignored・無番号）に置くだけ**（P2-03.3）。`rfcs/` は公開
repo の tracked ディレクトリなので、**採番と公開へ出す commit はこのゲートの仕事**（2026-08-25
著者判断、harness RFC-0001。「書くのは無人、公開に出すのは人間」）。無人実行の直後は
`git status --short rfcs/` が空のはず — 空でなければ、チェーンが tracked 領域に書いた異常として
Step 0(b) の読みに足す。

```bash
python3 scripts/rfc_inbox.py list
```

inbox の起票（`<slug>.md`、frontmatter に `filed_by:` / `producer:` が入っている）を
**1 件ずつ全文読んで機微点検**し、report を作る前に結果を項目にする（Step 1d の `rfc` 群）。見るのは
外に出て困る情報だけ — 本文の質・採否は triage digest の担当で、ここでは判断しない。
点検範囲は inbox に加えて `docs/plans/` + `docs/evidence/` + `tests/`（公開 tracked で、同じ経路で秘密・ローカルパス・本番由来の本文が混ざりうる。regex の正本は `config/secret-patterns.txt` — 無い間は目視）:

- 秘密・資格情報・個人情報・ローカル絶対パス（`/Users/...`）・非公開ログの生引用
- 未公開の外部固有名（他者の名前、未公表の共同作業）
- untrusted な材料（post 本文）からそのまま流れ込んだ文字列

3 択（`publish` / `edit` / `withdraw`）で、承認の後に処理する:

1. **公開可能** → そのまま採番へ
2. **一部が機微** → inbox のファイルの該当箇所だけ本文修正してから採番へ（診断の要点は残す）
3. **公開不可** → 撤回。inbox のファイルを削除し、その旨を commit message か次の digest に
   1 行残す（黙って消さない。`filed_by:` の run の audit 行が起票の記録として残る）

機械の点検 1 行: inbox（untracked なので `git grep` には映らない）は `grep -n -E -f config/secret-patterns.txt rfcs/.inbox/*.md`、採番後は `git grep -n -E -f config/secret-patterns.txt -- rfcs/` を走らせる
（`sync-research-data.sh` の commit 前スキャンと同じ値の形のリスト。ヒット 0 が基準）。

**計器の draft は消費計画が要る（ADR-0101）**: 新しい read-only 計器（読み値・分布・較正
スケール・監査面）を提案する draft は、消費計画 —（a）誰がいつ読むか（b）何回の読みで何を
決めるか（c）満了時の撤去条件 — を書いていなければ**受理しない**。不採択は「draft を理由
1 行つきで未受理のまま残す」で記録する（削除も却下台帳も作らない）。

公開可能にした分を採番して `rfcs/NNNN-<slug>.md` へ移す。番号は既存の最大 + 1（欠番は再利用
しない規約）、`rfcs/README.md` の index に行（タイトルは本文の最初の要約行）も足される —
タイトルが長い・不正確なら commit 前に直す。撤回した分は inbox から消してあるので載らない。
`~/.claude/scripts/claims.py` がある機で動かすときだけ `--claims-py` を付ける（私的な
lease の二重記録。無くても系譜は frontmatter の `filed_by:` に残る）。
採番の後、commit する前に `python3 scripts/rfc_index.py --validate` を通し（draft は state + state_since だけで通る。
`title` を足すと index に出る。accepted にするときは `review-when` / `alignment` も要る）、`python3 scripts/rfc_index.py` で
`rfcs/README.md` の index を再生成する（表と実体の drift を残さない — test が検査する）。

```bash
python3 scripts/rfc_inbox.py adopt                       # inbox の全件。選ぶなら --only <slug>.md ...
# claims がある機:  python3 scripts/rfc_inbox.py --claims-py ~/.claude/scripts/claims.py adopt
git -C "$(pwd)" add rfcs/
git -C "$(pwd)" commit -m "docs(rfcs): file weekly {end-date} diagnosis drafts"
```

push はこのゲートでは行わない（通常の push 手順に従う）。

#### 週次文書を公開面へ promote する（P2-05.1、ADR-0010 追補 2026-10-31）

毎日の無人 sync は data repo の `reports/analysis/` に何も足さず、書き換えず、消さない。`claude -p` の
セッションが書いた週次文書は、オーナーが読んだものだけを、ここで 1 本ずつ公開する（「書くのは無人、
公開に出すのは人間」— 上の rfcs と同じ規則）。

- **どの文書を**: 今週の `$MOLTBOOK_HOME/reports/analysis/weekly-{end-date}.md`（出すなら
  `weekly-{end-date}-findings.md` も）。1 本 1 項目で、report の `report` 群に載せる。項目を作るときに
  `shasum -a 256 "$MOLTBOOK_HOME/reports/analysis/<name>"` を取り、`target` はファイル名、`evidence` に
  文書のパスとその sha256、`change` にその sha256 を入れた下のコマンドを書く。オーナーは**そのパスの
  全文を読んで**から選ぶ — この通読がゲートで、見るのは上の 3 点（秘密・パス / 未公開の固有名 /
  untrusted な材料の流入）と、**他のエージェントの文章の引用**。コードがすること: Sample 節（他の
  エージェントの投稿を引く）を公開の写しから丸ごと落として 1 行の注記に置き換え、それ以外の場所に
  相手側の Context ラベルが残っていれば promote を拒み、takedown の `name:` / `post:` に当たれば拒む。
  地の文にラベル無しで引かれた他のエージェントの言葉はコードでは捕まえないので、見つけたら `withhold`
  にする。home の文書は週次チェーンの入力なので、公開のために直さない
- **どの承認のあとに**: `meta/approval` を受けた後、`decision=publish` の項目だけ。承認されたのは項目に
  記録した sha256 のバイト列で、実行はその hash を `--sha256` で渡す（文書が承認の後に変わっていれば
  script が拒む）。`withhold` は何も実行しない（文書は home に残り、後の週のゲートで改めて項目にできる）
- **どのコマンドで**（本番 Mac、repo root。launchd の sync-data（毎日 05:30）と時間を重ねない）:

```bash
bash scripts/sync-research-data.sh --promote weekly-{end-date}.md --sha256 <項目の evidence の sha256> "$PWD/.venv/bin/python"
git -C "${MOLTBOOK_DATA_REPO:-$HOME/MyAI_Lab/contemplative-agent-data}" log -1 --format=%B
```

`--promote` は 1 回の実行に 1 つだけ受ける（findings も出すならもう 1 回、それぞれの sha256 で）。公開の写しは
data repo の外で作って検査し（hash・Sample の除去・Context ラベル・takedown・home パス・秘密の形）、毎日の
sync を丸ごと行って home パス検出・秘密の形の scan・分岐検査が通った後に初めて data repo に置いて commit し、
origin があれば push まで行う。commit の前に止まれば置いた写しは元に戻るので、data repo に残り物は出ない
（残り物があれば、次の無人 sync はそれを commit も削除もせずに止まる）。commit の本文に
`promote: reports/analysis/<name>` の段落があることを 2 行目で確かめ、data repo の commit SHA を項目の
`commit` に書く。ERROR / `REFUSED <理由>` で止まったら（名前の形・`--sha256` の不一致・symlink・takedown・
`CONTEXT_LABEL`・home パス・秘密の形）その行を `outcome: pending` と `outcome_note` に写し、黙ってやり直さない。
文書を書き換えた（home パスの rewrite など）なら sha256 が変わるので、次のゲートで項目を作り直す。
公開済みの文書を取り下げるのは promote ではなく takedown の `file:` 行（ADR-0127）。

**CHANGELOG の `## [Unreleased]`（P0-06.5）**: この週に `done` にした RFC / `accepted` にした ADR は、
その commit で `CHANGELOG.md` の `## [Unreleased]` に 1 行足す（利用者に見える変更だけ。
内部の記録のみの RFC は足さない）。release 時に版見出しへ移し、`## [Unreleased]` は空で残す
（`scripts/release_consistency_check.py` がこの見出しの存在を見る）。

### Step 7. Gate メトリクスの記録（必須・最後）

承認結果を `pipeline-metrics.jsonl` に 1 行記録する（旧 build_decision_packet.py
gate-record は ADR-0098 で退役。`pipeline_audit.py` 直呼びが後継 — 同じ append-only
JSONL に同じ運転で書く）:

```bash
python3 scripts/pipeline_audit.py \
  --log "$MOLTBOOK_HOME/logs/pipeline-metrics.jsonl" \
  --run-id "gate-{end-date}" --event gate_record \
  --field insight_adopted=N --field insight_rejected=N --field insight_held=N \
  --field revision_offered=N --field revision_adopted=N --field revision_rejected=N \
  --field deadcode_deleted=N --field deadcode_whitelisted=N --field deadcode_held=N \
  --field skills_archived=N --field skills_archive_candidates=N --field skills_total=N \
  --field report_created_at=<meta/run.created_at> --field approval_at=<meta/approval.at>
```

ゲートの所要分（P2-01.2。時刻表のゲートの時間予算 127 分と照合する）は、report を作る時間（`gate_start` →
`report_created_at`）と実行の時間（`approval_at` → この行の `ts`）の和。`report_created_at` → `approval_at` は
人間を待つ時間で、所要分に入れない。T4 を行った回は `--field t4_run=<回数>` を足す（Step 0 (d)）。

`skills_archive_candidates` は機械が出した候補数（`weekly-{end-date}-archive-candidates.txt` の
行数、0 なら 0）、`skills_total` はゲート終了時の `skills/*.md` の本数。`insight_adopted` と
`skills_archived` を並べると店の入口と出口の差が週ごとに出る — 出口が入口に追いつかない間は
店は自律的に代謝しない（RFC-0021 の 2 窓読みの材料。2026-09-08 著者指示）。

スキルの改訂の裁定は `insight_*` に含めて数え（audit では同じ `insight` の行になる）、`revision_*` に
そのうちの改訂の件数を書く。改訂の採用で archive に移った元は `skills_archived` に入れる（採用 1・退役 1 で
store の本数は変わらない）。`revision_*` が 4 回ぶん溜まったら RFC-0084 の「消費計画と撤去条件」を読む。

`roadmap` / `docs` / `retire` / `census` / `baseline` 群の保留は `gate_item` の `decision=hold` にだけ残る
（`gate_record` に列は無い）。`*_held` は**保留が 0 件でも必ず渡す**（省略すると「保留 0 件の週」と「保留を数えなかった
セッション」が区別できなくなる）。`insight_held` は区分に保留が無いので常に 0 — 列は縦断記録の
連続性のために残す。

加えて **per-item のレンズ記録**（RFC-0010 Q7 — 説明係の推奨と人間の裁定を縦断記録に残す。
推奨・裁定の一致率が後から測れることが、eli5 ブリーフィングが実効フィルタ化していないかの
唯一の検証面）。裁定した項目 1 件につき 1 行:

```bash
python3 scripts/pipeline_audit.py \
  --log "$MOLTBOOK_HOME/logs/pipeline-metrics.jsonl" \
  --run-id "gate-{end-date}" --event gate_item \
  --field item="{staged-name | O-NNN | candidate-id | P-NNN | D-… | inbox の slug | 週次文書のファイル名}" \
  --field category="insight|revision|identity|deadcode|retire|docs|roadmap|census|baseline|rfc|report|verdict" \
  --field recommendation="{項目の options の値}" --field decision="{decisions/<id> の値}" \
  --field choice="{decisions/<id> の source: preset | chosen}" \
  --field content_hash="{audit 行の content_hash}" --field approver="{署名した人間の名前}"
```

`category=report` の行は `--field sha256=<項目に記録した文書の sha256>` を足す（承認したバイト列の記録。
`content_hash` は audit 行の hash なのでこの行には使わない）。

`content_hash` は `category=insight|revision|identity` の行で必須（P1-12.1 PR-B）: 直前の `adopt-staged` が
audit に書いた行の `content_hash`（stdout の行ではなく
`tail -n 20 "$MOLTBOOK_HOME/logs/audit.jsonl"` で `source=stage-*` の行を見て転記する）。1 週分の
`gate_item` がすべて audit 行に解決するかは
`python3 scripts/gate_item_audit_join.py --metrics "$MOLTBOOK_HOME/logs/pipeline-metrics.jsonl"
--audit "$MOLTBOOK_HOME/logs/audit.jsonl" --run-id "gate-{end-date}"` が 1 回で答える（解決しない行があれば
exit 1）。`approver` は Step 4 で署名した名前と同じ文字列 — `roadmap` 以外の全区分の行に
同じ署名の経路で付ける（D-P1-12-2 = B）。登録名は `docs/GOVERNANCE.md` の Accountable operator 行。

`category=roadmap` の行（Step 1c）は `recommendation` / `decision` が選択肢の記号（`A|B|C`、
束の閉じは `closed`）で、`recommender` を足す（様式の正本は Step 1c）。

### Step 8. 土曜の task-triage cycle（同じセッションで続ける）

Step 7 の後、同じセッションで repo の task-triage を 1 cycle 回す。順序は skill `task-stocktake`（棚卸し）→
skill `task-triage`。人間がこのセッションにいるので attended cycle として扱い、digest は task-triage §2 の
1 枚の report にして承認を受ける（ゲートの report とは別の 1 枚 — triage はゲートの実行結果を読むので、
ゲートの承認と実行の後にしか作れない）。オーナーの判断を土曜に 1 回の着席で受けるための配置で、
triage は Step 6d で commit した起票と当日の決定を読むので Step 7 の後に置く。

このセッションが土曜の唯一の判断役で、もう 1 つの cycle は水 17:07 のスレッド。ゲートを開かなかった週は
土曜の cycle も回らず、水曜の cycle が拾う（その週の棚卸しは飛ぶ）。gate メトリクスは Step 7 で閉じているので、
Step 8 の判断は triage の記録（`rfcs/` の照合節と commit）にだけ残す。

## Out of scope（このセッションでやらないこと）

- **code 修理の適用・再実装** — ADR-0098 で廃止。診断の F1 は draft として台帳に
  起票済みで、採否は task-triage digest、実装は triage の dispatch が担う
- **診断起票 draft の採否** — 存在の報告まで（Step 1）。決めるのは triage digest（Step 8）。
  ただし `rfcs/` の未コミット起票を機微点検して commit するのは**このセッション**（Step 6d）
- **過去週の一括処理** — 1 セッション 1 週
- **staging への書き込み**（adopt-staged 以外の経路での操作）
