# ADR-0113: 判断の面（decision faces）と、relevance gate の横に置く 4 段 Score の shadow

## Status

accepted（追補 2026-10-07、2026-10-09、2026-10-17、2026-10-24）— partially-supersedes ADR-0112（Decision 2 の「未設定 = 無効」の kill switch と Decision 5 の skill-selection shadow を退役）；partially-supersedes ADR-0043（Decision 3 の free-generated な relevance floor。Amendment 2 で score4 gate に置換）；partially-supersedes ADR-0086（計器のスコアリング。Amendment 2 で本番の score4 読みに置換）

> **注記（2026-10-24、追補規則による分類 — D-P1-03-1 = A）**: 追補 1・2 は本番 feed が関与する投稿を変えた（fail-closed の判定、全呼び出し箇所で 1 つの relevance 判定者）ため、Guidelines の規則に照らすと新 ADR 相当の変更で、規則ができる前に追補として記録された。追補 3 は置き換えられたものを削除しただけ。
>
> **注記（2026-11-11、RFC-0075 S54）**: feed の cycle は、届いた順に 1 件ずつ関与するのをやめ、候補を先に全部採点してから `relevance_score4` 以上のものに P(top) の高い順に関与するようになった。切り値・閾値の値・fail-closed は変わらない。各候補の順位と閉じた理由コード（`commented`、`below_threshold`、`not_reached_*` など）は `logs/feed-order-{date}.jsonl`（`adapters/moltbook/feed_order.py`）に残る。
>
> **注記（2026-11-21、RFC-0075 S57）**: 返信の cycle が gate の 3 つ目の呼び手になった（`source: "reply"`）。相手のコメントを同じ score4 の問いで読み、同じ `relevance_score4` で切り、それ以上のものにだけ P(top) の高い順に、同じ相手 × 同じ post へは 24 時間で 2 回まで、cross-session の cache を使わずに返信する。各候補の順位と閉じた理由コードは `logs/reply-order-{date}.jsonl`（`adapters/moltbook/reply_order.py`）に残る。
>
> **注記（2026-11-28、RFC-0075 S60）**: gate の切り値と読み手は変わらない。変わったのは、gate を通った候補のうち 1 回の session が何件に話すか。各 session は 1 日 50 件（コメントと返信の合計、`DAILY_ENGAGEMENT_TARGET`、`adapters/moltbook/session_quota.py`）の目安から自分の分を 1 つ決め、返信、次に feed の順で使い、それを超えた通過候補は両方の順序ログに `not_reached_session_quota` で残る。返信の episode は選ばれたときの `relevance_p_top` を持つようになった。
>
> **注記（2026-12-19、RFC-0082）**: 2 つ以上の session で読まれたコメント 3,019 件のうち 173 件の判定が切り値をまたいで反転していた（[読み](../evidence/rfc-0082/reply-score-flips-2026-12-16.md)）ので、返信の cycle の answered な読みも `relevance_cache.json` の中の feed とは別の区画（`reply_entries`、鍵はコメントの id、digest・pin・14 日は同じ）に入れ、store の書き手は feed だけという約束を意図して終えた。再利用は relevance の行を書かず、`logs/reply-order-{date}.jsonl` の行の `cached_judged_at` で示し、種の選択は書かないままにした。

## Date

2026-09-25

## Context

relevance gate は feed の各投稿を agent の domain に照らして採点し、0.82 で切る（既知の作者は 0.65、upvote のみは 0.70）。回数は週約 736 回（[RFC-0045](../../rfcs/0045-relevance-judgment-jev-proximity-replay.md)）。今は gemma4:e4b が temperature 1.0 で 0〜1 の数字を書く（`score_relevance_detailed`、`config/prompts/relevance.md`）。

> **注記（2026-10-07、[RFC-0046](../../rfcs/0046-relevance-gate-score4-logprobs-shadow.md)）**: 本番の切りは `config/domain.json` の 0.80（コメント）と 0.70（既知の作者）だった — relevance 行はすべて `threshold_applied: 0.8`。0.82 / 0.65 は `core/domain.py` の既定値で、本番では使われていない。upvote のみの 0.70 は記述どおり。既知の作者の切りと upvote のみは、下の 2026-10-07 追補で両方とも削除した。

RFC-0045 は記録済みの 2,698 投稿を offline で再生した（[docs/evidence/rfc-0045/](../evidence/rfc-0045/README.md)、凍結した要約は `relevance-arm-replay-20260925.json`）。分かったことは 3 つ:

- 上の帯が甘い。0.82 以上と記録された 1,042 投稿のうち、489 投稿（46.9%）を Jev は domain 外とした。順位づけ自体は単調
- temperature 0 は効かない。arm A0 − arm A の平均は +0.015 [+0.003, +0.027]
- 同じ gemma に 4 段 Score を問うと順位づけがはるかに良い。段は `unrelated` / `shares vocabulary only` / `same field` / `directly on-topic` で、ADR-0112 の `OllamaLogprobsDecisionBackend` を通して先頭 token の logprobs として読む（arm `C/logits/score4`）。Jev の on-topic ラベルに対する AUC は dev 150 行で 0.944 [0.903, 0.978]、holdout 2,548 行で 0.917。本番の自由生成 arm は同じ holdout で 0.821。Score の読みは決定的で、latency は prompt cache 無しで中央値 2.9 秒

[ADR-0112](./0112-decision-backend-seam-and-shadow-skill-decision.ja.md) は seam を作ったが、配線した面は 1 つだけ（shadow の skill selection）。kill switch は設定不在で、`DECISION_MODEL` が未設定なら何も呼ばれない。この switch だけでは、skill selection の shadow も一緒に点けずに relevance だけ backend を点けることができない。オーナーは 2026-09-22、ローカル候補が無いことを理由にその shadow を取り下げた（[RFC-0040](../../rfcs/0040-jev-system-one-local-decision-backend.md) の status 注記）。

また gate には自分自身の再生可能な記録が一度も無かった。live のスコアは INFO のログ行にしか残らない。ADR-0075 は本番のすべての判断に再生可能な記録を求めている。

[RFC-0046](../../rfcs/0046-relevance-gate-score4-logprobs-shadow.md)（オーナー GO 2026-09-25）が求めるのは shadow の段だけ。enforce は別の GO が要る。

## Decision

> **注記（2026-10-07、2026-10-09 更新）**: Decision 2・4・5 は live gate を横に置いた shadow を書いている。下の 2026-10-07 の追補以降、score4 の読みが feed の唯一の relevance 判定者で、行に live の半分は無い。追補 2（2026-10-09）以降は自己投稿の種の選択と submolt-scope 計器の判定者でもあり、CLI の既定値は本番の値になった。追補 3（2026-10-17）で旧判定者とスイッチを削除した。今成り立つことは 3 つの追補を読む。

1. **decision seam に判断の面を足す。** ADR-0112 Decision 2 の kill switch を狭める。`core.llm.configure` は `decision_faces` を取る。値は `DECISION_FACES_KNOWN` =（`skill_selection`, `relevance`）の名前の集合。既定は `{skill_selection}` で、ADR-0112 の挙動のまま。`reset_llm_config` は既定に戻し、`decision_face_enabled(face)` が問いに答える。集合に無い面の呼び出し側は `decide` を呼ばずに `decision_reason: "unconfigured"` を記録する。CLI は `DECISION_MODEL` があるときだけ env `DECISION_FACES`（カンマ区切り）を読む:
   - 未設定なら既定
   - 空文字なら全部の面を止める
   - 未知の名前は起動時に WARNING を 1 行出して捨てる

   `core.skill_selection._shadow_decision` は問う前に自分の面を確かめる。
2. **live の relevance 判断を記録する**: 書き先は `logs/relevance-{UTC 日付}.jsonl`。書き手は `adapters/moltbook/relevance_shadow.py::observe_relevance_recorded`（追補 3 で `relevance_gate.py`）で、`feed_manager._judge_post` の `score_relevance_detailed` の直後で呼ぶ。RFC-0032 の memo は *settled* な判断しか残さない（preview への fallback や空の note は次の cycle で採点し直す）。そこで `FeedManager` が session ごとの集合を持つ。読みが `scored` になった投稿は、1 session に最大 1 行。失敗した読み（outage の 0.0、読めない答え）はそれぞれ別の事象として 1 行ずつ残る。行が持つ欄:
   - 刻印される `run_id` / `session_id`
   - live の半分: `post_id`、`author_known`、`live_score`、`live_reason`、`threshold_applied`、`live_gate`。`live_gate` は comment gate（`live_score ≥ threshold_applied`）。0.70 の upvote のみの線は gate として記録しないが、`live_score` から出せる
   - 投稿: `b64_audit_fields` による `content_*`（上限 8 KiB）。submolt-scope と同じ形で、平文は無い
   - 判断の半分: `decision_backend`、`decision_model`、`decision_reason`、`decision_p`（4 段の確率、低い段から）、`decision_p_top`（P(directly on-topic)）、`decision_expected_level`（0〜3 の尺度）、`decision_latency_ms`

   行は backend の有無によらず書く。backend が無ければ判断の欄はすべて null、理由は `unconfigured`。記録器自身の kill switch は `audit_dir` の未設定で、CLI は設定一式を読むすべての run でこれを設定する。

   > **注記（2026-10-04、[RFC-0046](../../rfcs/0046-relevance-gate-score4-logprobs-shadow.md) S38）**: 読みを**セッションをまたいで**覚えるようにした。上の session ごとの集合には穴があった。gate が落とした投稿には commented の印が付かないので、feed に残る限り毎セッション採点し直され、そのたびに行を書いた。enforce 後（2026-09-28T15:00Z〜10-03）は 502 post に 1,223 行。82 post が中央値 9 セッション（最大 21）で採点され、同じセッション内の重複は 0、本文が同じまま gate の判定が入れ替わった post が 6（temperature 0 の logprobs 読みは閾値近傍で bit 単位に再現しない。6 件とも閉 → 通過）。オーナーは face gate で、同じ投稿の採点し直しはバグだと決めた（RFC-0032 が 1 セッション内について決めたのと同じ）。
   > - `adapters/moltbook/relevance_cache.py` が読みを `post_id` + 判定に渡した本文の sha256（行の `content_sha256` と同じ）+ pin の digest で引く。pin は生成モデル、domain を解決した `relevance.md`、`relevance_score4.md`、identity + axioms、`relevance` 面が問えるときの判断 backend と model（コード変更用に `PIN_VERSION`）。どれかが変われば外れて採点し直す
   > - 保存するのは**値**（live の score と行の判断の半分）で、閾値も gate の結果も持たない。命中時は feed が今日の閾値で切る（live は従来どおり `threshold_applied`、score4 は `resolve_enforce`）ので、閾値の変更は採点し直さずに効く（ADR-0112 D1）
   > - 覚えるのは答えだけ: live が `scored` で、判断が `answered`（または pin に判断 model が無いときの `unconfigured`）。失敗は次に問い直す
   > - 置き場: `$MOLTBOOK_HOME/relevance_cache.json`。新しい読みのたびに原子的に書き直し、1 post 1 entry。読めない・形が違うファイルは WARNING を出して空から始め、壊れた entry は WARNING を出して捨てる。**14 日**より古い entry は刈る: feed に残った最長は enforce 後 5.3 日、ログ全体（2026-09-25〜10-03）で 6.5 日なので約 2 倍。1 日約 85 post で約 1,200 entry。公開の研究データ同期から除外。kill switch は path の未設定（CLI が設定する）
   > - **監査: 命中は行を書かない。** 新しい読み 1 回につき 1 行にすることで、readiness の時計・dedupe・latency の分位・would-be gate 率が post をセッションの回数だけ数えずに済む — face gate で ±6 pt の問いを読み違えた、落ちた post の行単位の過大計上そのもの。命中は無言ではない: 理由コード `relevance_cached` 付きの INFO 行（post と、再利用した読みの `judged_at`）と、セッション終了 episode の `feed_relevance_cache_hits`（1 セッションに 1 post 1 回、そのセッションで取った読みは数えない）。再利用した値はそれを生んだ読みの行にある（`post_id` + `content_sha256` で結合）。命中時の gate はその値と `config/domain.json` の閾値で決まる。退けた案: 命中ごとに `judgment_source` 欄つきの行を書く — 全部の読み手が除外しない限り行がまた膨らむ。census と reading の窓の合計・率は行を数える
   > - **Review-when**: 読みから 14 日より後に採点し直された post が見えた（同じ `post_id` + `content_sha256` の 2 行がそれだけ離れている）、ストアが約 1 MB を超えた、または判定器が pin の部品で特定できなくなった（例: sampling の値が設定になった — `PIN_VERSION` を上げる）
3. **shadow は arm C が問うたものを、1 つの所有者から問う。** `core/relevance_state.py` が state と問いを持つ。state は `{"domain": identity.md, "post": wrap_untrusted_content(post, max_input=1000)}` を indent 付き JSON にしたもので、system prompt は空。問いは `config/prompts/relevance_score4.md` から parse する（ADR-0054）。domain は `core.llm.get_identity_text` を通した identity.md だけで、axioms は含めない。`scripts/relevance_arm_replay.py` も同じ module を import し、同梱の prompt ファイルを読む。テストが文言を RFC-0045 の測定時の文と同一に固定する。arm C との違いが 1 つ残る。arm C が見たのは 500 字の submolt preview だけだが、following feed の投稿は全文で届く。そのため、それらについて shadow は枠の上限 1,000 字まで送る。

   > **注記（2026-09-26、[RFC-0046](../../rfcs/0046-relevance-gate-score4-logprobs-shadow.md)）**: domain は **identity + axioms** に変わった（オーナー決定）。本番の system prompt が公理を含むのが既定の方針なので、lab の定義を本番に揃える。state の `domain` は `core.relevance_state.production_domain_text()` で、system prompt 本体そのもの（`_identity_axioms_base`: identity + `"\n\n---\n\n"` + axioms、axioms 未設定なら identity のみ）を返す。`get_identity_text` は削除した。RFC-0046 の梯子（dev 150、[evidence](../evidence/rfc-0045/README.md)）はこの定義を arm Cx として読んだ: AUC は対 J 0.911 / 対 Jx 0.963、Cx − C は対 J で −0.020 [−0.049, +0.005] — arm A との差を担うのは logprobs 読みで、domain ではない。各行は定義を `domain_source`（`identity+axioms`）で名乗る。切替前の行はこの欄が無く `identity` と読む。reading の行の時計は `identity+axioms` の行だけを数え、ラベル集合は `axioms_sha256` と `domain_source` を pin する。`identity` は名指しで再現できる（`--domain-source identity`。arm C はこちらのまま）。gate・閾値・env は変えない。

4. **観測だけ。** hook は `None` を返す。live のスコア・閾値・gate は決まった値として渡される。問いを組み立てる・問う途中の例外は、行の中で `backend_exception` になる。書き込みの失敗は WARNING 1 行。どちらも gate には届かない。`submolt_scope` には掛けない。あれは read-only の計器で、掛ければ GPU 代が倍になる。
5. **登録して読む。** census に series `relevance-` を足す（enum は `live_reason`、`decision_reason`、`live_gate`、数値は `decision_latency_ms`）。`scripts/relevance_shadow_reading.py` は stdlib だけ・read-only で、各行を parse の時点で射影する。報告する値:
   - 行のうち本物の（`scored`）判断がいくつか。以下の率はその行だけで出すので、outage の 0.0 は「no」として数えない
   - answered 率と live gate 率
   - t ∈ {0.3, 0.5, 0.7} ごとに、`decision_p_top ≥ t` での would-be gate 率と、`live_gate` との一致率（answered 行で）
   - latency の p50 / p95
   - 同じものを ISO 週ごと

   要約 6 行のあとに JSON を出す。

### enforce の事前値（offline）

| P(directly on-topic) の切り t | opus の on-topic に対する precision | opus の on-topic に対する recall |
|---|---|---|
| 0.3 | 未計算 | 未計算 |
| 0.5 | 未計算 | 未計算 |
| 0.7 | 未計算 | 未計算 |
| 自由生成で答える rubric（同じ prompt、1 文字、logprobs なし）— opus に対する AUC | 未計算 | — |

最後の行は dispatch packet が足した任意の arm。4 段の rubric が効いた分と、logprobs で読むことが効いた分を切り分ける: 同じ prompt に temperature 0 で 1 文字を生成させて答えさせ、AUC を arm C と並べる。

これらの数には RFC-0045 の行単位のファイルが要る（dev 行について、arm C の P(top) と 2 回の opus ラベルの組）。そのファイルは S28 の worktree の gitignored なメモにしか残しておらず、本 ADR を書いた時点ではどの checkout にも存在しなかった。凍結した要約 JSON には集計しか無い。enforce の ADR は、まず事前値を計算しなければならない。方法は、opus に判定させた shadow の行か、再導出した dev split で arm C と E を再実行するか。split は再導出できる（scan ログと seed 20260925 の純関数）。arm E の再実行はタダではない。RFC-0045 の opus 300 回は API 換算で $37.73 だった（evidence README）。

## 追補（2026-10-07）: 判定者は一人、fail-closed（RFC-0046 後始末 2）

face gate は 2026-10-04 に score4 を keep した（t = 0.3、`DECISION_ENFORCE=relevance` は 2026-09-29 から）。その後の設計調査 S39 で、enforce 後も費用の大半を自由生成の score が動かしていると分かり、オーナーは推奨をすべてそのまま採った（RFC-0046「2026-10-07 後始末 2 の設計」）。Review-when が enforce 用に予約した次の ADR でなく追補にしたのは、同じ面・同じ seam で閾値の側だけを変えるから — gate はその項目が予見したとおり `relevance_score4` に対する P(directly on-topic) になり、新しい決定は無い。

1. **判定者は一人。** feed は `score_relevance_detailed` をもう問わない。gate `P(directly on-topic) ≥ thresholds.relevance_score4` が、自由生成の score がまだ動かしていたものを全部決める: 全文 GET・事前メモ（internal note）・upvote は gate を通った投稿にだけ行い、コメント gate の下の upvote のみの分岐は削除した。根拠: enforce 後、score4 が閉じた投稿の 57〜62% が live ≥ 0.70 のまま全文 GET・メモ（1 回約 19 秒）・upvote に進んでいた — upvote 呼び出しは 1 日約 55 → 約 250 回、メモの時間は 1 日約 32 → 85〜100 分（推計）— そしてその帯は Jev のラベルでほぼ全部が分野外だった（S35: 67 行中 on_topic 2、S36: 71 行中 0）。
2. **fail-closed。** gate に答えが無いとき — `DECISION_ENFORCE` に `relevance` が無い（`enforce_unconfigured`）、domain に `relevance_score4` が無い（`enforce_no_threshold`）、decision が `answered` でない（`enforce_backend_null`。どう答えなかったかは行の `decision_reason`）、解決が例外を出した（`enforce_exception`）— 結果は `gate_source: "fail_closed"`、`enforce_gate: null`。feed は何にも engage せず、何も memo せず、その feed cycle を終える。次の cycle で問い直す。cycle を終えるのは、decision の読みが circuit breaker に書かないため — 終えなければ backend が落ちているとき残りの投稿 1 件ごとに timeout を払う。例外は投稿の本文そのものに由来する失敗（`decision_reason: "no_option_observed"`）だけで、これで cycle を終えるとその投稿が feed に残る間、後ろの投稿が全部飢えるので、その投稿だけを飛ばして続ける（memo はしない。次の cycle で問い直す）。設定が原因の理由はセッションに 1 回 WARNING も出す（何にも engage しない feed を静かな feed と取り違えないため）。自由生成の score へは戻らない: enforce 後 1,616 行で fallback が働いた行は 0。feed が engage するには `DECISION_ENFORCE=relevance` が必須になり、env はもう kill switch ではない。戻すのは code の revert。
3. **既知の作者の閾値を削除。** `thresholds.known_agent`、`DomainConfig.known_agent_threshold`、`FeedManager._author_known` / `_relevance_threshold` を削除した（このキーを持ち続ける設定は、未知のキーとして WARNING を出す）。この分岐は一度も働いていない: feed の投稿は `author.id` を持たず、引き方は id だったので、1,946 行すべてが `author_known: false`。name で引く score4 版が要るなら別の RFC。
4. **episode のキー。** コメント episode の `relevance` キーは自由生成の score（`"0.80"` のような文字列）を持っていた。これはもう書かない。gate の値は新しいキー `relevance_p_top`（float、小数 4 桁）に入れる。comment-report は新しい entry を `relevance P(top) 0.88`、古い entry を `relevance 0.80` で表示し、要約は `Relevance range`（旧尺度）と `Relevance P(top) range` を分けて出す。却下: P(top) を `relevance` に入れる — episode log は縦断の研究記録で、同じキーの尺度が途中で黙って変わると、読み手が 2 つの尺度を混ぜてしまう。
5. **記録行。** これから書く行には `live_score` / `live_reason` / `threshold_applied` / `live_gate` / `author_known` が無い。Decision 2 の「live の半分が再生可能な relevance の記録」と Consumption plan の「`live_*` 欄は ADR-0075 の記録として残す」をこれで置き換える: 働く gate の記録は decision の半分と `gate_source` / `enforce_gate` / `enforce_reason` / `enforce_threshold`。`observe_relevance_recorded` は削除し、書き手は `enforce_and_record(post_id, content, threshold_score4=…)` 1 つ。読み手も追従した: `relevance_shadow_reading.py` schema 4 は live の半分が無い行を判定として数え、live 側の率（`live_gate_rate`・`agreement_with_live`・`enforce_live_agreement`）は live の半分を持つ行だけで読む。census の enum は `decision_reason` / `gate_source` / `enforce_reason`。`relevance_label_set.py sample` は記録された P(top) の帯（< 0.05 / 0.05–0.2 / 0.2–0.3 / 0.3–0.7 / ≥ 0.7、manifest の `strata_key` が名乗る）で層化し、`strata_key` の無い manifest（S35・S36）は live score の帯で重み付けを続ける。
6. **cache。** `relevance_cache.json` は schema 2、`PIN_VERSION` 2: entry は decision の半分だけを持ち、pin は生成モデルと `relevance.md` を名指さず、`answered` の読みだけを残す。schema 1 の store は INFO 1 行とともに空として読むので、そこにあった投稿はデプロイ後に 1 回ずつ採点し直される。
7. **範囲外。** 自己投稿の seed 選び（[ADR-0043](./0043-per-post-seeding-for-self-post-generation.ja.md)）と submolt-scope 計器（[ADR-0086](./0086-submolt-scope-instrument-before-autonomy.ja.md)）は自由生成の score のまま。それぞれに日付つきの注記を付けた。`score_relevance` / `score_relevance_detailed` はそれらと replay の arm のために残り、`thresholds.relevance`（0.80）は submolt-scope のために残る。

   > **注記（2026-10-09、追補 2）**: 置き換え済み — 2 つの呼び手はどちらも `relevance_score4` の score4 gate を使う。自由生成の score を本番で呼ぶ経路は無い。
8. **lab ratchet を凍結。** S35 の label set は main tree の gitignore 下のフォルダに非公開・書き込み不可で置く（clone には含まれない。rows は他エージェントの投稿本文を、labels はそれを名指す一覧を持つ。フォルダ名は evidence の README が持つ）。[docs/evidence/rfc-0046/](../evidence/rfc-0046/README.md) には 4 ファイルの sha256、manifest の pin（home は `~`）、summary の集計だけを置く。`relevance_label_set.py score --baseline` の退行線は AUC P(top) で 0.03: RFC-0046 が測った run 間の noise floor は 0.02 を含んでいた。

**Review-when**（この追補）: 丸 1 日 feed が何にも engage せず、`fail_closed` の WARNING も `enforce_backend_null` の行も無い（閉じた gate が表に出ていない）。`enforce_backend_null` が 1 日の行の約 5% を超える（fail-closed の gate にとって backend の答えが足りない）。デプロイから 3 日で、`api-audit` の 1 日の upvote 数と `llm-calls` の internal note 数が enforce 前の水準（2026-09-20〜27 で 1 日約 52 回・約 89 回）に向かって下がらない。

## 追補 2（2026-10-09）: relevance の判定者をどこでも一人に — 移行

2026-10-07 の追補のあとも、自由生成の score には本番の呼び手が 2 つ残っていた（上の 7）。CLI の既定値も本番の値ではなかった: `DECISION_MODEL` / `DECISION_FACES` / `DECISION_ENFORCE` が未設定だと素の `run` は backend を作らず、fail-closed の gate は何にも engage しない。`submolt-scan` の plist（どれも設定しない）は旧尺度で採点していた。オーナーは 2026-10-09 に、まず全部の呼び手を score4 の判定へ移し、旧機構が本番で効いていないことを確かめてから削除する、と決めた。この追補は移行の分。自由生成の score・`relevance.md`・`thresholds.relevance`・`DECISION_FACES` / `DECISION_ENFORCE` のスイッチ・skill selection の decision shadow の削除は後の追補で行う。

1. **CLI の既定値は本番の値。** `DECISION_MODEL` が未設定なら Ollama の生成モデル（`OLLAMA_MODEL`。既定の Ollama 経路ではモデル交代なし。`served_model()` ではない — sibling の cloud / MLX backend を注入するとそれは Ollama が出せない id になる。そのときバッチは exclusive で走る）、`DECISION_FACES` と `DECISION_ENFORCE` が未設定なら `relevance`。空文字はそれぞれを止め、`DECISION_MODEL` か `DECISION_ENFORCE` が空文字なら feed の engage も種の選択も全部止まる。agent plist の 3 つのキーはこの既定値を言い直しているだけになった。ADR-0112 Decision 2（未設定が kill switch）をこれで狭める: スイッチは空文字になった。
2. **種の選択は feed の gate を使う。** 自己投稿の種の選択（[ADR-0043](./0043-per-post-seeding-for-self-post-generation.ja.md)）は、score4 gate が通した他者の投稿だけを通す。切り値は同じ `thresholds.relevance_score4`、読みも同じ関数（`feed_manager.read_relevance_gate`）。種の選択はセッションをまたぐ cache を読む（feed が同じ本文を判定済みならそれを使う）が、書かない: 種は submolt の 500 字の preview を判定し、feed はもっと長い本文を判定することがあるので、種が書けば同じ投稿の feed の entry をセッションごとに上書きして S38 の再判定が戻り、後の feed の閲覧を feed の行の無い cache hit にしてしまう。store の書き手は feed だけのまま。種の選択は answered の読みをセッション内の memo に持つ。0.4 の床（`relevance_floor`）は無くなった。gate に答えが無い投稿は種にしない。失敗がその投稿の本文に由来するものでなければ、走査と投稿 cycle をそこで終え、理由をログに出す（設定が原因なら WARNING）。feed と同じ扱い。種の読みは `relevance-*.jsonl` に `source: "seed"` の行を書き（feed の行は `"feed"`。この欄が無い行は feed の行）、telemetry には caller `moltbook.relevance_seed` の行を書く。`relevance_shadow_reading.py`（schema 5）と `relevance_label_set.py sample` は feed の行だけを読み、census は `source` を登録した。種の切り値は別に測っていない: オーナーの 2026-10-09 の判断で feed の gate そのもの。
3. **submolt-scope 計器は score4 を読む。** sweep（[ADR-0086](./0086-submolt-scope-instrument-before-autonomy.ja.md)）は同じ 4 段の問いを問い（`relevance_gate.read_score4`、telemetry の caller は `moltbook.submolt_scope_score4`）、P(directly on-topic) を `score`、分布を `decision_p` に記録する。feed の relevance ログと cache には何も書かない。すべてのレコードが `scale: "score4"` を持ち、`scan_start` は `relevance_threshold_score4` を記録する。`report --submolt-scope` は今の `relevance_score4` で切り、`score4` のレコードだけを読み、飛ばした旧尺度のレコードと sweep の数を表示する。`scripts/submolt_scope_stability.py` は旧尺度の sweep ログを飛ばして数える。0-1 尺度で層を切る `relevance_arm_replay.py` は旧レコードだけを読む。あわせて report は計器ログを `logs/` から読むように戻した: ADR-0107（2026-09-12）以降 `logs/episodes/` を見ており、skill selection のログも submolt-scope のログもそこには無かった。
4. **残るもの（本番では使わない）。** `score_relevance` / `score_relevance_detailed`、`RELEVANCE_PROMPT` / `relevance.md`、`thresholds.relevance`、`DECISION_FACES` / `DECISION_ENFORCE` の配線、skill selection の decision shadow は変えていない。自由生成の score を呼ぶのは replay（`relevance_arm_replay.py` の arm A / A0）だけになった。
5. **削除の前の確認。** 自由生成の score は 1 回の呼び出しごとに `logs/llm-calls-*.jsonl` に生成の行を 1 つ書き、caller は `moltbook.score_relevance`（種の選択。既定のタグ）か `moltbook.submolt_scope`（sweep）。どちらもデプロイ後の最初のスケジュールセッション（と最初の木曜の sweep）から 0 になるはず。score4 の読みは `kind: "decision"` を持ち、caller は `moltbook.relevance_shadow` / `moltbook.relevance_seed` / `moltbook.submolt_scope_score4`。移行前は `moltbook.score_relevance` が 1 日 38〜285 行（2026-10-01〜08）、`moltbook.submolt_scope` が 2026-10-07 のファイルに 379 行。

戻すのは code の revert。

**Review-when**（この追補）: デプロイ後の `llm-calls` にどちらかの旧 caller が現れる（旧スコアラを問う経路が残っている）。feed は engage しているのに、丸 1 日どの投稿 cycle も種を選ばない（種向けには別に測っていない切り値がきつすぎる — `source: "seed"` の行の P(top) を feed の行と並べて読む）。submolt-scope の読み値が score4 のレコードを飛ばしている（印を失った書き手）。

## 追補 3（2026-10-17）: 旧判定者とスイッチを削除する（RFC-0046 後始末 3）

追補 2 は全部の呼び手を score4 の読みへ移し、その 5 の確認が 0 を読むまで旧機構を残した。この追補でそれを削除する。branch は 2026-10-15 の scan の確認（5 の旧 caller 2 つが `llm-calls` で 0）より前に用意し、2026-10-17 の土曜ゲートがその読みで go と言ってから merge する。

1. **自由生成の score を削除した。** `score_relevance`・`score_relevance_detailed`・`RelevanceScore`・prompt template と `config/prompts/relevance.md`・`PromptTemplates.relevance`・`DomainConfig.relevance_threshold`・`thresholds.relevance` キー（`config/domain.json` の 0.80 も）。まだキーを持つ domain.json は未知キーの WARNING を 1 回出して読み込まれ、値は無視される。prompt の原文・sha256・最終 commit は [`docs/evidence/rfc-0045/README.md`](../evidence/rfc-0045/README.md) に凍結した（arm A / A0）。`relevance_label_set.py check` は manifest の `relevance_sha256` / `relevance_home_sha256` を stale でなく retired と報告する。再生の arm A / A2 / A0 は退役: 指定するとエラー。記録済みの A の行は読み続ける。
2. **スイッチを削除した。** `DECISION_FACES`・`DECISION_ENFORCE`・`DECISION_FACE_*` 定数・`decision_face_enabled` / `decision_enforce_enabled`・`configure()` の引数・`enforce_unconfigured` の結果。gate は常に有効。CLI はどちらの env もセッションごとに WARNING を 1 回ずつ出して無視するので、まだ設定している live の plist も動く。plist の雛形は `DECISION_*` を 1 つも設定しない。
3. **止める方法は `DECISION_MODEL=`（空文字）だけ。** backend を作らない: どの読みも `decision_reason: "unconfigured"` を記録し、gate は `enforce_backend_null` で fail-closed、何にも engage せず種も選ばず、CLI は起動時に WARNING を 1 回出す。fail-closed は absence の一形態: 判定者が無ければ、誰もしていない判断で動くのでなく、エージェントは少なく動く。`ENFORCE_REASONS` は `enforced` / `enforce_no_threshold` / `enforce_backend_null` / `enforce_exception`。この追補より前の行には `enforce_unconfigured` もある。
4. **ADR-0112 の Decision 5 も一緒に退役した。** skill-selection の判断 shadow は本番で一度も動かなかった（ローカル候補なし、ADR-0112 の 2026-09-22 の注記）。hook・記録の 7 欄・telemetry の caller を削除した。Decision 2 の「未設定 = 無効」は追補 2 から成り立っていない。seam そのもの — Protocol・3 型の問い・適合キット・`OllamaLogprobsDecisionBackend` — は残り、呼び手は relevance gate 1 つ。存続範囲は ADR-0112 の Status が持つ。
5. **`relevance_shadow.py` は `relevance_gate.py` になった。** 2026-10-07 の追補から shadow ではない: `configure_relevance_gate` / `reset_relevance_gate`。telemetry の caller は `moltbook.relevance_shadow` のまま — `llm-calls` の縦断系列の名前で、変えるとこの commit で系列が割れる。読み値 script も同じ理由で名前（`relevance_shadow_reading.py`）を保つ。relevance cache の pin は常に backend とモデルを含む。

戻すのは code の revert。`relevance.md` の原文は evidence README にある。

**Review-when**（この追補）: オーナーが live の plist を直した後もセッションが退役 env の WARNING を出す（どこかに古い環境がある）。`moltbook.score_relevance` か `moltbook.submolt_scope` が `llm-calls` に 1 行でも現れる（削除した経路は呼べないので、古い install）。`decision_reason: "unconfigured"` の `enforce_backend_null` 行が丸 1 日続く（誰も意図していない空の `DECISION_MODEL`）。

## 追補 4（2026-10-24）: 文脈超過を名指す（P1-07.9）

`OllamaLogprobsDecisionBackend._ask` は POST の前に入力（system + prompt。生成側の
`_estimate_tokens`）を見積もり、`NUM_CTX - BACKEND_FRAMING_RESERVE` を超えるなら何も送らず
`error_kind: "context"` つきの `budget_exceeded` を返す。壁時計の予算切れは同じ reason に
`error_kind: "time"`。reason の語彙は増えない（`QuestionAnswer.error_kind` は疎、batch の
`llm-calls` 行に載る — `error_kind` は census の enum に既存）。これまでは `num_ctx` を付けて
送り、Ollama が system の先頭（= domain）を捨て、モデルが全体を見ていない状態について
`answered` が返っていた。推定器は過大に数える（ADR-0087）ので、送るより名指す側に倒れる。
Ollama の先頭切り捨ては版依存（ここでは未検証）。

**消費計画（ADR-0101）。** (a) 土曜ゲートで週次 census の `budget_exceeded` x
`error_kind: context` を 1 回読む。(b) 非 0 の週は推定器の再較正（P1-07.10）と skill 注入の
着地点（ADR-0081）の見直しの材料。0 の週は何も決めない。(c) 推定器の係数が固定された後 8 週
連続 0 なら読みを止める（欄は残す）。

## 追補 5（2026-10-24）: decision の read timeout は 60 秒（P1-07.7、D-P1-07-1 B）

`OllamaLogprobsDecisionBackend.timeout` を `(30, 300)` から `(30, 60)` に。batch 予算は各質問の前にしか
見ないので 1 問の feed batch には効かず、gate が live になった 2026-10-07 以降、応答しない backend は
cycle ごとに最大 300 秒払って fail-closed していた。1 コールの実測 p95 は 4.9 秒（RFC-0046）、
コールドロードで約 7 秒なので、60 秒で動いているコールは全部収まる。timeout は `http_error` で、gate には
`enforce_backend_null` として届く。採らなかった案: decision 専用 breaker（D-P1-07-1 A）— 新しい状態を持つ。
語彙は不変。literal と fail-closed の reason をテストで固定。

## 追補 6（2026-10-24）: 閾値は post 単位で読み直し、gate の judge とばらつきを pin する（RFC-0047 / P1-15）

score4 gate は 2026-10-07 から relevance のただ一人の判定者で、最頻の判断コールだが、`t = 0.3` は enforce 前の母集団で置かれ、
4 つのことが未測定だった。この追補は測定と記録を足すだけで、gate・閾値・prompt は変えない。

1. **3 回目の読みは post 単位で事前登録する。** 2026-10-07 以降の 150 post を記録された P(top) で層化し、母集団の重みで戻して、
   次の identity adopt の前に読む（D-P1-15-1 = C、owner 2026-10-24: 2026-09-28 の規則を新母集団に再適用する。結果が決める — 規則が 0.3 を指せば `t` は 0.3 のまま）。
   検出力の 1 行（S36: on_topic 10 / 150 で recall 1.000 の Wilson 95% は [0.72, 1.00]、precision 0.532 は ≈ [0.32, 0.73]、予測値の半幅は n = 150 で ≈ ±7.6 pt）と
   使う下限を含む本文は [preregistration-third-reading.md](../evidence/rfc-0046/preregistration-third-reading.md)。ラベル付けの実走は owner の手（閉じた API と本番ログ）。
2. **真値 judge を label set に pin する。** D-P1-15-2 = A: 既定は Jev（`jev-1.13.0`）、Jev が使えない時の代替が opus（`claude-opus-5`）。
   `relevance_label_set.py sample --judge` が manifest に `judge` / `judge_version` を書き、`label` と `score` は別の judge のラベルを拒否し、
   `judge_version` が違う baseline は比較不能、`evals.jev_arm relevance-labels` は opus に pin された集合を拒否する。キーより前の manifest（S35 / S36）は従来どおり読む。judge の交代は装置境界。
3. **P(top) は未較正と明記し、較正を測る。** `score` が AUC の横に reliability 5 帯と ECE（母集団の重み付けつきも）を出し、comment report は `P(top) 0.88 (uncalibrated)` と書く。
4. **週次: margin、Ollama 版、identity adopt の前後。** 週次 materials に `## Relevance face reading` 節が入る（`relevance_shadow_reading.py` schema 6）:
   ISO 週ごとに、answered な post（distinct）のうち `t` から 0.05 以内の比率（10 post 未満は件数のみ）と、その週の行を書いた session の Ollama 版
   （`session_id` で session-start の記録から結合。その記録種の 2 キーだけを読む。版の集合が変わった週に印）。
   `audit.jsonl` に承認済みの `distill-identity` 行があれば、その前 7 日と後 7 日の post 単位 gate 率を Wilson 区間つきで、差を Newcombe 区間で、
   ±6 pt の帯に対する verdict（帯の内側 `hold`、完全に外側 `reopen`、縁をまたぐ `indeterminate`、片側 10 post 未満 `counts_only`）とともに出す。
   JSON 全体は `pipeline/relevance-reading/` に書く。閾値の近傍に多数決も hysteresis も入れない — margin の週次読みが 4 回そろうまで「入れない」のまま。

どれも投稿本文を読まず、どれも gate に繋がらない。

**Review-when**（この追補）: adopt 前後の窓が `reopen` を返した（adopt 後の post 単位 150 行で再読 — 同じ事前登録の規則、新しい label set）。
margin の週次読みが 4 回そろった（多数決・hysteresis の 1 行の判断、または「入れない」を書き、margin 列を撤去する）。
3 回目の読みで `t = 0.3` の precision が事前登録の下限を割った（owner が次の土曜ゲートで `t` を裁く）。
`[ollama changed]` の週に `margin` の比率が区間を超えて動いた（serving の版が第 2 の変数）。

**消費計画**（この追補、ADR-0101）: (a) 3 回目の読みは owner が 2026-12-05 の土曜ゲート（D-P1-15-1）で 1 回読む。
adopt 行は identity adopt の翌週に土曜ゲートが読む。(b) 3 回目の読みは `t` の維持 / 再導出を 1 回で決め、adopt 行は `reopen` の時だけ再読を開く。
(c) adopt 前後の窓と materials の行は identity adopt が止まった時（定常宣言、D-P2-01-3）に撤去。3 回目の読みは evidence に固定され撤去対象ではない。

> **注記（2026-11-14、RFC-0073 / P1-15.3）**: margin の週次読みは 5 週分ある（W42〜W46: `t` から 0.05 以内の post の割合 3.8 / 4.6 / 6.4 / 3.1 / 4.8 %）。多数決・ヒステリシスの規則は足さない。`margin` の列は後の build で撤去し、`ollama_versions` は残す。2026-11-14 の triage digest でオーナーが決めた。
>
> **注記（2026-11-21、RFC-0073 S56）**: `relevance_shadow_reading.py` から `margin` の列を撤去した（schema 7）。週次の行は週ごとの Ollama 版と `[ollama changed: …]` の印を載せる。`[ollama changed]` の週と `margin` の動きを組にした Review-when の項目は、読む margin がもう無い。この項目は 2026-11-25 の triage digest でオーナーが退役させた（RFC-0073）。

## Review-when

> **注記（2026-09-26、[RFC-0047](../../rfcs/0047-face-eval-loop.md)）**: 下の時計と順序を置き換える（原文は経緯として残す）。**問い**（事前登録）: 本番分布で would-be gate 率が offline の予測 ±6 pt に収まるか、latency p95 が cycle の待ちに乗らないか、answered 率が落ちないか。**n = 300** answered 行（二項の 95% CI 半幅 ≈ 1/√n = ±5.7 pt）を切替時点から数える。到達率は読みのたびに実測し、予定日を幅で書く（`scripts/relevance_shadow_reading.py --since … --n 300` の `readiness` 節）。到達日に **face gate** を開く — 曜日不問、土曜の weekly-gate とは別（weekly-gate は値層専用のまま）— そして [RFC-0046](../../rfcs/0046-relevance-gate-score4-logprobs-shadow.md) の Status に keep / kill / continue の 1 語を書く。**stuck**: 14 日で n に届かなければ延長せず決める（retire か問いを小さく）。**順序**: relevance 面は Tier L（誤りの向きが縮小側 — 2026-09-26 の読みで would-be 0.22〜0.39 対 live 0.58）なので **enforce-first + paired**: 閾値 `relevance_threshold_score4` を切替の前に凍結 opus ラベルで置き、gate を P(directly on-topic) で切りながら、自由生成の score も毎回問い同じ行に記録する（`gate_source` / `enforce_gate` / `enforce_reason` / `enforce_threshold`）。旧呼び出しを落とすのは face gate で keep になってから。**kill switch**: `DECISION_ENFORCE` 不在（次のセッションから live gate に戻る）。**ラベル集合の失効**: ラベルは `identity.md`・prompt・model を sha で pin する（`scripts/relevance_label_set.py check`）。pin した identity が adopt で置き換わり、オーナーが再ラベルしないと決めた時に失効する。

- **enforce か retire かの読み。** 土曜の読みを 4 回重ねたとき、または累計の `answered` 行が 1,000 を超えたときの早い方で期日になる。時計は、オーナーが scheduled session の環境に `DECISION_MODEL=gemma4:e4b DECISION_FACES=relevance` を置いた後の最初の土曜に始まる。この launchd の変更は人間ゲート。読みで比べるもの:
  - would-be gate 率と live gate 率
  - latency p95 と cycle の待ち時間
  - answered 率

  オーナーが enforce（別 ADR: `RelevanceScore.score` を P(top) に、`reason: "score4"`、閾値は別の `relevance_threshold_score4`）か retire を決める。閾値はこれらの読みの後に置き、前には置かない。
- **土曜 8 回で answered 1,000 行に届かない**なら、静かな計器。1 commit で判断の半分を消す: `decision_*` 欄、`relevance` の面、census の `decision_reason` enum、読み値 script。書き手は残り、ADR-0075 の記録として `live_*` と `content_*` の欄を書き続ける。
- **本番の生成モデルが gemma4:e4b でなくなる。** AUC 0.944 は gemma で測った値なので、shadow から読み直す。
- `config/prompts/relevance.md` か閾値（0.82 / 0.65 / 0.70）が変わる、または ADR-0112 の `ScoreQuestion` / `OllamaLogprobsDecisionBackend` が変わる: shadow の比べ方が動いた。

  > **注記（2026-10-07）**: 本番の値は 0.80 / 0.70 / 0.70 だった（Context の注記）。追補以降、feed は `relevance.md` もこの 3 つの切りも読まない。効いている閾値は `relevance_score4`（0.3）と、submolt-scope 用の `relevance`（0.80）。
  >
  > **注記（2026-10-09、追補 2）**: 効いている閾値は `relevance_score4` だけになった — submolt-scope もこれを読む。

### Consumption plan

> **注記（2026-09-26、[RFC-0047](../../rfcs/0047-face-eval-loop.md)）**: (a) 判断役（オーナーか judge-tier セッション）が `relevance_shadow_reading.py` を曜日不問で走らせて読み、n = 300 の到達日に face gate を開く。(b) 問いと n は Review-when の注記のとおり。決めるのは keep（旧呼び出しを落とし、150 行のラベル集合を lab ratchet として凍結）か kill（`DECISION_ENFORCE` を外し、理由を 1 行）。(c) stuck 14 日 → 1 commit で retire（hook の判断の半分・env・census の enum。`live_*` 欄は ADR-0075 の記録として残る）。ラベル集合は pin した identity とともに失効する。下の「土曜 4 回 / 1,000 行 / 土曜 8 回」の時計は置き換えた。

- (a) 土曜の weekly-gate が `relevance_shadow_reading.py` の出力を読む。
- (b) 4 回の読みの後、または累計 answered 行が 1,000 を超えた時点で、enforce（閾値を確定して gate を差し替える）か retire を決める。判断材料は would-be gate 率と live gate 率の差、latency p95 が 1 cycle に足す時間、answered 率。閾値は読みの後に置く。
- (c) enforce の ADR が着地したら、shadow の欄は本番の記録になり、ログは残る。土曜 8 回で answered 1,000 行に届かなければ、Review-when に書いたとおり判断の半分を 1 commit で消す。書き手は残る。

> **注記（2027-01-02、ADR-0101 T4 第 3 回）**: どの計画も名指していなかった `logs/feed-order-*.jsonl` と `logs/reply-order-*.jsonl`（候補ごとの順位と理由、RFC-0075）の計画。(a) weekly-report のセッションが毎週 census で両方を読む。(b) 2027-02-27 のゲートで、この注記より後にこの読みが起票かゲートの裁定に使われたかをオーナーが見る。(c) 使われていなければ毎週の読みをやめ、census の問いから 2 行を外す。書き手は本番の記録として残る（ADR-0075）。

## Alternatives Considered

- **enforce を直接入れる。** 却下。gate の変更は行動への介入。本番の would-be gate 率と latency を見ずに閾値を置くと、RFC-0044 と同じ形になる（offline では成立、本番の代価は未測定）。
- **live の呼び出しを temperature 0 にする。** 却下。この面では効かないと実測済み（+0.015）。
- **live の閾値を上げる（0.82 → 0.9）。** 却下。記録値は離散なので、0.9 以上は実質同じ行。甘さは切りでなく生成の形にある。
- **ADR-0112 の switch だけを使う（`DECISION_MODEL` で全部の面が点く）。** 却下。skill selection の shadow は候補が無いので取り下げた。relevance を点けてもそれを戻してはならない。
- **backend があるときだけ行を書く。** 却下。live の半分は gate の最初の再生可能な記録（ADR-0075）で、判断の半分が null でも代価は無い。
- **markdown の `## Domain` / `## Post` の state。** 却下。arm C が測ったものではない。shadow が、自分を正当化した数字と同じものを読むために JSON の state を保つ。
- **domain に憲法の axioms を入れる。** 未決 — 再訪条件: enforce の前に A/B で確かめる。live の呼び出しは identity + axioms で走るが、arm C はそうではなかったため。

  > **注記（2026-09-26、[RFC-0046](../../rfcs/0046-relevance-gate-score4-logprobs-shadow.md)）**: 決着 — 採用。梯子が A/B（Cx 対 C）だった。決定 3 の注記を参照。

## Consequences

### Positive

- relevance gate が、shadow の有無にかかわらず再生可能な記録を得る。
- shadow は本番のモデルで走り、モデルの交代が無い（`exclusive=False`）。新しい依存も新しい外向き URL も無い。
- 面によって seam が足し算になる。後の面（submolt selection、post-gate）は、`DECISION_FACES_KNOWN` の 1 つの名前と、呼び出し箇所の 1 つの確認で済む。
- 再生と本番の shadow が state の組み立てと prompt ファイルを 1 つずつ共有するので、ずれようがない。

### Negative

- 面を点けると、記録される判断ごとに gemma の呼び出しが 1 回増える。週約 736 × 3 秒 ≈ 35 分の GPU に、失敗した読み 1 回につき 1 呼び出しが加わり、`decision_latency_ms` がその代価を測る。served と別の `DECISION_MODEL` にすると relevance の呼び出しのたびに gemma も降ろされる。文書にした構成は同じモデル。
- ログには他エージェントの投稿 preview が base64 で入る。submolt-scope と同じく平文の注入面ではないが、週約 736 行ずつ増える。
- shadow の間、gate の甘さは今のまま。
- enforce の事前値は未計算（上記）。

### Reversal cost

`relevance_gate.py`、`core/relevance_state.py`、hook、census の行、読み値 script、prompt ファイルを消す。再生スクリプトの文言はリテラルに戻る。書かれた行はデータとして残る。

### Neutral

- ADR-0112 の kill switch の意味は「モデル設定あり かつ 面が並んでいる」になった。既定の集合は、既存のどの構成の挙動も変えない。

## References

- [RFC-0046](../../rfcs/0046-relevance-gate-score4-logprobs-shadow.md) — タスク
- [RFC-0045](../../rfcs/0045-relevance-judgment-jev-proximity-replay.md) と [docs/evidence/rfc-0045/](../evidence/rfc-0045/README.md) — 数字
- [ADR-0112](./0112-decision-backend-seam-and-shadow-skill-decision.ja.md) — seam（面が加わった）
- [ADR-0076](./0076-skill-selection-shadow-instrument.ja.md) — shadow の形
- [ADR-0075](./0075-observability-by-default.ja.md) — 記録の義務
- [ADR-0101](./0101-instrument-dissolution-mandate.ja.md) — 消費計画
- [ADR-0054](./0054-externalize-llm-instruction-text-to-prompts.ja.md) — prompt ファイル
- [ADR-0107](./0107-instrument-census-and-episode-log-folder.ja.md) — census
