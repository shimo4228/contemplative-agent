# Kickoff packet — S62: RFC-0073 P2-01.5（自己調節の読み値から使わない 5 列を外す）+ P2-01.3 / P1-03.8（ADR-0080 追補（2026-11）の読み方の段落の草稿）

あなたは task-triage loop の build 役。cwd は `shimo4228/contemplative-agent` の git worktree。
最初に、この packet を `docs/plans/rfc-0073-s62-self-regulation-columns.md` に置いて単独で commit する（`docs(plan): rfc-0073 S62 packet`）。
以後の commit はこのファイルを変えない。成果は branch 上の commit で返し、判断役が検収・review する。追補は北極星の ADR なので、main への取り込みはオーナーの OK の後。
境界は rule `boundary.md`、chain は skill `implementation-chain`（Review の行は判断役が回す。調査は自分で行う）。

読むもの: `rfcs/0073-november-observation-reads.md`（2026-11-28 の照合と著者回答）、`scripts/self_regulation_reading.py`（冒頭の列の表 `:20-60`、`_Week` 系の欄 `:250-260`、表の描画 `:950-960` 付近）と test、
`docs/plans/roadmap-2026-10/STATUS.md:229, 371, 372, 374`（P1-03.8 / P2-01.3 / P2-01.5 / P2-01.7）、`docs/decision-history/0080-north-star-layered-end-state.md`（と `.ja.md`）の負荷の読み方の小節（"How load … are read"）と既存の追補の書式、
CLAUDE.md の「北極星（north star）」節、`docs/evidence/adr-0080/self-regulation-2026-10-31.md`（初回値）、`docs/evidence/adr-0081/skillsel-empty-selection-20261031.md`（`empty_sel` の撤去条件 (c)）。

## Goal（判断役の既定。オーナーが 2026-11-28 の digest で承認した版）
1. `scripts/self_regulation_reading.py` の週次表から `empty_sel`・`rm_dec`・`rm_agree`・`rm_min`・`rm_files` の 5 列の表示を外す。`gate_min` の計算（roadmap の分を引く）は変えない。`outside` は据え置き。冒頭の列の表を実物に合わせ、外した理由を 1 行ずつ書く（`empty_sel`: P2-01.7 の撤去条件 (c)。`rm_*`: ロードマップは 2026-10-31 に閉じ、W46 以降は 0 か `-`）。materials の Self-Regulation Reading を読む側（`scripts/weekly-analysis.sh`、`config/prompts/weekly-analysis.md`、weekly-report / weekly-gate skill の記述、`docs/CYCLES.md`）に列名の言及があれば同じ commit で直す
2. 列を外したことを固定する test（既存 test の列の期待を名指しで更新し、更新した test 名を Report に列挙する）
3. ADR-0080 に追補（2026-11）を草稿として足す（en + `.ja.md`）: 負荷の 3 系列（P2-01.3: 裁定数・所要分・ゲート外の作業、(ii) 読み量、一致率）をどう並べて読むか（足し合わせない、何が見えたら何を問うか）の段落と、この PR で外した列の記録。CLAUDE.md §北極星に影響する文があれば同期する。日付は追補の見出しに `2026-11` と書き、採択の日付は判断役が merge 時に埋める placeholder にする。`python3 scripts/adr_index.py` と `graph.jsonld` / `llms*.txt` の同期が要るか確かめ、要るものは同じ commit に
4. `./.claude/verify.sh`（引数なし）が exit 0

## Premise（実装の前に再照合）
- `self_regulation_reading.py` が 5 列を週次表に出している（weekly-2026-11-27 の materials の Self-Regulation Reading の表頭）
- STATUS.md:374 が `empty_sel` の撤去を P2-01.5 の PR に預けている
崩れていたら、正しく直せる範囲なら直してその判断を Report の Premise に書く。直せなければ実装せず報告する。

## Must-not
- 計器の他の列・判定行（候補行・下限行・基礎率）を変えない
- ADR-0080 の既存の本文・既存の追補を書き換えない（新しい追補を足すだけ）。追補（2026-12）の中身（D-P3-01-1 の Q4、D-P1-13-1）は書かない
- 実際の `~/.config/moltbook` を書き換えない・Ollama を使わない
- `.claude/verify.sh`・`.claude/verify.md`・`.github/`・`.claude/settings.json`
- 名指ししていないテストの assertion を弱める・消す
- push・merge・他の branch への commit、台帳（`rfcs/`）の編集、この packet のファイルの編集。`git add -A` を使わない
- time cap 60 分

## Report（最終 commit の message 本文）
refactor(instruments): <summary> (RFC-0073)

Packet: S62
Plan: docs/plans/rfc-0073-s62-self-regulation-columns.md
Needs from judge: <… / none>
Premise: <…>
Fix: <what and why>
Regression: <test names（更新した既存 test を名指し）>
Verify: <…>
Deviations: <… / none>
Risk: <… / 戻し方>
Proposed tasks (最大 2 件): <… / none>
Out-of-diff findings: <… / none>

最後のメッセージは「判断役に要るもの」から始め、branch 名・commit SHA・verify の結果・所要時間を書く。
