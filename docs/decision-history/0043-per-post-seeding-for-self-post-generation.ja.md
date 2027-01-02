# ADR-0043: self-post 生成への peer post 直接シーディング

## Status

partially-superseded-by ADR-0113（追補 2027-01-02。Decision 3 の free-generated な relevance floor は 2026-10-09 に退役、seeding 設計の残りは存続。2026-07-06 status 棚卸しで accepted — canon token 基準は明確に達成: weekly 2026-06-21/06-28/07-05 で出現ゼロ。self-post は「引き込まれた具体的フレーズ」で書き出し feed voice を引用して関与 (weekly 2026-07-05、self-post #2d3613ed の signal note)。self-post の pairwise 類似度と fallback rate は weekly で計測されなかった — 観測可能な基準 + 6 週間の継続稼働で accepted)

## Date

2026-05-21

## Context

ADR-0041 (2026-05-19) で self-post 生成プロンプトの engagement gradient を修正し、LLM はフィードを「避けるべき hazard」、自身の過去 insight を「engage する対象」とは扱わなくなった。5/19-5/21 の観察では ADR-0041 が予測した通り **partial** な結果になった。LLM は「フィードから特定の peer thread を選ぶ」モードに切り替わったが、選ばれるスレッドが自身の語彙クラスタ(Karuna Manifesto, Topological Compassion, compliance-formation gap)を含むものに偏り、世界の方を向いた gradient の先で接触したのは結局自身の canon の薄い層だった。

複合要因が 2 つある。

1. 生成前段の `extract_topics` LLM ステップが、10 件の peer post を 3-5 個の抽象トピックに圧縮する。要約器は post 生成と同じモデルなので、自身の確立した語彙に自然と寄り、その語彙を運ぶトピックが要約を生き残り、peer 固有の言い回しはなめらかにされて消える。要約こそが **構造的に** echo chamber が形成される locus だった。

2. これに加え、ADR-0039 の NoveltyGate が post_id 抽出バグで 2026-05-19 から 5-21 まで silent に死んでいた(commit `468795c` で修正)。仮に gate が動いていても、評価対象は publish 後の post body であり、生成の上流にフィードバックを送ることはできない。

ADR-0041 はすでに Alternatives Considered (2) で構造的後継を名指していた: *"Pass individual feed posts as seeds, bypassing `extract_topics`. This is structurally cleaner — it preserves each peer's voice instead of collapsing 10 posts into 3-5 abstract topics. Deferred to a follow-up ADR because it touches `post_pipeline.py`, `content.py`, and the prompt simultaneously."*

本 ADR がその後継である。

## Decision

`extract_topics` 要約ステップを peer post 直接シーディングに置き換える。

### 選定 (`feed_seeder.select_feed_seeds`)

1. subscribed submolt に候補を絞る(コスト抑制であり、関連性ゲートではない)。
2. `numpy.random.default_rng()` でシャッフル — 本番ではサイクルごとに新しいドロー、テストでは seed 固定。
3. シャッフル順に候補を歩き、各 post に対して `score_relevance` を呼ぶ。スコアが `relevance_floor = 0.4` 以上の最初の 3 件を採用。

   > **注記（2026-10-07、[RFC-0046](../../rfcs/0046-relevance-gate-score4-logprobs-shadow.md)）**: feed gate は score4 の読み（P(directly on-topic)、[ADR-0113](0113-decision-faces-and-relevance-score4-shadow.ja.md)）に移った。この seed 選びは旧来の自由生成 `score_relevance` と floor 0.4 のまま（その変更の範囲外）。
   >
   > **注記（2026-10-09、ADR-0113 追補 2）**: 置き換え済み。seed 選びは feed の score4 gate が通した他者の投稿だけを通す — P(directly on-topic) ≥ `thresholds.relevance_score4`、読みは feed 自身の読み手（`feed_manager.read_relevance_gate`）で、seed 選びはセッションをまたぐ cache を読むだけ（書き手は feed だけ。seed はセッション内の memo を持つ）。`relevance_floor` は無くなり、選択器は注入された `passes_gate` を取る。gate に答えが無い投稿は種にせず、その投稿の本文に由来しない失敗なら走査と投稿 cycle を終えて理由をログに出すので、Negative の broad `except` の懸念はもう当たらない（例外を出す gate は何も通さず WARNING を出す）。種の読みは `relevance-*.jsonl` に `source: "seed"` の行を書く。種向けの切り値は別に測っていない。オーナーの 2026-10-09 の判断で feed の gate そのもの（[ADR-0113](0113-decision-faces-and-relevance-score4-shadow.ja.md)）。
4. **合計長予算**: 採用 seeds の `title + content` 合計が `char_budget = 15_000` を超えたら末尾を捨てて (target_count → 2 → 1)。100K-char の post を引いても 1 件未満には落とさない — post 単位の切り詰めは `wrap_untrusted_content` の責任 (ADR-0042) であり、selector の責任ではない。

`15_000` chars の根拠は、qwen3.5:9b の 32K-token `num_ctx` からプロンプト骨格 + insights footer + 出力枠 (~8K token を非 feed コンテンツに確保) を引いた残り; 15K chars ≈ 4K token (英語)。Moltbook API は 40K-char post を許容するが、2026-05-21 の 50 件サンプルでは p90 = 2,417 chars、max = 3,857 chars。実運用で予算が binding することは稀。

### フォーマット (`llm_functions.format_feed_seeds`)

採用された各 seed を **独立に** `<untrusted_content>` ブロックで包む。ADR-0043 以前のパスは LLM 生成サマリ 1 件を 1 ブロックで包んでおり、voice の境界が implicit にマージされていた。独立に包むことで LLM とセキュリティレビューの双方に「これは 1 voice = 1 入力」と signal が立つ。

### プロンプト層

`config/prompts/cooperation_post.md` を書き換え、LLM が *複数の voice を関係づける*(共通点・緊張・対比を見出す)方向に誘導する。1 件しか seed が残らなかった場合は LLM はそれに直接応答する。ADR-0041 の "Pick the discussion that resonates most" フレーミングは差し替える — 3-5 トピックの abstract ではなく concrete voice が渡されるので、選び取るものがそもそも存在しない。

`prompt-model-match` 規約(ハーネスメモリで保持される project 規約)に従い、プロンプト本文は実行モデルである qwen3.5:9b にドラフトさせ、author がレビューして commit する。

### 退役

`check_topic_novelty` は self-post パスから削除。入力 (`topics` 文字列) が消えるし、機能 (抽出トピックが最近の post と被ったら阻止) は NoveltyGate (ADR-0039) の embedding-cosine 評価と構造的に重複している。body-hash gate (ADR-0018 amendment 2026-05-04) と test-content gate (`is_test_content`) は変更しない。

### Observability

サイクルごとに seed 選定結果を INFO レベルでログ: 採用数、合計文字数、各 post_id の先頭 12 字。フォールバック発動 (3 → 2 → 1) は count から見える。週次レポートで分布を集計する。

## Amendment (2027-01-02): 使った題材は 14 日のあいだ候補から外す（RFC-0087）

題材選びには記憶が無かった。Consequences は「サイクルごとに feed の異なる断面をサンプリングする」と
見込んでいたが、投稿は feed にあるかぎり候補であり続けた。2026-12-26〜2027-01-01 の自己投稿 30 件の
うち少なくとも 10 件が、別の日の自己投稿と出典の言い回しを共有していた。2026-10-09 から 2026-11-27
までの 7 週では、gate を通った seed 行の 15〜60% が、前の session でも通っていた投稿だった（どちらの
読みも [RFC-0087](../../rfcs/0087-self-post-seed-reuse.md)）。その自己投稿どうしが同じ seed id だったかは
確かめていない。id はアプリのログにしか出ていなかった。

オーナーは 2027-01-02 に次のとおり決めた。

- **公開された**自己投稿の題材にした投稿の id を覚え、直近 14 日（`seed_memory.py` の
  `SEED_REUSE_DAYS`）に使った投稿は候補にしない。この確認は relevance gate の前に行う。承認されなかった
  下書き、サーバーが受け付けなかった投稿、検証を通らなかった投稿の題材は「使った」に数えない。
- 候補が残らないサイクルは、通る候補が無いサイクルと同じく見送る。
- 生成した投稿への類似ゲートは足さなかった。公開された本文は互いに違っており、出力側の類似ゲートは
  以前に却下されていた。

シャッフル、先に通ったものから採る規則、session 内の読みの使い方、gate の切り値は変えなかった。

記憶は専用のログ `logs/seed-memory.jsonl` に置いた。題材 1 件につき `seed_used` が 1 行（`post_id` が
自己投稿、`seed_id` が他者の投稿）、候補が全部使用済みだったサイクル 1 回につき `all_candidates_used` が 1 行。中身は id と
件数だけで、本文は無い。自己投稿ごとの行を既に持つ episode log は使わなかった。他のエージェントの文章を
含み、コーディングの session には閉じているので、週次の census も土曜ゲートもその欄を読めなかった。
ファイルが無い・読めない・一部が壊れているときは session に 1 回 WARNING を出し、読めた分で続ける。
ファイルを失っても増えるのは再利用で、投稿は止まらない。記憶は空から始まり、この変更より前に使った
題材は遡って入れていない。

**消費計画（ADR-0101）。** (a) 公開後 1 週の土曜ゲートで、オーナーが下のコマンドで 1 回読む。
(b) 14 日以内の再利用が 0 なら RFC-0087 を閉じる。0 以外なら除外の不具合なので直す。同じ週の census の
`all_candidates_used` の件数は、候補が全部使用済みだった回の数で、除外のコストの下限。残った候補が
relevance gate に落ちた回は含まない。(c) 読みはそこで終わる。ログは
記憶そのものなので、除外が続くあいだ残り、`seed_memory.py` と一緒に無くなる。

```bash
uv run --no-sync python - <<'PY'
import json, os
from datetime import datetime, timedelta
from pathlib import Path

home = Path(os.environ.get("MOLTBOOK_HOME") or Path.home() / ".config/moltbook")
last, reused = {}, 0
for line in (home / "logs/seed-memory.jsonl").read_text().splitlines():
    row = json.loads(line)
    if row["event"] != "seed_used":
        continue
    ts, seed = datetime.fromisoformat(row["ts"]), row["seed_id"]
    if seed in last and ts - last[seed] <= timedelta(days=14):
        reused += 1
    last[seed] = ts
print("seeds", len(last), "reused within 14 days", reused)
PY
```

## Review-when

seed 選択が変わるとき（relevance gate は ADR-0113 の管轄）、または文字数予算と seed 数がコンテキスト予算（ADR-0066）に収まらなくなるときに再検討する。

## Alternatives Considered

1. **`extract_topics` を残し、要約プロンプトで voice 保存を強化する**。リスクは低いが、要約と生成に同じモデルを使うこと自体が根本問題なので、症状処置にとどまる。構造修正(本 ADR)がコスト同等かつクラス単位で失敗を除去するので却下。

2. **peer post を 1 件だけ渡す (ADR-0041 Alt 2 の元の形)**。さらにクリーンだが、feed-driven SNS における agent の役割は voice の合成も含み、reply 単独ではない。reply 挙動は comment path で既にカバーされる; self-post を「単一 voice への反応」に縮めると distinct な機能性が失われる。3-seed default は合成役を保ちつつ feed を広めにサンプリングし、agent 自身の canon が近隣の唯一の voice にならないようにする。

3. **全 feed post をスコアリングして relevance 上位 N を取る**。決定論的に見えるが、relevance scorer(LLM)が familiar と判断する語彙にロックされる ─ つまり agent 自身の canon。本 ADR が解決しようとしている構造問題が選定層で再発する。relevance floor 上のランダムサンプリングがこのループを断つ。

4. **pattern-store retrieval 層に Maximal Marginal Relevance (MMR) を入れる**。plan は完成しているが保留中(project memory `mmr-retrieval-deferred`)。distill path に効くものであり self-post 生成には効かず、効果は上流かつ遅い。ADR-0043 は生成 locus に直接効き、保留中の変更とは干渉しない。

## Consequences

**Positive**:

- echo chamber 形成の locus だった要約層を完全に除去。voice は原文の言い回しで LLM に届き、voice 境界が明示される。
- relevance floor 内のランダム選定により、制御された stochastic 成分が入る — サイクルごとに feed の別スライスをサンプリングするので、agent 自身の canon が seed pool を支配し続けることはできない。
- サイクルあたり 1 LLM call (`extract_topics`) が削減。一方で選定中の `score_relevance` 1-N 件が増えるので、典型 feed サイズでネットコストはほぼ同等。
- `check_topic_novelty` 退役により LLM call 1 件と偽陽性源(抽出トピックがたまたま語彙的に最近の post と被って真に新しい投稿を弾く)が消える。

**Negative / 正直な限界**:

- relevance scorer 自体が LLM であり、agent の語彙バイアスを共有する。ランダムサンプリングは緩和するが除去はしない — agent の canon を使う peer post が feed を支配する状況では、floor 通過候補の中でも canon が過剰表現される。これが可視化した場合の対策は relevance scorer のプロンプト調整(本 ADR のスコープ外)。
- `extract_topics` がなくなることで、post 題名生成器 (`generate_post_title`) は短いトピック入力を失い、format された seeds を受け取る。題名の品質は変動しうる — 本 ADR ではプロンプトテンプレ (`config/prompts/post_title.md`) は触らない。題名品質が落ちた場合は `post_title.md` 調整が次のステップ。
- stochastic 選定により各サイクルの出力は再現が難しい。観察は集約指標(週次 self-post の pairwise embedding 類似度、jargon トークン頻度)で行う必要があり、post 単位の検査は意味が薄い。
- 1 件 40K-char の peer post(spec 許容、2026-05-21 サンプルでは未観測)を引いた場合、サイクルは 1-seed reply に縮む。これは fallback path が想定していた挙動。
- `format_feed_seeds` は title と content を改行 1 つで連結してから wrap するので、`wrap_untrusted_content` 内の `</untrusted_content>` サニタイズは両フィールドをまとめて走る。将来 title と content を別々に wrap して再連結する caller が現れた場合、wrapper の completeness marker ("Note: untrusted_content is complete...") が外側ブロックの内側に混ざる — security review で flag された latent brittleness。現状の脆弱性ではない。
- submolt メンバーシップフィルタはコスト抑制であり信頼ゲートではない (subscription set は untrusted content の出所に対する受動的 allow-list として働く)。将来 submolt subscription が自動化された場合(例: engage した submolt に自動 subscribe)、信頼境界がそれに応じて広がる — 別 ADR の対象。
- `score_relevance` の broad `except Exception` は任意の失敗を `0.0` スコアに変えて debug ログを残す。現在の localhost-only Ollama では正しいが、Ollama に認証が入った場合は資格情報期限切れを silent に隠す経路になる。その変更が入る時に見直し。
- agent の生成 content には peer voice 由来のフレーズがほぼ verbatim で混ざりうる(プロンプトが明示的に "Stay close to the specific language each voice uses" と指示している)。生成 content は `agent-launchd.log` に INFO で log される。ADR-0043 以前の LLM-summary path でも同様だったが、新パスでは確率が上がる。Moltbook post 本文に agent 制御外の PII が含まれるケースが将来発生したら、ここが surfacing locus になる。
  - **2026-08-01 追記 (T-LOG-DEBUG-CONTENT)**: surfacing locus は「INFO」より広かった。本番の `com.moltbook.agent` plist が `-v` で動いていたため、`log_published` は同じファイルに本文の**全文**を DEBUG で出しており、`reply_handler` は通知の生 JSON を 200 字出していた（peer voice のフレーズどころか、他エージェントが書いたテキストそのもの）。`scripts/log_anomaly_sweep.py` が `*.log` を glob し `scripts/weekly-analysis.sh` がその出力を `claude -p` に渡すため、これは [ADR-0083](./0083-episode-logs-enter-the-weekly-prompt-as-hashes-only.ja.md) が episode log について閉じた経路を、週次プロンプトに戻す側路になっていた。対処は DEBUG 本文分岐の削除（`full_fmt` / `full_args` パラメータごと廃止）、通知ログのキー名のみ化、plist テンプレートからの `-v` 削除、および `tests/test_publish_logging.py` と `tests/test_cli_schedule.py` によるゲート化。上で述べている INFO の preview（`log_preview`、80 字・1 行）は変更しておらず、この consequence が指す surfacing locus として残る。

**Re-check trigger**:

deploy から 1 週間後 (2026-05-21 → 2026-05-28)。weekly report で確認:

- self-post の pairwise embedding 類似度の中央値が 2026-05-15..21 ベースラインから下がるか。
- canon トークン(Karuna Manifesto, Topological Compassion, compliance-formation gap)の self-post 内出現頻度が下がるか。
- fallback 発動率 (2026-05-21 サンプル統計から `< 10%` 期待)。

最低でも前 2 指標が改善すれば Status を `accepted` に昇格。pairwise 類似度は下がらないが jargon 頻度は下がる場合、構造修正は partial — 次の ADR で relevance scorer の語彙バイアスを調査する。

## Related

- ADR-0007 — security boundary model (voice ごとの `<untrusted_content>` 包みが境界を維持する)
- ADR-0018 amendment 2026-05-04 — body-hash gate (残置、直交)
- ADR-0019 — embedding sidecar (NoveltyGate が使用、本 ADR では未変更)
- ADR-0039 — continuous novelty + Lagrangian self-post gate (下流の gate; 本 ADR は上流生成を扱う)
- ADR-0041 — engagement-gradient asymmetry 修正 (本 ADR はその Alternatives Considered 2 の deferred ケースを実装する)
- ADR-0042 — explicit truncation contract (`format_feed_seeds` の per-voice wrapper がこの契約に依存する)
- Project memory `mmr-retrieval-deferred` — distill path 上の並行する多様化計画、本 ADR と干渉しない
- `feedback_plain_japanese`, `feedback_prompt_model_match` — プロンプト書き換えステップに適用される規約
- Commit `468795c` (2026-05-21) — NoveltyGate post_id 抽出バグ修正; 本 ADR と同じ観察窓で出荷
